"""Offline BixCheck evidence evaluation for automatic Checkout tests 38–45."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Sequence

from .checkout import CheckoutOutcome, CheckoutResult, checkout_host, checkout_test
from .profiles import ControllerProfile


@dataclass(frozen=True, slots=True)
class CheckoutObservation:
    """One completed BixCheck step, timed from the start of its result reader.

    SCAN is the byte returned by a scan. CR03 is a wait-cycle observation.
    CR05 represents one five-read batch. CR06 and CR07 are helper results,
    never individual retries. Use None for an unobserved value.
    """

    elapsed_ms: int
    register: str
    value: int | None
    fresh: bool = True

    def __post_init__(self) -> None:
        if type(self.elapsed_ms) is not int or self.elapsed_ms < 0:
            raise ValueError("elapsed_ms must be a nonnegative integer")
        if type(self.register) is not str or self.register not in (
            "SCAN", "CR03", "CR05", "CR06", "CR07"
        ):
            raise ValueError("Expected SCAN, CR03, CR05, CR06 or CR07")
        if self.value is not None and (type(self.value) is not int or not 0 <= self.value <= 255):
            raise ValueError("Observation must contain a byte or None")
        if type(self.fresh) is not bool:
            raise ValueError("fresh must be a boolean")


def exhaust_window(number: int, host: str) -> tuple[int, int, int]:
    """Return batch limit, required terminal streak and minimum ms per batch."""

    if host == "5.0.21":
        return {38: 90, 39: 120, 40: 30}[number], 1, 270
    if host in ("5.5.00", "5.5.01"):
        return 360, 51, 510
    raise ValueError("no paired exhaust workflow")


def _exhaust(
    number: int, profile: ControllerProfile, host: str,
    steps: tuple[CheckoutObservation, ...], evidence: dict[str, object],
) -> tuple[CheckoutOutcome, str]:
    limit, required, interval = exhaust_window(number, host)
    test = checkout_test(number).for_profile(profile)
    evidence.update(
        iteration_limit=limit, required_consecutive=required, nominal_batch_ms=interval,
        rule=test.expectations[0].to_dict(),
    )
    streak = longest = previous = 0
    for index, step in enumerate(steps, 1):
        if step.register != "CR05" or step.elapsed_ms - previous < interval:
            return CheckoutOutcome.INDETERMINATE, f"Invalid CR05 batch or timing at {index}"
        if step.value is None or not step.fresh:
            return CheckoutOutcome.INDETERMINATE, f"Missing or stale CR05 at batch {index}"
        previous = step.elapsed_ms
        matched = test.evaluate({("C", 5): step.value}) is CheckoutOutcome.PASS
        streak = streak + 1 if matched else 0
        longest = max(longest, streak)
        evidence.update(CR05=step.value, final_run=streak, longest_run=longest)
        if index == limit or (required > 1 and streak >= required):
            if index != len(steps):
                return CheckoutOutcome.INDETERMINATE, "Extra data after the exhaust test ended"
            outcome = CheckoutOutcome.PASS if streak >= required else CheckoutOutcome.FAIL
            return outcome, f"BixCheck {host} exhaust predicate after {index} batches"
    return CheckoutOutcome.INDETERMINATE, "Exhaust observation ended before a verdict"


def _feed(
    steps: tuple[CheckoutObservation, ...], read_ms: int, evidence: dict[str, object]
) -> tuple[CheckoutOutcome, str]:
    """Reproduce the streak counter in ReadAutomaticResult, index 7."""

    evidence.update(minimum=16, maximum=104, required_consecutive=51, iteration_limit=120)
    previous = consecutive = longest = 0
    for index, step in enumerate(steps, 1):
        if step.register != "CR07" or step.elapsed_ms - previous < read_ms:
            return CheckoutOutcome.INDETERMINATE, f"Invalid CR07 step or timing at {index}"
        previous = step.elapsed_ms
        if step.value is None or not step.fresh:
            return CheckoutOutcome.INDETERMINATE, f"Missing or stale CR07 at iteration {index}"
        consecutive = consecutive + 1 if 16 <= step.value <= 104 else 0
        longest = max(longest, consecutive)
        evidence.update(longest_run=longest, final_run=consecutive)
        if consecutive == 51 or index == 120:
            if index != len(steps):
                return CheckoutOutcome.INDETERMINATE, "Extra data after the feed test ended"
            if consecutive == 51:
                return CheckoutOutcome.PASS, "51 consecutive CR07 results in the vendor range"
            return CheckoutOutcome.FAIL, "120 CR07 results without 51 consecutive in range"
    return CheckoutOutcome.INDETERMINATE, "Feed observation ended before a verdict"


def _igniter(
    steps: tuple[CheckoutObservation, ...],
    timed: bool,
    read_ms: int,
    evidence: dict[str, object],
) -> str | None:
    """Check the shared evidence before applying either side's result bit."""

    previous = index = 0
    if timed:
        misses = received_i = 0
        while index < 270 and misses < 5:
            if index >= len(steps):
                return "Incomplete igniter scan"
            step = steps[index]
            if step.register != "SCAN" or step.elapsed_ms - previous < 1000:
                return f"Invalid igniter scan or timing at iteration {index + 1}"
            if step.value is None or not step.fresh:
                return f"Missing or stale scan at iteration {index + 1}"
            if step.value == 0x49:
                misses = 0
                received_i += 1
            else:
                misses += 1
            index += 1
            previous = step.elapsed_ms
        evidence.update(scan_count=index, i_responses=received_i, trailing_non_i=misses)
        # A cold idle controller can already return CR06=03.
        if not received_i:
            return "Timed sequence activity is unconfirmed because no I response was observed"
        for cycle in range(1, 61):
            if index >= len(steps):
                return "Incomplete 60-cycle CR03 wait"
            step = steps[index]
            if step.register != "CR03" or step.elapsed_ms - previous < 1000:
                return f"Invalid CR03 step or timing at cycle {cycle}"
            if step.value is None or not step.fresh:
                return f"Missing or stale CR03 at cycle {cycle}"
            index += 1
            previous = step.elapsed_ms
        # The timed branch waits 100 ms before its final iterative read.
        previous += 100
    if len(steps) != index + 1 or steps[index].register != "CR06":
        return "Expected exactly one final CR06 result"
    result = steps[index]
    if result.elapsed_ms - previous < read_ms:
        return "CR06 arrived before the nominal read interval elapsed"
    if result.value is None or not result.fresh:
        return "Missing or stale CR06 result"
    return None


