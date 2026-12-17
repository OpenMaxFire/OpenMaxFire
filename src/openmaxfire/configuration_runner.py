"""Bounded settings execution on the in-memory simulator only."""

from __future__ import annotations

import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Callable, Mapping

from .audit import AuditSpan
from .backup import build_eeprom_backup, load_eeprom_backup, save_json_document
from .client import StoveIdentity
from .configuration import ConfigurationImage, ConfigurationPlan, _verify_plan
from .errors import CapabilityUnavailableError, SafetyInterlockError, VerificationError
from .protocol import decode_register_request, encode_write_register
from .session import ControllerSession
from .simulator import SimulatedTransport
from .transport import RecordingTransport


class ConfigurationExecutionOutcome(str, Enum):
    NO_CHANGES = "no_changes"
    VERIFIED = "verified"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True, slots=True)
class ConfigurationExecutionResult:
    outcome: ConfigurationExecutionOutcome
    profile_key: str
    prewrite_backup_sha256: str | None
    transaction: Mapping[str, object] | None
    observed: ConfigurationImage | None
    message: str = ""
    audit_span: AuditSpan | None = None
    backup_path: Path | None = None
    recovery_required: bool = False
    intent: str = "update"

    @property
    def verified(self) -> bool:
        return self.outcome is ConfigurationExecutionOutcome.VERIFIED

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": "openmaxfire.configuration-execution-result.v2",
            "outcome": self.outcome.value,
            "profile_key": self.profile_key,
            "intent": self.intent,
            "prewrite_backup_sha256": self.prewrite_backup_sha256,
            "backup_path": str(self.backup_path) if self.backup_path is not None else None,
            "transaction": dict(self.transaction) if self.transaction is not None else None,
            "observed_checksum": f"{self.observed.stored_checksum:04X}" if self.observed else None,
            "observed_sha256": self.observed.sha256 if self.observed else None,
            "verified": self.verified,
            "recovery_required": self.recovery_required,
            "message": self.message,
            "audit_span": self.audit_span.to_dict() if self.audit_span else None,
            "evidence_boundary": "simulator execution only",
        }


class _Cancelled(Exception):
    pass


def _endpoint(session: ControllerSession) -> SimulatedTransport:
    transport = session.client.transport
    while isinstance(transport, RecordingTransport):
        transport = transport.transport
    if not session.simulated_backend or not isinstance(transport, SimulatedTransport):
        raise CapabilityUnavailableError("physical configuration execution remains blocked")
    return transport


