"""Operator-driven J3 rehearsal and prototype flashing sessions.

This module is intentionally specific to the photographed target-powered
ADuM1201 cable. Reset is performed manually while one exclusive serial handle
remains open. No code in this module asserts RTS, DTR, UART BREAK, or the
application's software-loader request.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping

from .audit import AuditTrail
from .backup import save_json_document
from .client import MaxFireClient
from .errors import SafetyInterlockError, VerificationError
from .firmware import FirmwareImage
from .flashing import (
    LOADER_BAUDRATE,
    MANUAL_RESET_FIXTURE,
    FlashJournal,
    FlashPreparation,
    FlashSafetyInterlocks,
    FlashSessionState,
    FlashSessionStatus,
    LiveAttemptEvent,
    LiveLoaderPolicy,
    ManualResetQualification,
    approve_live_firmware,
    build_manual_reset_qualification,
    execute_manual_reset_live_loader_plan,
    execute_manual_reset_loader_rehearsal,
    load_manual_reset_qualification,
    prepare_live_flash,
    preserve_recovery_bundle,
    qualify_flash_preparation,
    validate_manual_reset_qualification_artifacts,
    verify_application_unchanged,
    verify_post_flash,
    wait_for_application_ready,
)
from .loader import LoaderAttemptOutcome
from .runtime_safety import DeferredTerminationSignals, SleepInhibitor
from .transport import (
    JsonlTrafficRecorder,
    RecordingTransport,
    SerialSettings,
    SerialTransport,
)


OperatorConfirmation = Callable[[str, str], bool]
ConsoleWriter = Callable[[str, bool], None]


@dataclass(frozen=True, slots=True)
class ManualFlashSettings:
    port: str
    current_baudrate: int
    cable_id: str
    session_dir: Path
    interlocks: FlashSafetyInterlocks
    timeout: float = 0.50
    request_delay: float = 0.05
    handoff_delay: float = 0.75
    application_ready_timeout: float = 30.0
    loader_policy: LiveLoaderPolicy = LiveLoaderPolicy()

    def __post_init__(self) -> None:
        if not isinstance(self.port, str) or not self.port.strip():
            raise ValueError("manual flash port must be non-empty")
        if (
            isinstance(self.current_baudrate, bool)
            or not isinstance(self.current_baudrate, int)
            or self.current_baudrate not in (9600, 19200)
        ):
            raise ValueError("current baudrate must be 9600 or 19200")
        if not isinstance(self.cable_id, str) or not self.cable_id.strip():
            raise ValueError("manual flash cable_id must be non-empty")
        if not isinstance(self.session_dir, Path):
            raise TypeError("manual flash session_dir must be a pathlib.Path")
        for name in ("timeout", "request_delay", "handoff_delay"):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value < 0
            ):
                raise ValueError(f"{name} must be a nonnegative number")
        if self.timeout <= 0:
            raise ValueError("timeout must be greater than zero")
        if (
            isinstance(self.application_ready_timeout, bool)
            or not isinstance(self.application_ready_timeout, (int, float))
            or not math.isfinite(self.application_ready_timeout)
            or self.application_ready_timeout <= 0
        ):
            raise ValueError("application_ready_timeout must be greater than zero")


@dataclass(frozen=True, slots=True)
class ManualFlashOutcome:
    exit_code: int
    successful: bool
    message: str
    session_dir: Path
    qualification: ManualResetQualification | None = None
    recovery_required: bool = False


@dataclass(slots=True)
class _PreparedSession:
    settings: ManualFlashSettings
    image_path: Path
    image: FirmwareImage
    preparation: FlashPreparation
    transport: SerialTransport
    state: FlashSessionState
    journal: FlashJournal

    def close(self) -> None:
        try:
            self.transport.close()
        finally:
            self.journal.close()


def exact_operator_confirmation(instruction: str, expected: str) -> bool:
    """Display a hardware action and require its exact acknowledgement."""

    print(instruction, flush=True)
    try:
        return input(f"Type {expected}: ").strip() == expected
    except EOFError:
        return False


def console_writer(message: str, error: bool = False) -> None:
    import sys

    print(message, file=sys.stderr if error else sys.stdout, flush=True)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _save(path: Path, document: Mapping[str, object]) -> None:
    save_json_document(document, path, overwrite=path.exists())


def _open_phase_client(
    prepared: _PreparedSession,
    *,
    baudrate: int,
    path: Path,
    phase: str,
) -> MaxFireClient:
    transport = prepared.transport
    transport.set_baudrate(baudrate)
    transport.set_timeout(prepared.settings.timeout)
    recorder = JsonlTrafficRecorder(
        path,
        metadata={
            "command": "manual-reset-j3",
            "phase": phase,
            "fixture": MANUAL_RESET_FIXTURE,
            "cable_id": prepared.settings.cable_id,
            "port": prepared.settings.port,
            "baudrate": baudrate,
            "timeout": prepared.settings.timeout,
            "serial_format": "8N1",
            "dtr": False,
            "rts": False,
            "ftdi_control_wires": "physically disconnected",
            "reset": "manual operator action",
            "single_exclusive_handle": True,
        },
        durable=True,
    )
    return MaxFireClient(
        RecordingTransport(transport, recorder, close_transport=False)
    )


def _begin_session(
    image_path: str | Path,
    settings: ManualFlashSettings,
    *,
    transport_factory: Callable[[SerialSettings], SerialTransport],
) -> _PreparedSession:
    image_source = Path(image_path)
    image = FirmwareImage.load(image_source)
    approved = approve_live_firmware(image)
    settings.interlocks.validate(
        calibration_required=True,
        downgrade=False,
        recovery_mode=False,
    )

    directory = settings.session_dir
    directory.mkdir(parents=True, exist_ok=False)
    state = FlashSessionState(
        directory,
        metadata={
            "fixture": MANUAL_RESET_FIXTURE,
            "cable_id": settings.cable_id,
            "port": settings.port,
            "current_baudrate": settings.current_baudrate,
            "target_baudrate": approved.application_baudrate,
            "image_sha256": image.sha256,
            "reset": "manual",
            "dtr": False,
            "rts": False,
            "uart_break": False,
        },
    )
    journal = FlashJournal(
        directory / "journal.jsonl",
        metadata={
            "fixture": MANUAL_RESET_FIXTURE,
            "cable_id": settings.cable_id,
            "port": settings.port,
            "image_sha256": image.sha256,
            "interlocks": settings.interlocks.to_dict(),
            "single_exclusive_serial_handle": True,
            "automatic_reset": False,
        },
    )
    transport: SerialTransport | None = None
    try:
        transport = transport_factory(
            SerialSettings(
                settings.port,
                settings.current_baudrate,
                settings.timeout,
                exclusive=True,
                dtr=False,
                rts=False,
            )
        )
        placeholder = _PreparedSession(
            settings,
            image_source,
            image,
            None,  # type: ignore[arg-type]
            transport,
            state,
            journal,
        )
        client = _open_phase_client(
            placeholder,
            baudrate=settings.current_baudrate,
            path=directory / "preflight-traffic.jsonl",
            phase="preflight",
        )
        try:
            preparation = prepare_live_flash(
                client,
                image,
                port=settings.port,
                current_baudrate=settings.current_baudrate,
                interlocks=settings.interlocks,
                request_delay=settings.request_delay,
                backup_path=directory / "eeprom-before.json",
            )
        finally:
            client.close()
        prepared = _PreparedSession(
            settings,
            image_source,
            image,
            preparation,
            transport,
            state,
            journal,
        )
        preparation_document = preparation.to_dict()
        _save(directory / "preparation.json", preparation_document)
        qualification = qualify_flash_preparation(preparation)
        _save(directory / "offline-qualification.json", qualification.to_dict())
        recovery = preserve_recovery_bundle(
            image_source,
            image,
            preparation_document,
            session_dir=directory,
        )
        journal.record(
            "preflight_complete",
            current_profile=preparation.current_profile.key,
            target_profile=preparation.approved.target_profile_key,
            identity_confirmations=preparation.identity_confirmations,
            eeprom_confirmation_reads=preparation.eeprom_confirmation_reads,
            recovery_manifest=dict(recovery),
        )
        state.transition(
            FlashSessionStatus.PREPARED,
            message=(
                "stable identity, repeated EEPROM backup, authenticated image, "
                "and offline whole-plan simulation passed"
            ),
            recovery_required=False,
            current_profile=preparation.current_profile.key,
            target_profile=preparation.approved.target_profile_key,
        )
        return prepared
    except BaseException:
        try:
            state.transition(
                FlashSessionStatus.FAILED_SAFE,
                message="session failed before loader traffic",
                recovery_required=False,
            )
        except Exception:
            pass
        if transport is not None:
            transport.close()
        journal.close()
        raise


def _run_rehearsal_cycle(
    prepared: _PreparedSession,
    *,
    cycle: int,
    confirm: OperatorConfirmation,
    write_console: ConsoleWriter,
) -> tuple[Mapping[str, object], str]:
    settings = prepared.settings
    directory = settings.session_dir
    cycles_dir = directory / "cycles"
    cycles_dir.mkdir(exist_ok=True)
    prepared.state.transition(
        FlashSessionStatus.REHEARSAL_ARMED,
        message=f"manual-reset zero-write rehearsal cycle {cycle} armed",
        recovery_required=False,
        cycle=cycle,
    )
    prepared.transport.set_baudrate(LOADER_BAUDRATE)
    prepared.transport.set_timeout(settings.timeout)
    expected = f"ARM REHEARSAL {cycle}"
    instruction = (
        f"Cycle {cycle}: manually hold the target in reset or switch target power OFF. "
        "Leave USB connected and leave the serial program open. After typing the "
        f"phrase below, immediately release reset or restore target power. Only EA "
        "and, after EB, ED are permitted; this cycle cannot send E3."
    )
    prepared.journal.record(
        "manual_reset_rehearsal_ready",
        purpose="zero_write_rehearsal",
        cycle=cycle,
        expected_phrase=expected,
    )

    audit_path = cycles_dir / f"loader-{cycle:03d}.jsonl"
    audit = AuditTrail(
        audit_path,
        metadata={
            "phase": "manual-reset-zero-write-rehearsal",
            "cycle": cycle,
            "fixture": MANUAL_RESET_FIXTURE,
            "cable_id": settings.cable_id,
            "program_blocks_allowed": False,
            "manual_reset": True,
        },
        durable=True,
        buffered=True,
    )
    try:
        if not confirm(instruction, expected):
            raise SafetyInterlockError(
                f"operator did not confirm manual reset for rehearsal cycle {cycle}"
            )
        result = execute_manual_reset_loader_rehearsal(
            prepared.transport,
            prepared.preparation,
            interlocks=settings.interlocks,
            policy=settings.loader_policy,
            audit=audit,
            journal=prepared.journal,
        )
    finally:
        audit.close()

    tx_payloads = tuple(
        event.data for event in audit.events if event.direction == "tx"
    )
    unexpected_tx = tuple(
        payload for payload in tx_payloads if payload not in (b"\xEA", b"\xED")
    )
    e3_count = sum(payload.startswith(b"\xE3") for payload in tx_payloads)
    if not result.successful or unexpected_tx or e3_count:
        document = {
            "schema": "openmaxfire.manual-reset-rehearsal-cycle.v1",
            "cycle": cycle,
            "fixture": MANUAL_RESET_FIXTURE,
            "cable_id": settings.cable_id,
            "image_sha256": prepared.image.sha256,
            "successful": False,
            "loader": result.to_dict(),
            "loader_traffic_sha256": _sha256(audit_path),
            "loader_tx_payloads": [item.hex().upper() for item in tx_payloads],
            "flash_write_commands_sent": e3_count,
            "unexpected_tx_events": len(unexpected_tx),
            "message": result.message,
        }
        cycle_path = cycles_dir / f"cycle-{cycle:03d}.json"
        _save(cycle_path, document)
        prepared.state.transition(
            FlashSessionStatus.REHEARSAL_FAILED,
            message=result.message,
            recovery_required=False,
            cycle=cycle,
        )
        raise VerificationError(result.message)

    client = _open_phase_client(
        prepared,
        baudrate=settings.current_baudrate,
        path=cycles_dir / f"application-{cycle:03d}.jsonl",
        phase=f"rehearsal-application-return-{cycle}",
    )
    try:
        if settings.handoff_delay:
            time.sleep(settings.handoff_delay)
        readiness = wait_for_application_ready(
            client,
            timeout=settings.application_ready_timeout,
        )
        unchanged, _, backup = verify_application_unchanged(
            client,
            prepared.preparation,
            port=settings.port,
            baudrate=settings.current_baudrate,
            request_delay=settings.request_delay,
        )
    finally:
        client.close()

    document = {
        "schema": "openmaxfire.manual-reset-rehearsal-cycle.v1",
        "cycle": cycle,
        "fixture": MANUAL_RESET_FIXTURE,
        "cable_id": settings.cable_id,
        "image_sha256": prepared.image.sha256,
        "successful": True,
        "loader": result.to_dict(),
        "application_readiness": readiness.to_dict(),
        "application_unchanged": unchanged.to_dict(),
        "loader_traffic_sha256": _sha256(audit_path),
        "loader_tx_payloads": [item.hex().upper() for item in tx_payloads],
        "flash_write_commands_sent": e3_count,
        "unexpected_tx_events": len(unexpected_tx),
        "message": "manual-reset zero-write cycle passed",
    }
    cycle_path = cycles_dir / f"cycle-{cycle:03d}.json"
    _save(cycle_path, document)
    _save(cycles_dir / f"eeprom-{cycle:03d}.json", backup)
    prepared.journal.record(
        "manual_reset_rehearsal_cycle_complete",
        cycle=cycle,
        loader_traffic_sha256=document["loader_traffic_sha256"],
        cycle_evidence_sha256=_sha256(cycle_path),
        flash_write_commands_sent=0,
        unexpected_tx_events=0,
    )
    prepared.state.transition(
        FlashSessionStatus.REHEARSAL_COMPLETE,
        message=f"manual-reset zero-write rehearsal cycle {cycle} verified",
        recovery_required=False,
        cycle=cycle,
    )
    write_console(
        f"Cycle {cycle} passed: EA/EB, ED/E4, passive application return, "
        "unchanged identity, and unchanged EEPROM.",
        False,
    )
    return document, _sha256(cycle_path)


def run_manual_reset_rehearsals(
    image_path: str | Path,
    settings: ManualFlashSettings,
    *,
    cycles: int,
    confirm: OperatorConfirmation = exact_operator_confirmation,
    write_console: ConsoleWriter = console_writer,
    transport_factory: Callable[[SerialSettings], SerialTransport] = SerialTransport,
) -> ManualFlashOutcome:
    """Run one or more fully verified zero-write manual-reset cycles."""

    if isinstance(cycles, bool) or not isinstance(cycles, int) or not 1 <= cycles <= 500:
        raise ValueError("rehearsal cycles must be between 1 and 500")
    prepared = _begin_session(
        image_path,
        settings,
        transport_factory=transport_factory,
    )
    hashes: list[str] = []
    anomalies: list[str] = []
    try:
        for cycle in range(1, cycles + 1):
            try:
                _, digest = _run_rehearsal_cycle(
                    prepared,
                    cycle=cycle,
                    confirm=confirm,
                    write_console=write_console,
                )
                hashes.append(digest)
            except (SafetyInterlockError, VerificationError) as exc:
                anomalies.append(f"cycle {cycle}: {exc}")
                break
        qualification = build_manual_reset_qualification(
            prepared.preparation,
            cable_id=settings.cable_id,
            evidence_sha256s=tuple(hashes),
            anomalies=tuple(anomalies),
        )
        _save(settings.session_dir / "qualification.json", qualification.to_dict())
        successful = len(hashes) == cycles and not anomalies
        message = f"{len(hashes)}/{cycles} zero-write rehearsal cycles passed. "
        message += (
            "No firmware was written. bench-flash runs its own fresh rehearsal."
            if successful else "Rehearsal failed. " + "; ".join(anomalies)
        )
        final = {
            "schema": "openmaxfire.manual-reset-session-result.v1",
            "mode": "zero_write_rehearsal",
            "successful": successful,
            "programming_performed": False,
            "recovery_required": False,
            "cycles_requested": cycles,
            "cycles_passed": len(hashes),
            "qualification": qualification.to_dict(),
            "message": message,
        }
        _save(settings.session_dir / "result.json", final)
        prepared.state.transition(
            (
                FlashSessionStatus.REHEARSAL_COMPLETE
                if successful
                else FlashSessionStatus.REHEARSAL_FAILED
            ),
            message=message,
            recovery_required=False,
            cycles_requested=cycles,
            cycles_passed=len(hashes),
            qualified_for_e3=qualification.qualified_for_e3,
        )
        return ManualFlashOutcome(
            0 if successful else 5,
            successful,
            message,
            settings.session_dir,
            qualification,
        )
    except BaseException as exc:
        try:
            prepared.state.transition(
                FlashSessionStatus.FAILED_SAFE,
                message=f"rehearsal session stopped without E3: {exc}",
                recovery_required=False,
                cycles_passed=len(hashes),
            )
        except Exception:
            pass
        raise
    finally:
        prepared.close()


def run_manual_reset_flash(
    image_path: str | Path,
    qualification_path: str | Path | None = None,
    settings: ManualFlashSettings | None = None,
    *,
    confirm: OperatorConfirmation = exact_operator_confirmation,
    write_console: ConsoleWriter = console_writer,
    transport_factory: Callable[[SerialSettings], SerialTransport] = SerialTransport,
    sleep_inhibitor_factory: Callable[[], SleepInhibitor] = SleepInhibitor,
) -> ManualFlashOutcome:
    """Rehearse once and verify the resulting evidence before programming.

    Pass settings by keyword when omitting the optional previous qualification.
    A supplied record is checked independently and never replaces this run.
    """
    if settings is None:
        raise TypeError("manual flash settings are required")
    previous = None
    if qualification_path is not None:
        previous = load_manual_reset_qualification(qualification_path)
        validate_manual_reset_qualification_artifacts(qualification_path, previous)
    prepared = _begin_session(
        image_path,
        settings,
        transport_factory=transport_factory,
    )
    programming_armed = False
    audit: AuditTrail | None = None
    try:
        if previous is not None:
            previous.validate_for(prepared.preparation, cable_id=settings.cable_id)
        _, digest = _run_rehearsal_cycle(
            prepared,
            cycle=1,
            confirm=confirm,
            write_console=write_console,
        )
        # Use this session's verified return for the writer's independent
        # on-disk check. A saved rehearsal from another run is never sufficient.
        qualification = build_manual_reset_qualification(
            prepared.preparation,
            cable_id=settings.cable_id,
            evidence_sha256s=(digest,),
        )
        qualification_file = settings.session_dir / "qualification.json"
        _save(qualification_file, qualification.to_dict())
        validate_manual_reset_qualification_artifacts(qualification_file, qualification)
        consent = (
            f"FLASH {prepared.preparation.approved.firmware_version} "
            f"{prepared.image.sha256[:12]}"
        )
        if not confirm(
            "Fresh zero-write rehearsal passed. The next phase can erase and rewrite "
            "the PIC application. Confirm the exact version/hash while the target is "
            "still running; no reset has been requested yet.",
            consent,
        ):
            raise SafetyInterlockError("operator did not authorize the exact E3 image")

        with sleep_inhibitor_factory() as sleep_inhibitor:
            sleep_inhibitor.ensure_active()
            prepared.transport.set_baudrate(LOADER_BAUDRATE)
            prepared.transport.set_timeout(settings.timeout)
            hold_phrase = f"TARGET HELD {prepared.image.sha256[:12]}"
            if not confirm(
                "Manually hold the target in reset or switch target power OFF now. "
                "Keep USB and this serial handle connected. Type the phrase only after "
                "the target is held, and keep it held while recovery state and the byte "
                "audit are prepared.",
                hold_phrase,
            ):
                raise SafetyInterlockError("operator did not confirm the target is held")

            prepared.state.transition(
                FlashSessionStatus.PROGRAMMING,
                message=(
                    "manual-reset programming armed; exact-image recovery remains "
                    "required until target identity and EEPROM verification pass"
                ),
                recovery_required=True,
                blocks_total=len(prepared.preparation.loader_plan.blocks),
                blocks_completed=0,
                qualification_file=qualification_file.name,
            )
            programming_armed = True
            prepared.journal.record(
                "manual_flash_target_held",
                consent_phrase=consent,
                hold_phrase=hold_phrase,
                qualification=qualification.to_dict(),
                sleep_inhibitor=sleep_inhibitor.backend,
            )
            audit = AuditTrail(
                settings.session_dir / "loader-traffic.jsonl",
                metadata={
                    "phase": "manual-reset-programming",
                    "fixture": MANUAL_RESET_FIXTURE,
                    "cable_id": settings.cable_id,
                    "image_sha256": prepared.image.sha256,
                    "manual_reset": True,
                    "dtr": False,
                    "rts": False,
                    "uart_break": False,
                    "buffered_identify_capture": True,
                },
                durable=True,
                buffered=True,
            )

            def progress(current: int, total: int, receipt) -> None:
                if current == 1 or current == total or current % 25 == 0:
                    sleep_inhibitor.ensure_active()
                    write_console(
                        f"Program blocks {current}/{total}; "
                        f"word 0x{receipt.word_address:04X}; attempts {receipt.attempts}",
                        False,
                    )

            def attempt_notice(event: LiveAttemptEvent) -> None:
                if event.receipt.outcome is LoaderAttemptOutcome.ACKNOWLEDGED:
                    return
                write_console(
                    f"Loader {event.receipt.outcome.value} at block "
                    f"{event.block_number}/{event.blocks_total}; "
                    f"{'retrying' if event.will_retry else 'aborting'}: {event.decision}",
                    True,
                )

            deferred = DeferredTerminationSignals()
            with deferred:
                loader_result = execute_manual_reset_live_loader_plan(
                    prepared.transport,
                    prepared.preparation,
                    cable_id=settings.cable_id,
                    qualification_path=qualification_file,
                    session_state=prepared.state,
                    interlocks=settings.interlocks,
                    confirm_release=confirm,
                    policy=settings.loader_policy,
                    audit=audit,
                    journal=prepared.journal,
                    progress=progress,
                    attempt_callback=attempt_notice,
                )
            audit.close()
            _save(settings.session_dir / "loader-result.json", loader_result.to_dict())

            if not loader_result.successful:
                message = loader_result.message
                program_frames = sum(
                    event.direction == "tx" and event.data.startswith(b"\xE3")
                    for event in audit.events
                )
                recovery_required = bool(
                    loader_result.recovery_required or program_frames
                )
                prepared.state.transition(
                    (
                        FlashSessionStatus.RECOVERY_REQUIRED
                        if recovery_required
                        else FlashSessionStatus.FAILED_SAFE
                    ),
                    message=message,
                    recovery_required=recovery_required,
                    blocks_total=loader_result.blocks_total,
                    blocks_completed=loader_result.blocks_completed,
                    program_frames_recorded=program_frames,
                )
                programming_armed = recovery_required
                _save(
                    settings.session_dir / "result.json",
                    {
                        "schema": "openmaxfire.manual-reset-session-result.v1",
                        "mode": "programming",
                        "successful": False,
                        "programming_performed": bool(program_frames),
                        "recovery_required": recovery_required,
                        "loader": loader_result.to_dict(),
                        "message": message,
                    },
                )
                return ManualFlashOutcome(
                    6 if recovery_required else 5,
                    False,
                    message,
                    settings.session_dir,
                    qualification,
                    recovery_required=recovery_required,
                )

            prepared.state.transition(
                FlashSessionStatus.VERIFYING,
                message=(
                    "all program blocks have PIC-side E4; target identity and "
                    "EEPROM verification remain required"
                ),
                recovery_required=True,
                blocks_total=loader_result.blocks_total,
                blocks_completed=loader_result.blocks_completed,
            )
            client = _open_phase_client(
                prepared,
                baudrate=prepared.preparation.approved.application_baudrate,
                path=settings.session_dir / "postflash-traffic.jsonl",
                phase="postflash-verification",
            )
            try:
                if settings.handoff_delay:
                    time.sleep(settings.handoff_delay)
                readiness = wait_for_application_ready(
                    client,
                    timeout=settings.application_ready_timeout,
                )
                verification, _, backup = verify_post_flash(
                    client,
                    prepared.preparation,
                    request_delay=settings.request_delay,
                )
            finally:
                client.close()
            _save(settings.session_dir / "postflash-readiness.json", readiness.to_dict())
            _save(settings.session_dir / "eeprom-after.json", backup)
            _save(settings.session_dir / "postflash-verification.json", verification.to_dict())
            status = (
                FlashSessionStatus.CALIBRATION_REQUIRED
                if verification.calibration_required
                else FlashSessionStatus.COMPLETE
            )
            message = (
                "firmware identity and unchanged EEPROM verified; calibration remains required"
                if verification.calibration_required
                else "firmware identity and unchanged EEPROM verified"
            )
            prepared.state.transition(
                status,
                message=message,
                recovery_required=False,
                programming_verified=True,
                ready_for_operation=verification.ready_for_operation,
            )
            programming_armed = False
            prepared.journal.record(
                "manual_flash_complete",
                target_profile=prepared.preparation.approved.target_profile_key,
                calibration_required=verification.calibration_required,
                cancellation_deferred=deferred.requested,
                deferred_signals=list(deferred.signal_names),
            )
            _save(
                settings.session_dir / "result.json",
                {
                    "schema": "openmaxfire.manual-reset-session-result.v1",
                    "mode": "programming",
                    "successful": True,
                    "programming_performed": True,
                    "recovery_required": False,
                    "ready_for_operation": verification.ready_for_operation,
                    "loader": loader_result.to_dict(),
                    "post_flash": verification.to_dict(),
                    "message": message,
                },
            )
            return ManualFlashOutcome(
                0,
                True,
                message,
                settings.session_dir,
                qualification,
            )
    except BaseException as exc:
        program_intent_recorded = bool(
            audit is not None
            and any(
                event.direction == "tx" and event.data.startswith(b"\xE3")
                for event in audit.events
            )
        )
        if programming_armed and program_intent_recorded:
            try:
                prepared.state.transition(
                    FlashSessionStatus.RECOVERY_REQUIRED,
                    message=f"programming session interrupted or verification failed: {exc}",
                    recovery_required=True,
                )
            except Exception:
                pass
        else:
            try:
                prepared.state.transition(
                    FlashSessionStatus.ABORTED_SAFE,
                    message=f"session stopped before any E3 intent was recorded: {exc}",
                    recovery_required=False,
                )
            except Exception:
                pass
        raise
    finally:
        if audit is not None and not audit.closed:
            audit.close()
        prepared.close()


__all__ = [
    "ManualFlashOutcome",
    "ManualFlashSettings",
    "exact_operator_confirmation",
    "run_manual_reset_flash",
    "run_manual_reset_rehearsals",
]
