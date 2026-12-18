"""Session-scoped factory Checkout for the CLI and GUI."""

from __future__ import annotations

import json
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from ..checkout import (
    CHECKOUT_TESTS, CheckoutKind, CheckoutOutcome, CheckoutReport, CheckoutResult,
    build_checkout_report, checkout_host, checkout_test, evaluate_checkout_output,
)
from ..checkout_inputs import evaluate_checkout_input
from ..checkout_runner import ReadOnlyCheckoutRunner
from ..checkout_sequences import CheckoutObservation, evaluate_checkout_sequence
from ..configuration import ConfigurationImage
from ..configuration_report import format_configuration_report
from ..errors import CapabilityUnavailableError
from ..profiles import PROFILES_BY_KEY
from ..services import execute_simulated_checkout
from ..session import ControllerSession
from ..simulator import SimulatedController


_MODES = (
    "list", "read", "manual", "simulate", "report", "reset",
    "prepare", "practice", "automatic", "print",
)
_PARAMS = {"mode", "number", "operator", "note", "observed", "observations", "apply", "export"}


def _boolean(value, name: str) -> bool:
    if type(value) is not bool:
        raise ValueError(f"{name} must be true or false")
    return value


def _answers(values: dict) -> dict[int, bool]:
    """JSON object keys are strings. Validate the entire request before polling."""
    answers = {}
    for key, value in values.items():
        number = int(key) if isinstance(key, str) and key.isdecimal() else key
        test = checkout_test(number)
        if number in answers or test.kind not in (CheckoutKind.PASSIVE, CheckoutKind.MANUAL):
            raise ValueError(f"Invalid or duplicate operator answer for test {number}")
        answers[number] = _boolean(value, "operator answer")
    return answers


def _recorded(session, number, observed, data):
    """Score supplied evidence without any controller request."""
    if number >= 38:
        if set(data) != {"trace"} or not isinstance(data["trace"], list) or observed is not None:
            raise ValueError("Automatic tests require a trace of timed observations")
        if len(data["trace"]) > 360:
            raise ValueError("A Checkout trace cannot exceed 360 observations")
        try:
            trace = [CheckoutObservation(**item) for item in data["trace"]]
        except TypeError as exc:
            raise ValueError("Expected elapsed_ms, register, value and optional fresh") from exc
        return evaluate_checkout_sequence(number, session.profile, trace)
    if checkout_test(number).kind is CheckoutKind.ACTUATOR:
        if set(data) - {"observed", "CR03", "fresh"}:
            raise ValueError("Expected an operator observation and optional CR03 feedback")
        if observed is not None and "observed" in data:
            raise ValueError("Provide one operator observation")
        verdict = _boolean(data.get("observed", observed), "observed")
        return (evaluate_checkout_output(
            number, session.profile, observed=verdict, cr03=data.get("CR03"),
            fresh=_boolean(data.get("fresh", False), "fresh"),
        ),)
    if 25 <= number <= 32 and data:
        allowed = {"fresh", "stale_fields", "profile_key", "CR04", "CR09", "CR0A",
                   "connected", "plausible", "position_confirmed"}
        if set(data) - allowed:
            raise ValueError("Unexpected recorded input field")
        if observed is not None:
            key = {25: "plausible", 32: "connected"}.get(number, "position_confirmed")
            if key in data:
                raise ValueError("Provide one operator observation")
            data = {**data, key: observed}
        return (evaluate_checkout_input(number, session.profile, data),)
    raise ValueError("Use a current input reading for this test")


def _read(session, number, observed, data, note, *, prepare=False):
    answers = _answers(data)
    if number is None:
        if observed is not None or note:
            raise ValueError("Choose a test number for an individual answer or note")
    else:
        if answers.keys() - {number} or (answers and observed is not None):
            raise ValueError("Provide one answer for the selected test")
        if observed is not None:
            answers[number] = observed
    runner = ReadOnlyCheckoutRunner(session)
    numbers = [number] if number is not None else None
    batch = runner.run_report(
        [1, 2, 3] if prepare else numbers,
        observations=answers, notes={number: note} if note else None,
    )
    # Capture this exact transfer for printing. Reading again later could
    # silently substitute an entirely different set of fuel adjustments.
    return batch, runner._configuration


