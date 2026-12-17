"""Offline Checkout 25–32 evidence and vendor threshold checks."""

from dataclasses import replace
from pathlib import Path
import unittest

from openmaxfire.checkout import CheckoutOutcome
from openmaxfire.checkout_inputs import checkout_input_register, evaluate_checkout_input
from openmaxfire.monitor import replay_capture
from openmaxfire.profiles import PROFILES_BY_KEY


EARLY = PROFILES_BY_KEY["fw202-format04"]
PAIRED = (
    (PROFILES_BY_KEY["fw206-format05"], "5.0.21"),
    (PROFILES_BY_KEY["fw270-format07"], "5.5.00"),
    (PROFILES_BY_KEY["fw271-format07"], "5.5.01"),
)
FW206 = PAIRED[0][0]


class CheckoutInputTests(unittest.TestCase):
    def test_addressed_read_sources(self):
        for profile in PROFILES_BY_KEY.values():
            self.assertEqual(
                [checkout_input_register(i, profile) for i in range(25, 33)],
                [4, 9, 9, 9, 10, 10, 10, None],
            )
        for number in (24, 33, 25.0, True):
            self.assertIsNone(checkout_input_register(number, FW206))
            with self.assertRaises(ValueError):
                evaluate_checkout_input(number, FW206, {})

    def test_all_trim_inputs_and_host_pairings(self):
        for profile, host in PAIRED:
            for number in range(26, 32):
                key = "CR09" if number <= 28 else "CR0A"
                accepted = {
                    26: range(4), 27: range(252, 256), 28: range(121, 135),
                    29: range(4), 30: range(252, 256), 31: range(121, 135),
                }[number]
                for raw in range(256):
                    evidence = {key: raw, "fresh": True, "position_confirmed": True}
                    result = evaluate_checkout_input(number, profile, evidence)
                    expected = CheckoutOutcome.PASS if raw in accepted else CheckoutOutcome.FAIL
                    self.assertEqual(result.outcome, expected, (host, number, raw))
                    self.assertEqual(result.observations[key], raw)
                    self.assertEqual(result.observations["bixcheck_version"], host)

    def test_202_physical_centers_are_comparisons_only(self):
        # The documented physical detents are distinct from the final settings.
        for number, key, raw, matches in ((28, "CR09", 120, False), (31, "CR0A", 121, True)):
            evidence = {key: raw, "fresh": True, "position_confirmed": True, "notes": "detent"}
            result = evaluate_checkout_input(number, EARLY, evidence)
            self.assertEqual(result.outcome, CheckoutOutcome.INDETERMINATE)
            self.assertIs(result.observations["in_vendor_range"], matches)
            self.assertIsNone(result.observations["bixcheck_version"])
            self.assertEqual(result.observations["notes"], "detent")
            self.assertNotIn("in_vendor_range", evidence)

    def test_missing_invalid_or_expired_evidence(self):
        base = {"CR09": 121, "fresh": True, "position_confirmed": True}
        for number in range(25, 33):
            result = evaluate_checkout_input(number, FW206, {})
            self.assertEqual(result.outcome, CheckoutOutcome.NOT_RUN)
        for evidence in (
            {"fresh": True, "position_confirmed": True, "T02": 121, "CR0A": 121},
            {"CR09": 121, "position_confirmed": True},
            {"CR09": 121, "fresh": True},
            {**base, "position_confirmed": False}, {**base, "position_confirmed": 1},
            {**base, "stale_fields": ["CR09"]}, {**base, "fresh": False},
            {**base, "fresh": 1}, {**base, "profile_key": EARLY.key},
            *({**base, "CR09": value} for value in (None, -1, 256, True, "79", 121.0)),
        ):
            with self.subTest(evidence=evidence):
                result = evaluate_checkout_input(28, FW206, evidence)
                self.assertEqual(result.outcome, CheckoutOutcome.INDETERMINATE)
        unknown = replace(FW206, firmware_minor=0x07)
        self.assertIsNone(checkout_input_register(28, unknown))
        result = evaluate_checkout_input(28, unknown, base)
        self.assertEqual(result.outcome, CheckoutOutcome.INDETERMINATE)

    def test_checkout_temperature_signedness_and_fahrenheit_overflow(self):
        # Even 5.0.21 Checkout sign-extends CR04. Its Monitor differs.
        for profile, _ in PAIRED:
            for raw, celsius, fahrenheit, legacy_f in (
                (0x11, 17, 62, 62), (0xFF, -1, 31, 31),
                (0x36, 54, 129, -127), (0x80, -128, -198, 58),
            ):
                result = evaluate_checkout_input(25, profile, {"CR04": raw, "fresh": True})
                self.assertEqual(result.outcome, CheckoutOutcome.INDETERMINATE)
                self.assertEqual(result.observations["board_temperature_c"], celsius)
                self.assertEqual(result.observations["board_temperature_f"], fahrenheit)
                self.assertEqual(result.observations["bixcheck_checkout_temperature_f"], legacy_f)

    def test_temperature_requires_operator_and_fresh_read(self):
        for plausible, outcome in (
            (True, CheckoutOutcome.PASS), (False, CheckoutOutcome.FAIL),
            ("yes", CheckoutOutcome.INDETERMINATE),
        ):
            readings = {"CR04": 21, "fresh": True, "plausible": plausible}
            result = evaluate_checkout_input(25, EARLY, readings)
            self.assertEqual(result.outcome, outcome)
            self.assertNotIn("bixcheck_checkout_temperature_f", result.observations)
        for readings in ({"T00": 21, "fresh": True}, {"CR04": 21, "fresh": False}):
            result = evaluate_checkout_input(25, FW206, {**readings, "plausible": True})
            self.assertEqual(result.outcome, CheckoutOutcome.INDETERMINATE)

    def test_thermocouple_points_do_not_determine_connection(self):
        for profile, key in ((EARLY, "T02"), (FW206, "T01")):
            for evidence, outcome in (
                ({key: 20, "fresh": True}, CheckoutOutcome.INDETERMINATE),
                ({"connected": True, key: 0}, CheckoutOutcome.PASS),
                ({"connected": False, key: 20}, CheckoutOutcome.FAIL),
                ({"connected": 1}, CheckoutOutcome.INDETERMINATE),
                ({"connected": True, "fresh": False}, CheckoutOutcome.INDETERMINATE),
            ):
                result = evaluate_checkout_input(32, profile, evidence)
                self.assertEqual(result.outcome, outcome)
                self.assertEqual(result.source, "offline_input")
                self.assertEqual(result.profile_key, profile.key)

    def test_physical_prefill_archive_has_different_controller_and_telemetry_values(self):
        path = (
            Path(__file__).resolve().parents[1]
            / "research/live/2026-08-30-fw206-compatibility"
            / "live-qualification/accidental-on-off-monitor-traffic.jsonl"
        )
        replay = replay_capture(path)
        sample = replay.state.typed_snapshot(now_monotonic_ns=replay.last_monotonic_ns)
        self.assertEqual(sample.profile_key, FW206.key)
        evidence = {
            "CR09": sample.controller_registers[9], "T02": sample.telemetry_bytes[2],
            "fresh": sample.fresh, "stale_fields": sample.stale_fields,
        }
        result = evaluate_checkout_input(28, FW206, evidence)
        self.assertEqual(result.observations["CR09"], 99)
        self.assertEqual(result.observations["T02"], 98)
        self.assertFalse(result.observations["in_vendor_range"])
        self.assertEqual(result.outcome, CheckoutOutcome.INDETERMINATE)
