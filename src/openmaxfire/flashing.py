"""Authenticated J3 firmware planning, rehearsal, and bench workflow.

The resident MaxFire loader is a separate binary protocol from the normal
ASCII service protocol.  This module is deliberately narrow: it accepts only
the exact authenticated factory Downloader images in :mod:`firmware_catalog`,
never sends the application's ``CW0FC4`` reset command. The general rehearsal,
programming, and recovery executors accept only exact in-process simulator
transports. A separate prototype path accepts the exact built-in serial
transport for the measured target-powered ADuM1201 cable, leaves reset entirely
manual, and requires durable evidence of one fresh zero-write rehearsal
before an ``E3`` frame can be transmitted.

That prototype path is not a consumer updater or a production qualification.
External PICkit recovery, expendable hardware, independent readback, and the
project-wide qualification matrix remain mandatory.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import time
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Callable, Mapping, TextIO

from .audit import AuditTrail
from .backup import build_eeprom_backup, save_json_document
from .client import MaxFireClient, StoveIdentity
from .compatibility import (
    PROJECT_CONTACT_EMAIL,
    PROJECT_URL,
    firmware_version_is_known_unsupported,
    require_supported_profile,
)
from .errors import (
    SafetyInterlockError,
    UnsupportedFirmwareError,
    VerificationError,
)
from .firmware import (
    LOADER_CHECKSUM_ACCEPTED_RESPONSE,
    LOADER_CHECKSUM_REJECTED_RESPONSE,
    LOADER_COMPLETE_REQUEST,
    LOADER_COMPLETE_RESPONSE,
    LOADER_IDENTIFY_REQUEST,
    LOADER_IDENTIFY_RESPONSE,
    LOADER_WRITE_FAILED_RESPONSE,
    LOADER_WRITE_VERIFIED_RESPONSE,
    FirmwareImage,
    FirmwareVariant,
    build_program_blocks,
)
from .firmware_catalog import FIRMWARE_CORPUS, FirmwareCorpusEntry
from .loader import (
    LoaderAttemptOutcome,
    LoaderAttemptReceipt,
    LoaderBlockReceipt,
    LoaderPlan,
    LoaderPolicy,
    LoaderState,
    build_loader_plan,
    execute_loader_plan,
)
from .profiles import ControllerProfile, PROFILES_BY_KEY, select_profile
from .protocol import AddressedResponse, ProtocolError, TelemetryResponse
from .transport import SerialTransport, Transport


LOADER_BAUDRATE = 9600
# Loader receive() starts with a count of three, but a pre-set TMR1IF consumes
# the first count immediately.  T1CON=0x21 clocks Timer1 from Fosc/4 with a
# 1:4 prescaler, leaving two real overflows from TMR1H=0x0B: about 200 ms at
# the photographed 10.000 MHz oscillator.  Host probes still need a much
# shorter read timeout than normal register traffic so several EA bytes land
# inside that window.
LOADER_BOOT_WINDOW_ESTIMATE_SECONDS = 0.200
RECOVERY_MARKER_FILENAME = "RECOVERY_REQUIRED.txt"
FLASH_STATE_FILENAME = "state.json"
RECOVERY_MANIFEST_FILENAME = "recovery-manifest.json"
RECOVERY_DELEGATION_FILENAME = "RECOVERY_DELEGATED_TO.json"
UNSUPPORTED_FIRMWARE_MESSAGE = (
    "firmware 2.73 is documented but not preserved or supported; contact "
    f"{PROJECT_CONTACT_EMAIL} or visit {PROJECT_URL}"
)
MANUAL_RESET_FIXTURE = "target-powered-adum1201-manual-reset.v1"
MANUAL_RESET_MINIMUM_REHEARSALS = 1


@dataclass(frozen=True, slots=True)
class ApprovedFirmware:
    """One exact factory image approved for the J3 resident loader."""

    entry: FirmwareCorpusEntry
    target_profile_key: str
    application_baudrate: int
    block_count: int
    wire_sha256: str

    @property
    def firmware_version(self) -> str:
        return self.entry.firmware_version

    @property
    def target_profile(self) -> ControllerProfile:
        return PROFILES_BY_KEY[self.target_profile_key]

    def to_dict(self) -> dict[str, object]:
        return {
            "firmware_version": self.firmware_version,
            "filename": self.entry.filename,
            "sha256": self.entry.sha256,
            "variant": self.entry.variant.value,
            "target_profile_key": self.target_profile_key,
            "loader_baudrate": LOADER_BAUDRATE,
            "application_baudrate": self.application_baudrate,
            "block_count": self.block_count,
            "wire_sha256": self.wire_sha256,
        }


_TARGET_PROFILE_BY_VERSION = {
    "2.06": "fw206-format05",
    "2.70": "fw270-format07",
    "2.71": "fw271-format07",
}

_ALLOWED_FORWARD_TRANSITIONS = {
    ("2.02", "2.06"),
    ("2.06", "2.70"),
    ("2.70", "2.71"),
}

_WIRE_AUTHENTICATION_BY_VERSION = {
    "2.06": (476, "2a88353ae8b916589c9a2e14c5e1e20e829dd8ce18c0adf1f7a136a478104d52"),
    "2.70": (481, "b8a80f01b099cd7371ebda7b103babc315ebef3e01fb4b1b2d5245786117b381"),
    "2.71": (486, "214d9c93864b9b27df7f45d299fc12bdc1ca4865ed9ea67aa23efc2c223a5b7d"),
}

APPROVED_FIRMWARE: Mapping[str, ApprovedFirmware] = {
    entry.sha256: ApprovedFirmware(
        entry,
        _TARGET_PROFILE_BY_VERSION[entry.firmware_version],
        PROFILES_BY_KEY[_TARGET_PROFILE_BY_VERSION[entry.firmware_version]].baudrates[0],
        _WIRE_AUTHENTICATION_BY_VERSION[entry.firmware_version][0],
        _WIRE_AUTHENTICATION_BY_VERSION[entry.firmware_version][1],
    )
    for entry in FIRMWARE_CORPUS
    if entry.firmware_version in _TARGET_PROFILE_BY_VERSION
    and entry.variant in (FirmwareVariant.DOWNLOADER, FirmwareVariant.EMBEDDED)
}


def _looks_like_273(image: FirmwareImage) -> bool:
    normalized = image.filename.casefold().replace("_", "").replace("-", "")
    return (
        firmware_version_is_known_unsupported(image.firmware_version)
        or "0273" in normalized
        or "2.73" in normalized
    )


def approve_live_firmware(image: FirmwareImage) -> ApprovedFirmware:
    """Authenticate an exact vendor J3 image or fail without a bypass."""

    if _looks_like_273(image):
        raise UnsupportedFirmwareError(UNSUPPORTED_FIRMWARE_MESSAGE)
    approved = APPROVED_FIRMWARE.get(image.sha256)
    if approved is None:
        raise VerificationError(
            "firmware SHA-256 is not in the authenticated J3 allowlist; unknown, "
            "modified, PICkit, and unpreserved images are blocked. Contact "
            f"{PROJECT_CONTACT_EMAIL} or visit {PROJECT_URL} if this is an "
            "unlisted original image"
        )
    entry = approved.entry
    mismatches: list[str] = []
    if image.filename != entry.filename:
        mismatches.append("filename")
    if image.firmware_version != entry.firmware_version:
        mismatches.append("firmware version")
    if image.variant is not entry.variant:
        mismatches.append("delivery variant")
    if len(image.program_words) != entry.program_words:
        mismatches.append("program-word count")
    if image.configuration_word != entry.configuration_word:
        mismatches.append("configuration word")
    if mismatches:
        raise VerificationError(
            "authenticated firmware metadata mismatch: " + ", ".join(mismatches)
        )
    blocks = build_program_blocks(image)
    if (
        len(blocks) != approved.block_count
        or _loader_frames_sha256(blocks) != approved.wire_sha256
    ):
        raise VerificationError("authenticated firmware loader-frame sequence mismatch")
    return approved


def _loader_frames_sha256(blocks) -> str:
    digest = hashlib.sha256()
    for block in blocks:
        frame = block.frame
        digest.update(len(frame).to_bytes(2, "big"))
        digest.update(frame)
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class FlashSafetyInterlocks:
    """Human-observable manual-reset bench prerequisites.

    These fields describe the target-powered ADuM1201 cable that was built and
    measured, not the retired bare-FTDI or direct-RTS reset arrangements. The
    control-wire and isolation assertions are intentionally physical: no
    serial-driver setting can prove them.
    """

    cold_expendable_bench_target: bool = False
    igniters_physically_unplugged: bool = False
    actuator_loads_physically_unplugged: bool = False
    verified_isolated_j3_wiring: bool = False
    j3_pin3_voltage: float | None = None
    ftdi_vcc_host_side_only: bool = False
    ftdi_control_wires_disconnected: bool = False
    host_target_grounds_isolated: bool = False
    manual_reset_method_ready: bool = False
    pickit_disconnected: bool = False
    pickit_recovery_tested_on_spare: bool = False
    computer_power_stable: bool = False
    target_power_stable_during_write: bool = False
    calibration_plan_ready: bool = False
    downgrade_stale_flash_accepted: bool = False
    recovery_target_matches_backup: bool = False

    def __post_init__(self) -> None:
        boolean_fields = (
            "cold_expendable_bench_target",
            "igniters_physically_unplugged",
            "actuator_loads_physically_unplugged",
            "verified_isolated_j3_wiring",
            "ftdi_vcc_host_side_only",
            "ftdi_control_wires_disconnected",
            "host_target_grounds_isolated",
            "manual_reset_method_ready",
            "pickit_disconnected",
            "pickit_recovery_tested_on_spare",
            "computer_power_stable",
            "target_power_stable_during_write",
            "calibration_plan_ready",
            "downgrade_stale_flash_accepted",
            "recovery_target_matches_backup",
        )
        for name in boolean_fields:
            if not isinstance(getattr(self, name), bool):
                raise TypeError(f"{name} must be a boolean")
        if self.j3_pin3_voltage is not None and (
            isinstance(self.j3_pin3_voltage, bool)
            or not isinstance(self.j3_pin3_voltage, (int, float))
            or not math.isfinite(self.j3_pin3_voltage)
            or not 0 <= self.j3_pin3_voltage <= 6
        ):
            raise ValueError("j3_pin3_voltage must be between 0 and 6 V")

    def missing(
        self,
        *,
        calibration_required: bool,
        downgrade: bool,
        recovery_mode: bool = False,
    ) -> tuple[str, ...]:
        j3_supply_verified = self.j3_pin3_voltage is not None and (
            4.75 <= self.j3_pin3_voltage <= 5.25
        )
        requirements = {
            "target is a cold, expendable bench controller": (
                self.cold_expendable_bench_target
            ),
            "both igniters are physically unplugged": self.igniters_physically_unplugged,
            "hazardous actuator loads are physically unplugged": (
                self.actuator_loads_physically_unplugged
            ),
            "J3 uses the photographed and continuity-checked isolated TX/RX wiring": (
                self.verified_isolated_j3_wiring
            ),
            "J3 pin 3 target supply is measured between 4.75 V and 5.25 V": (
                j3_supply_verified
            ),
            "FTDI red VCC powers only the ADuM host side": (
                self.ftdi_vcc_host_side_only
            ),
            "FTDI green RTS# and brown CTS# are physically disconnected and insulated": (
                self.ftdi_control_wires_disconnected
            ),
            "host and target grounds remain isolated": self.host_target_grounds_isolated,
            "manual target reset method is ready; software reset is absent": (
                self.manual_reset_method_ready
            ),
            "PICkit is physically disconnected during J3 operation": (
                self.pickit_disconnected
            ),
            "PICkit recovery was tested on a spare PIC/controller": (
                self.pickit_recovery_tested_on_spare
            ),
            "computer power is stable and the lid will remain open": (
                self.computer_power_stable
            ),
            "target power will remain stable after manual reset and throughout writes": (
                self.target_power_stable_during_write
            ),
        }
        if calibration_required:
            requirements["post-flash calibration/Format plan is ready"] = (
                self.calibration_plan_ready
            )
        if downgrade:
            requirements["sparse-downgrade stale Flash risk is accepted"] = (
                self.downgrade_stale_flash_accepted
            )
        if recovery_mode:
            requirements["physical recovery target matches the saved backup"] = (
                self.recovery_target_matches_backup
            )
        return tuple(label for label, satisfied in requirements.items() if not satisfied)

    def validate(
        self,
        *,
        calibration_required: bool,
        downgrade: bool,
        recovery_mode: bool = False,
    ) -> None:
        missing = self.missing(
            calibration_required=calibration_required,
            downgrade=downgrade,
            recovery_mode=recovery_mode,
        )
        if missing:
            raise SafetyInterlockError(
                "J3 workflow safety prerequisites are not satisfied: "
                + "; ".join(missing)
            )

    def to_dict(self) -> dict[str, object]:
        return {
            "cold_expendable_bench_target": self.cold_expendable_bench_target,
            "igniters_physically_unplugged": self.igniters_physically_unplugged,
            "actuator_loads_physically_unplugged": (
                self.actuator_loads_physically_unplugged
            ),
            "verified_isolated_j3_wiring": self.verified_isolated_j3_wiring,
            "j3_pin3_voltage": self.j3_pin3_voltage,
            "ftdi_vcc_host_side_only": self.ftdi_vcc_host_side_only,
            "ftdi_control_wires_disconnected": self.ftdi_control_wires_disconnected,
            "host_target_grounds_isolated": self.host_target_grounds_isolated,
            "manual_reset_method_ready": self.manual_reset_method_ready,
            "pickit_disconnected": self.pickit_disconnected,
            "pickit_recovery_tested_on_spare": self.pickit_recovery_tested_on_spare,
            "computer_power_stable": self.computer_power_stable,
            "target_power_stable_during_write": self.target_power_stable_during_write,
            "calibration_plan_ready": self.calibration_plan_ready,
            "downgrade_stale_flash_accepted": self.downgrade_stale_flash_accepted,
            "recovery_target_matches_backup": self.recovery_target_matches_backup,
        }


def _version_key(version: str) -> tuple[int, int]:
    major, minor = version.split(".", 1)
    return int(major), int(minor)


@dataclass(frozen=True, slots=True)
class LiveLoaderPolicy:
    """Outcome-specific retry limits for loader simulation and rehearsal.

    ``identify_retry_delay`` paces the non-writing ``EA`` loop independently;
    ``retry_delay`` applies only before a repeated program-block transmission.
    Checksum rejection proves no write began. A timeout before ``E7`` is still
    ambiguous because a reply can be lost, so only the identical row is ever
    replayed. A timeout after an observed ``E7`` receives one cautious replay.
    ``E5`` already includes the PIC loader's two internal row-write attempts:
    one host retry is allowed, while a second ``E5`` anywhere in the session
    aborts as a likely systemic power/contact/PIC problem. Unexpected bytes and
    transport errors are never retried blindly.
    """

    identify_attempts: int = 1500
    checksum_retries: int = 2
    pre_accept_timeout_retries: int = 2
    post_accept_timeout_retries: int = 1
    write_failure_retries: int = 1
    max_block_transmissions: int = 4
    retry_delay: float = 0.020
    probe_timeout: float = 0.020
    post_identify_settle_delay: float = 0.0
    response_timeout: float = 0.50
    identify_retry_delay: float = 0.0

    def __post_init__(self) -> None:
        if (
            isinstance(self.identify_attempts, bool)
            or not isinstance(self.identify_attempts, int)
            or not 1 <= self.identify_attempts <= 5000
        ):
            raise ValueError("identify_attempts must be between 1 and 5000")
        retry_fields = {
            "checksum_retries": self.checksum_retries,
            "pre_accept_timeout_retries": self.pre_accept_timeout_retries,
            "post_accept_timeout_retries": self.post_accept_timeout_retries,
            "write_failure_retries": self.write_failure_retries,
        }
        for name, value in retry_fields.items():
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 0 <= value <= 3
            ):
                raise ValueError(f"{name} must be between 0 and 3")
        if (
            isinstance(self.max_block_transmissions, bool)
            or not isinstance(self.max_block_transmissions, int)
            or not 1 <= self.max_block_transmissions <= 5
        ):
            raise ValueError("max_block_transmissions must be between 1 and 5")
        if (
            isinstance(self.retry_delay, bool)
            or not isinstance(self.retry_delay, (int, float))
            or not math.isfinite(self.retry_delay)
            or self.retry_delay < 0
            or self.retry_delay > 5
        ):
            raise ValueError("retry_delay must be between 0 and 5 seconds")
        if (
            isinstance(self.identify_retry_delay, bool)
            or not isinstance(self.identify_retry_delay, (int, float))
            or not math.isfinite(self.identify_retry_delay)
            or self.identify_retry_delay < 0
            or self.identify_retry_delay > 0.050
        ):
            raise ValueError(
                "identify_retry_delay must be between 0 and 0.050 seconds"
            )
        if (
            isinstance(self.probe_timeout, bool)
            or not isinstance(self.probe_timeout, (int, float))
            or not math.isfinite(self.probe_timeout)
            or not 0.001 <= self.probe_timeout <= 0.050
        ):
            raise ValueError("probe_timeout must be between 0.001 and 0.050 seconds")
        if (
            isinstance(self.post_identify_settle_delay, bool)
            or not isinstance(self.post_identify_settle_delay, (int, float))
            or not math.isfinite(self.post_identify_settle_delay)
            or self.post_identify_settle_delay < 0
            or self.post_identify_settle_delay > 5
        ):
            raise ValueError(
                "post_identify_settle_delay must be between 0 and 5 seconds"
            )
        if (
            isinstance(self.response_timeout, bool)
            or not isinstance(self.response_timeout, (int, float))
            or not math.isfinite(self.response_timeout)
            or not 0.05 <= self.response_timeout <= 5
        ):
            raise ValueError("response_timeout must be between 0.05 and 5 seconds")


class FlashJournal:
    """Crash-resistant state journal separate from the byte-exact audit."""

    SCHEMA = "openmaxfire.flash-journal.v1"

    def __init__(
        self,
        path: str | Path,
        *,
        metadata: Mapping[str, object],
    ):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._stream: TextIO = self.path.open("x", encoding="utf-8", newline="\n")
        self._sequence = 0
        self.record("session", metadata=dict(metadata))

    def record(self, event: str, **fields: object) -> None:
        if not event:
            raise ValueError("journal event name cannot be empty")
        self._sequence += 1
        document = {
            **fields,
            "schema": self.SCHEMA,
            "sequence": self._sequence,
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "monotonic_ns": time.perf_counter_ns(),
            "event": event,
        }
        self._stream.write(json.dumps(document, sort_keys=True) + "\n")
        self._stream.flush()
        os.fsync(self._stream.fileno())

    def close(self) -> None:
        if not self._stream.closed:
            self._stream.close()


class FlashSessionStatus(str, Enum):
    """Durable, operator-facing state of one physical flash attempt."""

    INITIALIZING = "initializing"
    PREPARED = "prepared"
    REHEARSAL_ARMED = "rehearsal_armed"
    REHEARSAL_FAILED = "rehearsal_failed_no_flash_written"
    REHEARSAL_COMPLETE = "rehearsal_complete_no_flash_written"
    PROGRAMMING = "programming_recovery_required_until_verified"
    RECOVERY_REQUIRED = "recovery_required"
    VERIFYING = "verifying_recovery_still_available"
    CALIBRATION_REQUIRED = "programming_verified_calibration_required"
    COMPLETE = "complete_verified"
    ABORTED_SAFE = "aborted_before_programming"
    FAILED_SAFE = "failed_before_programming"


def _fsync_directory(path: Path) -> None:
    """Best-effort directory durability on platforms that support it."""

    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _atomic_write_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        _fsync_directory(path.parent)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def _atomic_write_json(path: Path, document: Mapping[str, object]) -> None:
    encoded = (json.dumps(dict(document), indent=2, sort_keys=True) + "\n").encode(
        "utf-8"
    )
    _atomic_write_bytes(path, encoded)


def _exclusive_write_json(path: Path, document: Mapping[str, object]) -> None:
    """Create one small coordination record without replacing a peer's file."""

    encoded = (json.dumps(dict(document), indent=2, sort_keys=True) + "\n").encode(
        "utf-8"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        with os.fdopen(descriptor, "wb", closefd=True) as stream:
            descriptor = -1
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    _fsync_directory(path.parent)


class FlashSessionState:
    """Atomically updated state plus a conspicuous recovery marker.

    The marker is created *before* the first possible ``E3`` transmission and
    is removed only after target identity and unchanged EEPROM are verified.
    A killed process therefore leaves a self-contained recovery instruction
    beside the exact firmware copy and pre-flash backup.
    """

    SCHEMA = "openmaxfire.flash-session-state.v1"

    def __init__(self, directory: str | Path, *, metadata: Mapping[str, object]):
        self.directory = Path(directory)
        self.path = self.directory / FLASH_STATE_FILENAME
        self.marker_path = self.directory / RECOVERY_MARKER_FILENAME
        self._sequence = 0
        self._metadata = dict(metadata)
        self.transition(
            FlashSessionStatus.INITIALIZING,
            message="session created; no firmware block has been sent",
            recovery_required=False,
        )

    def transition(
        self,
        status: FlashSessionStatus,
        *,
        message: str,
        recovery_required: bool,
        **fields: object,
    ) -> Mapping[str, object]:
        if not isinstance(status, FlashSessionStatus):
            raise TypeError("status must be a FlashSessionStatus")
        if not isinstance(message, str) or not message.strip():
            raise ValueError("flash-session state message cannot be empty")
        self._sequence += 1
        document: dict[str, object] = {
            **fields,
            "schema": self.SCHEMA,
            "sequence": self._sequence,
            "updated_utc": datetime.now(timezone.utc).isoformat(),
            "status": status.value,
            "recovery_required": recovery_required,
            "message": message.strip(),
            "metadata": dict(self._metadata),
        }
        if recovery_required:
            marker = (
                "OPENMAXFIRE RECOVERY REQUIRED\n\n"
                "Do not operate the stove or reconnect the igniters. Do not delete or "
                "edit this directory. Physical J3 recovery is currently disabled. Use "
                "the documented conservative external-programmer/PICkit recovery "
                "procedure; any separately reviewed recovery must replay the exact "
                "image from block zero. Do not improvise a second J3 attempt. Preserve the exact "
                "target-powered ADuM1201 cable and manual-reset evidence, keep FTDI "
                "RTS#/CTS# physically parked, and never return to the rejected direct-"
                "diode or bare-FTDI reset paths.\n"
            ).encode("utf-8")
            _atomic_write_bytes(self.marker_path, marker)
        _atomic_write_json(self.path, document)
        if not recovery_required and self.marker_path.exists():
            self.marker_path.unlink()
            _fsync_directory(self.directory)
        return document


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def preserve_recovery_bundle(
    source_image: str | Path,
    image: FirmwareImage,
    preparation: Mapping[str, object],
    *,
    session_dir: str | Path,
) -> Mapping[str, object]:
    """Preserve the exact approved HEX and hash-bound preflight artifacts."""

    source = Path(source_image)
    directory = Path(session_dir)
    preparation_path = directory / "preparation.json"
    backup_path = directory / "eeprom-before.json"
    if not preparation_path.is_file() or not backup_path.is_file():
        raise VerificationError("recovery bundle requires preparation and EEPROM backup")
    rescue = directory / "rescue"
    rescue.mkdir(parents=False, exist_ok=False)
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != image.sha256:
        raise VerificationError("firmware file changed after it was authenticated")
    destination = rescue / image.filename
    if destination.exists():
        raise FileExistsError(destination)
    _atomic_write_bytes(destination, raw)
    if _file_sha256(destination) != image.sha256:
        raise VerificationError("preserved recovery image failed its SHA-256 readback")

    manifest: dict[str, object] = {
        "schema": "openmaxfire.recovery-manifest.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "firmware_filename": image.filename,
        "firmware_sha256": image.sha256,
        "firmware_size": len(raw),
        "preparation_sha256": _file_sha256(preparation_path),
        "eeprom_backup_sha256": _file_sha256(backup_path),
        "current_profile": preparation.get("current_profile", {}).get("key")
        if isinstance(preparation.get("current_profile"), Mapping)
        else None,
        "target_profile": preparation.get("approved_firmware", {}).get(
            "target_profile_key"
        )
        if isinstance(preparation.get("approved_firmware"), Mapping)
        else None,
        "replay_rule": "exact image from block zero; arbitrary checkpoint resume forbidden",
    }
    _atomic_write_json(rescue / RECOVERY_MANIFEST_FILENAME, manifest)
    return manifest


def _identity_document_matches(
    document: object,
    identity: StoveIdentity,
) -> bool:
    """Compare recovery identities across additive serialization changes.

    Recovery bundles created before v0.11 do not contain the structured
    ``support`` decision.  Their hash-bound core identity remains valid, while
    a present support document must still agree with the current decision.
    """

    if not isinstance(document, Mapping):
        return False
    expected = identity.to_dict()
    core_keys = (
        "firmware_version",
        "data_format",
        "probe_ok",
        "recognized_static_pairing",
        "profile_key",
        "registers",
    )
    if any(document.get(key) != expected[key] for key in core_keys):
        return False
    return "support" not in document or document["support"] == expected["support"]


def load_recovery_bundle(
    session_dir: str | Path,
    *,
    supplied_image: str | Path | None = None,
) -> tuple[FirmwareImage, Mapping[str, object], Mapping[str, object], Mapping[str, object]]:
    """Authenticate a self-contained prior session for exact-image replay."""

    directory = Path(session_dir)
    rescue = directory / "rescue"
    delegation_path = directory / RECOVERY_DELEGATION_FILENAME
    if delegation_path.exists():
        try:
            delegation = json.loads(delegation_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            delegation = {}
        successor = (
            delegation.get("recovery_session")
            if isinstance(delegation, Mapping)
            else None
        )
        detail = f"; use {successor}" if isinstance(successor, str) else ""
        raise VerificationError(
            "recovery responsibility was already delegated to a newer session"
            + detail
        )
    marker_path = directory / RECOVERY_MARKER_FILENAME
    state_path = directory / FLASH_STATE_FILENAME
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VerificationError(
            "recovery source has no readable durable flash state"
        ) from exc
    if (
        not marker_path.is_file()
        or not isinstance(state, Mapping)
        or state.get("schema") != FlashSessionState.SCHEMA
        or state.get("recovery_required") is not True
    ):
        raise VerificationError(
            "recovery source is not marked as an unresolved interrupted session"
        )
    manifest_path = rescue / RECOVERY_MANIFEST_FILENAME
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VerificationError(
            "recovery session has no readable authenticated recovery manifest"
        ) from exc
    if not isinstance(manifest, Mapping) or manifest.get("schema") != (
        "openmaxfire.recovery-manifest.v1"
    ):
        raise VerificationError("recovery manifest schema is not recognized")
    filename = manifest.get("firmware_filename")
    expected_sha = manifest.get("firmware_sha256")
    if (
        not isinstance(filename, str)
        or Path(filename).name != filename
        or not isinstance(expected_sha, str)
    ):
        raise VerificationError("recovery manifest firmware identity is invalid")
    state_metadata = state.get("metadata")
    if (
        not isinstance(state_metadata, Mapping)
        or state_metadata.get("image_sha256") != expected_sha
    ):
        raise VerificationError(
            "recovery state and manifest identify different firmware images"
        )
    image_path = rescue / filename
    preparation_path = directory / "preparation.json"
    backup_path = directory / "eeprom-before.json"
    checks = (
        (image_path, expected_sha, "firmware"),
        (preparation_path, manifest.get("preparation_sha256"), "preparation"),
        (backup_path, manifest.get("eeprom_backup_sha256"), "EEPROM backup"),
    )
    for path, expected, label in checks:
        if not isinstance(expected, str) or not path.is_file():
            raise VerificationError(f"recovery {label} artifact is missing")
        if _file_sha256(path) != expected:
            raise VerificationError(f"recovery {label} artifact SHA-256 mismatch")
    expected_size = manifest.get("firmware_size")
    if (
        isinstance(expected_size, bool)
        or not isinstance(expected_size, int)
        or expected_size < 1
        or image_path.stat().st_size != expected_size
    ):
        raise VerificationError("recovery firmware size does not match its manifest")
    image = FirmwareImage.load(image_path)
    approved = approve_live_firmware(image)
    if image.sha256 != expected_sha:
        raise VerificationError("recovery image does not match its manifest")
    if supplied_image is not None:
        supplied = FirmwareImage.load(supplied_image)
        approve_live_firmware(supplied)
        if supplied.sha256 != image.sha256:
            raise VerificationError(
                "supplied recovery image differs from the exact session image"
            )
    try:
        preparation = json.loads(preparation_path.read_text(encoding="utf-8"))
        backup = json.loads(backup_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise VerificationError("recovery JSON artifact is malformed") from exc
    if not isinstance(preparation, Mapping) or not isinstance(backup, Mapping):
        raise VerificationError("recovery artifacts must be JSON objects")
    approved_document = preparation.get("approved_firmware")
    plan_document = preparation.get("loader_plan")
    current_document = preparation.get("current_profile")
    if (
        not isinstance(approved_document, Mapping)
        or approved_document.get("sha256") != image.sha256
        or approved_document.get("filename") != image.filename
        or approved_document.get("target_profile_key") != approved.target_profile_key
        or approved_document.get("wire_sha256") != approved.wire_sha256
        or approved_document.get("block_count") != approved.block_count
        or not isinstance(plan_document, Mapping)
        or plan_document.get("image_sha256") != image.sha256
        or plan_document.get("profile_key") != manifest.get("current_profile")
        or not isinstance(current_document, Mapping)
        or current_document.get("key") != manifest.get("current_profile")
        or manifest.get("target_profile") != approved.target_profile_key
    ):
        raise VerificationError(
            "recovery preparation, manifest, and approved firmware do not agree"
        )
    backup_identity = _backup_identity(backup)
    backup_profile = require_supported_profile(backup_identity)
    backup_eeprom = _backup_eeprom(backup)
    if (
        backup_profile.key != manifest.get("current_profile")
        or not _identity_document_matches(
            preparation.get("current_identity"), backup_identity
        )
        or preparation.get("eeprom_before_sha256") != _eeprom_sha256(backup_eeprom)
    ):
        raise VerificationError(
            "recovery preparation and EEPROM backup identify different controllers"
        )
    return image, preparation, backup, manifest


def delegate_recovery_source(
    source_session: str | Path,
    recovery_session: str | Path,
    *,
    image_sha256: str,
) -> Mapping[str, object]:
    """Atomically hand unresolved recovery responsibility to a new session.

    The new session must already contain its own recovery marker and exact
    rescue bundle. A failed recovery is then continued from that newer session,
    while the old bundle cannot be replayed again accidentally.
    """

    source = Path(source_session)
    successor = Path(recovery_session)
    source_resolved = source.resolve()
    successor_resolved = successor.resolve()
    if source_resolved == successor_resolved:
        raise VerificationError("a recovery session cannot delegate to itself")
    try:
        successor_image, _, _, _ = load_recovery_bundle(successor)
    except VerificationError as exc:
        raise VerificationError(
            "new recovery session is not an authenticated self-contained bundle; "
            "source was not delegated"
        ) from exc
    if successor_image.sha256 != image_sha256:
        raise VerificationError(
            "new recovery session identifies a different firmware image; "
            "source was not delegated"
        )
    marker = source / RECOVERY_MARKER_FILENAME
    if not marker.is_file():
        raise VerificationError("recovery source marker disappeared before delegation")
    try:
        relative_successor = os.path.relpath(
            successor_resolved,
            start=source_resolved.parent,
        )
        successor_reference = Path(relative_successor).as_posix()
    except ValueError:
        # Windows cannot express a relative path across drive letters. The
        # basename remains a portable human locator without leaking a home path.
        successor_reference = successor.name
    document: dict[str, object] = {
        "schema": "openmaxfire.recovery-delegation.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "image_sha256": image_sha256,
        "recovery_session": successor_reference,
        "rule": "continue any unresolved recovery from the delegated session",
    }
    _exclusive_write_json(source / RECOVERY_DELEGATION_FILENAME, document)
    marker.unlink()
    _fsync_directory(source)
    return document


@dataclass(frozen=True, slots=True)
class FlashPreparation:
    approved: ApprovedFirmware
    current_identity: StoveIdentity
    current_profile: ControllerProfile
    loader_plan: LoaderPlan
    eeprom_before: Mapping[int, int]
    eeprom_backup: Mapping[str, object]
    data_format_migration_required: bool
    calibration_required: bool
    downgrade: bool
    identity_confirmations: int = 0
    eeprom_confirmation_reads: int = 0
    recovery_mode: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": "openmaxfire.flash-preparation.v2",
            "approved_firmware": self.approved.to_dict(),
            "current_identity": self.current_identity.to_dict(),
            "current_profile": self.current_profile.to_dict(),
            "loader_plan": self.loader_plan.to_dict(),
            "data_format_migration_required": self.data_format_migration_required,
            "calibration_required": self.calibration_required,
            "downgrade": self.downgrade,
            "identity_confirmations": self.identity_confirmations,
            "eeprom_confirmation_reads": self.eeprom_confirmation_reads,
            "recovery_mode": self.recovery_mode,
            "eeprom_before_sha256": _eeprom_sha256(self.eeprom_before),
            "physical_e3_enabled": False,
            "safety_boundary": (
                "this preparation cannot authorize physical E3; the separate "
                "manual-reset prototype executor additionally requires a fresh "
                "verified zero-write rehearsal and armed recovery session"
            ),
        }


@dataclass(frozen=True, slots=True)
class ManualResetQualification:
    """Evidence summary that may unlock the experimental manual-reset writer.

    This is a prototype gate, not a production-release certificate. The full
    qualification plan still requires multiple specimens, instrumented power
    and signal traces, and independent PICkit whole-chip readback.
    """

    cable_id: str
    created_utc: str
    image_sha256: str
    current_profile_key: str
    controller_identity: Mapping[str, object]
    eeprom_sha256: str
    total_cycles: int
    consecutive_successes: int
    flash_write_commands_sent: int
    unexpected_tx_events: int
    evidence_sha256s: tuple[str, ...]
    anomalies: tuple[str, ...] = ()
    fixture: str = MANUAL_RESET_FIXTURE

    def __post_init__(self) -> None:
        if self.fixture != MANUAL_RESET_FIXTURE:
            raise VerificationError("manual-reset qualification fixture is not recognized")
        for name in ("cable_id", "created_utc", "current_profile_key"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise VerificationError(
                    f"manual-reset qualification {name} must be non-empty"
                )
        for name in ("image_sha256", "eeprom_sha256"):
            value = getattr(self, name)
            if (
                not isinstance(value, str)
                or len(value) != 64
                or any(character not in "0123456789abcdef" for character in value)
            ):
                raise VerificationError(
                    f"manual-reset qualification {name} is not a lowercase SHA-256"
                )
        for name in (
            "total_cycles",
            "consecutive_successes",
            "flash_write_commands_sent",
            "unexpected_tx_events",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise VerificationError(
                    f"manual-reset qualification {name} must be a nonnegative integer"
                )
        if self.consecutive_successes > self.total_cycles:
            raise VerificationError(
                "manual-reset consecutive successes exceed the total cycle count"
            )
        if len(self.evidence_sha256s) != self.total_cycles:
            raise VerificationError(
                "manual-reset qualification must contain one evidence hash per cycle"
            )
        for digest in self.evidence_sha256s:
            if (
                not isinstance(digest, str)
                or len(digest) != 64
                or any(character not in "0123456789abcdef" for character in digest)
            ):
                raise VerificationError(
                    "manual-reset qualification contains an invalid evidence SHA-256"
                )
        if not isinstance(self.controller_identity, Mapping):
            raise VerificationError(
                "manual-reset qualification controller identity must be an object"
            )
        if not isinstance(self.anomalies, tuple) or any(
            not isinstance(item, str) or not item.strip() for item in self.anomalies
        ):
            raise VerificationError(
                "manual-reset qualification anomalies must be non-empty strings"
            )

    @property
    def qualified_for_e3(self) -> bool:
        return (
            self.total_cycles >= MANUAL_RESET_MINIMUM_REHEARSALS
            and self.consecutive_successes == self.total_cycles
            and self.flash_write_commands_sent == 0
            and self.unexpected_tx_events == 0
            and not self.anomalies
        )

    def require_clean_rehearsal(self) -> None:
        if not self.qualified_for_e3:
            raise SafetyInterlockError(
                "manual-reset qualification requires at least one clean zero-write "
                "EA/EB then ED/E4 cycle, with every recorded cycle successful"
            )

    def validate_for(
        self,
        preparation: FlashPreparation,
        *,
        cable_id: str,
    ) -> None:
        self.require_clean_rehearsal()
        if self.cable_id != cable_id:
            raise SafetyInterlockError(
                "manual-reset qualification was recorded for a different cable"
            )
        if self.image_sha256 != preparation.approved.entry.sha256:
            raise SafetyInterlockError(
                "manual-reset qualification was recorded for a different target image"
            )
        if self.current_profile_key != preparation.current_profile.key:
            raise SafetyInterlockError(
                "manual-reset qualification was recorded for a different controller profile"
            )
        if not _identity_document_matches(
            self.controller_identity, preparation.current_identity
        ):
            raise SafetyInterlockError(
                "manual-reset qualification was recorded for a different controller identity"
            )
        if self.eeprom_sha256 != _eeprom_sha256(preparation.eeprom_before):
            raise SafetyInterlockError(
                "manual-reset qualification EEPROM baseline does not match this preflight"
            )

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": "openmaxfire.manual-reset-qualification.v1",
            "fixture": self.fixture,
            "cable_id": self.cable_id,
            "created_utc": self.created_utc,
            "image_sha256": self.image_sha256,
            "current_profile_key": self.current_profile_key,
            "controller_identity": dict(self.controller_identity),
            "eeprom_sha256": self.eeprom_sha256,
            "total_cycles": self.total_cycles,
            "consecutive_successes": self.consecutive_successes,
            "minimum_consecutive_successes": MANUAL_RESET_MINIMUM_REHEARSALS,
            "flash_write_commands_sent": self.flash_write_commands_sent,
            "unexpected_tx_events": self.unexpected_tx_events,
            "evidence_sha256s": list(self.evidence_sha256s),
            "anomalies": list(self.anomalies),
            "qualified_for_e3": self.qualified_for_e3,
            "scope": "single-cable single-controller prototype qualification",
            "production_release_qualified": False,
        }

    @classmethod
    def from_document(cls, document: Mapping[str, object]) -> "ManualResetQualification":
        if document.get("schema") != "openmaxfire.manual-reset-qualification.v1":
            raise VerificationError(
                "manual-reset qualification schema is not recognized"
            )
        evidence = document.get("evidence_sha256s")
        anomalies = document.get("anomalies")
        if not isinstance(evidence, list) or not isinstance(anomalies, list):
            raise VerificationError(
                "manual-reset qualification evidence/anomalies must be arrays"
            )
        return cls(
            cable_id=document.get("cable_id"),  # type: ignore[arg-type]
            created_utc=document.get("created_utc"),  # type: ignore[arg-type]
            image_sha256=document.get("image_sha256"),  # type: ignore[arg-type]
            current_profile_key=document.get("current_profile_key"),  # type: ignore[arg-type]
            controller_identity=document.get("controller_identity"),  # type: ignore[arg-type]
            eeprom_sha256=document.get("eeprom_sha256"),  # type: ignore[arg-type]
            total_cycles=document.get("total_cycles"),  # type: ignore[arg-type]
            consecutive_successes=document.get("consecutive_successes"),  # type: ignore[arg-type]
            flash_write_commands_sent=document.get("flash_write_commands_sent"),  # type: ignore[arg-type]
            unexpected_tx_events=document.get("unexpected_tx_events"),  # type: ignore[arg-type]
            evidence_sha256s=tuple(evidence),  # type: ignore[arg-type]
            anomalies=tuple(anomalies),  # type: ignore[arg-type]
            fixture=document.get("fixture"),  # type: ignore[arg-type]
        )


def build_manual_reset_qualification(
    preparation: FlashPreparation,
    *,
    cable_id: str,
    evidence_sha256s: tuple[str, ...],
    anomalies: tuple[str, ...] = (),
) -> ManualResetQualification:
    """Summarize consecutive fully verified zero-write cycle artifacts."""

    return ManualResetQualification(
        cable_id=cable_id,
        created_utc=datetime.now(timezone.utc).isoformat(),
        image_sha256=preparation.approved.entry.sha256,
        current_profile_key=preparation.current_profile.key,
        controller_identity=preparation.current_identity.to_dict(),
        eeprom_sha256=_eeprom_sha256(preparation.eeprom_before),
        total_cycles=len(evidence_sha256s),
        consecutive_successes=len(evidence_sha256s) if not anomalies else 0,
        flash_write_commands_sent=0,
        unexpected_tx_events=0,
        evidence_sha256s=evidence_sha256s,
        anomalies=anomalies,
    )


def load_manual_reset_qualification(
    path: str | Path,
) -> ManualResetQualification:
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VerificationError(
            "manual-reset qualification is not readable JSON"
        ) from exc
    if not isinstance(document, Mapping):
        raise VerificationError("manual-reset qualification must be a JSON object")
    return ManualResetQualification.from_document(document)


def _read_manual_rehearsal_audit_tx(
    path: Path,
    *,
    cycle: int,
    cable_id: str,
) -> list[str]:
    """Parse durable JSONL instead of trusting a cycle's TX summary."""

    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise VerificationError(f"cannot read rehearsal audit {path.name}") from exc
    if not lines:
        raise VerificationError(f"rehearsal audit {path.name} is empty")

    documents: list[Mapping[str, object]] = []
    for line_number, line in enumerate(lines, start=1):
        try:
            document = json.loads(line)
        except json.JSONDecodeError as exc:
            raise VerificationError(
                f"rehearsal audit {path.name}:{line_number} is not JSON"
            ) from exc
        if not isinstance(document, Mapping):
            raise VerificationError(
                f"rehearsal audit {path.name}:{line_number} is not an object"
            )
        documents.append(document)

    session = documents[0]
    metadata = session.get("metadata")
    if (
        session.get("schema") != AuditTrail.SCHEMA
        or session.get("event") != "session"
        or not isinstance(metadata, Mapping)
        or metadata.get("phase") != "manual-reset-zero-write-rehearsal"
        or metadata.get("cycle") != cycle
        or metadata.get("fixture") != MANUAL_RESET_FIXTURE
        or metadata.get("cable_id") != cable_id
        or metadata.get("program_blocks_allowed") is not False
        or metadata.get("manual_reset") is not True
    ):
        raise VerificationError(f"rehearsal audit {path.name} has wrong session metadata")

    tx_payloads: list[str] = []
    expected_sequence = 1
    identify_probe_sent = False
    loader_identified = False
    completion_sent = False
    completion_acknowledged = False
    for line_number, event in enumerate(documents[1:], start=2):
        data_hex = event.get("data_hex")
        try:
            data = bytes.fromhex(data_hex) if isinstance(data_hex, str) else None
        except ValueError as exc:
            raise VerificationError(
                f"rehearsal audit {path.name}:{line_number} has invalid data_hex"
            ) from exc
        if (
            event.get("schema") != AuditTrail.SCHEMA
            or event.get("event") != "traffic"
            or event.get("sequence") != expected_sequence
            or event.get("direction") not in ("tx", "rx")
            or data is None
            or not data
            or event.get("byte_count") != len(data)
        ):
            raise VerificationError(
                f"rehearsal audit {path.name}:{line_number} is not a valid traffic event"
            )
        expected_sequence += 1
        if event.get("direction") == "tx":
            payload = data.hex().upper()
            tx_payloads.append(payload)
            if payload == "EA" and not completion_sent:
                identify_probe_sent = True
                continue
            if payload == "ED" and loader_identified and not completion_sent:
                completion_sent = True
                continue
            raise VerificationError(
                f"rehearsal audit {path.name} contains an invalid TX sequence"
            )
        if not completion_sent:
            clean_identify = all(
                value == LOADER_IDENTIFY_RESPONSE[0] for value in data
            )
            if loader_identified and not clean_identify:
                raise VerificationError(
                    f"rehearsal audit {path.name} contains bytes after its clean EB"
                )
            if identify_probe_sent and clean_identify:
                loader_identified = True
        elif data == LOADER_COMPLETE_RESPONSE and not completion_acknowledged:
            completion_acknowledged = True
        else:
            raise VerificationError(
                f"rehearsal audit {path.name} contains an invalid completion response"
            )

    if (
        len(tx_payloads) < 2
        or not loader_identified
        or not completion_acknowledged
        or tx_payloads[-1] != "ED"
        or any(payload != "EA" for payload in tx_payloads[:-1])
    ):
        raise VerificationError(
            f"rehearsal audit {path.name} does not prove EA/EB then ED/E4"
        )
    return tx_payloads


def validate_manual_reset_qualification_artifacts(
    qualification_path: str | Path,
    qualification: ManualResetQualification,
) -> None:
    """Re-read all cycle summaries and exact-byte traffic before physical E3."""

    qualification.require_clean_rehearsal()
    source = Path(qualification_path)
    cycles_dir = source.parent / "cycles"
    for cycle, expected_digest in enumerate(qualification.evidence_sha256s, start=1):
        path = cycles_dir / f"cycle-{cycle:03d}.json"
        if not path.is_file() or _file_sha256(path) != expected_digest:
            raise VerificationError(
                f"manual-reset qualification cycle {cycle} evidence is missing or changed"
            )
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise VerificationError(
                f"manual-reset qualification cycle {cycle} is not readable JSON"
            ) from exc
        loader = document.get("loader") if isinstance(document, Mapping) else None
        unchanged = (
            document.get("application_unchanged")
            if isinstance(document, Mapping)
            else None
        )
        tx_payloads = (
            document.get("loader_tx_payloads")
            if isinstance(document, Mapping)
            else None
        )
        traffic_digest = (
            document.get("loader_traffic_sha256")
            if isinstance(document, Mapping)
            else None
        )
        traffic_path = cycles_dir / f"loader-{cycle:03d}.jsonl"
        audit_tx_payloads: list[str] | None = None
        if traffic_path.is_file():
            try:
                audit_tx_payloads = _read_manual_rehearsal_audit_tx(
                    traffic_path,
                    cycle=cycle,
                    cable_id=qualification.cable_id,
                )
            except VerificationError:
                audit_tx_payloads = None
        if (
            not isinstance(document, Mapping)
            or document.get("schema")
            != "openmaxfire.manual-reset-rehearsal-cycle.v1"
            or document.get("cycle") != cycle
            or document.get("fixture") != qualification.fixture
            or document.get("cable_id") != qualification.cable_id
            or document.get("image_sha256") != qualification.image_sha256
            or document.get("successful") is not True
            or document.get("flash_write_commands_sent") != 0
            or document.get("unexpected_tx_events") != 0
            or not isinstance(tx_payloads, list)
            or not tx_payloads
            or tx_payloads[-1] != "ED"
            or any(payload != "EA" for payload in tx_payloads[:-1])
            or audit_tx_payloads != tx_payloads
            or not isinstance(traffic_digest, str)
            or not traffic_path.is_file()
            or _file_sha256(traffic_path) != traffic_digest
            or not isinstance(loader, Mapping)
            or loader.get("successful") is not True
            or loader.get("flash_write_commands_sent") != 0
            or loader.get("program_blocks_sent") != 0
            or not isinstance(unchanged, Mapping)
            or unchanged.get("successful") is not True
            or unchanged.get("identity") != qualification.controller_identity
            or unchanged.get("eeprom_sha256") != qualification.eeprom_sha256
        ):
            raise VerificationError(
                f"manual-reset qualification cycle {cycle} did not prove a clean zero-write return"
            )


def _confirm_identity(
    client: MaxFireClient,
    *,
    request_delay: float,
    confirmations: int,
) -> StoveIdentity:
    if not 2 <= confirmations <= 5:
        raise ValueError("identity confirmations must be between 2 and 5")
    identities = tuple(
        client.identify(request_delay=request_delay, read_attempts=3)
        for _ in range(confirmations)
    )
    if any(item != identities[0] for item in identities[1:]):
        raise VerificationError(
            "controller identity was not stable across repeated reads"
        )
    return identities[0]


def _confirm_eeprom(
    client: MaxFireClient,
    *,
    request_delay: float,
    reads: int,
    baseline: Mapping[int, int] | None = None,
) -> Mapping[int, int]:
    if not 2 <= reads <= 3:
        raise ValueError("EEPROM confirmation reads must be between 2 and 3")
    first = (
        client.read_eeprom(request_delay=request_delay, read_attempts=3)
        if baseline is None
        else baseline
    )
    snapshots = (first,) + tuple(
        client.read_eeprom(request_delay=request_delay, read_attempts=3)
        for _ in range(reads - 1)
    )
    for index, snapshot in enumerate(snapshots[1:], start=2):
        changed = [
            address
            for address in range(0x100)
            if snapshot.get(address) != first.get(address)
        ]
        if changed:
            raise VerificationError(
                f"EEPROM was not stable across read 1 and read {index}; first "
                f"difference A{changed[0]:02X}"
            )
    return first


def prepare_live_flash(
    client: MaxFireClient,
    image: FirmwareImage,
    *,
    port: str,
    current_baudrate: int,
    interlocks: FlashSafetyInterlocks,
    request_delay: float = 0.05,
    backup_path: str | Path | None = None,
    identity_confirmations: int = 3,
    eeprom_confirmation_reads: int = 2,
) -> FlashPreparation:
    """Identify and back up a normally running controller before loader entry."""

    approved = approve_live_firmware(image)
    identity = _confirm_identity(
        client,
        request_delay=request_delay,
        confirmations=identity_confirmations,
    )
    profile = require_supported_profile(identity)
    if current_baudrate not in profile.baudrates:
        raise VerificationError(
            f"controller {profile.key} is cataloged at {profile.baudrates}, not "
            f"{current_baudrate} baud"
        )
    eeprom = client.read_eeprom(request_delay=request_delay, read_attempts=3)
    backup = build_eeprom_backup(
        identity,
        eeprom,
        port=port,
        baudrate=current_baudrate,
    )
    # Persist the raw, complete read before any semantic gate can reject the
    # session.  A checksum or format mismatch blocks programming, but the
    # evidence that was safely read should not be discarded with the error.
    if backup_path is not None:
        save_json_document(backup, backup_path)
    _confirm_eeprom(
        client,
        request_delay=request_delay,
        reads=eeprom_confirmation_reads,
        baseline=eeprom,
    )
    if backup["checksum"]["matches"] is not True:  # type: ignore[index]
        raise VerificationError(
            "pre-flash EEPROM checksum is missing or invalid; raw backup was read but "
            "programming is blocked"
        )
    individualization = backup["individualization"]
    if not isinstance(individualization, Mapping) or not individualization.get(
        "controller_and_eeprom_format_match"
    ):
        raise VerificationError(
            "controller and EEPROM data formats do not match before flashing"
        )
    plan = build_loader_plan(image, profile, authenticated_simulator_plan=True)
    if not plan.simulator_executable:
        raise VerificationError(
            "; ".join(plan.compatibility.blockers) or "firmware plan is not executable"
        )
    migration = approved.target_profile.data_format != profile.data_format
    calibration = approved.firmware_version != profile.firmware_version
    downgrade = _version_key(approved.firmware_version) < _version_key(
        profile.firmware_version
    )
    validate_live_transition(profile.firmware_version, approved.firmware_version)
    interlocks.validate(
        calibration_required=calibration,
        downgrade=downgrade,
        recovery_mode=False,
    )
    return FlashPreparation(
        approved=approved,
        current_identity=identity,
        current_profile=profile,
        loader_plan=plan,
        eeprom_before=eeprom,
        eeprom_backup=backup,
        data_format_migration_required=migration,
        calibration_required=calibration,
        downgrade=downgrade,
        identity_confirmations=identity_confirmations,
        eeprom_confirmation_reads=eeprom_confirmation_reads,
    )


def _backup_identity(document: Mapping[str, object]) -> StoveIdentity:
    identity = document.get("controller_identity")
    if not isinstance(identity, Mapping):
        raise VerificationError("recovery backup has no controller identity")
    registers = identity.get("registers")
    if not isinstance(registers, Mapping):
        raise VerificationError("recovery backup has no identity registers")

    def value(name: str) -> int:
        raw = registers.get(name)
        if not isinstance(raw, str):
            raise VerificationError(f"recovery backup identity is missing {name}")
        try:
            parsed = int(raw, 16)
        except ValueError as exc:
            raise VerificationError(
                f"recovery backup identity {name} is not hexadecimal"
            ) from exc
        if not 0 <= parsed <= 0xFF:
            raise VerificationError(f"recovery backup identity {name} is not a byte")
        return parsed

    return StoveIdentity(
        probe=value("CR00"),
        data_format=value("CR08"),
        firmware_major=value("CR0B"),
        firmware_minor=value("CR0C"),
        reserved=value("CR0D"),
        version_readback=value("CR0E"),
    )


def _backup_eeprom(document: Mapping[str, object]) -> dict[int, int]:
    raw_hex = document.get("raw_hex")
    if not isinstance(raw_hex, str):
        raise VerificationError("recovery backup has no raw EEPROM image")
    try:
        raw = bytes.fromhex(raw_hex)
    except ValueError as exc:
        raise VerificationError("recovery backup raw EEPROM is not hexadecimal") from exc
    if len(raw) != 0x100:
        raise VerificationError("recovery backup must contain exactly 256 EEPROM bytes")
    encoded = document.get("eeprom")
    if not isinstance(encoded, Mapping):
        raise VerificationError("recovery backup has no addressed EEPROM map")
    for address, value in enumerate(raw):
        key = f"A{address:02X}"
        if encoded.get(key) != f"{value:02X}":
            raise VerificationError(f"recovery backup raw/addressed mismatch at {key}")
    return dict(enumerate(raw))


def prepare_recovery_flash(
    image: FirmwareImage,
    backup: Mapping[str, object],
    *,
    port: str,
    current_baudrate: int,
    interlocks: FlashSafetyInterlocks,
) -> FlashPreparation:
    """Rebuild preflight from a prior durable backup when the app cannot boot."""

    if backup.get("schema") != "openmaxfire.eeprom-backup.v1":
        raise VerificationError("recovery backup schema is not recognized")
    approved = approve_live_firmware(image)
    identity = _backup_identity(backup)
    profile = require_supported_profile(identity)
    if current_baudrate not in profile.baudrates:
        raise VerificationError(
            f"recovery backup profile {profile.key} is cataloged at {profile.baudrates}, "
            f"not {current_baudrate} baud"
        )
    eeprom = _backup_eeprom(backup)
    canonical = build_eeprom_backup(
        identity,
        eeprom,
        port=port,
        baudrate=current_baudrate,
    )
    if canonical["checksum"]["matches"] is not True:  # type: ignore[index]
        raise VerificationError("recovery backup EEPROM checksum is invalid")
    individualization = canonical["individualization"]
    if not isinstance(individualization, Mapping) or not individualization.get(
        "controller_and_eeprom_format_match"
    ):
        raise VerificationError(
            "recovery backup controller and EEPROM data formats do not match"
        )
    plan = build_loader_plan(image, profile, authenticated_simulator_plan=True)
    migration = approved.target_profile.data_format != profile.data_format
    calibration = approved.firmware_version != profile.firmware_version
    downgrade = _version_key(approved.firmware_version) < _version_key(
        profile.firmware_version
    )
    validate_live_transition(profile.firmware_version, approved.firmware_version)
    interlocks.validate(
        calibration_required=calibration,
        downgrade=downgrade,
        recovery_mode=True,
    )
    return FlashPreparation(
        approved=approved,
        current_identity=identity,
        current_profile=profile,
        loader_plan=plan,
        eeprom_before=eeprom,
        eeprom_backup=canonical,
        data_format_migration_required=migration,
        calibration_required=calibration,
        downgrade=downgrade,
        recovery_mode=True,
    )


def validate_live_transition(current: str, target: str) -> None:
    if current == target:
        raise VerificationError(
            "same-version J3 rewrites are blocked; exact replay is available only from "
            "a bound recovery session"
        )
    if _version_key(target) < _version_key(current):
        raise VerificationError(
            "J3 downgrades are blocked because sparse images can leave stale newer "
            "program words; use externally verified PICkit recovery instead"
        )
    if (current, target) not in _ALLOWED_FORWARD_TRANSITIONS:
        raise VerificationError(
            f"forward transition {current} to {target} skips an unvalidated vendor "
            "generation; use the preserved sequential upgrade path"
        )


def qualify_flash_preparation(preparation: FlashPreparation):
    """Run the exact authenticated plan through the strict simulator first."""

    from .simulator import SimulatedLoaderTransport

    result = execute_loader_plan(
        SimulatedLoaderTransport(),
        preparation.loader_plan,
        authorize=True,
        policy=LoaderPolicy(max_retries=0, transmit_terminal_block_attempt=False),
    )
    if not result.successful:
        raise VerificationError(
            "offline whole-image loader qualification failed: " + result.message
        )
    return result


@dataclass(frozen=True, slots=True)
class LoaderRehearsalResult:
    loader_identified: bool
    completion_sent: bool
    completion_acknowledged: bool
    identify_attempts: int
    message: str

    @property
    def successful(self) -> bool:
        return (
            self.loader_identified
            and self.completion_sent
            and self.completion_acknowledged
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": "openmaxfire.loader-rehearsal-result.v1",
            "loader_identified": self.loader_identified,
            "completion_sent": self.completion_sent,
            "completion_acknowledged": self.completion_acknowledged,
            "identify_attempts": self.identify_attempts,
            "successful": self.successful,
            "program_blocks_sent": 0,
            "flash_write_commands_sent": 0,
            "message": self.message,
            "protocol": "EA/EB then ED/E4; no E3 frame",
        }


def execute_loader_rehearsal(
    transport: Transport,
    preparation: FlashPreparation,
    *,
    interlocks: FlashSafetyInterlocks,
    policy: LiveLoaderPolicy | None = None,
    audit: AuditTrail | None = None,
    journal: FlashJournal | None = None,
) -> LoaderRehearsalResult:
    """Exercise the non-writing loader exchange in the exact simulator only."""

    return _execute_loader_rehearsal(
        transport,
        preparation,
        interlocks=interlocks,
        policy=policy,
        audit=audit,
        journal=journal,
        manual_reset_physical=False,
    )


def execute_manual_reset_loader_rehearsal(
    transport: SerialTransport,
    preparation: FlashPreparation,
    *,
    interlocks: FlashSafetyInterlocks,
    policy: LiveLoaderPolicy | None = None,
    audit: AuditTrail,
    journal: FlashJournal,
) -> LoaderRehearsalResult:
    """Run the zero-write exchange on the exact manual-reset bench cable.

    The function never sends ``E3``. It accepts only the built-in serial
    transport with inactive DTR/RTS configuration and requires durable audit
    and journal sinks. Reset remains a physical operator action outside this
    function.
    """

    _require_manual_reset_transport(transport)
    _require_physical_evidence_sinks(audit, journal)
    return _execute_loader_rehearsal(
        transport,
        preparation,
        interlocks=interlocks,
        policy=policy,
        audit=audit,
        journal=journal,
        manual_reset_physical=True,
    )


def _execute_loader_rehearsal(
    transport: Transport,
    preparation: FlashPreparation,
    *,
    interlocks: FlashSafetyInterlocks,
    policy: LiveLoaderPolicy | None,
    audit: AuditTrail | None,
    journal: FlashJournal | None,
    manual_reset_physical: bool,
) -> LoaderRehearsalResult:
    """Shared simulator/manual-reset implementation; never emits ``E3``."""

    if not manual_reset_physical:
        _require_simulated_programming_transport(transport)

    if preparation.recovery_mode:
        raise SafetyInterlockError(
            "loader rehearsal is unavailable in recovery mode because the saved "
            "application may already be incomplete"
        )
    selected = policy or LiveLoaderPolicy()
    approved = APPROVED_FIRMWARE.get(preparation.loader_plan.image_sha256)
    if approved is None or preparation.approved != approved:
        raise VerificationError("rehearsal preparation is not canonical")
    interlocks.validate(
        calibration_required=preparation.calibration_required,
        downgrade=preparation.downgrade,
        recovery_mode=False,
    )
    _require_loader_baud(transport)
    if journal is not None and not manual_reset_physical:
        journal.record(
            "loader_rehearsal_start",
            loader_baudrate=LOADER_BAUDRATE,
            identify_attempts=selected.identify_attempts,
            identify_retry_delay=selected.identify_retry_delay,
            probe_timeout=selected.probe_timeout,
            program_blocks_allowed=False,
        )
    _set_transport_timeout(transport, selected.probe_timeout)
    identified = False
    probes_sent = 0
    attempts_used = 0
    for attempt in range(1, selected.identify_attempts + 1):
        attempts_used = attempt
        buffered = _drain_available(transport, audit)
        if probes_sent and _contains_only_identify_responses(buffered):
            identified = True
            break
        _record_probe_write(transport, LOADER_IDENTIFY_REQUEST, audit)
        probes_sent += 1
        if _record_read(transport, audit) == LOADER_IDENTIFY_RESPONSE:
            identified = True
            break
        if selected.identify_retry_delay:
            time.sleep(selected.identify_retry_delay)
    _finish_probe_audit(audit)
    _set_transport_timeout(transport, selected.response_timeout)
    if not identified:
        result = LoaderRehearsalResult(
            False,
            False,
            False,
            attempts_used,
            "loader did not answer EA with EB; no E3 frame was sent",
        )
    else:
        tail = _drain_available(transport, audit)
        if tail and not _contains_only_identify_responses(tail):
            result = LoaderRehearsalResult(
                True,
                False,
                False,
                attempts_used,
                "unexpected bytes followed loader identify; no E3 frame was sent",
            )
            if journal is not None:
                journal.record(
                    "loader_rehearsal_unexpected_identify_tail",
                    data_hex=tail.hex(" ").upper(),
                )
                journal.record("loader_rehearsal_result", **result.to_dict())
            return result
        _record_write(transport, LOADER_COMPLETE_REQUEST, audit)
        response = _record_read(transport, audit)
        acknowledged = response == LOADER_COMPLETE_RESPONSE
        result = LoaderRehearsalResult(
            True,
            True,
            acknowledged,
            attempts_used,
            (
                "non-writing EA/EB and ED/E4 rehearsal completed"
                if acknowledged
                else "loader rehearsal ED was not acknowledged; no E3 frame was sent"
            ),
        )
    if journal is not None:
        journal.record("loader_rehearsal_result", **result.to_dict())
    return result


@dataclass(frozen=True, slots=True)
class ApplicationUnchangedVerification:
    identity: StoveIdentity
    identity_confirmations: int
    eeprom_confirmation_reads: int
    eeprom_sha256: str

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": "openmaxfire.application-unchanged-verification.v1",
            "identity": self.identity.to_dict(),
            "identity_confirmations": self.identity_confirmations,
            "eeprom_confirmation_reads": self.eeprom_confirmation_reads,
            "eeprom_sha256": self.eeprom_sha256,
            "identity_unchanged": True,
            "eeprom_unchanged": True,
            "successful": True,
        }


@dataclass(frozen=True, slots=True)
class ApplicationReadinessEvidence:
    """Passive proof that the application UART has finished starting.

    The controller emits periodic ``T`` and ``DW`` frames without a host
    request.  Waiting for one of those frames keeps the host TX line silent
    while the application initializes its two-byte PIC USART receive FIFO.
    """

    frame_kind: str
    raw: bytes
    ignored_frames: int
    serial_timeouts: int

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": "openmaxfire.application-readiness.v1",
            "ready": True,
            "evidence": "passive_periodic_telemetry",
            "frame_kind": self.frame_kind,
            "raw_hex": self.raw.hex(" ").upper(),
            "raw_ascii": self.raw.decode("ascii"),
            "ignored_frames": self.ignored_frames,
            "serial_timeouts": self.serial_timeouts,
            "host_transmissions": 0,
        }


def wait_for_application_ready(
    client: MaxFireClient,
    *,
    timeout: float = 30.0,
) -> ApplicationReadinessEvidence:
    """Wait for unsolicited application telemetry without transmitting.

    A fixed delay followed by an immediate ``CR00`` can reach firmware 2.02
    after its USART receiver is enabled but before its receive interrupt is
    servicing bytes.  Four request bytes can overrun the PIC's two-byte FIFO
    and leave reception disabled until reset.  Only an unsolicited ``T`` or
    periodic ``DW`` frame is accepted as readiness evidence here.
    """

    if (
        isinstance(timeout, bool)
        or not isinstance(timeout, (int, float))
        or not math.isfinite(timeout)
        or timeout <= 0
    ):
        raise ValueError("application readiness timeout must be greater than zero")

    deadline = time.monotonic() + float(timeout)
    ignored_frames = 0
    serial_timeouts = 0
    while time.monotonic() < deadline:
        try:
            frame = client.receive_response()
        except TimeoutError:
            serial_timeouts += 1
            continue
        except ProtocolError:
            # A baud transition or retained loader byte can leave one bounded
            # malformed fragment ahead of the first application line.
            ignored_frames += 1
            continue

        if isinstance(frame, TelemetryResponse):
            return ApplicationReadinessEvidence(
                "T", frame.raw, ignored_frames, serial_timeouts
            )
        if (
            isinstance(frame, AddressedResponse)
            and frame.unit == "D"
            and frame.opcode == "W"
        ):
            return ApplicationReadinessEvidence(
                "DW", frame.raw, ignored_frames, serial_timeouts
            )
        ignored_frames += 1

    raise TimeoutError(
        "application emitted no valid periodic telemetry within "
        f"{float(timeout):g} seconds; no CR00 or other application request was "
        "transmitted"
    )


def verify_application_unchanged(
    client: MaxFireClient,
    preparation: FlashPreparation,
    *,
    port: str,
    baudrate: int,
    request_delay: float = 0.05,
    identity_confirmations: int = 3,
    eeprom_confirmation_reads: int = 2,
) -> tuple[
    ApplicationUnchangedVerification,
    Mapping[int, int],
    Mapping[str, object],
]:
    """Prove that a non-writing loader rehearsal returned to the same app."""

    identity = _confirm_identity(
        client,
        request_delay=request_delay,
        confirmations=identity_confirmations,
    )
    if identity != preparation.current_identity:
        raise VerificationError(
            "application identity changed during the non-writing loader rehearsal"
        )
    eeprom = _confirm_eeprom(
        client,
        request_delay=request_delay,
        reads=eeprom_confirmation_reads,
    )
    changed = tuple(
        address
        for address in range(0x100)
        if eeprom[address] != preparation.eeprom_before[address]
    )
    if changed:
        raise VerificationError(
            f"EEPROM changed during loader rehearsal at A{changed[0]:02X}"
        )
    backup = build_eeprom_backup(identity, eeprom, port=port, baudrate=baudrate)
    verification = ApplicationUnchangedVerification(
        identity,
        identity_confirmations,
        eeprom_confirmation_reads,
        _eeprom_sha256(eeprom),
    )
    return verification, eeprom, backup


@dataclass(frozen=True, slots=True)
class LiveLoaderResult:
    state: LoaderState
    image_sha256: str
    blocks_total: int
    blocks_completed: int
    retries: int
    block_receipts: tuple[LoaderBlockReceipt, ...]
    loader_identified: bool
    pic_side_blocks_verified: bool
    completion_sent: bool
    completion_acknowledged: bool
    message: str
    write_failure_events: int = 0
    anomalies: tuple[str, ...] = ()
    diagnostic_errors: tuple[str, ...] = ()
    failure_outcome: LoaderAttemptOutcome | None = None
    recovery_required: bool = False

    @property
    def successful(self) -> bool:
        return (
            self.state is LoaderState.COMPLETE
            and self.loader_identified
            and self.pic_side_blocks_verified
            and self.completion_sent
            and self.completion_acknowledged
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": "openmaxfire.live-loader-result.v2",
            "state": self.state.value,
            "image_sha256": self.image_sha256,
            "blocks_total": self.blocks_total,
            "blocks_completed": self.blocks_completed,
            "retries": self.retries,
            "loader_identified": self.loader_identified,
            "pic_side_blocks_verified": self.pic_side_blocks_verified,
            "completion_sent": self.completion_sent,
            "completion_acknowledged": self.completion_acknowledged,
            "write_failure_events": self.write_failure_events,
            "anomalies": list(self.anomalies),
            "diagnostic_errors": list(self.diagnostic_errors),
            "diagnostics_complete": not self.diagnostic_errors,
            "failure_outcome": (
                self.failure_outcome.value if self.failure_outcome is not None else None
            ),
            "recovery_required": self.recovery_required,
            "successful": self.successful,
            "block_receipts": [item.to_dict() for item in self.block_receipts],
            "message": self.message,
            "evidence_boundary": (
                "E4 proves the resident PIC loader read back each submitted block; "
                "J3 cannot perform an independent whole-program-memory readback"
            ),
        }


ProgressCallback = Callable[[int, int, LoaderBlockReceipt], None]


@dataclass(frozen=True, slots=True)
class LiveAttemptEvent:
    block_number: int
    blocks_total: int
    word_address: int
    receipt: LoaderAttemptReceipt
    will_retry: bool
    decision: str

    def to_dict(self) -> dict[str, object]:
        return {
            "block_number": self.block_number,
            "blocks_total": self.blocks_total,
            "word_address": f"0x{self.word_address:04X}",
            "attempt": self.receipt.to_dict(),
            "will_retry": self.will_retry,
            "decision": self.decision,
        }


AttemptCallback = Callable[[LiveAttemptEvent], None]


def _remember_diagnostic_error(
    errors: list[str], label: str, exc: BaseException
) -> None:
    message = f"{label}: {type(exc).__name__}: {exc}"
    if message not in errors and len(errors) < 20:
        errors.append(message)


def _record_write(
    transport: Transport,
    data: bytes,
    audit: AuditTrail | None,
    diagnostic_errors: list[str] | None = None,
) -> None:
    if audit is not None:
        try:
            audit.record("tx", data)
        except Exception as exc:
            if diagnostic_errors is None:
                raise
            _remember_diagnostic_error(diagnostic_errors, "traffic audit write", exc)
    transport.write(data)


def _record_probe_write(
    transport: Transport,
    data: bytes,
    audit: AuditTrail | None,
    diagnostic_errors: list[str] | None = None,
) -> None:
    """Transmit a non-state-changing probe, then timestamp its completion.

    The loader identify byte is safe to repeat and does not write Flash.  Its
    audit timestamp is more useful immediately after the transport's serial
    flush than before JSON serialization.  State-changing E3 frames instead
    use :func:`_record_program_intent`, which persists intent before transport.
    """

    transport.write(data)
    if audit is not None:
        try:
            audit.record("tx", data)
        except Exception as exc:
            if diagnostic_errors is None:
                raise
            _remember_diagnostic_error(diagnostic_errors, "traffic audit write", exc)


def _finish_probe_audit(
    audit: AuditTrail | None,
    diagnostic_errors: list[str] | None = None,
) -> bool:
    """Make buffered probe evidence durable and resume per-event persistence."""

    if audit is None:
        return True
    sync = getattr(audit, "sync_durable", None)
    if not callable(sync):
        # Lightweight sinks remain useful for non-writing rehearsals. The
        # simulator's separate first-E3 intent gate still rejects this sink.
        return True
    try:
        sync()
        audit.buffered = False
    except Exception as exc:
        if diagnostic_errors is None:
            raise
        _remember_diagnostic_error(
            diagnostic_errors, "loader probe audit durability barrier", exc
        )
        return False
    return True


def _require_simulated_programming_transport(transport: Transport) -> None:
    """Hard-disable the generic loader executor except in the exact simulator."""

    # Import locally to keep the production flashing module independent of the
    # simulator at import time.  The class check prevents a physical transport
    # from opting itself in merely by adding a mutable marker attribute.
    from .simulator import SimulatedFlashSessionTransport, SimulatedLoaderTransport

    simulator_types = (SimulatedLoaderTransport, SimulatedFlashSessionTransport)
    if (
        type(transport) in simulator_types
        and getattr(transport, "simulation_only", False) is True
    ):
        return
    raise SafetyInterlockError(
        "generic physical loader traffic is disabled; use only a separately named "
        "fixture-specific executor after satisfying its spare-hardware gates. "
        "Attributes and simulator subclasses cannot bypass this lock"
    )


def _require_manual_reset_transport(transport: Transport) -> None:
    """Accept only the package's exact serial transport in its safe line state."""

    if type(transport) is not SerialTransport:
        raise SafetyInterlockError(
            "manual-reset loader traffic requires the exact built-in SerialTransport; "
            "wrappers, subclasses, and capability attributes cannot opt in"
        )
    settings = transport.settings
    if settings.dtr or settings.rts or not settings.exclusive:
        raise SafetyInterlockError(
            "manual-reset loader traffic requires an exclusive handle with DTR and "
            "RTS configured inactive"
        )


def _require_physical_evidence_sinks(
    audit: AuditTrail,
    journal: FlashJournal,
) -> None:
    """Require real, open, crash-resistant evidence sinks for physical traffic."""

    if (
        type(audit) is not AuditTrail
        or audit.path is None
        or not audit.durable
        or audit.closed
    ):
        raise SafetyInterlockError(
            "physical loader traffic requires an open, path-backed, durable AuditTrail"
        )
    if type(journal) is not FlashJournal or journal._stream.closed:
        raise SafetyInterlockError(
            "physical loader traffic requires an open, path-backed FlashJournal"
        )


def _require_armed_physical_session(
    session_state: FlashSessionState,
    preparation: FlashPreparation,
    *,
    cable_id: str,
    audit: AuditTrail,
    journal: FlashJournal,
) -> None:
    """Require the recovery marker and state to predate the first possible E3."""

    if type(session_state) is not FlashSessionState:
        raise SafetyInterlockError(
            "physical programming requires the built-in durable FlashSessionState"
        )
    directory = session_state.directory.resolve()
    if audit.path is None or audit.path.resolve().parent != directory:
        raise SafetyInterlockError(
            "physical programming audit must be stored in the armed session directory"
        )
    if journal.path.resolve().parent != directory:
        raise SafetyInterlockError(
            "physical programming journal must be stored in the armed session directory"
        )
    try:
        document = json.loads(session_state.path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SafetyInterlockError(
            "physical programming session state is not durable/readable"
        ) from exc
    metadata = document.get("metadata") if isinstance(document, Mapping) else None
    if (
        not session_state.marker_path.is_file()
        or not isinstance(document, Mapping)
        or document.get("schema") != FlashSessionState.SCHEMA
        or document.get("status") != FlashSessionStatus.PROGRAMMING.value
        or document.get("recovery_required") is not True
        or not isinstance(metadata, Mapping)
        or metadata.get("fixture") != MANUAL_RESET_FIXTURE
        or metadata.get("cable_id") != cable_id
        or metadata.get("image_sha256") != preparation.approved.entry.sha256
        or metadata.get("reset") != "manual"
        or metadata.get("dtr") is not False
        or metadata.get("rts") is not False
        or metadata.get("uart_break") is not False
    ):
        raise SafetyInterlockError(
            "physical programming requires a matching durable PROGRAMMING state and "
            "RECOVERY_REQUIRED marker before the first E3"
        )


def _record_program_intent(
    audit: AuditTrail | None,
    data: bytes,
    diagnostic_errors: list[str],
    *,
    fail_closed: bool,
) -> bool:
    """Persist one E3 intent, failing closed only before programming begins.

    The first E3 must have a successfully recorded and explicitly fsynced
    intent before it can reach the wire.  After one E3 has been transmitted,
    abandoning the remaining authenticated image solely because diagnostics
    failed is the more dangerous choice, so later evidence errors are retained
    in the result while transmission continues.
    """

    if audit is None:
        # This is reachable only for explicitly marked simulator transports;
        # physical transports are rejected before the loader exchange.
        return True

    intent_recorded = True
    try:
        audit.record("tx", data)
    except Exception as exc:
        intent_recorded = False
        _remember_diagnostic_error(
            diagnostic_errors, "program-block audit intent", exc
        )

    intent_durable = True
    sync = getattr(audit, "sync_durable", None)
    if not callable(sync):
        intent_durable = False
        _remember_diagnostic_error(
            diagnostic_errors,
            "program-block audit durability barrier",
            RuntimeError("audit sink has no sync_durable()"),
        )
    else:
        try:
            sync()
        except Exception as exc:
            intent_durable = False
            _remember_diagnostic_error(
                diagnostic_errors, "program-block audit durability barrier", exc
            )

    return (intent_recorded and intent_durable) or not fail_closed


def _record_read(
    transport: Transport,
    audit: AuditTrail | None,
    diagnostic_errors: list[str] | None = None,
) -> bytes:
    data = transport.read(1)
    if audit is not None:
        try:
            audit.record("rx", data)
        except Exception as exc:
            if diagnostic_errors is None:
                raise
            _remember_diagnostic_error(diagnostic_errors, "traffic audit read", exc)
    return data


def _drain_available(
    transport: Transport,
    audit: AuditTrail | None,
    diagnostic_errors: list[str] | None = None,
) -> bytes:
    reader = getattr(transport, "read_available", None)
    if reader is None:
        return b""
    data = bytes(reader())
    if data and audit is not None:
        try:
            audit.record("rx", data)
        except Exception as exc:
            if diagnostic_errors is None:
                raise
            _remember_diagnostic_error(diagnostic_errors, "traffic audit drain", exc)
    return data


def _contains_only_identify_responses(data: bytes) -> bool:
    """Accept delayed EB bytes only when no unrelated byte is interleaved."""

    return bool(data) and all(value == LOADER_IDENTIFY_RESPONSE[0] for value in data)


def _journal_record(
    journal: FlashJournal | None,
    diagnostic_errors: list[str],
    event: str,
    **fields: object,
) -> None:
    if journal is None:
        return
    try:
        journal.record(event, **fields)
    except Exception as exc:
        _remember_diagnostic_error(diagnostic_errors, "flash journal", exc)


def _notify_attempt(
    callback: AttemptCallback | None,
    event: LiveAttemptEvent,
    diagnostic_errors: list[str],
) -> None:
    if callback is None:
        return
    try:
        callback(event)
    except Exception as exc:
        _remember_diagnostic_error(diagnostic_errors, "attempt callback", exc)


def _notify_progress(
    callback: ProgressCallback | None,
    current: int,
    total: int,
    receipt: LoaderBlockReceipt,
    diagnostic_errors: list[str],
) -> None:
    if callback is None:
        return
    try:
        callback(current, total, receipt)
    except Exception as exc:
        _remember_diagnostic_error(diagnostic_errors, "progress callback", exc)


def _require_loader_baud(transport: Transport) -> None:
    settings = getattr(transport, "settings", None)
    baudrate = getattr(settings, "baudrate", None)
    if baudrate is not None and baudrate != LOADER_BAUDRATE:
        raise SafetyInterlockError(
            f"resident loader must be opened at {LOADER_BAUDRATE} baud, not {baudrate}"
        )


def _set_transport_timeout(transport: Transport, timeout: float) -> None:
    setter = getattr(transport, "set_timeout", None)
    if setter is not None:
        setter(timeout)


def _classify_block_attempt(
    transport: Transport,
    audit: AuditTrail | None,
    diagnostic_errors: list[str] | None = None,
) -> tuple[LoaderAttemptOutcome, tuple[bytes, ...]]:
    first = _record_read(transport, audit, diagnostic_errors)
    responses = [first]
    if first == LOADER_CHECKSUM_REJECTED_RESPONSE:
        return LoaderAttemptOutcome.CHECKSUM_REJECTED, tuple(responses)
    if first == LOADER_CHECKSUM_ACCEPTED_RESPONSE:
        second = _record_read(transport, audit, diagnostic_errors)
        responses.append(second)
        if second == LOADER_WRITE_VERIFIED_RESPONSE:
            return LoaderAttemptOutcome.ACKNOWLEDGED, tuple(responses)
        if second == LOADER_WRITE_FAILED_RESPONSE:
            return LoaderAttemptOutcome.WRITE_VERIFICATION_FAILED, tuple(responses)
        if not second:
            return LoaderAttemptOutcome.POST_ACCEPT_TIMEOUT, tuple(responses)
        return LoaderAttemptOutcome.UNEXPECTED_RESPONSE, tuple(responses)
    if not first:
        return LoaderAttemptOutcome.PRE_ACCEPT_TIMEOUT, tuple(responses)
    return LoaderAttemptOutcome.UNEXPECTED_RESPONSE, tuple(responses)


def _retry_decision(
    outcome: LoaderAttemptOutcome,
    *,
    outcome_counts: Counter[LoaderAttemptOutcome],
    write_failure_events: int,
    transmissions: int,
    policy: LiveLoaderPolicy,
) -> tuple[bool, str]:
    if outcome is LoaderAttemptOutcome.ACKNOWLEDGED:
        return False, "PIC loader returned E7 then E4"
    if outcome is LoaderAttemptOutcome.TRANSPORT_ERROR:
        return False, "transport error is not retried"
    if outcome is LoaderAttemptOutcome.UNEXPECTED_RESPONSE:
        return False, "unexpected bytes are not retried because framing may be lost"
    if transmissions >= policy.max_block_transmissions:
        return False, "per-block transmission ceiling reached"
    if outcome is LoaderAttemptOutcome.CHECKSUM_REJECTED:
        allowed = outcome_counts[outcome] <= policy.checksum_retries
        return allowed, (
            "E8 proves no write began; resend the identical authenticated block"
            if allowed
            else "E8 checksum-retry budget exhausted"
        )
    if outcome is LoaderAttemptOutcome.PRE_ACCEPT_TIMEOUT:
        allowed = outcome_counts[outcome] <= policy.pre_accept_timeout_retries
        return allowed, (
            "no E7 was received; cautiously resend the identical block"
            if allowed
            else "pre-E7 timeout budget exhausted"
        )
    if outcome is LoaderAttemptOutcome.POST_ACCEPT_TIMEOUT:
        allowed = outcome_counts[outcome] <= policy.post_accept_timeout_retries
        return allowed, (
            "E7 was received but final verification was lost; allow one idempotent replay"
            if allowed
            else "post-E7 timeout budget exhausted"
        )
    if outcome is LoaderAttemptOutcome.WRITE_VERIFICATION_FAILED:
        allowed = (
            write_failure_events == 1
            and outcome_counts[outcome] <= policy.write_failure_retries
        )
        return allowed, (
            "first E5 in session; allow one identical host retry"
            if allowed
            else "second E5 indicates a likely systemic write/power/contact failure"
        )
    return False, "outcome has no safe retry policy"


def execute_live_loader_plan(
    transport: Transport,
    preparation: FlashPreparation,
    *,
    interlocks: FlashSafetyInterlocks,
    policy: LiveLoaderPolicy | None = None,
    audit: AuditTrail | None = None,
    journal: FlashJournal | None = None,
    progress: ProgressCallback | None = None,
    attempt_callback: AttemptCallback | None = None,
) -> LiveLoaderResult:
    """Execute an authenticated plan only on the in-process loader simulator.

    Physical transports fail before any loader byte.  No attribute or caller
    confirmation can bypass that boundary.
    """

    return _execute_live_loader_plan(
        transport,
        preparation,
        interlocks=interlocks,
        policy=policy,
        audit=audit,
        journal=journal,
        progress=progress,
        attempt_callback=attempt_callback,
        manual_reset_physical=False,
    )


def execute_manual_reset_live_loader_plan(
    transport: SerialTransport,
    preparation: FlashPreparation,
    *,
    cable_id: str,
    qualification_path: str | Path,
    session_state: FlashSessionState,
    interlocks: FlashSafetyInterlocks,
    confirm_release: Callable[[str, str], bool],
    policy: LiveLoaderPolicy | None = None,
    audit: AuditTrail,
    journal: FlashJournal,
    progress: ProgressCallback | None = None,
    attempt_callback: AttemptCallback | None = None,
) -> LiveLoaderResult:
    """Run the prototype E3 writer after the complete manual-reset gate.

    This is deliberately narrower than general live flashing: it accepts only
    the exact target-powered ADuM1201/manual-reset fixture, a verified rehearsal
    in this session, and a session already carrying a durable recovery marker.
    """

    qualification = load_manual_reset_qualification(qualification_path)
    validate_manual_reset_qualification_artifacts(
        qualification_path,
        qualification,
    )
    qualification.validate_for(preparation, cable_id=cable_id)
    _require_manual_reset_transport(transport)
    _require_physical_evidence_sinks(audit, journal)
    _require_armed_physical_session(
        session_state,
        preparation,
        cable_id=cable_id,
        audit=audit,
        journal=journal,
    )
    if Path(qualification_path).resolve().parent != session_state.directory.resolve():
        raise SafetyInterlockError(
            "physical programming requires fresh rehearsal evidence in this session"
        )
    selected = policy or LiveLoaderPolicy()
    arm_phrase = f"ARM E3 {preparation.approved.entry.sha256[:12]}"
    journal.record(
        "manual_flash_release_ready",
        expected_phrase=arm_phrase,
        image_sha256=preparation.approved.entry.sha256,
        loader_baudrate=LOADER_BAUDRATE,
        identify_attempts=selected.identify_attempts,
        probe_timeout=selected.probe_timeout,
        program_blocks=len(preparation.loader_plan.blocks),
    )
    if not confirm_release(
        "Recovery state and byte audit are durable. Keep the target in reset or "
        "powered OFF. After typing the phrase, immediately release reset or restore "
        "target power; do not disturb target power, USB, J3, or the computer until "
        "verification finishes.",
        arm_phrase,
    ):
        raise SafetyInterlockError("operator did not release/arm the manual flash")
    return _execute_live_loader_plan(
        transport,
        preparation,
        interlocks=interlocks,
        policy=policy,
        audit=audit,
        journal=journal,
        progress=progress,
        attempt_callback=attempt_callback,
        manual_reset_physical=True,
        record_start_event=False,
    )


def _execute_live_loader_plan(
    transport: Transport,
    preparation: FlashPreparation,
    *,
    interlocks: FlashSafetyInterlocks,
    policy: LiveLoaderPolicy | None,
    audit: AuditTrail | None,
    journal: FlashJournal | None,
    progress: ProgressCallback | None,
    attempt_callback: AttemptCallback | None,
    manual_reset_physical: bool,
    record_start_event: bool = True,
) -> LiveLoaderResult:
    """Shared authenticated simulator/manual-reset loader state machine."""

    selected = policy or LiveLoaderPolicy()
    plan = preparation.loader_plan
    approved = APPROVED_FIRMWARE.get(plan.image_sha256)
    if approved is None or preparation.approved != approved:
        raise VerificationError("preparation does not reference a canonical approved image")
    # Re-check the immutable values that cross the preflight/loader boundary.
    if plan.image_sha256 != approved.entry.sha256:
        raise VerificationError("loader plan image hash changed after preflight")
    if plan.firmware_version != approved.firmware_version:
        raise VerificationError("loader plan target version changed after preflight")
    if (
        not plan.authenticated_simulator_plan
        or not plan.simulator_executable
        or not plan.blocks
    ):
        raise VerificationError("loader plan has no executable authenticated blocks")
    if (
        len(plan.blocks) != approved.block_count
        or _loader_frames_sha256(plan.blocks) != approved.wire_sha256
    ):
        raise VerificationError("loader plan frame sequence is not the authenticated image")
    current = select_profile(preparation.current_identity)
    if (
        current is None
        or current.key != preparation.current_profile.key
        or plan.profile_key != preparation.current_profile.key
    ):
        raise VerificationError("controller identity/profile changed after preflight")
    interlocks.validate(
        calibration_required=preparation.calibration_required,
        downgrade=preparation.downgrade,
        recovery_mode=preparation.recovery_mode,
    )
    if not manual_reset_physical:
        _require_simulated_programming_transport(transport)
    _require_loader_baud(transport)

    diagnostic_errors: list[str] = []
    anomalies: list[str] = []
    if record_start_event:
        _journal_record(
            journal,
            diagnostic_errors,
            "loader_start",
            image_sha256=plan.image_sha256,
            block_count=len(plan.blocks),
            loader_baudrate=LOADER_BAUDRATE,
            boot_window_estimate_seconds=LOADER_BOOT_WINDOW_ESTIMATE_SECONDS,
            probe_timeout=selected.probe_timeout,
            identify_retry_delay=selected.identify_retry_delay,
            post_identify_settle_delay=selected.post_identify_settle_delay,
            response_timeout=selected.response_timeout,
            retry_policy={
                "checksum_retries": selected.checksum_retries,
                "pre_accept_timeout_retries": selected.pre_accept_timeout_retries,
                "post_accept_timeout_retries": selected.post_accept_timeout_retries,
                "write_failure_retries": selected.write_failure_retries,
                "max_block_transmissions": selected.max_block_transmissions,
                "block_retry_delay": selected.retry_delay,
                "second_e5_aborts_session": True,
            },
        )

    loader_identified = False
    identify_probes_sent = 0
    identify_attempts_used = 0
    identify_transport_failed = False
    probe_miss_count = 0
    probe_miss_samples: list[dict[str, object]] = []
    _set_transport_timeout(transport, selected.probe_timeout)
    for attempt in range(1, selected.identify_attempts + 1):
        identify_attempts_used = attempt
        try:
            discarded = _drain_available(transport, audit, diagnostic_errors)
        except (OSError, TimeoutError, ValueError) as exc:
            _remember_diagnostic_error(diagnostic_errors, "loader identify transport", exc)
            identify_transport_failed = True
            break
        if identify_probes_sent and _contains_only_identify_responses(discarded):
            loader_identified = True
            _journal_record(
                journal,
                diagnostic_errors,
                "loader_identified",
                attempt=attempt,
                source="late_buffered_response",
                discarded_hex=discarded.hex(" ").upper(),
            )
            break
        try:
            _record_probe_write(
                transport, LOADER_IDENTIFY_REQUEST, audit, diagnostic_errors
            )
            identify_probes_sent += 1
            response = _record_read(transport, audit, diagnostic_errors)
        except (OSError, TimeoutError, ValueError) as exc:
            _remember_diagnostic_error(diagnostic_errors, "loader identify transport", exc)
            identify_transport_failed = True
            break
        if response == LOADER_IDENTIFY_RESPONSE:
            loader_identified = True
            _journal_record(
                journal,
                diagnostic_errors,
                "loader_identified",
                attempt=attempt,
                discarded_hex=discarded.hex(" ").upper(),
            )
            break
        if response or discarded:
            probe_miss_count += 1
            if len(probe_miss_samples) < 8:
                probe_miss_samples.append(
                    {
                        "attempt": attempt,
                        "response_hex": response.hex(" ").upper(),
                        "discarded_hex": discarded.hex(" ").upper(),
                    }
                )
        if selected.identify_retry_delay:
            time.sleep(selected.identify_retry_delay)
    probe_audit_ready = _finish_probe_audit(audit, diagnostic_errors)
    if any(error.startswith("traffic audit ") for error in diagnostic_errors):
        probe_audit_ready = False
    _set_transport_timeout(transport, selected.response_timeout)
    if probe_miss_count:
        _journal_record(
            journal,
            diagnostic_errors,
            "loader_probe_misses",
            count=probe_miss_count,
            samples=probe_miss_samples,
            samples_truncated=probe_miss_count > len(probe_miss_samples),
        )
    if not probe_audit_ready:
        _journal_record(
            journal,
            diagnostic_errors,
            "loader_probe_audit_sync_failed",
            attempts=identify_attempts_used,
            loader_identified=loader_identified,
        )
        return LiveLoaderResult(
            state=LoaderState.FAILED,
            image_sha256=plan.image_sha256,
            blocks_total=len(plan.blocks),
            blocks_completed=0,
            retries=max(0, identify_attempts_used - 1),
            block_receipts=(),
            loader_identified=loader_identified,
            pic_side_blocks_verified=False,
            completion_sent=False,
            completion_acknowledged=False,
            message=(
                "loader probe evidence could not be made durable; "
                "no program block was sent"
            ),
            diagnostic_errors=tuple(diagnostic_errors),
            failure_outcome=LoaderAttemptOutcome.TRANSPORT_ERROR,
            recovery_required=preparation.recovery_mode,
        )
    if loader_identified:
        try:
            identify_tail = _drain_available(transport, audit, diagnostic_errors)
        except (OSError, TimeoutError, ValueError) as exc:
            identify_tail = b""
            identify_transport_failed = True
            loader_identified = False
            _remember_diagnostic_error(
                diagnostic_errors, "loader identify tail transport", exc
            )
        if identify_tail:
            clean_tail = _contains_only_identify_responses(identify_tail)
            _journal_record(
                journal,
                diagnostic_errors,
                "loader_identify_tail",
                data_hex=identify_tail.hex(" ").upper(),
                accepted=clean_tail,
            )
            if not clean_tail:
                loader_identified = False
    if not loader_identified:
        _journal_record(
            journal,
            diagnostic_errors,
            "loader_identify_failed",
            attempts=identify_attempts_used,
            transport_failed=identify_transport_failed,
        )
        return LiveLoaderResult(
            state=LoaderState.FAILED,
            image_sha256=plan.image_sha256,
            blocks_total=len(plan.blocks),
            blocks_completed=0,
            retries=max(0, identify_attempts_used - 1),
            block_receipts=(),
            loader_identified=False,
            pic_side_blocks_verified=False,
            completion_sent=False,
            completion_acknowledged=False,
            message=(
                "loader identify transport failed; no program block was sent"
                if identify_transport_failed
                else "loader did not answer EA with a clean EB response; no program block was sent"
            ),
            diagnostic_errors=tuple(diagnostic_errors),
            failure_outcome=(
                LoaderAttemptOutcome.TRANSPORT_ERROR
                if identify_transport_failed
                else LoaderAttemptOutcome.PRE_ACCEPT_TIMEOUT
            ),
            recovery_required=preparation.recovery_mode,
        )

    if selected.post_identify_settle_delay:
        _journal_record(
            journal,
            diagnostic_errors,
            "loader_post_identify_settle_started",
            seconds=selected.post_identify_settle_delay,
        )
        time.sleep(selected.post_identify_settle_delay)
        try:
            settle_tail = _drain_available(transport, audit, diagnostic_errors)
        except (OSError, TimeoutError, ValueError) as exc:
            _remember_diagnostic_error(
                diagnostic_errors, "loader settle tail transport", exc
            )
            return LiveLoaderResult(
                state=LoaderState.FAILED,
                image_sha256=plan.image_sha256,
                blocks_total=len(plan.blocks),
                blocks_completed=0,
                retries=max(0, identify_attempts_used - 1),
                block_receipts=(),
                loader_identified=True,
                pic_side_blocks_verified=False,
                completion_sent=False,
                completion_acknowledged=False,
                message=(
                    "transport failed during the post-identify settle; "
                    "no program block was sent"
                ),
                diagnostic_errors=tuple(diagnostic_errors),
                failure_outcome=LoaderAttemptOutcome.TRANSPORT_ERROR,
                recovery_required=preparation.recovery_mode,
            )
        clean_settle_tail = not settle_tail or _contains_only_identify_responses(
            settle_tail
        )
        _journal_record(
            journal,
            diagnostic_errors,
            "loader_post_identify_settle_finished",
            seconds=selected.post_identify_settle_delay,
            data_hex=settle_tail.hex(" ").upper(),
            accepted=clean_settle_tail,
        )
        if not clean_settle_tail:
            return LiveLoaderResult(
                state=LoaderState.FAILED,
                image_sha256=plan.image_sha256,
                blocks_total=len(plan.blocks),
                blocks_completed=0,
                retries=max(0, identify_attempts_used - 1),
                block_receipts=(),
                loader_identified=True,
                pic_side_blocks_verified=False,
                completion_sent=False,
                completion_acknowledged=False,
                message=(
                    "unexpected serial bytes arrived during the post-identify "
                    "settle; no program block was sent"
                ),
                anomalies=(
                    "unexpected post-identify bytes: "
                    + settle_tail.hex(" ").upper(),
                ),
                diagnostic_errors=tuple(diagnostic_errors),
                failure_outcome=LoaderAttemptOutcome.UNEXPECTED_RESPONSE,
                recovery_required=preparation.recovery_mode,
            )

    receipts: list[LoaderBlockReceipt] = []
    completed = 0
    retries = 0
    write_failure_events = 0
    program_frame_transmitted = False
    for block_index, block in enumerate(plan.blocks):
        attempts: list[LoaderAttemptReceipt] = []
        acknowledged = False
        outcome_counts: Counter[LoaderAttemptOutcome] = Counter()
        final_outcome = LoaderAttemptOutcome.UNEXPECTED_RESPONSE
        for attempt in range(1, selected.max_block_transmissions + 1):
            if attempt > 1:
                if selected.retry_delay:
                    time.sleep(selected.retry_delay)
                try:
                    late = _drain_available(transport, audit, diagnostic_errors)
                except (OSError, TimeoutError, ValueError) as exc:
                    _remember_diagnostic_error(
                        diagnostic_errors, "loader retry drain transport", exc
                    )
                    previous = attempts[-1]
                    attempts[-1] = LoaderAttemptReceipt(
                        previous.attempt,
                        previous.responses,
                        LoaderAttemptOutcome.TRANSPORT_ERROR,
                    )
                    final_outcome = LoaderAttemptOutcome.TRANSPORT_ERROR
                    event = LiveAttemptEvent(
                        block_index + 1,
                        len(plan.blocks),
                        block.word_address,
                        attempts[-1],
                        False,
                        "transport failed while checking for a delayed reply; block was not resent",
                    )
                    _journal_record(
                        journal,
                        diagnostic_errors,
                        "block_retry_aborted",
                        **event.to_dict(),
                    )
                    _notify_attempt(attempt_callback, event, diagnostic_errors)
                    break
                if late:
                    anomalies.append(
                        f"late loader bytes before block 0x{block.word_address:04X} "
                        f"attempt {attempt}: {late.hex(' ').upper()}"
                    )
                    _journal_record(
                        journal,
                        diagnostic_errors,
                        "late_loader_bytes",
                        block_index=block_index,
                        word_address=f"0x{block.word_address:04X}",
                        data_hex=late.hex(" ").upper(),
                    )
                    # Match a delayed reply to the exact phase observed on the
                    # prior attempt. E4 is valid only after E7 was consumed;
                    # E7/E4 is valid only when neither byte was consumed.
                    previous = attempts[-1]
                    delayed_acknowledgement = (
                        previous.outcome is LoaderAttemptOutcome.POST_ACCEPT_TIMEOUT
                        and late == LOADER_WRITE_VERIFIED_RESPONSE
                    ) or (
                        previous.outcome is LoaderAttemptOutcome.PRE_ACCEPT_TIMEOUT
                        and late
                        == LOADER_CHECKSUM_ACCEPTED_RESPONSE
                        + LOADER_WRITE_VERIFIED_RESPONSE
                    )
                    if delayed_acknowledgement:
                        attempts[-1] = LoaderAttemptReceipt(
                            previous.attempt,
                            previous.responses + (late,),
                            LoaderAttemptOutcome.ACKNOWLEDGED,
                        )
                        acknowledged = True
                        final_outcome = LoaderAttemptOutcome.ACKNOWLEDGED
                        break
                    attempts[-1] = LoaderAttemptReceipt(
                        previous.attempt,
                        previous.responses + (late,),
                        LoaderAttemptOutcome.UNEXPECTED_RESPONSE,
                    )
                    final_outcome = LoaderAttemptOutcome.UNEXPECTED_RESPONSE
                    break
            first_program_intent_ready = _record_program_intent(
                audit,
                block.frame,
                diagnostic_errors,
                fail_closed=not program_frame_transmitted,
            )
            if not first_program_intent_ready:
                _journal_record(
                    journal,
                    diagnostic_errors,
                    "first_program_intent_audit_failed",
                    block_index=block_index,
                    word_address=f"0x{block.word_address:04X}",
                    attempt=attempt,
                    program_frames_transmitted=0,
                )
                return LiveLoaderResult(
                    state=LoaderState.FAILED,
                    image_sha256=plan.image_sha256,
                    blocks_total=len(plan.blocks),
                    blocks_completed=0,
                    retries=0,
                    block_receipts=(),
                    loader_identified=True,
                    pic_side_blocks_verified=False,
                    completion_sent=False,
                    completion_acknowledged=False,
                    message=(
                        "first program-block intent could not be recorded and "
                        "made durable; no E3 frame was sent"
                    ),
                    diagnostic_errors=tuple(diagnostic_errors),
                    failure_outcome=LoaderAttemptOutcome.TRANSPORT_ERROR,
                    recovery_required=preparation.recovery_mode,
                )
            try:
                transport.write(block.frame)
                program_frame_transmitted = True
                outcome, responses = _classify_block_attempt(
                    transport, audit, diagnostic_errors
                )
            except (OSError, TimeoutError, ValueError) as exc:
                _remember_diagnostic_error(
                    diagnostic_errors, "loader block transport", exc
                )
                outcome = LoaderAttemptOutcome.TRANSPORT_ERROR
                responses = ()
            receipt_attempt = LoaderAttemptReceipt(attempt, responses, outcome)
            attempts.append(receipt_attempt)
            outcome_counts[outcome] += 1
            if outcome is LoaderAttemptOutcome.WRITE_VERIFICATION_FAILED:
                write_failure_events += 1
                anomalies.append(
                    f"E5 at block {block_index + 1}/{len(plan.blocks)} "
                    f"word 0x{block.word_address:04X} attempt {attempt}"
                )
            if outcome is LoaderAttemptOutcome.ACKNOWLEDGED:
                acknowledged = True
                final_outcome = outcome
                will_retry = False
                decision = "PIC loader returned E7 then E4"
            else:
                will_retry, decision = _retry_decision(
                    outcome,
                    outcome_counts=outcome_counts,
                    write_failure_events=write_failure_events,
                    transmissions=attempt,
                    policy=selected,
                )
                final_outcome = outcome
            event = LiveAttemptEvent(
                block_index + 1,
                len(plan.blocks),
                block.word_address,
                receipt_attempt,
                will_retry,
                decision,
            )
            _journal_record(
                journal,
                diagnostic_errors,
                "block_attempt",
                **event.to_dict(),
            )
            _notify_attempt(attempt_callback, event, diagnostic_errors)
            if acknowledged or not will_retry:
                break

        retries += max(0, len(attempts) - 1)
        receipt = LoaderBlockReceipt(
            block.word_address,
            len(block.data),
            len(attempts),
            acknowledged,
            final_outcome,
            tuple(attempts),
        )
        receipts.append(receipt)
        _notify_progress(
            progress,
            block_index + 1,
            len(plan.blocks),
            receipt,
            diagnostic_errors,
        )
        if not acknowledged:
            _journal_record(
                journal,
                diagnostic_errors,
                "programming_failed",
                block_index=block_index,
                word_address=f"0x{block.word_address:04X}",
                outcome=final_outcome.value,
                completed_blocks=completed,
                exact_replay_from_block_zero_required=True,
            )
            return LiveLoaderResult(
                state=LoaderState.FAILED,
                image_sha256=plan.image_sha256,
                blocks_total=len(plan.blocks),
                blocks_completed=completed,
                retries=retries,
                block_receipts=tuple(receipts),
                loader_identified=True,
                pic_side_blocks_verified=False,
                completion_sent=False,
                completion_acknowledged=False,
                message=(
                    f"block 0x{block.word_address:04X} failed after "
                    f"{len(attempts)} bounded attempts ({final_outcome.value}); "
                    "do not operate the stove and preserve the session; physical J3 "
                    "recovery is disabled, so use the documented conservative external-programmer "
                    "procedure or a future qualified fixture-specific recovery tool"
                ),
                write_failure_events=write_failure_events,
                anomalies=tuple(anomalies),
                diagnostic_errors=tuple(diagnostic_errors),
                failure_outcome=final_outcome,
                recovery_required=True,
            )
        completed += 1

    completion_sent = False
    completion_transport_failed = False
    try:
        _record_write(
            transport, LOADER_COMPLETE_REQUEST, audit, diagnostic_errors
        )
        completion_sent = True
        completion_response = _record_read(transport, audit, diagnostic_errors)
    except (OSError, TimeoutError, ValueError) as exc:
        _remember_diagnostic_error(diagnostic_errors, "loader completion transport", exc)
        completion_transport_failed = True
        completion_response = b""
    completion_acknowledged = completion_response == LOADER_COMPLETE_RESPONSE
    _journal_record(
        journal,
        diagnostic_errors,
        "completion_response",
        response_hex=completion_response.hex(" ").upper(),
        sent=completion_sent,
        acknowledged=completion_acknowledged,
    )
    return LiveLoaderResult(
        state=LoaderState.COMPLETE if completion_acknowledged else LoaderState.FAILED,
        image_sha256=plan.image_sha256,
        blocks_total=len(plan.blocks),
        blocks_completed=completed,
        retries=retries,
        block_receipts=tuple(receipts),
        loader_identified=True,
        pic_side_blocks_verified=True,
        completion_sent=completion_sent,
        completion_acknowledged=completion_acknowledged,
        message=(
            "all blocks received E7/E4 and loader completion received E4"
            if completion_acknowledged
            else (
                "all blocks received E7/E4, but ED acknowledgement was absent; "
                "verify the target application before probing the loader again"
            )
        ),
        write_failure_events=write_failure_events,
        anomalies=tuple(anomalies),
        diagnostic_errors=tuple(diagnostic_errors),
        failure_outcome=(
            None
            if completion_acknowledged
            else (
                LoaderAttemptOutcome.TRANSPORT_ERROR
                if completion_transport_failed
                else (
                    LoaderAttemptOutcome.PRE_ACCEPT_TIMEOUT
                    if not completion_response
                    else LoaderAttemptOutcome.UNEXPECTED_RESPONSE
                )
            )
        ),
        recovery_required=not completion_acknowledged,
    )


def recover_live_loader_completion(
    transport: Transport,
    result: LiveLoaderResult,
    *,
    audit: AuditTrail | None = None,
    journal: FlashJournal | None = None,
    identify_attempts: int = 3,
    probe_timeout: float = 0.020,
) -> bool:
    """Retry final handoff on the exact built-in simulator transport only.

    This is legal only when every block previously received its PIC-side E4.
    If the target application is already running, it will not answer ``EA`` and
    no second ``ED`` is sent. Physical completion recovery is hard-disabled
    until a fixture-specific recovery implementation is separately qualified.
    """

    _require_simulated_programming_transport(transport)
    if (
        not result.pic_side_blocks_verified
        or result.blocks_completed != result.blocks_total
    ):
        raise SafetyInterlockError(
            "completion recovery requires E4 verification for every program block"
        )
    if result.completion_acknowledged:
        return True
    if (
        isinstance(identify_attempts, bool)
        or not isinstance(identify_attempts, int)
        or not 1 <= identify_attempts <= 10
    ):
        raise ValueError("identify_attempts must be between 1 and 10")
    if (
        isinstance(probe_timeout, bool)
        or not isinstance(probe_timeout, (int, float))
        or not math.isfinite(probe_timeout)
        or not 0.001 <= probe_timeout <= 0.050
    ):
        raise ValueError("probe_timeout must be between 0.001 and 0.050 seconds")
    _require_loader_baud(transport)
    _set_transport_timeout(transport, float(probe_timeout))
    diagnostic_errors: list[str] = []
    for attempt in range(1, identify_attempts + 1):
        try:
            _drain_available(transport, audit, diagnostic_errors)
            _record_write(
                transport, LOADER_IDENTIFY_REQUEST, audit, diagnostic_errors
            )
            response = _record_read(transport, audit, diagnostic_errors)
        except (OSError, TimeoutError, ValueError):
            return False
        if response == LOADER_IDENTIFY_RESPONSE:
            try:
                _record_write(
                    transport, LOADER_COMPLETE_REQUEST, audit, diagnostic_errors
                )
                done = _record_read(transport, audit, diagnostic_errors)
            except (OSError, TimeoutError, ValueError):
                return False
            acknowledged = done == LOADER_COMPLETE_RESPONSE
            _journal_record(
                journal,
                diagnostic_errors,
                "completion_recovery",
                loader_identified=True,
                identify_attempt=attempt,
                response_hex=done.hex(" ").upper(),
                acknowledged=acknowledged,
            )
            return acknowledged
    _journal_record(
        journal,
        diagnostic_errors,
        "completion_recovery",
        loader_identified=False,
        identify_attempts=identify_attempts,
        acknowledged=False,
    )
    return False


def _eeprom_sha256(values: Mapping[int, int]) -> str:
    return hashlib.sha256(bytes(values[address] for address in range(0x100))).hexdigest()


@dataclass(frozen=True, slots=True)
class PostFlashVerification:
    identity: StoveIdentity
    target_profile_matched: bool
    eeprom_unchanged: bool
    eeprom_before_sha256: str
    eeprom_after_sha256: str
    changed_eeprom_addresses: tuple[int, ...]
    calibration_required: bool
    identity_confirmations: int = 3
    eeprom_confirmation_reads: int = 2

    @property
    def programming_verified(self) -> bool:
        return self.target_profile_matched and self.eeprom_unchanged

    @property
    def ready_for_operation(self) -> bool:
        return self.programming_verified and not self.calibration_required

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": "openmaxfire.post-flash-verification.v2",
            "identity": self.identity.to_dict(),
            "target_profile_matched": self.target_profile_matched,
            "eeprom_unchanged": self.eeprom_unchanged,
            "eeprom_before_sha256": self.eeprom_before_sha256,
            "eeprom_after_sha256": self.eeprom_after_sha256,
            "changed_eeprom_addresses": [f"A{item:02X}" for item in self.changed_eeprom_addresses],
            "calibration_required": self.calibration_required,
            "identity_confirmations": self.identity_confirmations,
            "eeprom_confirmation_reads": self.eeprom_confirmation_reads,
            "programming_verified": self.programming_verified,
            "ready_for_operation": self.ready_for_operation,
        }


def verify_post_flash(
    client: MaxFireClient,
    preparation: FlashPreparation,
    *,
    request_delay: float = 0.05,
    identity_confirmations: int = 3,
    eeprom_confirmation_reads: int = 2,
) -> tuple[PostFlashVerification, Mapping[int, int], Mapping[str, object]]:
    """Verify target identity and byte-identical EEPROM after application handoff."""

    identity = _confirm_identity(
        client,
        request_delay=request_delay,
        confirmations=identity_confirmations,
    )
    profile = require_supported_profile(identity)
    target_matched = profile.key == preparation.approved.target_profile_key
    if not target_matched:
        raise VerificationError(
            f"post-flash application identity {profile.key!r} does not match target "
            f"{preparation.approved.target_profile_key}"
        )
    after = _confirm_eeprom(
        client,
        request_delay=request_delay,
        reads=eeprom_confirmation_reads,
    )
    changed = tuple(
        address
        for address in range(0x100)
        if preparation.eeprom_before[address] != after[address]
    )
    verification = PostFlashVerification(
        identity,
        True,
        not changed,
        _eeprom_sha256(preparation.eeprom_before),
        _eeprom_sha256(after),
        changed,
        preparation.calibration_required,
        identity_confirmations,
        eeprom_confirmation_reads,
    )
    backup = build_eeprom_backup(
        identity,
        after,
        port=str(preparation.eeprom_backup["connection"]["port"]),  # type: ignore[index]
        baudrate=preparation.approved.application_baudrate,
    )
    if changed:
        raise VerificationError(
            f"post-flash EEPROM changed at {len(changed)} address(es), beginning A{changed[0]:02X}"
        )
    return verification, after, backup


def live_flashing_supported() -> bool:
    """Return whether general/production physical E3 programming is qualified."""

    return False


__all__ = [
    "APPROVED_FIRMWARE",
    "FLASH_STATE_FILENAME",
    "LOADER_BAUDRATE",
    "LOADER_BOOT_WINDOW_ESTIMATE_SECONDS",
    "MANUAL_RESET_FIXTURE",
    "MANUAL_RESET_MINIMUM_REHEARSALS",
    "RECOVERY_DELEGATION_FILENAME",
    "RECOVERY_MANIFEST_FILENAME",
    "RECOVERY_MARKER_FILENAME",
    "UNSUPPORTED_FIRMWARE_MESSAGE",
    "ApplicationUnchangedVerification",
    "ApprovedFirmware",
    "FlashJournal",
    "FlashPreparation",
    "FlashSessionState",
    "FlashSessionStatus",
    "FlashSafetyInterlocks",
    "LiveAttemptEvent",
    "LiveLoaderPolicy",
    "LiveLoaderResult",
    "LoaderRehearsalResult",
    "ManualResetQualification",
    "PostFlashVerification",
    "approve_live_firmware",
    "build_manual_reset_qualification",
    "delegate_recovery_source",
    "execute_loader_rehearsal",
    "execute_live_loader_plan",
    "execute_manual_reset_live_loader_plan",
    "execute_manual_reset_loader_rehearsal",
    "load_manual_reset_qualification",
    "load_recovery_bundle",
    "live_flashing_supported",
    "prepare_live_flash",
    "prepare_recovery_flash",
    "preserve_recovery_bundle",
    "qualify_flash_preparation",
    "recover_live_loader_completion",
    "verify_application_unchanged",
    "verify_post_flash",
    "validate_manual_reset_qualification_artifacts",
    "validate_live_transition",
]