def _sample_trace(number, profile):
    """Synthetic feedback only. There is no command path for tests 41–45."""
    old = checkout_host(profile) == "5.0.21"
    if number == 45:
        delay = 270 if old else 510
        steps = [CheckoutObservation(i * delay, "CR07", 32) for i in range(1, 52)]
    else:
        steps = []
        if number in (41, 42):
            steps.extend(CheckoutObservation(i * 1000, "SCAN", 0x49 if i == 1 else 0)
                         for i in range(1, 7))
            steps.extend(CheckoutObservation(i * 1000, "CR03", 0) for i in range(7, 67))
        steps.append(CheckoutObservation(
            (66100 if steps else 0) + (2700 if old else 510), "CR06", 3
        ))
    return evaluate_checkout_sequence(number, profile, steps)


def _simulate_one(session, number, observed):
    test = checkout_test(number)
    if number >= 38 and observed is not None:
        raise ValueError("An operator answer cannot override an automatic test")
    if number >= 41:
        return _sample_trace(number, session.profile)
    if number >= 38 and checkout_host(session.profile) is None:
        return evaluate_checkout_sequence(number, session.profile, ())
    if number == 15:
        # No separate stop action is established. Grade only the observation.
        return (evaluate_checkout_output(number, session.profile, observed=observed),)
    if test.kind is CheckoutKind.ACTUATOR:
        return (execute_simulated_checkout(
            session, number, authorize=True, observation_provider=lambda _: observed,
        ),)
    return (ReadOnlyCheckoutRunner(session).run_test(number, observation=observed),)


def _practice(profile, numbers, observed=None, *, full=False):
    """Use a disposable simulator so staged inputs cannot leak into a session."""
    device = SimulatedController(profile, allow_writes=True)
    inputs = {
        4: (1, 0), 5: (1, 2), 6: (1, 1), 7: (1, 4), 8: (1, 8),
        11: (2, 32), 12: (2, 0), 13: (2, 64), 14: (2, 0), 16: (2, 0),
        25: (4, 21), 26: (9, 0), 27: (9, 255), 28: (9, 128),
        29: (10, 0), 30: (10, 255), 31: (10, 128),
        33: (6, 4), 34: (6, 0), 36: (2, 0), 37: (2, 4),
        38: (5, 120), 39: (5, 64), 40: (5, 0),
    }
    with ControllerSession.simulated(controller=device) as demo:
        runner = ReadOnlyCheckoutRunner(demo)
        initial = runner.run_report([1, 2, 3]) if full else None
        rows = list(initial.results[:3]) if initial else []
        for number in numbers:
            if number in inputs:
                address, value = inputs[number]
                device.registers["C", address] = value
            answer = (True if observed is None else observed) if number < 38 else None
            rows.extend(_simulate_one(demo, number, answer))
    staged = tuple(replace(row, source="synthetic", observations={
        **row.observations, "synthetic": True, "evaluator": row.source,
    }) for row in rows)
    return staged, initial, runner._configuration


def _clean(value):
    # Keep user notes and device identity strings from forging result lines.
    return " ".join(str(value or "").split()).translate(
        {code: None for code in range(32)}
    )


def _print_text(report, rows, summary, image):
    profile = PROFILES_BY_KEY[report.profile_key]
    identity = report.configuration_identity or {}
    lines = [
        "OpenMaxFire   |   Checkout report",
        summary,
        f"Firmware {profile.firmware_version}   |   Format {profile.data_format:02X}"
        f"   |   BixCheck {checkout_host(profile) or 'unpaired'}",
        "Operator   " + (_clean(report.operator_id) or "Unspecified"),
        "Started    " + (report.started_at or "Not started"),
        f"Elapsed    {report.duration_seconds or 0:.2f} seconds",
        "Model      " + (_clean(identity.get("model_name")) or "Unknown"),
        "Serial     " + (_clean(identity.get("serial_number")) or "Unknown"),
        "Production " + (_clean(identity.get("production_date")) or "Unknown"),
        "Checksum   " + (report.configuration_checksum or "Unavailable"),
    ]
    if any(row["source"] == "synthetic" for row in rows):
        lines.append("Includes synthetic examples. These do not verify hardware.")
    lines.extend(("", "CHECKS"))
    for row in rows:
        outcome = row["outcome"].replace("_", " ").capitalize()
        source = row["source"].replace("_", " ")
        lines.append(f"{row['number']:02d}   {outcome:<14} {row['title']} [{source}]")
        if row["outcome"] == "fail":
            lines.append("     Check " + row["failure_hint"])
        if row["outcome"] == "indeterminate":
            lines.append("     " + (_clean(row["message"]) or "Insufficient evidence"))
        if row["observations"].get("operator_note"):
            lines.append("     Note   " + _clean(row["observations"]["operator_note"]))
    lines.extend(("", "FUEL SETTINGS AT VERIFICATION", "Keep a separate full backup for restoration."))
    if report.configuration_backup_sha256:
        lines.append("Image SHA-256   " + report.configuration_backup_sha256)
    if image is None or image.sha256 != report.configuration_backup_sha256:
        lines.append("No matching settings image. Run the connection checks to capture one.")
    elif checkout_host(profile) is None:
        lines.append("No BixCheck settings layout for this version. Use Fuel settings for raw values.")
    else:
        try:
            calibration = format_configuration_report(
                image, profile, layout="loader", run_date=datetime.fromisoformat(report.started_at)
            )
        except ValueError as error:
            lines.append("Settings unavailable. " + str(error))
        else:
            lines.extend(calibration.splitlines())
    return "\n".join(lines) + "\n"


