"""Exercise manual and passive Checkout through identified simulator sessions."""

import unittest
from unittest.mock import patch

from openmaxfire import (
    AuditTrail,
    CheckoutOutcome,
    ControllerSession,
    READ_ONLY_CHECKOUT_TESTS,
    ReadOnlyCheckoutRunner,
    SimulatedController,
)


# Independent vendor predicates, as (test, C address, mask, expected).
SINGLE_INPUTS = (
    (4, 1, 0xFF, 0), (5, 1, 0xFF, 2), (6, 1, 0xFF, 1),
    (7, 1, 0xFF, 4), (8, 1, 0xFF, 8),
    (11, 2, 0x20, 0x20), (12, 2, 0x20, 0),
    (13, 2, 0x40, 0x40), (14, 2, 0x40, 0),
    (33, 6, 4, 4), (34, 6, 4, 0),
    # Fuel selection is supplemental input evidence for the manual vendor rows.
    (36, 2, 4, 0), (37, 2, 4, 4),
)
MANUAL = (17, 25, 26, 27, 28, 29, 30, 31, 32, 35)


class Clock:
    """Advance the runner's deadlines independently of serial I/O."""

    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class CheckoutRunnerTests(unittest.TestCase):
    def setUp(self):
        self.device = SimulatedController("fw206-format05")
        self.session = self.enterContext(ControllerSession.simulated(controller=self.device))
        self.runner = ReadOnlyCheckoutRunner(self.session)
        self.device.requests.clear()  # Exclude session identification.

    def tearDown(self):
        for request in self.device.requests:
            self.assertEqual(request.opcode, "R")
            self.assertIn(request.unit, ("A", "C"))

    def test_all_single_register_bytes_through_the_runner(self):
        for number, address, mask, expected in SINGLE_INPUTS:
            for raw in range(256):
                self.device.registers["C", address] = raw
                result = self.runner.run_test(number)
                matches = raw & mask == expected
                outcome = CheckoutOutcome.PASS if matches else CheckoutOutcome.FAIL
                self.assertEqual(result.outcome, outcome, (number, raw))
                self.assertEqual(result.observations[f"CR{address:02X}"], f"{raw:02X}")
                self.assertEqual(self.device.requests[-1].address, address)
        self.assertEqual(len(self.device.requests), 256 * len(SINGLE_INPUTS))

    def test_excess_unsolicited_frames_leave_no_stale_result_on_retry(self):
        self.device.registers["C", 1] = 0
        self.device.faults.malformed_prefix_once = b"T0900\n" * 129
        first = self.runner.run_test(4)
        self.assertEqual(first.outcome, CheckoutOutcome.INDETERMINATE)
        self.device.registers["C", 1] = 2
        second = self.runner.run_test(4)
        self.assertEqual(second.outcome, CheckoutOutcome.FAIL)
        self.assertEqual(second.observations["CR01"], "02")

    def test_operator_conflicts_and_missing_reads(self):
        for number, address, mask, expected in SINGLE_INPUTS:
            with self.subTest(number=number):
                for raw, operator, register in (
                    (expected, False, "pass"), (expected ^ mask, True, "fail")
                ):
                    self.device.registers["C", address] = raw
                    result = self.runner.run_test(number, observation=operator)
                    self.assertEqual(result.outcome, CheckoutOutcome.INDETERMINATE)
                    self.assertIs(result.observations["operator"], operator)
                    self.assertEqual(result.observations["register_outcome"], register)
                    self.assertIn("conflict", result.message)
                self.device.faults.drop_reads.add(("C", address))
                result = self.runner.run_test(number, observation=True)
                self.assertEqual(result.outcome, CheckoutOutcome.INDETERMINATE)
                self.assertTrue(result.observations["errors"])
                self.assertNotIn(f"CR{address:02X}", result.observations)
                self.device.faults.drop_reads.clear()

    def test_plate_pair_all_combinations_and_missing_halves(self):
        for limit, motor in ((0, 0), (1, 0), (0, 2), (1, 2)):
            self.device.registers["C", 2] = 0xFE | limit
            self.device.registers["C", 3] = 0xFD | motor
            result = self.runner.run_test(16)
            expected = CheckoutOutcome.FAIL if limit or motor else CheckoutOutcome.PASS
            self.assertEqual(result.outcome, expected)
            self.assertEqual([r.address for r in self.device.requests[-2:]], [2, 3])
            self.assertFalse(result.observations["physical_stop_verified"])
            self.assertEqual(result.observations["bixcheck_version"], "5.0.21")
        for missing in ((2,), (3,), (2, 3)):
            # A missing half is indeterminate even when the other half fails.
            self.device.faults.drop_reads = {("C", address) for address in missing}
            result = self.runner.run_test(16)
            self.assertEqual(result.outcome, CheckoutOutcome.INDETERMINATE)
            self.assertEqual(len(result.observations["errors"]), len(missing))

    def test_plate_halves_are_never_merged_across_polls(self):
        clock = Clock()
        read = self.session.read_register

        def alternating(address, *, unit):
            missing = 3 if clock.now == 0 else 2
            self.device.faults.drop_reads = {("C", missing)}
            return read(address, unit=unit)

        with patch("openmaxfire.checkout_runner.time", clock), patch.object(
            self.session, "read_register", alternating
        ):
            result = self.runner.run_test(16, timeout_seconds=0.2, poll_interval=0.1)
        self.assertEqual(result.outcome, CheckoutOutcome.INDETERMINATE)
        self.assertEqual(result.observations["attempts"], 2)
        self.assertNotIn("CR02", result.observations)
        self.assertEqual(result.observations["CR03"], "00")

    def test_late_results_and_stale_plate_pair_are_indeterminate(self):
        clock = Clock()
        read = self.session.read_register

        def delayed(address, *, unit):
            clock.sleep(0.3)
            return read(address, unit=unit)

        with patch("openmaxfire.checkout_runner.time", clock), patch.object(
            self.session, "read_register", delayed
        ):
            late_pass = self.runner.run_test(4, timeout_seconds=0.25)
            late_fail = self.runner.run_test(5, timeout_seconds=0.25)
            pair = self.runner.run_test(16)
        self.assertEqual(late_pass.outcome, CheckoutOutcome.INDETERMINATE)
        self.assertEqual(late_fail.outcome, CheckoutOutcome.INDETERMINATE)
        self.assertEqual(pair.outcome, CheckoutOutcome.INDETERMINATE)
        self.assertTrue(pair.observations["stale_pair"])

    def test_poll_retries_until_input_matches_or_deadline(self):
        clock = Clock()
        with patch("openmaxfire.checkout_runner.time", clock):
            expired = self.runner.run_test(5, timeout_seconds=0.25, poll_interval=0.1)
            self.assertEqual(expired.outcome, CheckoutOutcome.FAIL)
            self.assertEqual(expired.observations["attempts"], 3)
            self.assertEqual(clock.now, 0.25)

            def change_input(delay):
                clock.now += delay
                self.device.registers["C", 1] = 2

            clock.sleep = change_input
            matched = self.runner.run_test(5, timeout_seconds=0.25, poll_interval=0.1)
        self.assertEqual(matched.outcome, CheckoutOutcome.PASS)
        self.assertEqual(matched.observations["retries"], 1)

    def test_unobserved_manual_rows_and_visual_verdicts_need_no_io(self):
        self.assertTrue(all(
            row.outcome is CheckoutOutcome.NOT_RUN for row in self.runner.run_tests(MANUAL)
        ))
        for number, key in ((17, "operator"), (32, "connected"), (35, "operator")):
            for verdict, expected in ((True, CheckoutOutcome.PASS), (False, CheckoutOutcome.FAIL)):
                row = self.runner.run_test(number, observation=verdict, note="visual check")
                self.assertEqual(row.outcome, expected)
                self.assertIs(row.observations[key], verdict)
                self.assertEqual(row.observations["operator_note"], "visual check")
        self.assertEqual(self.device.requests, [])

    def test_thermometer_and_trims_use_current_addressed_reads(self):
        rows = ((25, 4, 21), (26, 9, 3), (27, 9, 252), (28, 9, 121),
                (29, 10, 0), (30, 10, 255), (31, 10, 134))
        for number, address, raw in rows:
            with self.subTest(number=number):
                self.device.registers["C", address] = raw
                result = self.runner.run_test(number, observation=True)
                self.assertEqual(result.outcome, CheckoutOutcome.PASS)
                self.assertEqual(result.observations[f"CR{address:02X}"], raw)
                self.assertTrue(result.observations["fresh"])
                if number == 25:
                    self.assertEqual(result.observations["board_temperature_f"], 69)
                negative = self.runner.run_test(number, observation=False)
                self.assertEqual(
                    negative.outcome,
                    CheckoutOutcome.FAIL if number == 25 else CheckoutOutcome.INDETERMINATE,
                )
                self.device.faults.drop_reads.add(("C", address))
                missing = self.runner.run_test(number, observation=True)
                self.assertEqual(missing.outcome, CheckoutOutcome.INDETERMINATE)
                self.assertFalse(missing.observations["fresh"])
                self.device.faults.drop_reads.clear()
        self.device.registers["C", 9] = 120
        self.assertEqual(self.runner.run_test(28, observation=True).outcome, CheckoutOutcome.FAIL)

    def test_detent_result_depends_on_the_identified_host_pairing(self):
        for profile, version in (
            ("fw202-format04", None), ("fw206-format05", "5.0.21"),
            ("fw270-format07", "5.5.00"), ("fw271-format07", "5.5.01"),
        ):
            device = SimulatedController(profile, controller_registers={9: 120, 10: 121})
            with self.subTest(profile=profile), ControllerSession.simulated(controller=device) as session:
                fan, feed = ReadOnlyCheckoutRunner(session).run_tests(
                    (28, 31), observations={28: True, 31: True}
                )
                self.assertEqual(fan.observations["bixcheck_version"], version)
                self.assertFalse(fan.observations["in_vendor_range"])
                self.assertTrue(feed.observations["in_vendor_range"])
                if version is None:
                    self.assertEqual(fan.outcome, CheckoutOutcome.INDETERMINATE)
                    self.assertEqual(feed.outcome, CheckoutOutcome.INDETERMINATE)
                else:
                    self.assertEqual(fan.outcome, CheckoutOutcome.FAIL)
                    self.assertEqual(feed.outcome, CheckoutOutcome.PASS)
                self.assertTrue(all(r.opcode == "R" for r in device.requests))

    def test_cancel_between_plate_reads_preserves_previous_rows_and_stops_batch(self):
        report = self.runner.run_report(
            (17, 16, 25), observations={17: True, 25: True},
            cancel=lambda: bool(self.device.requests),
        )
        self.assertTrue(report.aborted)
        self.assertTrue(report.cancelled)
        self.assertFalse(report.complete)
        self.assertEqual(report.results[16].outcome, CheckoutOutcome.PASS)
        self.assertEqual(report.results[15].outcome, CheckoutOutcome.INDETERMINATE)
        self.assertTrue(report.results[15].cancelled)
        self.assertEqual(report.results[24].outcome, CheckoutOutcome.NOT_RUN)
        self.assertEqual([r.address for r in self.device.requests], [2])

    def test_post_read_cancellation_keeps_evidence_without_passing(self):
        result = self.runner.run_test(4, cancel=lambda: bool(self.device.requests))
        self.assertTrue(result.cancelled)
        self.assertEqual(result.outcome, CheckoutOutcome.INDETERMINATE)
        self.assertEqual(result.observations["CR01"], "00")
        self.assertEqual([r.address for r in self.device.requests], [1])

    def test_default_report_includes_supplied_manual_observations_only(self):
        report = self.runner.run_report(
            observations={17: False, 25: True, 32: True, 35: None}, notes={17: "observed"},
        )
        executed = {r.test_number for r in report.results if r.outcome is not CheckoutOutcome.NOT_RUN}
        self.assertEqual(executed, set(READ_ONLY_CHECKOUT_TESTS) | {17, 25, 32})
        self.assertEqual(report.counts["executed"], 20)
        self.assertEqual(report.results[16].outcome, CheckoutOutcome.FAIL)
        self.assertEqual(report.results[16].observations["operator_note"], "observed")
        self.assertEqual(report.results[24].source, "simulated")
        self.assertEqual(report.results[31].outcome, CheckoutOutcome.PASS)

    def test_audit_spans_separate_visual_and_addressed_checks(self):
        audit = AuditTrail()
        with ControllerSession.simulated(audit=audit) as session:
            visual, pair = ReadOnlyCheckoutRunner(session).run_tests((35, 16), observations={35: True})
        self.assertEqual(visual.audit_span.event_count, 0)
        self.assertEqual(pair.audit_span.tx_bytes, 8)
        self.assertGreater(pair.audit_span.rx_bytes, 0)

    def test_invalid_options_and_early_cancellation_send_nothing(self):
        for options in (
            {"observation": 1}, {"note": 12}, {"timeout_seconds": float("nan")},
            {"poll_interval": -1}, {"timeout_seconds": True}, {"poll_interval": float("inf")},
        ):
            with self.assertRaises(ValueError):
                self.runner.run_test(11, **options)
        row = self.runner.run_test(11, cancel=lambda: True)
        self.assertTrue(row.cancelled)
        self.assertEqual(row.outcome, CheckoutOutcome.INDETERMINATE)
        self.assertEqual(self.device.requests, [])
