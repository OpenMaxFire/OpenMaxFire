"""Checkout reports preserve what was observed, including gaps and cancellations."""

from dataclasses import replace
from datetime import datetime
import hashlib
import json
import unittest
from unittest.mock import patch

from openmaxfire import (
    PROFILES_BY_KEY,
    AuditTrail,
    CheckoutOutcome,
    CheckoutReport,
    CheckoutResult,
    ConfigurationImage,
    ControllerSession,
    ReadOnlyCheckoutRunner,
    SimulatedController,
    StoveIdentity,
    build_checkout_report,
)


PROFILE = PROFILES_BY_KEY["fw271-format07"]


class CheckoutReportTests(unittest.TestCase):
    def test_empty_report_keeps_missing_evidence_unknown(self):
        report = build_checkout_report(PROFILES_BY_KEY["fw202-format04"], ())
        data = report.to_dict()
        self.assertEqual(report.counts["not_run"], 45)
        self.assertEqual(report.counts["executed"], 0)
        self.assertFalse(report.complete)
        self.assertFalse(report.passed)
        for name in (
            "bixcheck", "identity", "configuration_identity", "configuration_checksum",
            "configuration_backup_sha256", "backup_reference", "operator_id",
            "started_at", "duration_seconds",
        ):
            self.assertIsNone(data[name], name)
        self.assertTrue(all(not r.observations and r.audit_span is None for r in report.results))

    def test_every_checkout_row_includes_a_diagnostic_hint(self):
        report = build_checkout_report(PROFILE, ())
        for result in report.results:
            self.assertTrue(result.to_dict()["failure_hint"].strip(), result.test_number)

    def test_sorted_counts_distinguish_unknown_skipped_and_unlisted(self):
        rows = (
            CheckoutResult(35, CheckoutOutcome.FAIL, {"operator": False}),
            CheckoutResult(1, CheckoutOutcome.INDETERMINATE, {}),
            CheckoutResult(9, CheckoutOutcome.NOT_RUN, {}),
            CheckoutResult(4, CheckoutOutcome.PASS, {"CR01": "00"}),
        )
        sparse = build_checkout_report(PROFILE, iter(rows), include_unrun=False)
        self.assertEqual([r.test_number for r in sparse.results], [1, 4, 9, 35])
        self.assertEqual(sparse.counts, {
            "listed": 4, "executed": 3, "pass": 1, "fail": 1, "indeterminate": 1, "not_run": 1,
        })
        full = build_checkout_report(PROFILE, iter(rows))
        self.assertEqual([r.test_number for r in full.results], list(range(1, 46)))
        self.assertEqual(full.counts, {**sparse.counts, "listed": 45, "not_run": 42})
        self.assertEqual(full.to_dict()["counts"], full.counts)
        self.assertFalse(full.complete)
        self.assertFalse(full.passed)

    def test_only_decisive_uncancelled_results_can_complete(self):
        rows = [CheckoutResult(n, CheckoutOutcome.PASS, {}) for n in range(1, 46)]
        for outcome, complete, passed in (
            (CheckoutOutcome.PASS, True, True),
            (CheckoutOutcome.FAIL, True, False),
            (CheckoutOutcome.INDETERMINATE, False, False),
            (CheckoutOutcome.NOT_RUN, False, False),
        ):
            with self.subTest(outcome=outcome):
                last = replace(rows[-1], outcome=outcome)
                report = build_checkout_report(PROFILE, [*rows[:-1], last])
                self.assertIs(report.complete, complete)
                self.assertIs(report.passed, passed)
        aborted = build_checkout_report(PROFILE, rows, aborted=True)
        self.assertTrue(aborted.to_dict()["aborted"])
        self.assertFalse(aborted.cancelled)
        self.assertFalse(aborted.complete)
        self.assertFalse(aborted.passed)
        rows[-1] = replace(rows[-1], outcome=CheckoutOutcome.FAIL, cancelled=True)
        cancelled = build_checkout_report(PROFILE, rows)
        self.assertTrue(cancelled.cancelled)
        self.assertFalse(cancelled.complete)
        self.assertFalse(cancelled.passed)

    def test_reject_duplicate_unknown_and_contradictory_rows(self):
        row = CheckoutResult(1, CheckoutOutcome.PASS, {})
        with self.assertRaises(ValueError):
            build_checkout_report(PROFILE, [row, replace(row, outcome=CheckoutOutcome.FAIL)])
        for number in (0, 46, True, 1.0, "1"):
            with self.subTest(number=number), self.assertRaises(ValueError):
                replace(row, test_number=number)
        with self.assertRaises(ValueError):
            replace(row, outcome="pass")
        with self.assertRaises(ValueError):
            replace(row, cancelled=True)

    def test_reject_unknown_or_mixed_profiles_even_with_same_format(self):
        with self.assertRaises(ValueError):
            CheckoutReport("unknown", None, None, ())
        with self.assertRaises(ValueError):
            build_checkout_report(replace(PROFILE, firmware_minor=0x70), ())
        with self.assertRaises(ValueError):
            build_checkout_report(PROFILE, (), identity=StoveIdentity(0, 7, 2, 0x70, 0, 0))
        mixed = CheckoutResult(4, CheckoutOutcome.PASS, {}, profile_key="fw270-format07")
        with self.assertRaises(ValueError):
            build_checkout_report(PROFILE, [mixed])

    def test_stored_configuration_and_running_identity_remain_distinct(self):
        raw = bytearray(256)
        raw[:3] = bytes.fromhex("123405")
        raw[3:11] = b"TEST0001"
        raw[11:19] = b"01232007"
        raw[19:35] = b"TEST MODEL".ljust(16, b"\xff")
        identity = StoveIdentity(0, 7, 2, 0x71, 0, 0)
        report = build_checkout_report(
            PROFILE, (), identity=identity, configuration=ConfigurationImage.from_bytes(raw),
            source="replay", operator_id="bench-1", backup_reference="backup.json",
            started_at="2026-08-30T14:00:00+00:00", duration_seconds=3.5,
        )
        data = json.loads(json.dumps(report.to_dict(), allow_nan=False))
        self.assertEqual(data["source"], "replay")
        self.assertEqual(data["operator_id"], "bench-1")
        self.assertEqual(data["backup_reference"], "backup.json")
        self.assertEqual(data["started_at"], "2026-08-30T14:00:00+00:00")
        self.assertEqual(data["duration_seconds"], 3.5)
        self.assertEqual(data["bixcheck"], "5.5.01")
        self.assertEqual(data["identity"]["data_format"], "07")
        self.assertEqual(data["configuration_identity"], {
            "data_format": "05", "serial_number": "TEST0001",
            "production_date": "01232007", "model_name": "TEST MODEL",
        })
        self.assertEqual(data["configuration_checksum"], "1234")
        self.assertEqual(data["configuration_backup_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(data["counts"]["executed"], 0)

    def test_invalid_durations_rejected(self):
        for duration in (True, -1, float("nan"), float("inf"), "1"):
            with self.subTest(duration=duration):
                with self.assertRaises(ValueError):
                    build_checkout_report(PROFILE, (), duration_seconds=duration)
                with self.assertRaises(ValueError):
                    CheckoutResult(1, CheckoutOutcome.FAIL, {}, duration_seconds=duration)


class RunnerReportTests(unittest.TestCase):
    def test_report_after_disconnect_uses_only_completed_reads(self):
        audit = AuditTrail()
        raw = bytes.fromhex("123407") + bytes(253)
        controller = SimulatedController(PROFILE, eeprom=raw)
        with ControllerSession.simulated(controller=controller, audit=audit) as session:
            runner = ReadOnlyCheckoutRunner(session)
            checkpoint = audit.checkpoint()
            results = runner.run_tests([1])
            span = audit.span(checkpoint)
        self.assertTrue(session.closed)
        with (
            patch.object(session, "read_register") as read,
            patch.object(session, "read_configuration_image") as backup,
            patch.object(session, "refresh_identity") as identify,
        ):
            report = runner.report(results, operator_id="bench-1", backup_reference="demo.json")
            data = report.to_dict()
            read.assert_not_called()
            backup.assert_not_called()
            identify.assert_not_called()
        self.assertEqual(audit.span(checkpoint), span)
        self.assertGreater(span.rx_bytes, 0)
        self.assertEqual(data["results"][0]["audit_span"], span.to_dict())
        self.assertEqual(data["source"], "simulated")
        self.assertEqual(data["operator_id"], "bench-1")
        self.assertEqual(data["backup_reference"], "demo.json")
        self.assertEqual(data["configuration_checksum"], "1234")
        self.assertEqual(data["configuration_backup_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertIsNotNone(datetime.fromisoformat(data["started_at"]).tzinfo)
        self.assertGreaterEqual(data["duration_seconds"], results[0].duration_seconds)
        self.assertGreaterEqual(results[0].duration_seconds, 0)
        self.assertFalse(report.passed)

    def test_standalone_nonverification_has_no_previous_backup(self):
        with ControllerSession.simulated(PROFILE) as session:
            runner = ReadOnlyCheckoutRunner(session)
            prior = runner.report([runner.run_test(1)])
            current = runner.report([runner.run_test(4)])
        self.assertIsNotNone(prior.configuration_backup_sha256)
        self.assertIsNone(current.configuration_backup_sha256)
        self.assertIsNone(current.configuration_checksum)
        self.assertIsNone(current.configuration_identity)
        self.assertIsNone(current.backup_reference)

    def test_runner_rejects_stale_results_even_if_checked_region_matches(self):
        controller = SimulatedController("fw206-format05")
        with ControllerSession.simulated(controller=controller) as session:
            runner = ReadOnlyCheckoutRunner(session)
            first = runner.run_test(2)
            # Format 05 checks through A9A. A change beyond it still changes the backup.
            controller.registers["A", 0xFF] ^= 1
            second, format_row = runner.run_tests([2, 3])
            old, new = first.observations, second.observations
            self.assertEqual(old["stored_checksum"], new["stored_checksum"])
            self.assertEqual(old["calculated_checksum"], new["calculated_checksum"])
            self.assertNotEqual(old["backup_sha256"], new["backup_sha256"])
            with self.assertRaises(ValueError):
                runner.report([first])
            with self.assertRaises(ValueError):
                build_checkout_report(session.profile, [first, format_row])
            offline = build_checkout_report(session.profile, [second, format_row])
            self.assertEqual(offline.counts["executed"], 2)
            self.assertEqual(offline.configuration_backup_sha256, new["backup_sha256"])
            self.assertIsNone(offline.configuration_identity)
            current = runner.report([second])
            self.assertEqual(current.configuration_backup_sha256, new["backup_sha256"])

    def test_skipped_outputs_and_absent_observations_never_pass(self):
        with ControllerSession.simulated(PROFILE) as session:
            runner = ReadOnlyCheckoutRunner(session)
            prior = runner.run_report([1])
            report = runner.run_report(
                [9, 17, 32, 35], observations={17: True, 35: False}, notes={17: "checked"}
            )
        self.assertTrue(prior.configuration_backup_sha256)
        self.assertIsNone(report.configuration_backup_sha256)
        self.assertEqual(report.results[16].observations["operator_note"], "checked")
        self.assertEqual(report.results[16].outcome, CheckoutOutcome.PASS)
        self.assertEqual(report.results[34].outcome, CheckoutOutcome.FAIL)
        self.assertEqual(report.results[8].outcome, CheckoutOutcome.NOT_RUN)
        self.assertEqual(report.results[31].outcome, CheckoutOutcome.NOT_RUN)
        self.assertEqual(report.counts["not_run"], 43)
        self.assertFalse(report.complete)

    def test_cancelled_batch_serializes_explicit_flags_and_skipped_rows(self):
        with ControllerSession.simulated(PROFILE) as session:
            report = ReadOnlyCheckoutRunner(session).run_report(
                [4, 35], observations={35: True}, cancel=lambda: True
            )
        data = json.loads(json.dumps(report.to_dict(), allow_nan=False))
        self.assertTrue(data["cancelled"])
        self.assertTrue(data["aborted"])
        self.assertFalse(data["complete"])
        self.assertFalse(data["passed"])
        self.assertTrue(data["results"][3]["cancelled"])
        self.assertEqual(data["results"][3]["outcome"], "indeterminate")
        self.assertEqual(data["results"][34]["outcome"], "not_run")
