"""Read-only application diagnostics and per-session service availability."""

from __future__ import annotations

from dataclasses import dataclass, replace

from .ash import estimate_time_to_ash_dump
from .backup import EepromBackup, parse_eeprom_backup
from .checkout import (
    CHECKOUT_TESTS, CheckoutKind, CheckoutResult, checkout_host, evaluate_checkout_verification,
    plan_checkout_test,
)
from .models import StoveSnapshot
from .monitor import AlarmObservation
from .session import ConnectionInfo, ControllerSession, LinkStatus
from .simulator import SimulatedTransport
from .transport import RecordingTransport


@dataclass(frozen=True, slots=True)
class SessionFeatures:
    """Which services can be offered in this session, independent of user consent.

    This is a snapshot for presentation. Every operation still applies its own
    fresh identity, authorization, evidence and safety checks.
    """

    profile_key: str
    bixcheck_version: str | None
    simulated: bool
    link_status: LinkStatus
    read_only_services: bool
    control: bool
    configuration_execution: bool
    checkout_actions: tuple[int, ...]
    checkout_unpaired: tuple[int, ...]

    @property
    def calibration_previews(self) -> bool:
        return self.bixcheck_version is not None

    def to_dict(self) -> dict[str, object]:
        return {
            "profile_key": self.profile_key, "bixcheck_version": self.bixcheck_version,
            "simulated": self.simulated, "link_status": self.link_status.value,
            "read_only_services": self.read_only_services, "control": self.control,
            "configuration_execution": self.configuration_execution,
            "calibration_previews": self.calibration_previews,
            "checkout_actions": list(self.checkout_actions),
            "checkout_unpaired": list(self.checkout_unpaired),
        }


def session_features(session: ControllerSession) -> SessionFeatures:
    """Describe the endpoint without touching the serial stream or authorizing I/O."""
    profile = session.profile
    host = checkout_host(profile)
    endpoint = session.client.transport
    while isinstance(endpoint, RecordingTransport):
        endpoint = endpoint.transport
    available = not session.closed and session.identity.profile == profile
    simulated = session.simulated_backend
    if isinstance(endpoint, SimulatedTransport):
        available = (available and not endpoint.closed and endpoint.responsive
                     and endpoint.controller.profile == profile)
    available = available and session.link_status is LinkStatus.RESPONDING
    writable = (available and simulated and isinstance(endpoint, SimulatedTransport)
                and endpoint.controller.allow_writes is True)
    unpaired = () if host else (*range(26, 32), *range(38, 46))
    actions = []
    if writable:
        for row in CHECKOUT_TESTS:
            if row.kind is CheckoutKind.ACTUATOR and row.number not in unpaired:
                plan = plan_checkout_test(row.number, profile)
                if plan.operations and plan.cleanup:
                    actions.append(row.number)
    return SessionFeatures(
        profile.key, host, simulated, session.link_status, available, writable,
        writable, tuple(actions), unpaired,
    )


@dataclass(frozen=True, slots=True)
class DiagnosticReport:
    """A read-only snapshot and the independent link, checksum and format checks."""

    connection: ConnectionInfo
    features: SessionFeatures
    snapshot: StoveSnapshot
    alarm_history: tuple[AlarmObservation, ...]
    backup: EepromBackup
    checks: tuple[CheckoutResult, ...]

    def to_dict(self) -> dict[str, object]:
        """Export the report. Save backup.to_dict() separately for lossless restoration."""
        image = self.backup.image
        profile = self.backup.identity.profile
        validation = image.validate(profile)
        return {
            "schema": "openmaxfire.diagnostics.v1",
            "source": "simulated" if self.connection.simulated else "serial",
            "connection": self.connection.to_dict(), "features": self.features.to_dict(),
            "identity": self.backup.identity.to_dict(),
            "snapshot": self.snapshot.to_dict(),
            "alarm_history": [event.to_dict() for event in self.alarm_history],
            "ash_estimate": estimate_time_to_ash_dump(self.snapshot, image).to_dict(),
            "backup_sha256": self.backup.sha256,
            "configuration": {
                "validation": validation.to_dict(),
                "stored_checksum": f"{image.stored_checksum:04X}",
                "fields": image.decoded() if validation.valid else None,
            },
            "checks": [check.to_dict() for check in self.checks],
        }


def collect_diagnostics(
    session: ControllerSession, *, request_delay: float = 0.10,
) -> DiagnosticReport:
    """Capture one backup, then poll for up-to-date status without any write.

    Propagate link errors. A completed transfer may contain a bad checksum,
    which remains visible in the report and in the untouched backup.
    """
    with session._workflow_lock.reading():
        backup = parse_eeprom_backup(session.configuration_backup_document(request_delay=request_delay))
        snapshot = session.poll_snapshot(request_delay=request_delay)
        source = "simulated" if session.simulated_backend else "serial"
        checks = tuple(
            replace(evaluate_checkout_verification(
                number, backup.identity, session.profile,
                probe=backup.identity.probe, configuration=backup.image,
            ), source=source)
            for number in (1, 2, 3)
        )
        return DiagnosticReport(
            session.connection, session_features(session), snapshot,
            session.monitor.alarm_history, backup, checks,
        )
