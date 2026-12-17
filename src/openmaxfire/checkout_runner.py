"""Non-writing factory diagnostics for identified sessions."""

from __future__ import annotations

import math
import time
from dataclasses import replace
from datetime import datetime, timezone
from typing import Callable, Iterable, Mapping

from .checkout import (
    CHECKOUT_TESTS,
    CheckoutKind,
    CheckoutOutcome,
    CheckoutReport,
    CheckoutResult,
    build_checkout_report,
    checkout_host,
    checkout_test,
    evaluate_checkout_verification,
)
from .checkout_inputs import checkout_input_register, evaluate_checkout_input
from .configuration import ConfigurationImage
from .session import ControllerSession


READ_ONLY_CHECKOUT_TESTS = tuple(
    row.number for row in CHECKOUT_TESTS
    if row.kind in (CheckoutKind.VERIFICATION, CheckoutKind.PASSIVE)
)
CancelCheck = Callable[[], bool]


class _Cancelled(Exception):
    """Stop the current read-only batch without losing previous results."""


def _check_cancel(cancel: CancelCheck | None) -> None:
    if cancel and cancel():
        raise _Cancelled


def _validate_window(timeout_seconds: float, poll_interval: float) -> None:
    for value in (timeout_seconds, poll_interval):
        if (
            isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or value < 0
        ):
            raise ValueError("timeout_seconds and poll_interval must be finite and nonnegative")


def _read_sample(session: ControllerSession, address: int, *, unit: str = "C") -> int:
    """A response queued before this request cannot establish a fresh sample.

    Preserve the drain in the serial audit. Do not give buffered bytes a new
    timestamp. Partial telemetry across the gap must not form a measurement.
    The wire has no transaction IDs, so callers still need exclusive access.
    """

    drain = getattr(session.client.transport, "read_available", None)
    if drain is not None and drain():
        session.monitor.discard_incomplete_pairs()
    return session.read_register(address, unit=unit)


