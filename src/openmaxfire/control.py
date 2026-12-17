"""Typed normal-control planning and outcome models.

Plans are deliberately separate from transmission. The low-level firmware-2.02
OFF/ON/UP/DOWN bytes are physically validated, but reliable state/result
verification is not. High-level physical execution therefore remains blocked.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .audit import AuditSpan
from .models import StoveSnapshot
from .profiles import Capability, CapabilityState, ControllerProfile
from .protocol import REMOTE_BUTTON_REGISTER, RemoteButton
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

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": "openmaxfire.control-result.v1",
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


def plan_control(
    action: ControlAction | str,
    profile: ControllerProfile,
    snapshot: StoveSnapshot | None = None,
    *,
    target_level: int | None = None,
) -> ControlPlan:
    """Create an idempotence-aware offline normal-control plan."""

    action = ControlAction(action)
    if action is ControlAction.SET_LEVEL:
        if isinstance(target_level, bool) or not isinstance(target_level, int):
            raise ValueError("set_level requires an integer target_level")
        if not 1 <= target_level <= 8:
            raise ValueError("target_level must be between 1 and 8")
    elif target_level is not None:
        raise ValueError("target_level is valid only with set_level")

    blockers: list[str] = []
    if snapshot is not None:
        if not snapshot.fresh:
            blockers.append("controller snapshot is stale")
        if snapshot.profile_key != profile.key:
            blockers.append("snapshot profile does not match requested controller profile")

    # The selected level can differ from the operating level during startup
    # or ramping. Never infer a selection from the state byte.
    selected = snapshot.target_heat_level if snapshot else None
    if action in (ControlAction.UP, ControlAction.DOWN, ControlAction.SET_LEVEL):
        if type(selected) is not int or not 1 <= selected <= 8:
            blockers.append("a fresh target heat level between 1 and 8 is required")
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
        already = bool(snapshot and snapshot.operating_state and snapshot.operating_state.phase == "off")
        if not already:
            operations.append(_operation(RemoteButton.OFF))
        verification = "observe the controller enter the Off family"
    elif action is ControlAction.ON:
        already = bool(
            snapshot
            and snapshot.operating_state
            and snapshot.operating_state.phase
            in ("prefill", "started", "starting", "ignited", "operating", "ramping")
        )
        if not already:
            operations.append(_operation(RemoteButton.ON))
        verification = "observe startup, operating, or ramping state"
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

    state = profile.capabilities.state(Capability.NORMAL_CONTROL)
    if state is not CapabilityState.AVAILABLE and operations:
        blockers.append(f"normal control capability is {state.value}")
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
