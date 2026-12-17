"""Controller-aware service workflows above the register client.

Read-only workflows are usable with real sessions.  State-changing executors
currently accept only the explicit simulator backend and therefore cannot be
used to bypass the evidence gates published by controller profiles.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, replace
from enum import Enum
from typing import Callable, Mapping

from .audit import AuditSpan
from .checkout import (
    CheckoutKind,
    CheckoutOutcome,
    CheckoutResult,
    checkout_host,
    checkout_test,
    evaluate_checkout_output,
    plan_checkout_test,
)
from .checkout_runner import READ_ONLY_CHECKOUT_TESTS, ReadOnlyCheckoutRunner, _read_sample
from .checkout_sequences import CheckoutObservation, evaluate_checkout_sequence, exhaust_window
from .configuration import ConfigurationImage, ConfigurationPlan
from .control import ControlAction, ControlOutcome, ControlResult, plan_control
from .errors import (
    CapabilityUnavailableError,
    SafetyInterlockError,
    VerificationError,
)
from .models import StoveSnapshot
from .profiles import TelemetryLayout
from .protocol import RemoteButton
from .session import ControllerSession
from .transactions import TransactionOperation, TransactionPlan, execute_transaction


class ConfigurationExecutionOutcome(str, Enum):
    NO_CHANGES = "no_changes"
    VERIFIED = "verified"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class ConfigurationExecutionResult:
    outcome: ConfigurationExecutionOutcome
    profile_key: str
    prewrite_backup_sha256: str
    transaction: Mapping[str, object] | None
    observed: ConfigurationImage | None
    message: str = ""
    audit_span: AuditSpan | None = None

    @property
    def verified(self) -> bool:
        return self.outcome is ConfigurationExecutionOutcome.VERIFIED

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": "openmaxfire.configuration-execution-result.v1",
            "outcome": self.outcome.value,
            "profile_key": self.profile_key,
            "prewrite_backup_sha256": self.prewrite_backup_sha256,
            "transaction": dict(self.transaction) if self.transaction else None,
            "observed_checksum": (
                f"{self.observed.stored_checksum:04X}"
                if self.observed is not None
                else None
            ),
            "verified": self.verified,
            "message": self.message,
            "audit_span": self.audit_span.to_dict() if self.audit_span else None,
            "evidence_boundary": "simulator execution only",
        }


def execute_configuration_plan(
    session: ControllerSession,
    plan: ConfigurationPlan,
    *,
    authorize: bool = False,
) -> ConfigurationExecutionResult:
    """Execute and fully verify a configuration plan on the simulator only."""

    checkpoint = session.audit.checkpoint() if session.audit is not None else 0
    if plan.profile_key != session.profile.key:
        raise VerificationError("configuration plan profile does not match session")
    before = session.read_configuration_image()
    backup_sha = hashlib.sha256(before.raw).hexdigest()
    if before != plan.current:
        raise VerificationError("controller configuration changed after the plan was built")
    if not plan.has_writes:
        return ConfigurationExecutionResult(
            ConfigurationExecutionOutcome.NO_CHANGES,
            session.profile.key,
            backup_sha,
            None,
            before,
            "configuration already matches target",
            _audit_span(session, checkpoint),
        )
    if not authorize:
        raise PermissionError("configuration writes were not explicitly authorized")
    if not session.simulated_backend:
        raise CapabilityUnavailableError(
            "physical configuration execution remains unvalidated and blocked"
        )
    try:
        transaction = execute_transaction(
            session.client,
            TransactionPlan(plan.operations, "simulated configuration apply"),
            allow_writes=True,
        )
        observed = session.read_configuration_image()
    except Exception as exc:
        return ConfigurationExecutionResult(
            ConfigurationExecutionOutcome.FAILED,
            session.profile.key,
            backup_sha,
            None,
            None,
            f"configuration execution interrupted: {exc}",
            _audit_span(session, checkpoint),
        )
    transaction_ok = bool(transaction.get("success"))
    verified = transaction_ok and observed == plan.target and observed.checksum_valid
    return ConfigurationExecutionResult(
        outcome=(
            ConfigurationExecutionOutcome.VERIFIED
            if verified
            else ConfigurationExecutionOutcome.FAILED
        ),
        profile_key=session.profile.key,
        prewrite_backup_sha256=backup_sha,
        transaction=transaction,
        observed=observed,
        message=(
            "complete A00-AFF image and checksum match"
            if verified
            else "post-write verification failed"
        ),
        audit_span=_audit_span(session, checkpoint),
    )


def execute_control(
    session: ControllerSession,
    action: ControlAction | str,
    *,
    target_level: int | None = None,
    authorize: bool = False,
    minimum_interval: float = 0.25,
) -> ControlResult:
    """Execute and verify normal control against the simulator only."""

    checkpoint = session.audit.checkpoint() if session.audit is not None else 0
    started = time.monotonic_ns()
    before = session.poll_snapshot()
    plan = plan_control(action, session.profile, before, target_level=target_level)
    requests: list[bytes] = []

    def result(
        outcome: ControlOutcome, message: str, after: StoveSnapshot | None = None
    ) -> ControlResult:
        return ControlResult(
            action=plan.action,
            outcome=outcome,
            requests=tuple(requests),
            before=before,
            after=after,
            message=message,
            audit_span=_audit_span(session, checkpoint),
        )

    if not plan.operations and plan.blockers:
        return result(ControlOutcome.INDETERMINATE, ", ".join(plan.blockers))

    # An addressed reply can advance overall freshness while a control
    # sample is still retained from a previous poll.
    format04 = session.profile.telemetry_layout is TelemetryLayout.FORMAT_04
    if plan.action in (ControlAction.OFF, ControlAction.ON):
        index = 0x0C if format04 else 0x09
    else:
        index = 0x0B if format04 else 0x14
    observed = session.monitor.telemetry_observed_monotonic_ns(index)
    if observed is None or observed <= started or before.operating_state is None:
        return result(
            ControlOutcome.INDETERMINATE,
            f"missing or stale operating state or T{index:02X} sample",
        )
    if plan.already_satisfied:
        return result(
            ControlOutcome.ALREADY_SATISFIED,
            "requested controller state is already satisfied",
            before,
        )
    if not authorize:
        raise PermissionError("normal control was not explicitly authorized")
    if not session.simulated_backend:
        raise CapabilityUnavailableError(
            "high-level physical normal-control verification remains incomplete and blocked"
        )
    if plan.action is not ControlAction.OFF:
        _check_control_inputs(before)
    session.claim_control_window(minimum_interval)
    after = before
    try:
        for operation in plan.operations:
            if requests:
                _check_control_inputs(after)
                session.claim_control_window(minimum_interval)
            previous = after
            button = RemoteButton(operation.value)
            receipt = session.client.remote_button(button)
            requests.append(receipt.request)
            sent = time.monotonic_ns()
            if len(requests) < len(plan.operations) and minimum_interval:
                time.sleep(minimum_interval)
            after = session.poll_snapshot()
            observed = session.monitor.telemetry_observed_monotonic_ns(index)
            if (
                observed is None
                or observed <= sent
                or not _control_verified(button, previous, after)
            ):
                return result(
                    ControlOutcome.INDETERMINATE,
                    f"no fresh T{index:02X} evidence of the expected {button.name} result",
                    after,
                )
    except Exception as exc:
        return result(
            ControlOutcome.INDETERMINATE,
            f"control execution or verification was interrupted: {exc}",
        )
    return result(ControlOutcome.VERIFIED, plan.verification, after)


def _check_control_inputs(snapshot: StoveSnapshot) -> None:
    inputs = snapshot.physical_inputs
    if inputs is None:
        raise SafetyInterlockError("fresh physical inputs are required")
    if inputs.firebox_door_open:
        raise SafetyInterlockError("firebox door is open")
    if inputs.ash_drawer_open:
        raise SafetyInterlockError("ash drawer is open")


def _control_verified(
    button: RemoteButton,
    before: StoveSnapshot,
    after: StoveSnapshot,
) -> bool:
    state = after.operating_state
    if state is None or not after.fresh or after.profile_key != before.profile_key:
        return False
    if button is RemoteButton.OFF:
        return state.phase == "off"
    if button is RemoteButton.ON:
        return state.phase in (
            "prefill", "started", "starting", "ignited", "operating", "ramping"
        )
    if before.target_heat_level is None or after.target_heat_level is None:
        return False
    step = 1 if button is RemoteButton.UP else -1
    return after.target_heat_level == before.target_heat_level + step


ObservationProvider = Callable[[int], bool | None]


def _checkout_simulator(session: ControllerSession):
    """Inspect the actual endpoint, including beneath serial auditing."""

    from .simulator import SimulatedTransport
    from .transport import RecordingTransport

    transport = session.client.transport
    while isinstance(transport, RecordingTransport):
        transport = transport.transport
    if not session.simulated_backend or not isinstance(transport, SimulatedTransport):
        raise CapabilityUnavailableError(
            "physical Checkout actuator execution remains unvalidated and blocked"
        )
    if session.closed or transport.closed or not transport.controller.allow_writes:
        raise SafetyInterlockError("Checkout requires an open write-enabled simulator")
    return transport


def _simulated_exhaust(
    session: ControllerSession, number: int, host: str, cancel: Callable[[], bool] | None,
) -> CheckoutResult:
    """Use simulated time and record the final sample of each five-read batch."""

    limit, required, interval = exhaust_window(number, host)
    test = checkout_test(number).for_profile(session.profile)
    steps: list[CheckoutObservation] = []
    streak = 0
    for index in range(1, limit + 1):
        for _ in range(5):
            if cancel and cancel():
                return evaluate_checkout_sequence(
                    number, session.profile, steps, cancelled=True
                )[0]
            try:
                value = _read_sample(session, 5)
            except Exception as exc:
                incomplete = evaluate_checkout_sequence(number, session.profile, steps)[0]
                return replace(
                    incomplete, outcome=CheckoutOutcome.INDETERMINATE,
                    message=f"missing exhaust feedback in batch {index}: {exc}",
                    observations={**incomplete.observations, "read_error": str(exc)},
                )
        steps.append(CheckoutObservation(index * interval, "CR05", value))
        matched = test.evaluate({("C", 5): value}) is CheckoutOutcome.PASS
        streak = streak + 1 if matched else 0
        if required > 1 and streak >= required:
            break
    return evaluate_checkout_sequence(number, session.profile, steps)[0]


def execute_simulated_checkout(
    session: ControllerSession,
    number: int,
    *,
    authorize: bool = False,
    observation_provider: ObservationProvider | None = None,
    cancel: Callable[[], bool] | None = None,
) -> CheckoutResult:
    """Run only reconstructable actions on a write-enabled in-memory endpoint.

    No timing delays or physical responses are inferred. Tests without a
    verified stop action remain available through offline evaluation only.
    """

    test = checkout_test(number)
    if test.kind is not CheckoutKind.ACTUATOR:
        return ReadOnlyCheckoutRunner(session).run_test(number, cancel=cancel)
    if authorize is not True:
        raise PermissionError("Checkout actuator execution was not explicitly authorized")
    simulator = _checkout_simulator(session)
    plan = plan_checkout_test(number, session.profile)
    if not plan.operations:
        raise CapabilityUnavailableError("no standalone Checkout action")
    if not plan.cleanup:
        raise SafetyInterlockError("proven Checkout cleanup action is unavailable")
    host = checkout_host(session.profile)
    if number >= 38 and host is None:
        raise CapabilityUnavailableError("no paired BixCheck automatic test rule")
    checkpoint = session.audit.checkpoint() if session.audit is not None else 0
    began = time.monotonic()
    commands: list[str] = []
    cleanup: list[str] = []
    cleanup_errors: list[str] = []
    if cancel and cancel():
        return CheckoutResult(
            number, CheckoutOutcome.NOT_RUN, {}, "cancelled before action",
            _audit_span(session, checkpoint), source="simulated",
            profile_key=session.profile.key, cancelled=True, duration_seconds=0.0,
        )

    def issue(operation: TransactionOperation, requests: list[str]) -> None:
        if _checkout_simulator(session) is not simulator or not simulator.responsive:
            raise SafetyInterlockError("simulator unavailable or changed")
        assert operation.address is not None and operation.value is not None
        unit = operation.unit or "C"
        receipt = session.client.write_register(operation.address, operation.value, unit=unit)
        requests.append(receipt.request.hex().upper())
        if simulator.controller.command_values.get((unit, operation.address)) != operation.value:
            raise VerificationError("simulator did not record the command")

    observed = None
    try:
        for operation in plan.operations:
            issue(operation, commands)
        if number >= 38:
            assert host is not None
            result = _simulated_exhaust(session, number, host, cancel)
        else:
            observed = observation_provider(number) if observation_provider else None
            status = _read_sample(session, 3) if number in (18, 19) else None
            result = evaluate_checkout_output(
                number, session.profile, observed=observed, cr03=status, fresh=status is not None
            )
        if not result.cancelled and cancel and cancel():
            result = replace(
                result, cancelled=True, outcome=CheckoutOutcome.INDETERMINATE, message="cancelled"
            )
    except Exception as exc:
        result = CheckoutResult(
            number, CheckoutOutcome.INDETERMINATE, {"operator": observed, "error": str(exc)},
            f"actuator workflow failed: {exc}"
        )
    finally:
        for operation in plan.cleanup:
            try:
                issue(operation, cleanup)
            except Exception as exc:
                cleanup_errors.append(str(exc))
    evidence = {
        **result.observations, "command_requests": commands, "cleanup_requests": cleanup,
        "cleanup_command_recorded": not cleanup_errors, "physical_stop_verified": False,
    }
    if cleanup_errors:
        evidence["cleanup_errors"] = cleanup_errors
        result = replace(
            result, outcome=CheckoutOutcome.INDETERMINATE, message="mandatory cleanup failed"
        )
    return replace(
        result, observations=evidence, audit_span=_audit_span(session, checkpoint),
        source="simulated", profile_key=session.profile.key,
        duration_seconds=time.monotonic() - began,
    )


def _audit_span(session: ControllerSession, checkpoint: int) -> AuditSpan | None:
    return session.audit.span(checkpoint) if session.audit is not None else None
