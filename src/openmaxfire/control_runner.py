"""Bounded, simulator-only normal control. Never replay an ambiguous press."""

from __future__ import annotations

import math
import time
from dataclasses import replace
from typing import Callable

from .control import (
    ControlAction, ControlOutcome, ControlResult, ControlSample, ControlStep,
    _ACTIVE, _HEAT, _slots, _validate_request, evaluate_control_step, plan_control,
)
from .errors import CapabilityUnavailableError, SafetyInterlockError, VerificationError
from .models import StoveSnapshot
from .profiles import TelemetryLayout
from .protocol import (
    AddressedResponse, RemoteButton, ResponseFrame, TelemetryResponse,
    decode_operating_state, decode_register_request, encode_remote_button,
)
from .session import ControllerSession
from .simulator import SimulatedTransport
from .transport import RecordingTransport


class _Cancelled(Exception):
    pass


def _endpoint(session: ControllerSession) -> SimulatedTransport:
    transport = session.client.transport
    while isinstance(transport, RecordingTransport):
        transport = transport.transport
    if not session.simulated_backend or not isinstance(transport, SimulatedTransport):
        raise CapabilityUnavailableError("high-level physical normal control remains blocked")
    return transport


def _check_inputs(view: StoveSnapshot) -> None:
    inputs = view.physical_inputs
    if inputs is None or view.panel_buttons is None:
        raise SafetyInterlockError("fresh door, drawer and front panel inputs required")
    if inputs.firebox_door_open:
        raise SafetyInterlockError("firebox door is open")
    if inputs.ash_drawer_open:
        raise SafetyInterlockError("ash drawer is open")
    if view.panel_buttons.raw:
        raise SafetyInterlockError("a local panel button is active")
    alarms = view.alarms
    if (
        alarms.fault_code or alarms.firebox_door_warning
        or alarms.ash_drawer_warning or alarms.feeder_wheel_warning
    ):
        raise SafetyInterlockError("a recognized fault or warning is active")


def _sample(view: StoveSnapshot, index: int) -> ControlSample:
    key = f"T{index:02X}"
    return ControlSample(view.sample_monotonic_ns[key], index, view.telemetry_bytes[index])


