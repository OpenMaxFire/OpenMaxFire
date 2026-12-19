"""Local activity records are deliberately independent of serial traffic logs."""
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from openmaxfire.app import activity
from openmaxfire.app.workspace import Workspace
from openmaxfire.j3_service import J3TransferError


class ActivityTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.root / "logs" / "activity.jsonl"
        self.app = self.enterContext(Workspace(self.root, simulate=True))

    def events(self):
        return [json.loads(line) for line in self.path.read_text().splitlines()]

    def test_activity_redacts_requests_and_records_rejections(self):
        self.app.run("status")
        self.app.run("control", command="up", apply=True)
        with self.assertRaises(ValueError):
            self.app.run("do not log this secret")
        with self.assertRaises(ValueError):
            self.app.run("service-flash", token="top-secret", confirm="private",
                         expected_session_id="stale-session", ack=True)
        status, control, unknown, start, rejected = self.events()
        self.assertEqual(status["action"], "status")
        self.assertEqual((control["command"], control["control_result"]), ("up", "verified"))
        self.assertEqual(unknown["action"], "unknown")
        self.assertEqual(start["id"], rejected["id"])
        self.assertEqual((start["outcome"], rejected["outcome"]), ("started", "rejected"))
        self.assertEqual(rejected["error_type"], "ValueError")
        self.assertGreaterEqual(rejected["duration_ms"], 0)
        for value in ("secret", "private", "token", "confirm", "stale-session", str(self.root),
                      "telemetry_bytes", "snapshot"):
            self.assertNotIn(value, self.path.read_text())
        if os.name == "posix":
            self.assertEqual(self.path.stat().st_mode & 0o077, 0)

    def test_service_records_link_backup_intent_and_verification(self):
        backup = self.app.run("service-backup")
        folder = Path(backup["backup_path"])
        plan = self.app.run("service-plan", route="j5", operation="bootloader", loader="omf11")["plan"]
        self.app.run("service-flash", token=plan["token"], confirm=plan["confirm"], ack=True)
        _, saved, _, preview, start, result = self.events()
        link = sha256((folder / "manifest.json").read_bytes()).hexdigest()[:16]
        for event in (saved, preview, start, result):
            self.assertEqual(event["manifest_id"], link)
        self.assertEqual(start["id"], result["id"])
        self.assertEqual(result["route"], "j5")
        self.assertEqual(result["operation"], "bootloader")
        self.assertEqual(result["target_version"], "2.06")
        self.assertEqual(result["target_loader"], "omf11")
        self.assertTrue(result["verified"])
        for secret in (backup["backup_path"], plan["token"], plan["confirm"]):
            self.assertNotIn(secret, self.path.read_text())
        self.assertTrue(list(folder.glob("intent-*.json")))
        self.assertTrue(list(folder.glob("result-*.json")))
        self.app.run("service-backup", kind="program")
        readback = self.events()[-1]
        self.assertEqual(readback["backup_kind"], "program")
        self.assertEqual(readback["program_words_compared"], 8192)
        self.assertTrue(readback["settings_paired"])
        self.assertNotEqual(link, readback["manifest_id"])

    def test_transfer_error_keeps_counts_and_drops_messages(self):
        failure = J3TransferError("omf11", "word 0x0400", 256, "private-message")
        wrapped = OSError("private-path")
        wrapped.__cause__ = failure
        with patch.object(self.app, "_dispatch", side_effect=wrapped), self.assertRaises(OSError):
            self.app.run("service-flash")
        record = self.events()[-1]
        self.assertEqual(record["outcome"], "failed")
        self.assertEqual((record["blocks_acknowledged"], record["step"]), (256, "word 0x0400"))
        self.assertNotIn("private", self.path.read_text())

    def test_ipe_failure_records_exit_code_and_stage_without_output(self):
        from openmaxfire.programmer import IpecmdFailure

        failure = IpecmdFailure("read", 2, "Error: private-message", None)
        wrapped = OSError("private-path")
        wrapped.__cause__ = failure
        for err in (failure, wrapped):
            with patch.object(self.app, "_dispatch", side_effect=err), self.assertRaises(type(err)):
                self.app.run("service-open")
            record = self.events()[-1]
            self.assertEqual(record["outcome"], "failed")
            self.assertEqual((record["ipecmd_operation"], record["ipecmd_exit"]), ("read", 2))
        self.assertNotIn("private", self.path.read_text())

    def test_rotation_keeps_only_three_parseable_logs(self):
        with patch.object(activity, "_LIMIT", 500):
            for _ in range(9):
                self.app.run("info")
        files = list(self.path.parent.iterdir())
        self.assertCountEqual([p.name for p in files], ["activity.jsonl", "activity.1.jsonl", "activity.2.jsonl"])
        for path in files:
            self.assertTrue(path.stat().st_size <= 500)
            for line in path.read_text().splitlines():
                self.assertEqual(json.loads(line)["action"], "info")

    def test_log_failure_preserves_original_results(self):
        self.path.parent.write_text("not a folder")
        with self.assertLogs(activity.__name__, level="WARNING") as warnings:
            self.assertTrue(self.app.run("info")["connection"]["connected"])
            with self.assertRaisesRegex(ValueError, "Unknown workspace action"):
                self.app.run("secret")
        self.assertEqual(len(warnings.output), 2)
        self.assertNotIn(str(self.root), str(warnings.output))
