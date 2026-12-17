"""Typed normal-control planning and outcome models.

Plans are deliberately separate from transmission. The low-level firmware-2.02
OFF/ON/UP/DOWN bytes are physically validated, but reliable state/result
verification is not. High-level physical execution therefore remains blocked.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable

from .audit import AuditSpan
from .models import StoveSnapshot
from .profiles import PROFILES_BY_KEY, Capability, CapabilityState, ControllerProfile, TelemetryLayout
from .protocol import REMOTE_BUTTON_REGISTER, RemoteButton, decode_operating_state
from .transactions import TransactionOperation


class ControlAction(str, Enum):
    OFF = "off"
    ON = "on"
    UP = "up"
    DOWN = "down"
    SET_LEVEL = "set_level"


class ControlOutcome(str, Enum):
    ALREADY_SATISFIED = "already_satisfied"
    SENT = "sent"
    ACCEPTED = "accepted"
    VERIFIED = "verified"
    REJECTED = "rejected"
    TIMED_OUT = "timed_out"
    INDETERMINATE = "indeterminate"


_ACTIVE = frozenset(("prefill", "started", "starting", "ignited", "operating", "ramping"))
_HEAT = frozenset((ControlAction.UP, ControlAction.DOWN, ControlAction.SET_LEVEL))


def _slots(profile: ControllerProfile) -> tuple[int, int]:
    """Operating state and selected level, in that order."""
    if profile.telemetry_layout is TelemetryLayout.FORMAT_04:
        return 0x0C, 0x0B
    return 0x09, 0x14


@dataclass(frozen=True, slots=True)
class ControlSample:
    """One complete T byte. Use one clock for the button and all samples."""

    monotonic_ns: int
    index: int
    value: int

    def __post_init__(self) -> None:
        if type(self.monotonic_ns) is not int or self.monotonic_ns < 0:
            raise ValueError("expected a nonnegative sample time in nanoseconds")
        for field in (self.index, self.value):
            if type(field) is not int or not 0 <= field <= 255:
                raise ValueError("expected a telemetry index and value in 0..255")

    def to_dict(self) -> dict[str, object]:
        return {"monotonic_ns": self.monotonic_ns, "field": f"T{self.index:02X}",
                "raw": f"{self.value:02X}"}


@dataclass(frozen=True, slots=True)
class ControlStep:
    """Evidence for one button. A target request may have several steps."""

    profile_key: str
    action: ControlAction
    outcome: ControlOutcome
    before: ControlSample | None
    sent_ns: int
    samples: tuple[ControlSample, ...]
    message: str

    def to_dict(self) -> dict[str, object]:
        return {
            "profile_key": self.profile_key, "action": self.action.value,
            "outcome": self.outcome.value, "sent_ns": self.sent_ns,
            "before": self.before.to_dict() if self.before else None,
            "samples": [sample.to_dict() for sample in self.samples],
            "message": self.message,
        }


def evaluate_control_step(
    action: ControlAction | str,
    profile: ControllerProfile,
    before: ControlSample | None,
    samples: Iterable[ControlSample],
    *,
    sent_ns: int,
    timed_out: bool = False,
) -> ControlStep:
    """Evaluate one transmission window, ending before any other command.

    Supply the relevant telemetry field in chronological order. The caller
    establishes the clock, profile, continuity and baseline freshness. This
    function checks ordering and the observed transition, never causation.
    """

    action = ControlAction(action)
    if action is ControlAction.SET_LEVEL:
        raise ValueError("evaluate each UP or DOWN button separately")
    if PROFILES_BY_KEY.get(profile.key) != profile:
        raise ValueError("unsupported control profile")
    if type(sent_ns) is not int or sent_ns < 0 or type(timed_out) is not bool:
        raise ValueError("expected a nonnegative send time and boolean timed_out")
    readings = tuple(samples)
    if (before is not None and not isinstance(before, ControlSample)) or any(
        not isinstance(item, ControlSample) for item in readings
    ):
        raise TypeError("expected ControlSample observations")

    def result(outcome: ControlOutcome, message: str) -> ControlStep:
        return ControlStep(profile.key, action, outcome, before, sent_ns, readings, message)

    unknown = ControlOutcome.INDETERMINATE
    index = _slots(profile)[1 if action in _HEAT else 0]
    if before is None or before.monotonic_ns >= sent_ns or before.index != index:
        return result(unknown, f"no valid pre-command T{index:02X} baseline")
    previous_ns = sent_ns
    for sample in readings:
        if sample.index != index or sample.monotonic_ns <= previous_ns:
            return result(unknown, f"wrong, repeated or out-of-order T{index:02X} evidence")
        previous_ns = sample.monotonic_ns

    partial = False
    if action in _HEAT:
        initial = (before.value & 7) + 1
        expected = initial + (1 if action is ControlAction.UP else -1)
        if not 1 <= expected <= 8:
            return result(unknown, "selection was already at the button limit")
        for sample in readings:
            level = (sample.value & 7) + 1
            if level == expected:
                partial = True
            elif level != initial or partial:
                return result(unknown, f"unexpected selection {level}, expected {expected}")
        if partial:
            return result(ControlOutcome.VERIFIED, f"selected level changed from {initial} to {expected}")
    else:
        starting = action is ControlAction.ON
        baseline = decode_operating_state(before.value).phase
        if starting and baseline != "off":
            return result(unknown, "ON requires an Off baseline")
        if not starting and baseline in ("off", "cooldown", "undefined"):
            return result(unknown, "no running or starting baseline for OFF")
        consecutive = off_count = 0
        for sample in readings:
            phase = decode_operating_state(sample.value).phase
            if phase == "undefined" or (starting and phase in ("startup_error", "cooldown", "ash_dump")):
                return result(unknown, f"unexpected state {phase}")
            reached = phase in _ACTIVE if starting else phase in ("off", "cooldown")
            if reached:
                consecutive += 1
                if phase == "off":
                    off_count += 1
                elif off_count:
                    return result(unknown, "state returned to Cooldown after Off")
            elif consecutive:
                return result(unknown, "the observed transition did not persist")
        if consecutive >= 2:
            if starting:
                return result(ControlOutcome.VERIFIED, "two startup or running samples")
            if off_count >= 2:
                return result(ControlOutcome.VERIFIED, "two consecutive Off samples")
            return result(ControlOutcome.ACCEPTED, "shutdown observed, fully Off remains unconfirmed")
        partial = consecutive == 1

    if not timed_out:
        return result(ControlOutcome.SENT, f"awaiting fresh T{index:02X} confirmation")
    if not readings or partial:
        return result(unknown, f"insufficient post-command T{index:02X} evidence")
    return result(ControlOutcome.TIMED_OUT, "no requested change observed within the polling window")


@dataclass(frozen=True, slots=True)
class ControlPlan:
    profile_key: str
    action: ControlAction
    target_level: int | None
    operations: tuple[TransactionOperation, ...]
    already_satisfied: bool
    executable: bool
    blockers: tuple[str, ...]
    verification: str

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": "openmaxfire.control-plan.v1",
            "profile_key": self.profile_key,
            "action": self.action.value,
            "target_level": self.target_level,
            "operations": [operation.to_dict() for operation in self.operations],
            "already_satisfied": self.already_satisfied,
            "executable": self.executable,
            "blockers": list(self.blockers),
            "verification": self.verification,
        }


@dataclass(frozen=True, slots=True)
class ControlResult:
    action: ControlAction
    outcome: ControlOutcome
    requests: tuple[bytes, ...]
    before: StoveSnapshot | None
    after: StoveSnapshot | None
    message: str = ""
    audit_span: AuditSpan | None = None
    steps: tuple[ControlStep, ...] = ()
    target_level: int | None = None
    cancelled: bool = False
    source: str = "unspecified"

    @property
    def transmitted(self) -> bool:
        """True when at least one completed transmission receipt is available."""
        return bool(self.requests)

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": "openmaxfire.control-result.v2",
            "source": self.source,
            "steps": [step.to_dict() for step in self.steps],
            "transmitted": self.transmitted,
            "target_level": self.target_level,
            "cancelled": self.cancelled,
            "action": self.action.value,
            "outcome": self.outcome.value,
            "requests_hex": [request.hex(" ").upper() for request in self.requests],
            "before": self.before.to_dict() if self.before else None,
            "after": self.after.to_dict() if self.after else None,
            "message": self.message,
            "audit_span": self.audit_span.to_dict() if self.audit_span else None,
        }


def _operation(button: RemoteButton) -> TransactionOperation:
    return TransactionOperation(
        op="write",
        unit="C",
        address=REMOTE_BUTTON_REGISTER,
        value=int(button),
        verify=False,
    )


def _validate_request(action: ControlAction | str, target_level: int | None) -> ControlAction:
    action = ControlAction(action)
    if action is ControlAction.SET_LEVEL:
        if isinstance(target_level, bool) or not isinstance(target_level, int):
            raise ValueError("set_level requires an integer target_level")
        if not 1 <= target_level <= 8:
            raise ValueError("target_level must be between 1 and 8")
    elif target_level is not None:
        raise ValueError("target_level is valid only with set_level")
    return action


def plan_control(
    action: ControlAction | str,
    profile: ControllerProfile,
    snapshot: StoveSnapshot | None = None,
    *,
    target_level: int | None = None,
) -> ControlPlan:
    """Create an idempotence-aware offline normal-control plan."""

    action = _validate_request(action, target_level)
    blockers: list[str] = []
    if PROFILES_BY_KEY.get(profile.key) != profile:
        blockers.append("unsupported controller profile")
    state_slot, select_slot = _slots(profile)
    phase = None
    if snapshot is None:
        blockers.append("a fresh controller snapshot is required")
    else:
        if not snapshot.fresh:
            blockers.append("controller snapshot is stale")
        if (
            snapshot.profile_key != profile.key
            or snapshot.firmware_version != profile.firmware_version
            or snapshot.data_format != profile.data_format
        ):
            blockers.append("snapshot profile does not match requested controller profile")

        state = snapshot.operating_state
        if state is None or f"T{state_slot:02X}" in snapshot.stale_fields:
            blockers.append("a fresh operating state is required")
        else:
            phase = state.phase
            if phase not in _ACTIVE and phase not in ("off", "cooldown", "ash_dump", "startup_error"):
                blockers.append("operating state is unknown")
            raw = snapshot.telemetry_bytes.get(state_slot)
            if raw is not None and (state.raw != raw or decode_operating_state(raw).phase != phase):
                blockers.append("state disagrees with raw telemetry")
        expected = {
            0: 0, 8: profile.data_format, 11: profile.firmware_major, 12: profile.firmware_minor,
            13: profile.reserved, 14: profile.version_readback,
        }
        if any(snapshot.controller_registers.get(k, v) != v for k, v in expected.items()):
            blockers.append("register identity conflicts with the controller profile")

    # The selected level can differ from the operating level during startup
    # or ramping. Never infer a selection from the state byte.
    selected = snapshot.target_heat_level if snapshot else None
    if action in _HEAT:
        if type(selected) is not int or not 1 <= selected <= 8:
            blockers.append("a fresh target heat level between 1 and 8 is required")
        if snapshot is not None:
            if f"T{select_slot:02X}" in snapshot.stale_fields:
                blockers.append("selected heat level is stale")
            raw = snapshot.telemetry_bytes.get(select_slot)
            if raw is not None and (raw & 7) + 1 != selected:
                blockers.append("selection disagrees with raw telemetry")
    if blockers:
        return ControlPlan(
            profile_key=profile.key,
            action=action,
            target_level=target_level,
            operations=(),
            already_satisfied=False,
            executable=False,
            blockers=tuple(blockers),
            verification="obtain a fresh snapshot for the requested controller profile",
        )

    already = False
    operations: list[TransactionOperation] = []
    verification = "observe a fresh operating-state transition"
    if action is ControlAction.OFF:
        already = phase == "off"
        if phase == "cooldown":
            blockers.append("shutdown is already underway")
        elif not already:
            operations.append(_operation(RemoteButton.OFF))
        verification = "distinguish two shutdown observations from two fully Off samples"
    elif action is ControlAction.ON:
        already = phase in _ACTIVE
        if phase == "off":
            operations.append(_operation(RemoteButton.ON))
        elif not already:
            blockers.append("starting requires an Off baseline")
        verification = "observe two fresh startup or running states"
    elif action is ControlAction.UP:
        already = selected == 8
        if not already:
            operations.append(_operation(RemoteButton.UP))
        verification = "observe target heat level increase by one"
    elif action is ControlAction.DOWN:
        already = selected == 1
        if not already:
            operations.append(_operation(RemoteButton.DOWN))
        verification = "observe target heat level decrease by one"
    else:
        assert selected is not None and target_level is not None
        already = selected == target_level
        button = RemoteButton.UP if target_level > selected else RemoteButton.DOWN
        operations.extend(_operation(button) for _ in range(abs(target_level - selected)))
        verification = f"observe target heat level {target_level}"

    if operations and action in _HEAT and phase not in _ACTIVE:
        blockers.append("changing selection requires startup, operating or ramping state")
        operations.clear()
    capability = profile.capabilities.state(Capability.NORMAL_CONTROL)
    if capability is not CapabilityState.AVAILABLE and operations:
        blockers.append(f"normal control capability is {capability.value}")
    return ControlPlan(
        profile_key=profile.key,
        action=action,
        target_level=target_level,
        operations=tuple(operations),
        already_satisfied=already,
        executable=not blockers,
        blockers=tuple(blockers),
        verification=verification,
    )
