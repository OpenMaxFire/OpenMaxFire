"""Reconstruct independent partial Checkout reports from recorded reads.

Run `python examples/replay_checkout.py` after installing OpenMaxFire. Add
`--json` to see the observations and the NOT_RUN entries for every report.
No port is opened. Nothing is sent to a controller.
"""

import argparse
from dataclasses import replace
from datetime import datetime
import json
from itertools import groupby
from pathlib import Path

from openmaxfire import (
    PROFILES_BY_KEY,
    CheckoutOutcome,
    CheckoutReport,
    CheckoutResult,
    ConfigurationImage,
    StoveIdentity,
    build_checkout_report,
    checkout_test,
    evaluate_checkout_input,
    evaluate_checkout_verification,
    replay_capture,
    require_supported_profile,
)
from openmaxfire.protocol import AddressedResponse, ResponseFrame


ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / "research" / "live"
EARLY = LIVE / "2026-08-22-fw202-format04" / "captures"
LATER = LIVE / "2026-08-30-fw206-compatibility" / "initial-identification"
FAN_NOTES = "docs/reverse-engineering/live-fw202-format04.md#cold-cr-register-baseline"


def _recorded(result: CheckoutResult, path: Path, **details: str) -> CheckoutResult:
    return replace(
        result,
        source="replay",
        observations={
            **result.observations,
            "recording": path.relative_to(ROOT).as_posix(),
            **details,
        },
    )


def _timing(path: Path, end: str | None) -> dict[str, str | float]:
    if end is None:
        raise ValueError("expected a timestamped recording")
    with path.open(encoding="utf-8") as stream:
        start = json.loads(next(stream))["created_utc"]
    elapsed = datetime.fromisoformat(end) - datetime.fromisoformat(start)
    return {"started_at": start, "duration_seconds": elapsed.total_seconds()}


def backup_report(path: Path) -> CheckoutReport:
    """Use the identity and one full A00–AFF read from the same backup."""
    controller = {}
    eeprom = {}

    def collect(frame: ResponseFrame) -> None:
        if not isinstance(frame, AddressedResponse) or frame.opcode != "R":
            return
        if frame.unit not in ("A", "C"):
            return
        values = eeprom if frame.unit == "A" else controller
        if frame.address in values:
            raise ValueError("expected a single backup without duplicate reads")
        values[frame.address] = frame.value

    replay = replay_capture(path, on_frame=collect)
    if (
        replay.session_metadata.get("command") != "backup"
        or replay.malformed_lines
        or replay.trailing_bytes
    ):
        raise ValueError("expected an intact backup recording")
    identity_addresses = (0x00, 0x08, 0x0B, 0x0C, 0x0D, 0x0E)
    if not all(address in controller for address in identity_addresses):
        raise ValueError("missing identity reads")
    identity = StoveIdentity(*(controller[address] for address in identity_addresses))
    profile = require_supported_profile(identity)
    configuration = ConfigurationImage.from_mapping(eeprom)
    results = []
    for number in (1, 2, 3):
        result = evaluate_checkout_verification(
            number, identity, profile, probe=identity.probe, configuration=configuration
        )
        results.append(_recorded(result, path))
    return build_checkout_report(
        profile, results, identity=identity, configuration=configuration,
        source="replay", backup_reference=path.relative_to(ROOT).as_posix(),
        **_timing(path, replay.typed_snapshot().observed_utc),
    )


def fan_low_report() -> CheckoutReport:
    """The session notes establish the profile and the physical low position."""
    path = EARLY / "CR09.jsonl"
    replay = replay_capture(path)
    sample = replay.typed_snapshot()
    if replay.malformed_lines or replay.trailing_bytes or replay.parsed_frames != 1:
        raise ValueError("expected the single recorded fan trim read")
    # This capture contains only CR09. Leave the identity and backup empty.
    profile = PROFILES_BY_KEY["fw202-format04"]
    result = evaluate_checkout_input(26, profile, {
        "CR09": sample.controller_registers[0x09],
        "fresh": sample.fresh and "CR09" not in sample.stale_fields,
        "position_confirmed": True,  # Documented in FAN_NOTES for this read.
    })
    return build_checkout_report(
        profile, [_recorded(result, path, position_reference=FAN_NOTES)],
        source="replay", **_timing(path, sample.observed_utc),
    )