class _ControlRun:
    """Own observations and one immutable endpoint choice for a single request."""

    def __init__(
        self, session: ControllerSession, action: ControlAction, target: int | None,
        minimum_interval: float, timeout: float, interval: float,
        max_polls: int, cancel: Callable[[], bool] | None,
    ):
        self.session = session
        self.client = session.client
        self.transport = self.client.transport
        self.endpoint = _endpoint(session)
        self.device = self.endpoint.controller
        self.profile = session.profile
        self.action = action
        self.target = target
        self.minimum_interval = minimum_interval
        self.timeout = timeout
        self.interval = interval
        self.max_polls = max_polls
        self.cancel = cancel
        self.state_slot, self.select_slot = _slots(self.profile)
        self.slot = self.select_slot if action in _HEAT else self.state_slot
        self.audit = session.audit
        self.checkpoint = self.audit.checkpoint() if self.audit else 0
        self.before: StoveSnapshot | None = None
        self.after: StoveSnapshot | None = None
        self.requests: list[bytes] = []
        self.steps: list[ControlStep] = []

    def _guard(self, *, writing: bool = False) -> None:
        if (
            self.session.client is not self.client or self.client.transport is not self.transport
            or _endpoint(self.session) is not self.endpoint or self.endpoint.controller is not self.device
            or self.device.profile != self.profile or self.session.profile != self.profile
            or not self.profile.matches(self.session.identity)
        ):
            raise VerificationError("control endpoint or identity changed")
        if self.session.closed or self.endpoint.closed or not self.endpoint.responsive:
            raise VerificationError("simulator unavailable")
        if writing and self.device.allow_writes is not True:
            raise SafetyInterlockError("normal control requires a write-enabled simulator")

    def _require_settled(self) -> None:
        # Negative evidence only. An empty simulator queue never proves success.
        if self.device.remote_button_pending:
            raise VerificationError("a simulated press is still pending, collect fresh observations")

    def _check_cancel(self) -> None:
        if self.cancel and self.cancel():
            raise _Cancelled

    def _wait(self, duration: float) -> None:
        until = time.perf_counter() + duration
        while duration > 0:
            self._check_cancel()
            time.sleep(min(duration, 0.05) if self.cancel else duration)
            duration = until - time.perf_counter()

    def _poll(self) -> StoveSnapshot:
        self._check_cancel()
        self._guard()
        # Discard queued snapshots and immediate command echoes. The audit
        # retains the bytes. Only a new poll can provide confirmation.
        if self.transport.read_available():
            self.session.monitor.discard_incomplete_pairs()
        self._guard()
        # A snapshot only retains the last byte per slot. Check the entire poll
        # so a later matching reading cannot hide a jump or a changed interlock.
        evidence: dict[str, set[int | str]] = {}
        check_inputs = self.action is not ControlAction.OFF
        later = self.profile.telemetry_layout is TelemetryLayout.BIXCHECK_5

        def observe(frame: ResponseFrame) -> None:
            if isinstance(frame, TelemetryResponse):
                for index, value in enumerate(frame.values, frame.index):
                    if index == self.state_slot:
                        phase = decode_operating_state(value).phase
                        group = "active" if phase in _ACTIVE else phase
                        evidence.setdefault("phase", set()).add(group)
                    elif self.action in _HEAT and index == self.select_slot:
                        evidence.setdefault("selection", set()).add((value & 7) + 1)
                    elif check_inputs and later and index == 0x13:
                        evidence.setdefault("door warning", set()).add(value & 8)
            elif (
                check_inputs and isinstance(frame, AddressedResponse)
                and frame.unit == "C" and frame.opcode == "R" and frame.address in (1, 2)
            ):
                value = frame.value if frame.address == 1 else frame.value & 0x60
                evidence.setdefault(f"CR{frame.address:02X}", set()).add(value)

        # Windows Python 3.11/3.12 can timestamp an entire poll in one
        # monotonic_ns tick. Use the same high-resolution clock as the monitor.
        fence = time.perf_counter_ns()
        view = self.session.poll_snapshot(on_frame=observe)
        self._guard()
        for field, values in evidence.items():
            if len(values) > 1:
                raise VerificationError(f"conflicting {field} readings in one poll: {sorted(values)}")
        required = ["CR00", "CR01", "CR02", "CR08", "CR0B", "CR0C", "CR0D", "CR0E",
                    f"T{self.state_slot:02X}"]
        if self.action in _HEAT:
            required.append(f"T{self.select_slot:02X}")
        if view.profile_key != self.profile.key or not view.fresh or view.operating_state is None:
            raise VerificationError("no fresh state for the identified controller")
        for field in required:
            if field in view.stale_fields or view.sample_monotonic_ns.get(field, -1) <= fence:
                raise VerificationError(f"missing or retained {field} reading")
        if self.action in _HEAT and view.target_heat_level is None:
            raise VerificationError("missing selected level")
        return view

    def _result(self, outcome: ControlOutcome, message: str, *, cancelled: bool = False) -> ControlResult:
        if self.steps and self.steps[-1].outcome is ControlOutcome.SENT:
            self.steps[-1] = replace(self.steps[-1], outcome=outcome, message=message)
        return ControlResult(
            self.action, outcome, tuple(self.requests), self.before, self.after, message,
            self.audit.span(self.checkpoint) if self.audit else None,
            steps=tuple(self.steps), target_level=self.target, cancelled=cancelled, source="simulated",
        )

    def _confirm_no_write(self, first: StoveSnapshot) -> ControlResult:
        self.after = first
        self._check_cancel()
        self._guard()
        if self.action not in _HEAT:
            # Count independent polls even when no transmission is needed.
            second = self._poll()
            self.after = second
            self._check_cancel()
            self._guard()
            self._require_settled()
            initial = first.operating_state.phase
            phase = second.operating_state.phase
            if self.action is ControlAction.OFF:
                if initial == "cooldown" and phase in ("cooldown", "off"):
                    return self._result(ControlOutcome.ACCEPTED, "shutdown already underway, no OFF sent")
                matches = initial == phase == "off"
            else:
                matches = initial in _ACTIVE and phase in _ACTIVE
            if not matches:
                raise VerificationError("operating state changed while confirming the request")
        return self._result(ControlOutcome.ALREADY_SATISFIED, "request already satisfied, no command sent")

    def _press(self, button: RemoteButton, view: StoveSnapshot) -> ControlStep:
        self._check_cancel()
        self._guard(writing=True)
        self._require_settled()
        if button is not RemoteButton.OFF:
            _check_inputs(view)
        before = _sample(view, self.slot)
        action = ControlAction(button.name.lower())
        self.session.claim_control_window(self.minimum_interval)
        count = len(self.device.requests)
        self.after = None
        receipt = self.client.remote_button(button)
        sent_ns = time.perf_counter_ns()
        self.requests.append(receipt.request)
        samples: list[ControlSample] = []
        self.steps.append(evaluate_control_step(action, self.profile, before, (), sent_ns=sent_ns))
        self._guard(writing=True)
        if (
            receipt.request != encode_remote_button(button)
            or self.device.requests[count:] != [decode_register_request(receipt.request)]
            or self.device.command_values.get(("C", 0x0E)) != int(button)
        ):
            raise VerificationError("simulator did not record this button request")

        deadline = time.perf_counter() + self.timeout
        for attempt in range(self.max_polls):
            if attempt:
                remaining = deadline - time.perf_counter()
                if remaining <= 0:
                    break
                self._wait(min(self.interval, remaining))
                if time.perf_counter() >= deadline:
                    break
            after = self._poll()
            self.after = after
            samples.append(_sample(after, self.slot))
            # Retain even a conflicting reading if an interlock interrupts verification.
            self.steps[-1] = replace(self.steps[-1], samples=tuple(samples))
            self._check_cancel()
            self._guard(writing=True)
            if self.timeout and time.perf_counter() > deadline:
                raise VerificationError("poll completed after the deadline")
            if button is not RemoteButton.OFF:
                _check_inputs(after)
            if action in _HEAT and after.operating_state.phase not in _ACTIVE:
                raise VerificationError("controller left startup or operation during level change")
            step = evaluate_control_step(action, self.profile, before, samples, sent_ns=sent_ns)
            if step.outcome is not ControlOutcome.SENT:
                self._require_settled()
                self.steps[-1] = step
                return step
            self.steps[-1] = step
        self.steps[-1] = evaluate_control_step(
            action, self.profile, before, samples, sent_ns=sent_ns, timed_out=True
        )
        return self.steps[-1]

    def run(self, authorize: bool) -> ControlResult:
        try:
            self.before = view = self._poll()
            self._require_settled()
            plan = plan_control(self.action, self.profile, view, target_level=self.target)
            if plan.already_satisfied or (
                self.action is ControlAction.OFF and view.operating_state.phase == "cooldown"
            ):
                return self._confirm_no_write(view)
            if not plan.operations:
                locked = view.operating_state.phase in ("cooldown", "off", "ash_dump", "startup_error")
                outcome = ControlOutcome.REJECTED if locked else ControlOutcome.INDETERMINATE
                return self._result(outcome, ", ".join(plan.blockers))
            if authorize is not True:
                raise PermissionError("normal control was not explicitly authorized")

            # Never execute a queued batch. Confirm one exact change before
            # replanning, with at most seven presses across the full range.
            for _ in range(len(plan.operations)):
                button = RemoteButton(plan.operations[0].value)
                step = self._press(button, view)
                if step.outcome is not ControlOutcome.VERIFIED or self.action is not ControlAction.SET_LEVEL:
                    return self._result(step.outcome, step.message)
                if self.after.target_heat_level == self.target:
                    return self._result(ControlOutcome.VERIFIED, f"selected level {self.target} confirmed")
                expected = self.after.target_heat_level
                elapsed = (time.perf_counter_ns() - step.sent_ns) / 1e9
                self._wait(max(0.0, self.minimum_interval - elapsed))
                self.after = view = self._poll()
                if view.target_heat_level != expected:
                    raise VerificationError("selection changed between confirmed presses")
                plan = plan_control(self.action, self.profile, view, target_level=self.target)
                if not plan.operations or plan.operations[0].value != button:
                    raise VerificationError("no consistent next button")
            raise VerificationError("target not confirmed within the original button budget")
        except _Cancelled:
            return self._result(ControlOutcome.INDETERMINATE, "control cancelled", cancelled=True)
        except (PermissionError, SafetyInterlockError, CapabilityUnavailableError) as exc:
            if not self.requests:
                raise
            return self._result(ControlOutcome.INDETERMINATE, str(exc))
        except Exception as exc:
            return self._result(ControlOutcome.INDETERMINATE, f"control interrupted: {exc}")


