"""Machine-readable BixCheck Checkout catalog and offline planning.

The 45 reachable factory tests are represented here as data.  This module does
not execute actuator commands; all such plans remain blocked until the relevant
controller profile is physically validated and cleanup/recovery is proven.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, replace
from enum import Enum
from types import MappingProxyType
from typing import Iterable, Mapping

from .audit import AuditSpan
from .client import StoveIdentity
from .configuration import ConfigurationImage
from .profiles import PROFILES_BY_KEY, Capability, CapabilityState, ControllerProfile
from .protocol import calculate_configuration_checksum, stove_multiply_parameter_to_percentage
from .transactions import TransactionOperation


def checkout_host(profile: ControllerProfile) -> str | None:
    """The paired BixCheck build, never inferred from the format alone."""

    if PROFILES_BY_KEY.get(profile.key) != profile:
        return None
    return {
        "fw206-format05": "5.0.21",
        "fw270-format07": "5.5.00",
        "fw271-format07": "5.5.01",
    }.get(profile.key)


class CheckoutKind(str, Enum):
    VERIFICATION = "verification"
    PASSIVE = "passive"
    ACTUATOR = "actuator"
    MANUAL = "manual"


class CheckoutOutcome(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    INDETERMINATE = "indeterminate"
    NOT_RUN = "not_run"


@dataclass(frozen=True, slots=True)
class RegisterExpectation:
    unit: str
    address: int
    mask: int = 0xFF
    expected: int | None = None
    minimum: int | None = None
    maximum: int | None = None

    def evaluate(self, values: Mapping[tuple[str, int], int]) -> CheckoutOutcome:
        value = values.get((self.unit, self.address))
        if type(value) is not int or not 0 <= value <= 255:
            return CheckoutOutcome.INDETERMINATE
        masked = value & self.mask
        if self.expected is not None and masked != self.expected:
            return CheckoutOutcome.FAIL
        if self.minimum is not None and masked < self.minimum:
            return CheckoutOutcome.FAIL
        if self.maximum is not None and masked > self.maximum:
            return CheckoutOutcome.FAIL
        return CheckoutOutcome.PASS

    def to_dict(self) -> dict[str, object]:
        return {
            "register": f"{self.unit}R{self.address:02X}",
            "mask": f"{self.mask:02X}",
            "expected": f"{self.expected:02X}" if self.expected is not None else None,
            "minimum": f"{self.minimum:02X}" if self.minimum is not None else None,
            "maximum": f"{self.maximum:02X}" if self.maximum is not None else None,
        }


@dataclass(frozen=True, slots=True)
class CheckoutTestDefinition:
    number: int
    key: str
    title: str
    kind: CheckoutKind
    instruction: str
    failure_hint: str = ""
    expectations: tuple[RegisterExpectation, ...] = ()
    command: tuple[int, int] | None = None
    command_by_format: Mapping[int, tuple[int, int]] | None = None
    cleanup: tuple[int, int] | None = None
    timeout_seconds: float | None = None
    evidence: str = "vendor BixCheck/manual plus static reconstruction"

    @property
    def state_changing(self) -> bool:
        return self.kind is CheckoutKind.ACTUATOR

    def command_for(self, profile: ControllerProfile) -> tuple[int, int] | None:
        if self.command_by_format is not None:
            return self.command_by_format.get(profile.data_format)
        return self.command

    def for_profile(self, profile: ControllerProfile) -> CheckoutTestDefinition:
        """Resolve the vendor stop threshold only for a paired profile."""

        if self.number != 40:
            return self
        host = checkout_host(profile)
        if host is None:
            return replace(self, expectations=(), evidence="No paired exhaust-stop rule")
        limit = 3 if host == "5.0.21" else 0
        return replace(
            self,
            expectations=(RegisterExpectation("C", 0x05, maximum=limit),),
            evidence=f"BixCheck {host} accepts CR05 from 0 to {limit} inclusive",
        )

    def evaluate(
        self,
        values: Mapping[tuple[str, int], int],
        *,
        profile: ControllerProfile | None = None,
    ) -> CheckoutOutcome:
        """Evaluate one register sample, not an entire timed sequence."""

        test = self.for_profile(profile) if profile is not None else self
        if not test.expectations:
            return CheckoutOutcome.INDETERMINATE
        outcomes = tuple(item.evaluate(values) for item in test.expectations)
        if CheckoutOutcome.INDETERMINATE in outcomes:
            return CheckoutOutcome.INDETERMINATE
        if CheckoutOutcome.FAIL in outcomes:
            return CheckoutOutcome.FAIL
        return CheckoutOutcome.PASS

    def to_dict(self) -> dict[str, object]:
        return {
            "number": self.number,
            "key": self.key,
            "title": self.title,
            "kind": self.kind.value,
            "instruction": self.instruction,
            "failure_hint": self.failure_hint,
            "state_changing": self.state_changing,
            "expectations": [item.to_dict() for item in self.expectations],
            "timeout_seconds": self.timeout_seconds,
            "evidence": self.evidence,
        }


def _expect(address: int, expected: int, *, mask: int = 0xFF) -> RegisterExpectation:
    return RegisterExpectation("C", address, mask=mask, expected=expected)


def _passive(
    number: int,
    key: str,
    title: str,
    instruction: str,
    *expectations: RegisterExpectation,
    failure_hint: str = "",
) -> CheckoutTestDefinition:
    return CheckoutTestDefinition(
        number,
        key,
        title,
        CheckoutKind.PASSIVE,
        instruction,
        failure_hint,
        tuple(expectations),
    )


def _manual(
    number: int,
    key: str,
    title: str,
    instruction: str,
    *,
    failure_hint: str = "",
) -> CheckoutTestDefinition:
    return CheckoutTestDefinition(
        number,
        key,
        title,
        CheckoutKind.MANUAL,
        instruction,
        failure_hint,
    )


_TESTS: list[CheckoutTestDefinition] = [
    CheckoutTestDefinition(1, "communication", "Data communications link", CheckoutKind.VERIFICATION, "Read controller identity", "Connection or software version"),
    CheckoutTestDefinition(2, "checksum", "Configuration checksum verified", CheckoutKind.VERIFICATION, "Read EEPROM and verify its checksum", "Configuration/checksum mismatch"),
    CheckoutTestDefinition(3, "data_format", "Data format matched", CheckoutKind.VERIFICATION, "Compare controller and EEPROM data formats", "Incorrect software/data format"),
    _passive(4, "buttons_none", "No front-panel buttons pressed", "Do not press any front-panel buttons", _expect(0x01, 0x00), failure_hint="Control cable or a button still pressed"),
    _passive(5, "button_on", "Front-panel ON button", "Press only ON", _expect(0x01, 0x02), failure_hint="Control cable or a button other than ON pressed"),
    _passive(6, "button_off", "Front-panel OFF button", "Press only OFF", _expect(0x01, 0x01), failure_hint="Control cable or a button other than OFF pressed"),
    _passive(7, "button_up", "Front-panel UP button", "Press only UP", _expect(0x01, 0x04), failure_hint="Control cable or a button other than UP pressed"),
    _passive(8, "button_down", "Front-panel DOWN button", "Press only DOWN", _expect(0x01, 0x08), failure_hint="Control cable or a button other than DOWN pressed"),
    CheckoutTestDefinition(9, "leds_on", "All front-panel LEDs on", CheckoutKind.ACTUATOR, "Confirm all LEDs illuminate", "Control cable", command=(0x04, 0xFF), cleanup=(0x04, 0x00), timeout_seconds=10.0),
    CheckoutTestDefinition(10, "leds_off", "All front-panel LEDs off", CheckoutKind.ACTUATOR, "Confirm all LEDs turn off", "Control cable", command=(0x04, 0x00), cleanup=(0x04, 0x00), timeout_seconds=10.0),
    _passive(11, "door_open", "Door switch open", "Open the front door", _expect(0x02, 0x20, mask=0x20), failure_hint="Switch wiring or circuit board"),
    _passive(12, "door_closed", "Door switch closed", "Close the front door", _expect(0x02, 0x00, mask=0x20), failure_hint="Switch wiring or switch tab"),
    _passive(13, "drawer_open", "Ash-drawer switch open", "Open the ash drawer", _expect(0x02, 0x40, mask=0x40), failure_hint="Switch wiring"),
    _passive(14, "drawer_closed", "Ash-drawer switch closed", "Close the ash drawer", _expect(0x02, 0x00, mask=0x40), failure_hint="Switch wiring"),
    CheckoutTestDefinition(15, "plate_motor_on", "Plate motor on", CheckoutKind.ACTUATOR, "Confirm the plate motor runs", "Motor wiring", command=(0x05, 0x00)),
    _passive(16, "plate_motor_off", "Plate motor off", "Wait for the plate motor to stop", _expect(0x02, 0x00, mask=0x01), _expect(0x03, 0x00, mask=0x02), failure_hint="Limit switch"),
    _manual(17, "plates_burn_position", "Plates in burn position", "Confirm the plates are in burn position", failure_hint="Limit switch or motor brake"),
    CheckoutTestDefinition(18, "air_pump_on", "Air pump on", CheckoutKind.ACTUATOR, "Confirm the air pump runs", "Pump wiring", expectations=(_expect(0x03, 0x04, mask=0x04),), command=(0x06, 0x00), cleanup=(0x07, 0x00), timeout_seconds=10.0),
    CheckoutTestDefinition(19, "air_pump_off", "Air pump off", CheckoutKind.ACTUATOR, "Confirm the air pump stops", "Pump wiring", expectations=(_expect(0x03, 0x00, mask=0x04),), command=(0x07, 0x00), cleanup=(0x07, 0x00), timeout_seconds=10.0),
]


# The host checks CR08 <= 3 for the historical 1–4 encoding. All four
# controller profiles here use the percentage branch.
for level in range(1, 5):
    number = 19 + level
    _TESTS.append(
        CheckoutTestDefinition(
            number,
            f"convection_{level}",
            f"Convection fan level {level}",
            CheckoutKind.ACTUATOR,
            f"Confirm convection fan level {level}",
            "Fan wiring",
            command_by_format=MappingProxyType(
                {fmt: (0x08, level * 25) for fmt in (4, 5, 7)}
            ),
            cleanup=(0x08, 0x00),
            timeout_seconds=10.0,
        )
    )


_TESTS.extend(
    (
        CheckoutTestDefinition(24, "convection_off", "Convection fan off", CheckoutKind.ACTUATOR, "Confirm the convection fan stops", "Fan wiring", command=(0x08, 0x00), cleanup=(0x08, 0x00), timeout_seconds=10.0),
        _manual(25, "thermometer", "Board thermometer plausibility", "Read CR04 and confirm a plausible temperature", failure_hint="Igniter-board wiring"),
        _manual(26, "fan_pot_low", "Fan potentiometer low", "Turn the fan potentiometer fully left", failure_hint="Circuit board wiring"),
        _manual(27, "fan_pot_high", "Fan potentiometer high", "Turn the fan potentiometer fully right", failure_hint="Circuit board wiring"),
        _manual(28, "fan_pot_center", "Fan potentiometer center detent", "Turn the fan potentiometer to center detent", failure_hint="Circuit board wiring"),
        _manual(29, "feed_pot_low", "Feed potentiometer low", "Turn the feed potentiometer fully left", failure_hint="Circuit board wiring"),
        _manual(30, "feed_pot_high", "Feed potentiometer high", "Turn the feed potentiometer fully right", failure_hint="Circuit board wiring"),
        _manual(31, "feed_pot_center", "Feed potentiometer center detent", "Turn the feed potentiometer to center detent", failure_hint="Circuit board wiring"),
        _manual(32, "thermocouple", "Thermocouple connected", "Confirm the thermocouple is connected", failure_hint="Connection"),
        _passive(33, "thermostat_open", "Thermostat open", "Open the thermostat contact", _expect(0x06, 0x04, mask=0x04), failure_hint="Circuit board or switch connection"),
        _passive(34, "thermostat_closed", "Thermostat closed", "Close the thermostat contact", _expect(0x06, 0x00, mask=0x04), failure_hint="Circuit board or switch connection"),
        _manual(35, "power_wiring", "Power-inlet wiring observation", "Inspect factory power-inlet wire order", failure_hint="Power inlet wire order"),
        _passive(36, "fuel_b_wood", "Fuel switch wood/Fuel B", "Select wood/Fuel B", _expect(0x02, 0x00, mask=0x04), failure_hint="Circuit board or switch connection"),
        _passive(37, "fuel_a_corn", "Fuel switch corn/Fuel A", "Select corn/Fuel A", _expect(0x02, 0x04, mask=0x04), failure_hint="Circuit board or switch connection"),
        CheckoutTestDefinition(38, "exhaust_full", "Exhaust fan full power", CheckoutKind.ACTUATOR, "Run the exhaust fan at full power", "Fan wiring or R59", expectations=(RegisterExpectation("C", 0x05, minimum=0x78),), command=(0x09, 0x80), cleanup=(0x09, 0x00)),
        CheckoutTestDefinition(39, "exhaust_half", "Exhaust fan half power", CheckoutKind.ACTUATOR, "Run the exhaust fan at half power", "Fan wiring or R59", expectations=(RegisterExpectation("C", 0x05, minimum=0x38, maximum=0x48),), command=(0x09, 0x40), cleanup=(0x09, 0x00)),
        CheckoutTestDefinition(40, "exhaust_off", "Exhaust fan off", CheckoutKind.ACTUATOR, "Stop the exhaust fan", "Fan wiring or R59", command=(0x09, 0x00), cleanup=(0x09, 0x00)),
        CheckoutTestDefinition(41, "igniter_1_test", "Left/#1 igniter test", CheckoutKind.ACTUATOR, "Run the timed igniter-1 workflow", "Igniter connection, fuse, or igniter"),
        CheckoutTestDefinition(42, "igniter_2_test", "Right/#2 igniter test", CheckoutKind.ACTUATOR, "Run the timed igniter-2 workflow", "Igniter connection, fuse, or igniter", command=(0x0D, 0x00)),
        CheckoutTestDefinition(43, "igniter_1_check", "Left/#1 igniter follow-up", CheckoutKind.ACTUATOR, "Check igniter-1 result", "Igniter connection, fuse, or igniter"),
        CheckoutTestDefinition(44, "igniter_2_check", "Right/#2 igniter follow-up", CheckoutKind.ACTUATOR, "Check igniter-2 result", "Igniter connection, fuse, or igniter", command=(0x0A, 0x00)),
        CheckoutTestDefinition(45, "feed_motor_sensor", "Feed motor and sensor", CheckoutKind.ACTUATOR, "Test feed motor, magnets, and sensor", "Sensor, motor, or magnets", command=(0x0B, 0x20)),
    )
)


if tuple(test.number for test in _TESTS) != tuple(range(1, 46)):
    raise RuntimeError("Checkout catalog must contain exactly tests 1 through 45")

CHECKOUT_TESTS: tuple[CheckoutTestDefinition, ...] = tuple(_TESTS)
CHECKOUT_TESTS_BY_NUMBER: Mapping[int, CheckoutTestDefinition] = MappingProxyType(
    {test.number: test for test in CHECKOUT_TESTS}
)


@dataclass(frozen=True, slots=True)
class CheckoutPlan:
    profile_key: str
    test: CheckoutTestDefinition
    operations: tuple[TransactionOperation, ...]
    cleanup: tuple[TransactionOperation, ...]
    executable: bool
    blockers: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": "openmaxfire.checkout-plan.v1",
            "profile_key": self.profile_key,
            "test": self.test.to_dict(),
            "operations": [operation.to_dict() for operation in self.operations],
            "cleanup": [operation.to_dict() for operation in self.cleanup],
            "executable": self.executable,
            "blockers": list(self.blockers),
        }


def checkout_test(number: int) -> CheckoutTestDefinition:
    if type(number) is not int:
        raise ValueError("Checkout test number must be an integer")
    try:
        return CHECKOUT_TESTS_BY_NUMBER[number]
    except KeyError as exc:
        raise ValueError("Checkout test number must be between 1 and 45") from exc


def plan_checkout_test(number: int, profile: ControllerProfile) -> CheckoutPlan:
    """Return an offline plan; actuator execution remains deliberately blocked."""

    test = checkout_test(number).for_profile(profile)
    command = test.command_for(profile)
    operations = (
        (
            TransactionOperation(
                op="write", unit="C", address=command[0], value=command[1]
            ),
        )
        if command
        else ()
    )
    cleanup = (
        (
            TransactionOperation(
                op="write", unit="C", address=test.cleanup[0], value=test.cleanup[1]
            ),
        )
        if test.cleanup
        else ()
    )
    blockers: list[str] = []
    if PROFILES_BY_KEY.get(profile.key) != profile:
        blockers.append("unsupported controller profile")
    if test.kind in (CheckoutKind.MANUAL, CheckoutKind.VERIFICATION):
        blockers.append("requires a higher-level observation/verification provider")
    if test.kind is CheckoutKind.ACTUATOR:
        state = profile.capabilities.state(Capability.CHECKOUT_ACTUATOR)
        if state is not CapabilityState.AVAILABLE:
            blockers.append(f"actuator Checkout capability is {state.value}")
        else:
            blockers.append("physical Checkout actuator execution remains blocked")
        if command is None:
            blockers.append("complete action sequence is grouped with the following test")
        if number >= 38 and checkout_host(profile) is None:
            blockers.append("no paired BixCheck automatic test rule")
        if test.cleanup is None:
            blockers.append("proven actuator-off cleanup is not available")
    if test.command_by_format is not None and command is None:
        blockers.append("no command encoding is known for this data format")
    return CheckoutPlan(
        profile_key=profile.key,
        test=test,
        operations=operations,
        cleanup=cleanup,
        executable=not blockers,
        blockers=tuple(blockers),
    )


def _copy_observation(value: object) -> object:
    """Detach nested observations and retain invalid samples as printable evidence."""
    if isinstance(value, Mapping):
        return {key: _copy_observation(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_copy_observation(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        # A malformed reading is scored before serialization. It must not
        # introduce a nonstandard JSON NaN or Infinity into the report.
        return repr(value)
    if isinstance(value, (bytes, bytearray)):
        return repr(value)
    return value


@dataclass(frozen=True, slots=True)
class CheckoutResult:
    test_number: int
    outcome: CheckoutOutcome
    observations: Mapping[str, object]
    message: str = ""
    audit_span: AuditSpan | None = None
    source: str = "unspecified"
    profile_key: str | None = None
    cancelled: bool = False
    duration_seconds: float | None = None

    def __post_init__(self) -> None:
        checkout_test(self.test_number)
        if not isinstance(self.outcome, CheckoutOutcome):
            raise ValueError("invalid Checkout outcome")
        if self.duration_seconds is not None and (
            type(self.duration_seconds) not in (int, float)
            or not math.isfinite(self.duration_seconds) or self.duration_seconds < 0
        ):
            raise ValueError("duration must be finite and nonnegative")
        if self.cancelled and self.outcome is CheckoutOutcome.PASS:
            raise ValueError("a cancelled check cannot pass")
        object.__setattr__(self, "observations", _copy_observation(self.observations))

    def to_dict(self) -> dict[str, object]:
        test = checkout_test(self.test_number)
        return {
            "test_number": self.test_number,
            "key": test.key,
            "title": test.title,
            "kind": test.kind.value,
            "failure_hint": test.failure_hint,
            "outcome": self.outcome.value,
            "observations": _copy_observation(self.observations),
            "message": self.message,
            "audit_span": self.audit_span.to_dict() if self.audit_span else None,
            "profile_key": self.profile_key,
            "source": self.source,
            "cancelled": self.cancelled,
            "duration_seconds": self.duration_seconds,
        }


def _check_backup_origin(
    profile: ControllerProfile, configuration: ConfigurationImage | None
) -> None:
    # Untagged bytes can be evidence of a format mismatch (test 3). A bank
    # attributed to a different controller cannot be this run's evidence.
    if configuration is not None and configuration.source_profile_key not in (None, profile.key):
        raise ValueError("configuration source does not match the Checkout profile")


def evaluate_checkout_verification(
    number: int,
    identity: StoveIdentity,
    profile: ControllerProfile,
    *,
    probe: int | None = None,
    configuration: ConfigurationImage | None = None,
) -> CheckoutResult:
    """Evaluate link, checksum or format independently from a single backup."""

    if checkout_test(number).kind is not CheckoutKind.VERIFICATION:
        raise ValueError("expected verification test 1, 2 or 3")
    if identity.profile != profile:
        raise ValueError("identity does not match the Checkout profile")
    _check_backup_origin(profile, configuration)

    observations: dict[str, object] = {"bixcheck_version": checkout_host(profile)}
    outcome = CheckoutOutcome.INDETERMINATE
    message = "complete configuration read unavailable"
    if configuration is not None:
        observations["backup_sha256"] = hashlib.sha256(configuration.raw).hexdigest()
    if number == 1:
        observations["eeprom_bytes"] = len(configuration.raw) if configuration else 0
        if type(probe) is int and 0 <= probe <= 255:
            observations["CR00"] = f"{probe:02X}"
            if probe != 0:
                outcome, message = CheckoutOutcome.FAIL, "unexpected controller probe"
            elif configuration is not None:
                outcome, message = CheckoutOutcome.PASS, "probe and complete EEPROM read"
        else:
            message = "controller probe unavailable"
    elif configuration is not None and number == 2:
        # The unmodified image is the source of truth for backup integrity.
        # Also expose the legacy UI's potentially lossy signed-byte round trip.
        stored = configuration.stored_checksum
        raw = configuration.raw
        calculated = calculate_configuration_checksum(identity.data_format, raw[2:])
        observations.update(
            stored_checksum=f"{stored:04X}", calculated_checksum=f"{calculated:04X}",
            checksum_format=f"{identity.data_format:02X}",
            nonzero=stored != 0,
        )
        if checkout_host(profile):
            displayed = dict(enumerate(raw))
            if identity.data_format == 7:
                for address in (0x6B, 0x6C, 0x6D, 0x9B, 0x9C, 0x9D):
                    percent = stove_multiply_parameter_to_percentage(raw[address], address)
                    displayed[address] = (percent + 128) % 256 - 128
            vendor = calculate_configuration_checksum(
                identity.data_format, displayed, displayed_lean_burn_values=identity.data_format == 7
            )
            observations.update(
                vendor_checksum=f"{vendor:04X}", vendor_match=bool(stored and stored == vendor)
            )
        outcome = CheckoutOutcome.PASS if stored and stored == calculated else CheckoutOutcome.FAIL
        message = "nonzero raw checksum over the controller's configured range"
        if observations.get("vendor_match") is False and outcome is CheckoutOutcome.PASS:
            message += " (BixCheck display conversion disagrees)"
    elif configuration is not None:
        observations.update(
            controller_format=f"{identity.data_format:02X}",
            eeprom_format=f"{configuration.data_format:02X}",
        )
        matches = identity.data_format != 0 and identity.data_format == configuration.data_format
        outcome = CheckoutOutcome.PASS if matches else CheckoutOutcome.FAIL
        message = "controller and EEPROM data formats"
    return CheckoutResult(
        number, outcome, observations, message, source="offline_input", profile_key=profile.key
    )


@dataclass(frozen=True, slots=True)
class CheckoutReport:
    profile_key: str
    configuration_checksum: str | None
    configuration_backup_sha256: str | None
    results: tuple[CheckoutResult, ...]
    identity: StoveIdentity | None = None
    operator_id: str | None = None
    source: str = "offline"
    started_at: str | None = None
    duration_seconds: float | None = None
    backup_reference: str | None = None
    configuration_identity: Mapping[str, object] | None = None
    aborted: bool = False

    def __post_init__(self) -> None:
        rows = {row.test_number: row for row in self.results}
        if len(rows) != len(self.results):
            raise ValueError("provide one final result per Checkout test")
        # Each side of an igniter pair comes from the same final CR06 read.
        # Combining the successful side of two different attempts is invalid.
        for left, right in ((41, 42), (43, 44)):
            if left in rows and right in rows:
                a, b = rows[left], rows[right]
                if CheckoutOutcome.NOT_RUN in (a.outcome, b.outcome):
                    continue
                if a.observations.get("trace") != b.observations.get("trace"):
                    raise ValueError(f"Checkout tests {left} and {right} require the same trace")
        if self.profile_key not in PROFILES_BY_KEY:
            raise ValueError("unknown Checkout profile")
        if self.identity and self.identity.profile != PROFILES_BY_KEY[self.profile_key]:
            raise ValueError("report identity does not match its profile")
        if any(row.profile_key not in (None, self.profile_key) for row in self.results):
            raise ValueError("cannot mix controller profiles in one report")
        if self.duration_seconds is not None and (
            type(self.duration_seconds) not in (int, float)
            or not math.isfinite(self.duration_seconds)
            or self.duration_seconds < 0
        ):
            raise ValueError("duration must be finite and nonnegative")

    @property
    def counts(self) -> dict[str, int]:
        counts = {outcome.value: 0 for outcome in CheckoutOutcome}
        for row in self.results:
            counts[row.outcome.value] += 1
        counts["listed"] = len(self.results)
        counts["executed"] = counts["listed"] - counts["not_run"]
        return counts

    @property
    def cancelled(self) -> bool:
        return any(row.cancelled for row in self.results)

    @property
    def complete(self) -> bool:
        return (
            not self.aborted and not self.cancelled
            and len(self.results) == len(CHECKOUT_TESTS)
            and all(row.outcome in (CheckoutOutcome.PASS, CheckoutOutcome.FAIL)
                    for row in self.results)
        )

    @property
    def passed(self) -> bool:
        return self.complete and all(row.outcome is CheckoutOutcome.PASS for row in self.results)

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": "openmaxfire.checkout-report.v2",
            "profile_key": self.profile_key,
            "bixcheck": checkout_host(PROFILES_BY_KEY[self.profile_key]),
            "identity": self.identity.to_dict() if self.identity else None,
            "configuration_identity": _copy_observation(self.configuration_identity),
            "operator_id": self.operator_id,
            "started_at": self.started_at,
            "duration_seconds": self.duration_seconds,
            "source": self.source,
            "configuration_checksum": self.configuration_checksum,
            "configuration_backup_sha256": self.configuration_backup_sha256,
            "backup_reference": self.backup_reference,
            "counts": self.counts,
            "cancelled": self.cancelled,
            "aborted": self.aborted,
            "complete": self.complete,
            "passed": self.passed,
            "results": [result.to_dict() for result in self.results],
        }


def build_checkout_report(
    profile: ControllerProfile,
    results: Iterable[CheckoutResult],
    *,
    identity: StoveIdentity | None = None,
    configuration: ConfigurationImage | None = None,
    operator_id: str | None = None,
    source: str = "offline",
    backup_reference: str | None = None,
    started_at: str | None = None,
    duration_seconds: float | None = None,
    aborted: bool = False,
    include_unrun: bool = True,
) -> CheckoutReport:
    """Build a portable report without reading hardware or inventing missing evidence."""

    if PROFILES_BY_KEY.get(profile.key) != profile:
        raise ValueError("unsupported Checkout profile")
    _check_backup_origin(profile, configuration)
    rows = list(results)
    if include_unrun:
        present = {row.test_number for row in rows}
        rows.extend(
            CheckoutResult(
                test.number, CheckoutOutcome.NOT_RUN, {}, "no result supplied",
                source="none", profile_key=profile.key,
            )
            for test in CHECKOUT_TESTS if test.number not in present
        )
    config_identity = None
    digests = {row.observations["backup_sha256"] for row in rows if "backup_sha256" in row.observations}
    if configuration is not None:
        digests.add(hashlib.sha256(configuration.raw).hexdigest())
    if len(digests) > 1:
        raise ValueError("configuration changed between Checkout observations")
    if configuration is not None:
        # Keep the stored strings distinct from the identity of the running firmware.
        raw = configuration.raw
        config_identity = {
            "data_format": f"{configuration.data_format:02X}",
            "serial_number": raw[3:11].rstrip(b"\x00\xff ").decode("ascii", "backslashreplace"),
            "production_date": raw[11:19].rstrip(b"\x00\xff ").decode("ascii", "backslashreplace"),
            "model_name": raw[19:35].rstrip(b"\x00\xff ").decode("ascii", "backslashreplace"),
        }
    return CheckoutReport(
        profile_key=profile.key,
        configuration_checksum=f"{configuration.stored_checksum:04X}" if configuration else None,
        configuration_backup_sha256=next(iter(digests), None),
        results=tuple(sorted(rows, key=lambda row: row.test_number)),
        identity=identity, operator_id=operator_id, source=source, started_at=started_at,
        duration_seconds=duration_seconds, backup_reference=backup_reference,
        configuration_identity=config_identity, aborted=aborted,
    )


def evaluate_checkout_output(
    number: int,
    profile: ControllerProfile,
    *,
    observed: bool | None,
    cr03: int | None = None,
    fresh: bool = False,
    note: str = "",
) -> CheckoutResult:
    """Grade an existing operator observation without running an output.

    An affirmative pump observation needs fresh supporting status. CR03 on
    the plate test is recorded for context and does not establish motion.
    """

    test = checkout_test(number)
    if test.kind is not CheckoutKind.ACTUATOR or number >= 38:
        raise ValueError("expected an interactive output test")
    if PROFILES_BY_KEY.get(profile.key) != profile:
        raise ValueError("unknown Checkout profile")
    if observed is not None and type(observed) is not bool:
        raise ValueError("operator observation must be True, False or None")
    evidence: dict[str, object] = {
        "operator": observed, "operator_note": note,
        "bixcheck_version": checkout_host(profile),
    }
    if number in (15, 18, 19):
        evidence.update(CR03=cr03, fresh=fresh)
    outcome = CheckoutOutcome.INDETERMINATE
    message = "operator observation required"
    if observed is not None:
        outcome = CheckoutOutcome.PASS if observed else CheckoutOutcome.FAIL
        message = "operator observation"
        if number in (18, 19):
            check = test.evaluate({("C", 3): cr03} if fresh is True and cr03 is not None else {})
            evidence["register_outcome"] = check.value
            if check is CheckoutOutcome.INDETERMINATE and observed:
                outcome = CheckoutOutcome.INDETERMINATE
                message = "missing fresh pump status"
            elif check not in (CheckoutOutcome.INDETERMINATE, outcome):
                outcome = CheckoutOutcome.INDETERMINATE
                message = "operator observation conflicts with the pump status bit"
            else:
                message = "operator observation and pump status"
    return CheckoutResult(
        number, outcome, evidence, message, source="offline_observation", profile_key=profile.key
    )