class _ConfigurationRun:
    def __init__(self, session: ControllerSession, plan: ConfigurationPlan, cancel: Callable | None):
        self.session = session
        self.client = session.client
        self.transport = self.client.transport
        self.endpoint = _endpoint(session)
        self.device = self.endpoint.controller
        self.identity = session.identity
        self.profile = session.profile
        self.audit = session.audit
        self.checkpoint = self.audit.checkpoint() if self.audit else 0
        self.cancel = cancel
        self.started = time.monotonic()
        self.created = datetime.now(timezone.utc).isoformat()
        self.backup_path: Path | None = None
        self.saved = None
        self.expected = bytearray()
        self.before: ConfigurationImage | None = None
        self.observed: ConfigurationImage | None = None
        self.records: list[dict[str, object]] = []
        self.attempted = False
        try:
            self.plan = _verify_plan(plan, self.profile)
        except (ValueError, PermissionError, TypeError) as exc:
            raise VerificationError(f"invalid configuration plan: {exc}") from exc

    def _guard(self) -> None:
        if (
            self.client is not self.session.client or self.client.transport is not self.transport
            or _endpoint(self.session) is not self.endpoint or self.endpoint.controller is not self.device
            or self.session.identity != self.identity or self.session.profile != self.profile
            or self.device.profile != self.profile or self.identity.profile != self.profile
            or self.endpoint.closed or self.session.closed or not self.endpoint.responsive
        ):
            raise VerificationError("configuration endpoint unavailable or changed")
        if self.plan.has_writes and self.device.allow_writes is not True:
            raise SafetyInterlockError("configuration requires a write-enabled simulator")

    def _check(self) -> None:
        if self.cancel and self.cancel():
            raise _Cancelled
        self._guard()

    def _read(self, address: int, unit: str) -> int:
        self._check()
        # A queued reply (including an echo) is not a fresh readback.
        if self.transport.read_available():
            self.session.monitor.discard_incomplete_pairs()
            self._guard()
        value = self.session.read_register(address, unit=unit)
        self._guard()
        return value

    def _identity(self) -> None:
        observed = StoveIdentity(*(self._read(i, "C") for i in (0, 8, 11, 12, 13, 14)))
        if self.identity != observed:
            raise VerificationError("controller identity changed")

    def _check_memory(self, expected: bytes | bytearray) -> None:
        # An injected read override must not conceal changed EEPROM or
        # masquerade as another identity. These simulator checks only veto.
        values = self.device.registers
        identity = StoveIdentity(*(values["C", i] for i in (0, 8, 11, 12, 13, 14)))
        if identity != self.identity or any(
            values["A", i] != value for i, value in enumerate(expected)
        ):
            raise VerificationError("simulated memory disagrees with the captured image or identity")

    def _image(self) -> ConfigurationImage:
        self._identity()
        raw = bytes(self._read(i, "A") for i in range(256))
        self._identity()
        self._check_memory(raw)
        return ConfigurationImage(raw, source_profile_key=self.profile.key)

    def _save(self, path: Path | None) -> None:
        assert self.before is not None
        if path is None:
            path = Path(tempfile.mkdtemp(prefix="openmaxfire-")) / "before.json"
        document = build_eeprom_backup(
            self.identity, dict(enumerate(self.before.raw)),
            port=self.session.connection.port, baudrate=self.session.connection.baudrate,
        )
        if self.plan.intent in ("update", "restore"):
            # A second process can reconstruct the intended prefix without
            # trusting serialized commands or regenerating calculator values.
            document["simulated_change"] = {
                "intent": self.plan.intent,
                "source_sha256": self.before.sha256,
                "target_sha256": self.plan.target.sha256,
                "target_hex": self.plan.target.raw.hex().upper(),
            }
        destination = save_json_document(document, path)
        backup = load_eeprom_backup(destination)
        if (backup.identity != self.identity or backup.image != self.before
                or backup.sha256 != self.before.sha256 or backup.to_dict() != document):
            raise ValueError("backup readback does not match the original controller image")
        self.backup_path = destination.absolute()
        self.saved = backup
        self.expected = bytearray(self.before.raw)

    def _check_backup(self) -> None:
        if self.backup_path is None or load_eeprom_backup(self.backup_path) != self.saved:
            raise ValueError("saved pre-write backup changed during execution")

    def _write(self, index: int) -> None:
        operation = self.plan.operations[index]
        unit, address, value = operation.unit, operation.address, operation.value
        assert unit is not None and address is not None and value is not None
        self._check()
        self._check_backup()
        self._check_memory(self.expected)
        count = len(self.device.requests)
        self.attempted = True
        receipt = self.client.write_register(address, value, unit=unit)
        record = {"index": index, **operation.to_dict(), "request_hex": receipt.request.hex(" ").upper(),
                  "verification_requested": operation.verify, "verified": False}
        self.records.append(record)
        self._guard()
        if (receipt.request != encode_write_register(address, value, unit=unit)
                or self.device.requests[count:] != [decode_register_request(receipt.request)]):
            raise VerificationError("simulator did not record the planned request")
        if operation.verify:
            # The simulator commits synchronously. Do not assume physical timing.
            actual = self._read(address, unit)
            record.update(readback=f"{actual:02X}", verified=actual == value)
            self.expected[address] = value
            if actual != value:
                raise VerificationError(f"{unit}{address:02X} readback mismatch")

    def _result(self, outcome: ConfigurationExecutionOutcome, message: str) -> ConfigurationExecutionResult:
        success = outcome in (ConfigurationExecutionOutcome.VERIFIED, ConfigurationExecutionOutcome.NO_CHANGES)
        transaction = {
            "schema": "openmaxfire.transaction-result.v1",
            "created_utc": self.created,
            "description": "simulated configuration " + self.plan.intent,
            "success": success,
            "failure": None if success else message,
            "elapsed_seconds": time.monotonic() - self.started,
            "operations_planned": len(self.plan.operations),
            "operations_completed": len(self.records),
            "results": self.records,
        }
        return ConfigurationExecutionResult(
            outcome=outcome, profile_key=self.profile.key, intent=self.plan.intent,
            prewrite_backup_sha256=self.before.sha256 if self.before else None,
            transaction=transaction if self.plan.has_writes else None,
            observed=self.observed, backup_path=self.backup_path, message=message,
            recovery_required=self.attempted and not success,
            audit_span=self.audit.span(self.checkpoint) if self.audit else None,
        )

    def run(self, backup_path: Path | None) -> ConfigurationExecutionResult:
        try:
            self.before = self._image()
            if self.before != self.plan.current:
                raise VerificationError("controller configuration changed after planning")
            if not self.plan.has_writes:
                self.observed = self.before
                return self._result(ConfigurationExecutionOutcome.NO_CHANGES, "configuration already matches")
            self._check()
            self._save(backup_path)
            # Publication may take time. Never apply a plan to a changed image.
            if self._image() != self.before:
                raise VerificationError("configuration changed while saving the backup")
            for index in range(len(self.plan.operations)):
                self._write(index)
            self.observed = self._image()
            self._check_backup()
            if self.observed != self.plan.target or not self.observed.validate(self.profile).valid:
                raise VerificationError("complete post-write image or checksum mismatch")
            return self._result(ConfigurationExecutionOutcome.VERIFIED, "all 256 bytes and checksum verified")
        except _Cancelled:
            return self._result(ConfigurationExecutionOutcome.CANCELLED, "configuration cancelled")
        except (VerificationError, SafetyInterlockError, CapabilityUnavailableError) as exc:
            if not self.attempted:
                raise
            return self._result(ConfigurationExecutionOutcome.FAILED, str(exc))
        except Exception as exc:
            return self._result(ConfigurationExecutionOutcome.FAILED, f"configuration interrupted: {exc}")


def execute_configuration_plan(
    session: ControllerSession,
    plan: ConfigurationPlan,
    *,
    authorize: bool = False,
    backup_path: str | Path | None = None,
    cancel: Callable[[], bool] | None = None,
) -> ConfigurationExecutionResult:
    """Apply a revalidated plan exclusively on an in-memory simulator.

    Save and reopen an exclusive pre-write backup. With no path specified
    a unique temporary directory is retained for the caller. Cancellation
    stops further work. Recovery is always a separate, explicit decision.
    """
    if cancel is not None and not callable(cancel):
        raise TypeError("cancel must be callable")
    if not session._workflow_lock.acquire(blocking=False):
        raise SafetyInterlockError("another controller workflow is in progress")
    try:
        run = _ConfigurationRun(session, plan, cancel)
        if run.plan.has_writes and authorize is not True:
            raise PermissionError("configuration writes were not explicitly authorized")
        return run.run(Path(backup_path) if backup_path is not None else None)
    finally:
        session._workflow_lock.release()
