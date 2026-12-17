"""Exercise offline Checkout reconstruction with independent physical captures."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

from openmaxfire import CheckoutOutcome, CheckoutReport, replay_capture


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "replay_checkout.py"


class FrameCallbackTests(unittest.TestCase):
    def test_only_parsed_rx_frames_precede_their_own_snapshots(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "traffic.jsonl"
            events = [
                ("tx", b"AR00"),
                ("rx", b"AR0"),
                ("rx", b"0ef\ninvalid\nCR0900\nT0300\nAR01"),
            ]
            path.write_text("".join(
                json.dumps({"event": "traffic", "direction": d, "data_hex": data.hex()})
                + "\n" for d, data in events
            ), encoding="utf-8")
            seen = []
            replay = replay_capture(
                path, on_frame=lambda frame: seen.append(frame.raw),
                on_snapshot=lambda sample: seen.append(sample.controller_registers.get(9)),
            )
        self.assertEqual(seen, [b"AR00ef", None, b"CR0900", 0, b"T0300", 0])
        self.assertEqual(replay.parsed_frames, 3)
        self.assertEqual(replay.malformed_lines, 1)
        self.assertEqual(replay.trailing_bytes, b"AR01")


class ReplayCheckoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.example = runpy.run_path(str(EXAMPLE))
        cls.early, cls.fan, cls.later, cls.switches, cls.repaired = cls.example["reports"]()

    def assert_outcomes(self, report, expected):
        self.assertIsInstance(report, CheckoutReport)
        self.assertFalse(report.complete)
        self.assertFalse(report.passed)
        self.assertEqual(report.source, "replay")
        self.assertEqual([r.test_number for r in report.results], list(range(1, 46)))
        for result in report.results:
            outcome = expected.get(result.test_number, CheckoutOutcome.NOT_RUN)
            self.assertIs(result.outcome, outcome, result.test_number)
            if outcome is not CheckoutOutcome.NOT_RUN:
                self.assertEqual(result.source, "replay")
                self.assertTrue((ROOT / result.observations["recording"]).is_file())

    def test_202_backup_valid_without_any_trim_claim(self):
        self.assert_outcomes(self.early, {n: CheckoutOutcome.PASS for n in (1, 2, 3)})
        self.assertEqual(self.early.profile_key, "fw202-format04")
        self.assertEqual(self.early.configuration_backup_sha256,
                         "5ceb73151c785a4561f37abe5f379bd1f94d3b6833fc83636453d82124174f0e")
        self.assertTrue(self.early.backup_reference.endswith("fw202-backup-2.jsonl"))

    def test_202_fan_record_preserves_evidence_without_a_paired_host(self):
        self.assert_outcomes(self.fan, {26: CheckoutOutcome.INDETERMINATE})
        observed = self.fan.results[25].observations
        self.assertEqual(observed["CR09"], 0)
        self.assertTrue(observed["position_confirmed"])
        self.assertTrue(observed["in_vendor_range"])
        self.assertTrue(observed["recording"].endswith("/CR09.jsonl"))
        self.assertIsNone(self.fan.identity)
        self.assertFalse(self.fan.configuration_backup_sha256)
        self.assertFalse(self.fan.backup_reference)

    def test_206_read_succeeded_despite_bad_checksum(self):
        self.assert_outcomes(self.later, {
            1: CheckoutOutcome.PASS, 2: CheckoutOutcome.FAIL, 3: CheckoutOutcome.PASS,
        })
        self.assertEqual(self.later.profile_key, "fw206-format05")
        self.assertEqual(self.later.configuration_backup_sha256,
                         "c1b8da891e94357f1d3bb23004d44aa663943f1d28fb734bef56dfa3e5bd0cfd")
        self.assertIn("initial-identification/eeprom-01-traffic.jsonl", self.later.backup_reference)

    def test_read_only_sample_cannot_stand_in_for_backup(self):
        with self.assertRaisesRegex(ValueError, "backup"):
            self.example["backup_report"](self.example["EARLY"] / "CR09.jsonl")

    def test_truncated_backup_cannot_borrow_missing_bytes(self):
        original = self.example["EARLY"] / "fw202-backup-2.jsonl"
        with tempfile.TemporaryDirectory() as tmp:
            partial = Path(tmp) / original.name
            with original.open(encoding="utf-8") as source, partial.open("w", encoding="utf-8") as out:
                for line in source:
                    if json.loads(line).get("data_ascii") == "ARFF":
                        break
                    out.write(line)
            with self.assertRaisesRegex(ValueError, "missing AFF"):
                self.example["backup_report"](partial)

    def test_measured_switch_transitions_and_restoration(self):
        self.assert_outcomes(self.switches, {
            n: CheckoutOutcome.PASS for n in (11, 12, 13, 14, 33, 34, 36, 37)
        })
        for n, count in ((11, 24), (13, 21), (33, 7), (37, 24)):
            observed = self.switches.results[n - 1].observations
            self.assertTrue(observed["baseline_restored"])
            self.assertEqual(observed["matches"], count)
        self.assertIsNone(self.switches.configuration_backup_sha256)

    def test_latest_isolated_cable_backup_does_not_inherit_previous_failure(self):
        self.assert_outcomes(self.repaired, {n: CheckoutOutcome.PASS for n in (1, 2, 3)})
        self.assertEqual(self.repaired.configuration_checksum, "576B")
        self.assertNotEqual(self.later.configuration_backup_sha256,
                            self.repaired.configuration_backup_sha256)

    def test_known_backups_replay_and_damaged_record_is_rejected(self):
        initial = self.example["LATER"]
        early = self.example["EARLY"]
        root = self.example["LIVE"]
        repair = initial.parent / "checksum-repair"
        isolated = root / "2026-09-09-isolated-cable"
        fixtures = {
            "EFCE": (
                early / "fw202-backup-2.jsonl", early / "fw202-backup-3.jsonl",
                root / "2026-08-30-fw202-compatibility/captures/baseline-backup-traffic.jsonl",
            ),
            "D168": (
                initial / "eeprom-01-traffic.jsonl", initial / "eeprom-02-traffic.jsonl",
                repair / "prewrite-eeprom-traffic.jsonl",
            ),
            "576B": (
                repair / "postwrite-eeprom-02-traffic.jsonl",
                repair / "post-coldboot-eeprom-traffic.jsonl",
                isolated / "eeprom-01-traffic.jsonl", isolated / "eeprom-02-traffic.jsonl",
            ),
        }
        for stored, paths in fixtures.items():
            for path in paths:
                with self.subTest(path=path):
                    report = self.example["backup_report"](path)
                    self.assertEqual(report.configuration_checksum, stored)
                    expected = CheckoutOutcome.FAIL if stored == "D168" else CheckoutOutcome.PASS
                    self.assertEqual(report.results[1].outcome, expected)
        with self.assertRaisesRegex(ValueError, "intact backup"):
            self.example["backup_report"](repair / "postwrite-eeprom-traffic.jsonl")

    def test_summary_and_full_json(self):
        def invoke(*args):
            with patch("sys.argv", [str(EXAMPLE), *args]), redirect_stdout(StringIO()) as stream:
                runpy.run_path(str(EXAMPLE), run_name="__main__")
            return stream.getvalue()

        text = invoke()
        self.assertIn("44 tests NOT_RUN", text)
        self.assertEqual(text.count("42 tests NOT_RUN"), 3)
        self.assertIn("stored EFCE, calculated EFCE", text)
        self.assertIn("stored D168, calculated 576B", text)
        self.assertIn("CR09=00", text)
        self.assertIn("FAIL", text)
        self.assertIn("INDETERMINATE", text)
        self.assertEqual(json.loads(invoke("--json")), [
            report.to_dict() for report in (self.early, self.fan, self.later, self.switches, self.repaired)
        ])