def switch_report() -> CheckoutReport:
    """Require the documented baseline, switch transition and restoration.

    The operator changed one switch at a time in this specific recording.
    Short bounces are preserved and cannot stand in for held positions.
    """
    path = LATER.parent / "live-qualification" / "input-matrix-traffic.jsonl"
    recorded: dict[int, list[int]] = {}

    def collect(frame: ResponseFrame) -> None:
        if isinstance(frame, AddressedResponse) and frame.unit == "C" and frame.opcode == "R":
            recorded.setdefault(frame.address, []).append(frame.value)

    replay = replay_capture(path, on_frame=collect)
    if replay.malformed_lines or replay.trailing_bytes:
        raise ValueError("incomplete switch recording")
    fields = (0, 8, 11, 12, 13, 14)
    if any(len(set(recorded.get(address, []))) != 1 for address in fields):
        raise ValueError("missing or inconsistent recorded identity")
    identity = StoveIdentity(*(recorded[address][0] for address in fields))
    profile = require_supported_profile(identity)
    results = []
    for baseline, changed in ((12, 11), (14, 13), (36, 37), (34, 33)):
        initial = checkout_test(baseline)
        address = initial.expectations[0].address
        raw = recorded.get(address, [])
        before = [initial.evaluate({("C", address): byte}) is CheckoutOutcome.PASS for byte in raw]
        # At least two samples per position is a replay check, not a factory limit.
        held = [value for value, run in groupby(before) if len(list(run)) >= 2]
        restored = held[:1] == [True] and False in held and held[-1:] == [True]
        for number in (baseline, changed):
            test = checkout_test(number)
            matched = [byte for byte in raw if test.evaluate({("C", address): byte}) is CheckoutOutcome.PASS]
            result = CheckoutResult(
                number, CheckoutOutcome.PASS if restored and matched else CheckoutOutcome.INDETERMINATE,
                {
                    "register": f"CR{address:02X}", "samples": len(raw),
                    "matches": len(matched), "baseline_restored": restored,
                    "runs": [[f"{value:02X}", len(list(run))] for value, run in groupby(raw)],
                },
                "Input transition and return during the recorded switch test",
                profile_key=profile.key,
            )
            results.append(_recorded(
                result, path, position_reference=(path.parent / "README.md").relative_to(ROOT).as_posix()
            ))
    return build_checkout_report(
        profile, results, identity=identity, source="replay",
        **_timing(path, replay.typed_snapshot().observed_utc),
    )


def reports() -> tuple[CheckoutReport, ...]:
    return (
        backup_report(EARLY / "fw202-backup-2.jsonl"),
        fan_low_report(),
        backup_report(LATER / "eeprom-01-traffic.jsonl"),
        switch_report(),
        backup_report(LIVE / "2026-09-09-isolated-cable" / "eeprom-02-traffic.jsonl"),
    )


def _detail(result: CheckoutResult) -> str:
    values = result.observations
    if result.test_number == 1:
        return f"CR00={values['CR00']}, {values['eeprom_bytes']} EEPROM bytes"
    if result.test_number == 2:
        return f"stored {values['stored_checksum']}, calculated {values['calculated_checksum']}"
    if result.test_number == 3:
        return f"CR08={values['controller_format']}, A02={values['eeprom_format']}"
    if "matches" in values:
        return f"{values['register']} matched {values['matches']} of {values['samples']} samples"
    return f"CR09={values['CR09']:02X}  {result.message}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print all full reports")
    if parser.parse_args().json:
        print(json.dumps([report.to_dict() for report in reports()], indent=2))
        return
    for report in reports():
        observed = [r for r in report.results if r.outcome is not CheckoutOutcome.NOT_RUN]
        print(f"{report.profile_key}  {observed[0].observations['recording']}")
        for result in observed:
            test = checkout_test(result.test_number)
            print(f"  {test.number:02d}  {test.title}  {result.outcome.name}  {_detail(result)}")
        print(f"  {len(report.results) - len(observed)} tests NOT_RUN")


if __name__ == "__main__":
    main()