def execute_control(
    session: ControllerSession,
    action: ControlAction | str,
    *,
    target_level: int | None = None,
    authorize: bool = False,
    minimum_interval: float = 0.25,
    timeout_seconds: float = 1.0,
    poll_interval: float = 0.05,
    max_polls: int = 32,
    cancel: Callable[[], bool] | None = None,
) -> ControlResult:
    """Verify each button on an exclusive simulator session, without retrying it.

    The timeout and poll budget apply per button. Zero timeout allows only
    one immediate poll. A shutdown may be accepted before the controller
    reaches Off. Physical execution is unavailable regardless of authorization.
    """

    action = _validate_request(action, target_level)
    for value in (minimum_interval, timeout_seconds, poll_interval):
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError("control timing values must be finite and nonnegative")
    if type(max_polls) is not int or not 1 <= max_polls <= 1024:
        raise ValueError("max_polls must be between 1 and 1024")
    if cancel is not None and not callable(cancel):
        raise TypeError("cancel must be callable")
    if not session._workflow_lock.acquire(blocking=False):
        raise SafetyInterlockError("another control request is in progress")
    try:
        return _ControlRun(
            session, action, target_level, minimum_interval, timeout_seconds, poll_interval,
            max_polls, cancel,
        ).run(authorize)
    finally:
        session._workflow_lock.release()