def evaluate_checkout_sequence(
    number: int,
    profile: ControllerProfile,
    observations: Sequence[CheckoutObservation],
    *,
    cancelled: bool = False,
) -> tuple[CheckoutResult, ...]:
    """Score one recorded attempt without performing I/O or waiting.

    Either member of a pair returns both results in test order. Supply one
    trace per pair, or one per exhaust or feed test. A pass describes the recorded
    BixCheck predicate only. See docs/reverse-engineering/checkout-sequences.md.
    """

    if type(number) is not int or number not in range(38, 46):
        raise ValueError("Expected Checkout test number 38 through 45")
    if type(cancelled) is not bool:
        raise ValueError("cancelled must be a boolean")
    steps = tuple(observations)
    if not all(isinstance(step, CheckoutObservation) for step in steps):
        raise TypeError("Expected a sequence of CheckoutObservation instances")
    if number <= 40:
        group = (number,)
    elif number <= 42:
        group = (41, 42)
    elif number <= 44:
        group = (43, 44)
    else:
        group = (45,)
    host = checkout_host(profile)
    elapsed_ms = steps[-1].elapsed_ms if steps else None
    evidence: dict[str, object] = {
        "bixcheck_version": host,
        "group": list(group),
        "trace": [asdict(step) for step in steps],
        "elapsed_ms": elapsed_ms,
    }

    def result(
        test: int, outcome: CheckoutOutcome, message: str, **details: int
    ) -> CheckoutResult:
        return CheckoutResult(
            test_number=test,
            outcome=outcome,
            observations={**evidence, **details},
            message=message,
            source="offline_sequence",
            profile_key=profile.key,
            cancelled=cancelled,
            duration_seconds=elapsed_ms / 1000 if elapsed_ms is not None else None,
        )

    def report(outcome: CheckoutOutcome, message: str) -> tuple[CheckoutResult, ...]:
        return tuple(result(test, outcome, message) for test in group)

    unknown = CheckoutOutcome.INDETERMINATE
    if cancelled:
        return report(unknown, "Cancelled attempt. Prior checkbox values are excluded.")
    if host is None:
        return report(unknown, "No paired BixCheck version for this controller")
    if not steps:
        return report(CheckoutOutcome.NOT_RUN, "No observations supplied")
    if number <= 40:
        return report(*_exhaust(number, profile, host, steps, evidence))
    # 5.0.21 honors the iteration count (10 for CR06 and 1 for CR07).
    # Both 5.5 releases make one fixed batch regardless of that argument.
    read_ms = 510
    if host == "5.0.21":
        read_ms = 270 if number == 45 else 2700
    evidence["nominal_read_ms"] = read_ms
    if number == 45:
        return report(*_feed(steps, read_ms, evidence))
    issue = _igniter(steps, number <= 42, read_ms, evidence)
    if issue:
        return report(unknown, issue)

    value = steps[-1].value
    assert value is not None
    return tuple(
        result(
            test,
            CheckoutOutcome.PASS if value & mask else CheckoutOutcome.FAIL,
            f"CR06 side {side} bit is {'set' if value & mask else 'clear'}",
            CR06=value,
            mask=mask,
        )
        for side, (test, mask) in enumerate(zip(group, (1, 2)), 1)
    )
