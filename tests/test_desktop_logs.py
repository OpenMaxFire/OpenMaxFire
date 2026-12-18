"""Opt-in tests of native log controls using the in-process simulator."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from openmaxfire.app.workspace import Workspace


@unittest.skipUnless(os.environ.get("OPENMAXFIRE_TK_TESTS") == "1", "Needs a Tk test display")
class DesktopLogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import tkinter as tk
        except ImportError as exc:
            raise unittest.SkipTest("Tk not installed") from exc
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest(str(exc)) from exc
        cls.addClassCleanup(cls.root.destroy)
        cls.root.geometry("842x464")

    def setUp(self):
        from openmaxfire.app.desktop import logs

        self.workspace = self.enterContext(Workspace(Path(self.enterContext(TemporaryDirectory()))))
        self.simulated = self.connected = True
        self.failed = self.paused = False
        self.unit = "C"
        self.errors = []
        self.root.report_callback_exception = lambda *error: self.errors.append(error)
        self.save = self.enterContext(patch.object(logs, "save_file", return_value=True))
        self.open = self.enterContext(patch.object(logs, "open_file"))
        self.show = self.enterContext(patch.object(logs, "show_text"))
        self.error = self.enterContext(patch.object(logs.messagebox, "showerror"))

    def create(self, profile):
        from openmaxfire.app.desktop.logs import LogsPage

        self.connection = self.workspace.run("connect", profile=profile)["connection"]
        self.log = self.workspace.run("log", operation="status")
        self.history = []
        self.page = LogsPage(self.root, self)
        self.page.pack(fill="both", expand=True)
        self.addCleanup(self.page.destroy)
        self.page.activate()
        self.refresh()
        self.root.update()
        return self.page

    def tearDown(self):
        self.assertFalse(self.errors)

    def call(self, action, callback, on_error=None, **params):
        try:
            data = self.workspace.run(action, **params)
        except ValueError as exc:
            on_error(str(exc))
        else:
            callback(data)

    def refresh(self):
        self.status = self.workspace.run("status")
        self.log = self.status["log"]
        self.history.append(dict(self.status["snapshot"]["telemetry"], time=len(self.history)))
        self.page.tick(self.status)

    def note(self, text):
        self.last_note = text

    def test_stop_save_review_and_invalid_import(self):
        page = self.create("2.71")
        page.preset.set("BixCheck")
        page.preset.event_generate("<<ComboboxSelected>>")
        self.root.update()
        page.start.invoke()
        self.assertIn("flue_log_fields.recent_sample_raw", self.log["fields"])
        self.assertTrue(page.custom.instate(["disabled"]))
        page.start.invoke()
        self.refresh()
        self.assertEqual(self.log["rows"], 1)
        page.start.invoke()
        self.refresh()
        page.view.invoke()
        self.assertEqual(page.review[2]["rows"], 2)
        page.plot.previous.invoke()
        self.assertEqual(page.plot.position, 0)
        page.finish.invoke()
        self.assertEqual(self.log["state"], "stopped")
        _, name, text = self.save.call_args.args
        self.assertTrue(name.endswith(".csv"))
        self.assertIn("ash_estimate.log_value", text)
        page.live.invoke()
        self.assertIsNone(page.review)
        self.open.return_value = "Temp C,TC Points,\n26,3,\n27,5,\n"
        page.open.invoke()
        page.plot.metric.current(1)
        page.plot.metric.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual(page.review[2]["summary"]["average"], 4)
        self.open.return_value = "garbage"
        page.open.invoke()
        self.error.assert_called_once()
        self.assertEqual(page.review[2]["field"], "TC Points")
        self.assertEqual(self.log["rows"], 2)

    def test_traffic_replay_and_export_do_not_touch_session(self):
        page = self.create("2.02")
        self.assertNotIn("bixcheck", page.preset_keys)
        checkpoint = self.workspace.session.audit.checkpoint()
        page.tabs.select(page.replay)
        page.replay_current.invoke()
        self.assertGreater(page.report["parsed_frames"], 0)
        page.history.previous.invoke()
        page.replay_summary.invoke()
        page.replay_readings.invoke()
        page.audit_info.invoke()
        self.assertEqual(self.show.call_count, 3)
        page.audit_save.invoke()
        self.open.return_value = self.save.call_args.args[2]
        page.replay_clear.invoke()
        self.assertIsNone(page.report)
        page.replay_open.invoke()
        page.replay_save.invoke()
        report = self.save.call_args.args[2]
        self.assertTrue(report["history"])
        self.assertNotIn("connection", report)
        self.assertEqual(self.workspace.session.audit.checkpoint(), checkpoint)

    def test_choose_reorder_and_preserve_unsaved_columns(self):
        from openmaxfire.app.desktop import logs

        page = self.create("2.70")
        chooser = logs._Columns(page, page.catalog["available_fields"], [], [], page._set_fields)
        chooser.search.set("heat level")
        chooser.left.selection_set(chooser.matches.index("current_heat_level"))
        chooser.left.selection_set(chooser.matches.index("target_heat_level"))
        chooser.add()
        chooser.right.selection_set(1)
        chooser.move(-1)
        chooser.confirm.invoke()
        page.start.invoke()
        page.stop.invoke()
        self.assertEqual(self.log["fields"], ["target_heat_level", "current_heat_level"])
        with patch.object(logs.messagebox, "askokcancel", return_value=False) as prompt:
            page.start.invoke()
        prompt.assert_called_once()
        self.assertEqual(self.log["state"], "stopped")
        self.assertEqual(self.log["rows"], 1)
