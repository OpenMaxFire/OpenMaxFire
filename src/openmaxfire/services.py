"""Controller-aware service workflows above the register client.

Read-only workflows are usable with real sessions.  State-changing executors
currently accept only the explicit simulator backend and therefore cannot be
used to bypass the evidence gates published by controller profiles.
"""

from __future__ import annotations

import time
from dataclasses import replace
from typing import Callable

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
from .configuration_runner import (
    ConfigurationExecutionOutcome, ConfigurationExecutionResult, execute_configuration_plan,
)
from .control_runner import execute_control
from .errors import (
    CapabilityUnavailableError,
    SafetyInterlockError,
    VerificationError,
)
from .session import ControllerSession
from .transactions import TransactionOperation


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
    if (session.closed or transport.closed or transport.controller.allow_writes is not True
            or transport.controller.profile != session.profile or session.identity.profile != session.profile):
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
    """Keep simulated output work exclusive with normal control and settings."""
    if not session._workflow_lock.acquire(blocking=False):
        raise SafetyInterlockError("another controller workflow is in progress")
    try:
        return _execute_checkout(session, number, authorize=authorize,
                                 observation_provider=observation_provider, cancel=cancel)
    finally:
        session._workflow_lock.release()


def _execute_checkout(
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
    controller = simulator.controller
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
        if (_checkout_simulator(session) is not simulator or simulator.controller is not controller
                or not simulator.responsive):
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