class ReadOnlyCheckoutRunner:
    """Collect fresh evidence. Never issue any writes, including telemetry setup."""

    def __init__(self, session: ControllerSession):
        self.session = session
        self._start_batch()

    def _start_batch(self) -> None:
        self._configuration: ConfigurationImage | None = None
        self._began = time.monotonic()
        self._started_at = datetime.now(timezone.utc).isoformat()

    def _verification(self, number: int, cancel: CancelCheck | None) -> CheckoutResult:
        profile = self.session.profile
        evidence: dict[str, object] = {}
        try:
            probe = _read_sample(self.session, 0) if number == 1 else None
            if probe is not None:
                evidence["CR00"] = f"{probe:02X}"
            if self._configuration is None:
                # Retry a short read once, discarding the entire partial bank.
                for attempt in (1, 2):
                    evidence["transfer_attempts"] = attempt
                    try:
                        raw = bytearray()
                        self.session.refresh_identity()
                        for address in range(256):
                            _check_cancel(cancel)
                            raw.append(_read_sample(self.session, address, unit="A"))
                        self.session.refresh_identity()
                        self._configuration = ConfigurationImage(bytes(raw), profile.key)
                        break
                    except _Cancelled:
                        raise
                    except Exception as exc:
                        if attempt == 2:
                            evidence["eeprom_bytes"] = len(raw)
                            raise
                        evidence["first_transfer_error"] = str(exc)
            if number in (2, 3):
                _check_cancel(cancel)
                first = _read_sample(self.session, 8)
                _check_cancel(cancel)
                second = _read_sample(self.session, 8)
                evidence["CR08_samples"] = [f"{first:02X}", f"{second:02X}"]
                if first != second or second != self.session.identity.data_format:
                    self._configuration = None
                    return CheckoutResult(
                        number, CheckoutOutcome.INDETERMINATE, evidence,
                        "format changed during Checkout, re-identify before continuing",
                    )
            result = evaluate_checkout_verification(
                number, self.session.identity, profile, probe=probe,
                configuration=self._configuration,
            )
            return replace(result, observations={**result.observations, **evidence})
        except _Cancelled:
            raise
        except Exception as exc:
            self._configuration = None
            return CheckoutResult(number, CheckoutOutcome.INDETERMINATE, evidence, str(exc))

    def _manual(self, number: int, observation: bool | None) -> CheckoutResult:
        if observation is None:
            return CheckoutResult(
                number, CheckoutOutcome.NOT_RUN, {}, "operator observation required"
            )
        if number in (17, 35):
            return CheckoutResult(
                number, CheckoutOutcome.PASS if observation else CheckoutOutcome.FAIL,
                {"operator": observation}, "operator observation only",
            )
        key = {25: "plausible", 32: "connected"}.get(number, "position_confirmed")
        inputs: dict[str, object] = {key: observation}
        address = checkout_input_register(number, self.session.profile)
        if address is not None:
            try:
                inputs[f"CR{address:02X}"] = _read_sample(self.session, address)
                inputs["fresh"] = True
            except Exception as exc:
                inputs.update(fresh=False, error=str(exc))
        return evaluate_checkout_input(number, self.session.profile, inputs)

    def _passive(
        self,
        number: int,
        timeout_seconds: float,
        poll_interval: float,
        observation: bool | None,
        cancel: CancelCheck | None,
    ) -> CheckoutResult:
        test = checkout_test(number)
        deadline = time.monotonic() + timeout_seconds
        attempts = 0
        errors: list[str] = []
        while True:
            _check_cancel(cancel)
            attempts += 1
            values: dict[tuple[str, int], int] = {}
            sampled_at = time.monotonic()
            for expectation in test.expectations:
                _check_cancel(cancel)
                key = (expectation.unit, expectation.address)
                if key not in values:
                    try:
                        values[key] = _read_sample(self.session, key[1], unit=key[0])
                    except Exception as exc:
                        errors.append(str(exc))
            now = time.monotonic()
            outcome = test.evaluate(values)
            # Never retain half a pair between polls. Bound its age even for
            # a single attempt with no outer polling deadline.
            stale_pair = number == 16 and now - sampled_at > 0.5
            if stale_pair or (timeout_seconds and now > deadline):
                outcome = CheckoutOutcome.INDETERMINATE
            if outcome is CheckoutOutcome.PASS or now >= deadline:
                break
            if poll_interval:
                time.sleep(min(deadline - now, poll_interval))
            if time.monotonic() >= deadline:
                break
        observations: dict[str, object] = {
            f"{unit}R{address:02X}": f"{value:02X}"
            for (unit, address), value in values.items()
        }
        observations.update(attempts=attempts, retries=attempts - 1, stale_pair=stale_pair)
        if errors:
            observations["errors"] = errors
        message = test.instruction
        if number == 16:
            message = "Both plate signals must clear. This does not prove motion stopped."
        if number in (36, 37):
            message = "Fuel switch input, separate from the vendor's manual decision"
        if observation is not None:
            observations.update(operator=observation, register_outcome=outcome.value)
            if outcome is not CheckoutOutcome.INDETERMINATE and (
                observation != (outcome is CheckoutOutcome.PASS)
            ):
                outcome = CheckoutOutcome.INDETERMINATE
                message = "operator observation conflicts with register evidence"
        return CheckoutResult(number, outcome, observations, message)

    def _collect(
        self,
        number: int,
        observation: bool | None,
        note: str,
        timeout_seconds: float,
        poll_interval: float,
        cancel: CancelCheck | None,
    ) -> CheckoutResult:
        test = checkout_test(number)
        if observation is not None and type(observation) is not bool:
            raise ValueError("operator observation must be True, False or None")
        if not isinstance(note, str):
            raise ValueError("operator note must be text")
        if observation is not None and test.kind in (CheckoutKind.ACTUATOR, CheckoutKind.VERIFICATION):
            raise ValueError("this test cannot be decided by a read-only operator verdict")
        checkpoint = self.session.audit.checkpoint() if self.session.audit else 0
        began = time.monotonic()
        try:
            _check_cancel(cancel)
            if test.kind is CheckoutKind.ACTUATOR:
                result = CheckoutResult(
                    number, CheckoutOutcome.NOT_RUN, {}, "output test excluded from read-only run"
                )
            elif test.kind is CheckoutKind.VERIFICATION:
                result = self._verification(number, cancel)
            elif test.kind is CheckoutKind.MANUAL:
                result = self._manual(number, observation)
            else:
                result = self._passive(number, timeout_seconds, poll_interval, observation, cancel)
            if cancel and cancel():
                result = replace(
                    result, outcome=CheckoutOutcome.INDETERMINATE, message="cancelled", cancelled=True
                )
        except _Cancelled:
            result = CheckoutResult(
                number, CheckoutOutcome.INDETERMINATE, {}, "cancelled", cancelled=True
            )
        evidence = dict(result.observations)
        if note:
            evidence["operator_note"] = note
        if number == 16:
            evidence["bixcheck_version"] = checkout_host(self.session.profile)
            evidence["physical_stop_verified"] = False
        return replace(
            result, observations=evidence, profile_key=self.session.profile.key,
            source=self._source if result.outcome is not CheckoutOutcome.NOT_RUN else "none",
            duration_seconds=time.monotonic() - began,
            audit_span=self.session.audit.span(checkpoint) if self.session.audit else None,
        )

    @property
    def _source(self) -> str:
        return "simulated" if self.session.simulated_backend else "live_read_only"

    def run_test(
        self,
        number: int,
        *,
        observation: bool | None = None,
        note: str = "",
        timeout_seconds: float = 0.0,
        poll_interval: float = 0.10,
        cancel: CancelCheck | None = None,
    ) -> CheckoutResult:
        """Collect one row. A standalone verification always reads a new bank."""

        _validate_window(timeout_seconds, poll_interval)
        with self.session._workflow_lock.reading():
            self._start_batch()
            return self._collect(number, observation, note, timeout_seconds, poll_interval, cancel)

    def run_tests(
        self,
        numbers: Iterable[int],
        *,
        observations: Mapping[int, bool | None] | None = None,
        notes: Mapping[int, str] | None = None,
        timeout_seconds: float = 0.0,
        poll_interval: float = 0.10,
        cancel: CancelCheck | None = None,
    ) -> tuple[CheckoutResult, ...]:
        """Run a batch, sharing one verified transfer only within that batch."""

        _validate_window(timeout_seconds, poll_interval)
        with self.session._workflow_lock.reading():
            self._start_batch()
            results: list[CheckoutResult] = []
            for number in numbers:
                result = self._collect(
                    number, (observations or {}).get(number), (notes or {}).get(number, ""),
                    timeout_seconds, poll_interval, cancel,
                )
                results.append(result)
                if result.cancelled:
                    break
            return tuple(results)

    def report(
        self, results: Iterable[CheckoutResult], *,
        operator_id: str | None = None, backup_reference: str | None = None,
        include_unrun: bool = False, aborted: bool = False,
    ) -> CheckoutReport:
        """Summarize this run without more I/O, even after a disconnect."""

        rows = tuple(results)
        if self._source == "live_read_only" and any(
            row.source not in ("live_read_only", "none") for row in rows
        ):
            raise ValueError("offline results cannot be labelled as live reads")
        return build_checkout_report(
            self.session.profile, rows, identity=self.session.identity,
            configuration=self._configuration, operator_id=operator_id,
            source=self._source, backup_reference=backup_reference,
            started_at=self._started_at, duration_seconds=time.monotonic() - self._began,
            include_unrun=include_unrun, aborted=aborted,
        )

    def run_report(
        self,
        numbers: Iterable[int] | None = None,
        *,
        operator_id: str | None = None,
        backup_reference: str | None = None,
        observations: Mapping[int, bool | None] | None = None,
        notes: Mapping[int, str] | None = None,
        timeout_seconds: float = 0.0,
        poll_interval: float = 0.10,
        cancel: CancelCheck | None = None,
    ) -> CheckoutReport:
        """Return all 45 rows, marking every unrequested or skipped test not run."""

        if numbers is None:
            numbers = sorted(set(READ_ONLY_CHECKOUT_TESTS).union(observations or {}))
        with self.session._workflow_lock.reading():
            results = self.run_tests(
                numbers, observations=observations, notes=notes,
                timeout_seconds=timeout_seconds, poll_interval=poll_interval, cancel=cancel,
            )
            return self.report(
                results, operator_id=operator_id, backup_reference=backup_reference,
                include_unrun=True, aborted=any(result.cancelled for result in results),
            )