def _response(mode, report, directory, export, image=None):
    filename = None
    document = report.to_dict() if report else None
    profile = PROFILES_BY_KEY[report.profile_key] if report else None
    rows = []
    for test in CHECKOUT_TESTS:
        row = (report.results[test.number - 1] if report else
               CheckoutResult(test.number, CheckoutOutcome.NOT_RUN, {}, source="none"))
        definition = test.for_profile(profile) if profile else test
        rows.append({**definition.to_dict(), **row.to_dict()})
    counts = report.counts if report else {
        "pass": 0, "fail": 0, "indeterminate": 0, "not_run": 45, "executed": 0, "listed": 45,
    }
    source = report.source if report else "catalog"
    synthetic = any(row["source"] == "synthetic" for row in rows)
    summary = (f"{source.replace('_', ' ').capitalize()} · {counts['pass']} passed · "
               f"{counts['fail']} failed · {counts['indeterminate']} indeterminate · "
               f"{counts['not_run']} not run")
    print_text = None
    if mode == "print" or export:
        if not document:
            raise ValueError("No Checkout session to export")
        if mode == "print":
            print_text = _print_text(report, rows, summary, image)
        if export:
            ext = "txt" if print_text else "json"
            filename = f"checkout-{uuid4().hex}.{ext}"
            payload = print_text or json.dumps(document, indent=2, allow_nan=False) + "\n"
            directory.mkdir(parents=True, exist_ok=True)
            with (directory / filename).open("x", encoding="utf-8") as stream:
                stream.write(payload)
    return {
        "print_text": print_text,
        "mode": mode, "rows": rows, "counts": counts, "summary": summary,
        "report": document, "synthetic": synthetic, "file": filename,
    }


