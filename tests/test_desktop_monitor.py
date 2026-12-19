"""Exercise the monitor on Tk's main thread with a disposable simulator."""

import csv
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from openmaxfire.app.workspace import Workspace

try:
    import tkinter as tk
except ImportError:
    tk = None


@unittest.skipIf(tk is None, "Tk is not installed")
class MonitorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest(str(exc)) from exc
        from openmaxfire.app.desktop.main import style_window

        cls.addClassCleanup(cls.root.destroy)
        cls.root.geometry("842x464")
        style_window(cls.root)

    def setUp(self):
        from openmaxfire.app.desktop.monitor import MonitorPage

        directory = Path(self.enterContext(TemporaryDirectory()))
        self.workspace = self.enterContext(Workspace(directory, simulate=True))
        self.errors = []
        self.root.report_callback_exception = lambda *error: self.errors.append(error)
        self.calls = []
        self.paused = self.failed = False
        self.unit = "F"
        self.status = self.workspace.run("status")
        self.connection = self.status["connection"]
        self.history = []
        self.page = MonitorPage(self.root, self)
        self.addCleanup(self.page.destroy)
        self.page.pack(fill="both", expand=True)
        self.page.activate()
        self.page.tick(self.status)
        self.root.update()

    def tearDown(self):
        self.assertFalse(self.errors)

    def call(self, action, callback, on_error=None, **params):
        self.calls.append((action, params))
        callback(self.workspace.run(action, **params))

    def test_readings_profile_lights_units_filters_and_early_fallback(self):
        page = self.page
        for profile in ("2.02", "2.06", "2.70", "2.71"):
            with self.subTest(profile=profile):
                self.workspace.run("connect", profile=profile)
                self.status = self.workspace.run("status")
                self.connection = self.status["connection"]
                page.tick(self.status)
                page.select("telemetry")
                self.root.update()
                self.assertIn("°F", page.groups[1][0][1].cget("text"))
                self.assertEqual(page.groups[0][1][1].cget("text"), "4 / 4")
                if profile != "2.02":
                    self.assertNotEqual(page.lamps[0].cget("background"), page.lamps[7].cget("background"))
                page.select("readings")
                page.search.set("T08")
                self.assertTrue(page.readings.tree.get_children())
                page.search.set("unrecognized sensor name")
                self.assertFalse(page.readings.tree.get_children())
                page.search.set("")
                page.select("flue")
                self.root.update()
                if profile == "2.02":
                    self.assertTrue(page.early_note.winfo_ismapped())
                else:
                    self.assertEqual(len(page.flue_table.tree.get_children()), 16)
                    expected = "Low temperature count" if profile == "2.71" else "Sample timer"
                    self.assertEqual(page.flue_table.tree.item("7", "values")[0], expected)
        self.assertFalse(self.calls)

    def test_invalid_register_never_requests_io_and_diagnostics_are_explicit(self):
        page = self.page
        page.select("readings")
        page.address.delete(0, "end")
        page.address.insert(0, "CW02")
        page.read.invoke()
        self.assertFalse(self.calls)
        page.address.delete(0, "end")
        page.address.insert(0, "cr02")
        page.read.invoke()
        self.assertIn("CR02", page.byte.cget("text"))
        page.select("diagnostics")
        self.assertEqual(self.calls, [("read", {"unit": "C", "address": 2})])
        self.assertTrue(page.save_report.instate(["disabled"]))
        page.diagnose.invoke()
        self.assertEqual(self.calls[-1], ("diagnostics", {}))
        self.assertFalse(page.save_report.instate(["disabled"]))
        self.assertEqual(len(page.checks.tree.get_children()), 3)
        self.assertIn("3 of 3 checks passed", page.progress.cget("text"))
        self.assertTrue(page.sensors.tree.get_children())
        with patch("openmaxfire.app.desktop.monitor.save_file") as save:
            page.save_report.invoke()
            self.assertEqual(save.call_args.args[2]["backup_sha256"], page.report["backup_sha256"])

    def test_patch_check_is_explicit_and_replaces_the_previous_result(self):
        page = self.page
        page.select("diagnostics")
        page.tick(self.workspace.run("status"))
        self.assertFalse(self.calls)
        with patch("openmaxfire.app.workspace.detect_firmware_patch", side_effect=[
            {"status": "detected", "message": "Patch detected."},
            {"status": "timeout", "message": "Patch status unknown."},
        ]):
            page.check_patch.invoke()
            self.assertEqual(page.patch_result.cget("text"), "Patch detected.")
            page.check_patch.invoke()
            self.assertEqual(page.patch_result.cget("text"), "Patch status unknown.")
        self.assertEqual(self.calls, [("check-patch", {})] * 2)
        self.assertFalse(page.check_patch.instate(["disabled"]))
        self.assertTrue(page.save_report.instate(["disabled"]))

    def test_chart_inspection_keeps_sample_and_exports_missing_values_as_empty(self):
        page = self.page
        self.history = [{"time": float(i), "board_temperature_f": v}
                        for i, v in enumerate([12, None, 30])]
        page.select("graphs")
        page.scrub.set(1)
        self.history.append({"time": 3.0, "board_temperature_f": 42})
        page.tick(self.status)
        self.assertEqual(page.graph.marker, 1)
        self.assertEqual(page.graph.values, [12, None, 30, 42])
        with patch("openmaxfire.app.desktop.monitor.save_file") as save:
            page._save_series()
            rows = list(csv.reader(io.StringIO(save.call_args.args[2])))
            self.assertEqual(rows[0], ["observed_utc", "board_temperature_f"])
            self.assertEqual([r[1] for r in rows[1:]], ["12", "", "30", "42"])

    def test_alarm_and_flue_evidence_are_exported_without_extra_polls(self):
        page = self.page
        self.workspace.run("demo", door_open=True)
        page.tick(self.workspace.run("status"))
        page.select("faults")
        self.assertIn("Open", page.switches.cget("text"))
        with patch("openmaxfire.app.desktop.monitor.save_file") as save:
            page._save_faults()
            event = save.call_args.args[2]
            self.assertTrue(event["switches"]["firebox_door_open"])
            self.assertTrue(event["events"])
            page._save_flue()
            data = save.call_args.args[2]
            self.assertEqual(len(data["normal_history"]), 8)
            self.assertEqual(len(data["fields"]), 16)
            self.assertTrue(data["diagnostic_bytes"])
        self.paused = True
        page.stale()
        self.assertIn("paused", page.notice.cget("text"))
        self.assertFalse(self.calls)