class Checkout:
    """Keep one current result per row for the identified connection."""

    def __init__(self):
        self._connection = None
        self._report: CheckoutReport | None = None
        self._image: ConfigurationImage | None = None
        self._began = 0.0

    def handle(
        self, session: ControllerSession | None, action: str, params: dict, directory: Path
    ) -> dict:
        if action != "checkout" or not isinstance(params, dict) or set(params) - _PARAMS:
            raise ValueError("Unknown Checkout action or parameter")
        mode = params.get("mode", "list")
        if mode not in _MODES:
            raise ValueError("Unknown Checkout mode")
        number = params.get("number")
        if number is not None:
            checkout_test(number)
        observed = params.get("observed")
        if observed is not None:
            _boolean(observed, "observed")
        apply = _boolean(params.get("apply", False), "apply")
        export = _boolean(params.get("export", False), "export")
        operator = params.get("operator")
        note = params.get("note", "")
        data = params.get("observations", {})
        if not isinstance(data, dict) or not isinstance(note, str):
            raise ValueError("Expected an observations object and a text note")
        if operator is not None and not isinstance(operator, str):
            raise ValueError("Operator must be text")
        if data:
            try:
                json.dumps(data, allow_nan=False)
            except (TypeError, ValueError, RecursionError) as exc:
                raise ValueError("Observations must be valid JSON") from exc
        if mode in ("prepare", "automatic", "print") and (
                number is not None or observed is not None or data or note):
            raise ValueError(f"{mode} does not accept individual checks or observations")
        if mode in ("prepare", "print") and apply:
            raise ValueError(f"{mode} never applies changes")
        if session is not None:
            connection = (session, session.client.transport, session.identity, session.simulated_backend)
            if connection != self._connection:
                self._connection, self._report, self._image = connection, None, None
        if mode == "reset":
            self._report, self._image = None, None
        if mode in ("list", "report", "reset", "print"):
            if self._report is None and session is not None:
                self._report = build_checkout_report(
                    session.profile, (), identity=session.identity,
                    source="simulated" if session.simulated_backend else "live_read_only",
                )
            if operator is not None and self._report:
                self._report = replace(self._report, operator_id=operator or None)
            return _response(mode, self._report, directory, export, self._image)
        if session is None or session.closed:
            raise ValueError("Connect to a controller or simulator before running Checkout")

        began = time.monotonic()
        started_at = datetime.now(timezone.utc).isoformat()
        previous = self._report
        if previous and previous.source == "synthetic":
            previous = None  # Never blend demonstration results into another run.
        if previous and previous.started_at:
            began, started_at = self._began, previous.started_at
        if operator is None and previous:
            operator = previous.operator_id
        operator = operator or None
        batch = None
        image = self._image if previous else None
        if mode in ("simulate", "practice", "automatic"):
            if not session.simulated_backend:
                raise CapabilityUnavailableError("Output tests require the simulator")
            if not apply:
                raise PermissionError("Simulated Checkout requires explicit apply=true")
            if data or (number is None and (note or observed is not None)):
                raise ValueError("Use manual mode for recorded observations")
            if mode == "automatic":
                # Each paired trace supplies both left and right results.
                rows, _, _ = _practice(session.profile, [38, 39, 40, 41, 43, 45])
            elif mode == "practice":
                if number is None or not 4 <= number <= 37:
                    raise ValueError("Select an interactive test from 4 to 37")
                rows, _, _ = _practice(session.profile, [number], observed)
            elif number is None:
                began = time.monotonic()
                start = datetime.now(timezone.utc).isoformat()
                rows, initial, image = _practice(
                    session.profile, (*range(4, 42), 43, 45), full=True
                )
                self._report = replace(
                    initial, source="synthetic", operator_id=operator, started_at=start,
                    duration_seconds=time.monotonic() - began, results=rows,
                )
                self._image = image
                return _response(mode, self._report, directory, export)
            else:
                rows = _simulate_one(session, number, observed)
                if number >= 41:
                    rows = tuple(replace(r, source="synthetic", observations={
                        **r.observations, "synthetic": True
                    }) for r in rows)
        elif mode == "manual" and (
            number is None or checkout_test(number).kind is CheckoutKind.ACTUATOR
            or (25 <= number <= 32 and any(not str(k).isdecimal() for k in data))
        ):
            if number is None:
                raise ValueError("Select a test for a manual observation")
            rows = _recorded(session, number, observed, data)
        else:
            if mode == "manual" and observed is None and not data:
                raise ValueError("Manual mode requires an operator observation")
            batch, captured = _read(session, number, observed, data, note, prepare=mode == "prepare")
            rows = tuple(row for row in batch.results if row.source != "none"
                         or row.test_number == number)

        merged = {r.test_number: r for r in previous.results} if previous else {}
        # Retain configuration metadata only for the bank that produced these rows.
        bank = previous
        if batch and any(row.test_number <= 3 for row in rows):
            bank, image = batch, captured
            if not batch.configuration_backup_sha256 or (
                previous and batch.configuration_backup_sha256 != previous.configuration_backup_sha256
            ):
                for key in (1, 2, 3):
                    merged.pop(key, None)
        for row in rows:
            if note:
                row = replace(row, observations={**row.observations, "operator_note": note})
            merged[row.test_number] = row
        sources = {row.source for row in merged.values()} - {"none"}
        source = "simulated" if session.simulated_backend else "live_read_only"
        if not session.simulated_backend and sources - {"live_read_only"}:
            source = "mixed" if "live_read_only" in sources else "offline"
        report = build_checkout_report(
            session.profile, merged.values(), identity=session.identity, operator_id=operator,
            source=source, started_at=started_at, duration_seconds=time.monotonic() - began,
        )
        if bank and bank.configuration_backup_sha256 == report.configuration_backup_sha256:
            report = replace(report, configuration_identity=bank.configuration_identity,
                             configuration_checksum=bank.configuration_checksum)
        self._report, self._began, self._image = report, began, image
        return _response(mode, report, directory, export)
