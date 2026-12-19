"""Native configuration workflows against a disposable simulator, no real controller."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from openmaxfire.app.workspace import Workspace

try:
    import tkinter as tk
    from tkinter import ttk
except ImportError:
    tk = None
else:
    from openmaxfire.app.desktop import fuel


class _App:
    simulated = connected = True
    failed = paused = False

    def __init__(self, root, workspace):
        self.root = root
        self.work = workspace
        self.connection = self.work.run("info")["connection"]
        self.pages = {}
        self.messages = []

    def call(self, action, callback, on_error=None, **params):
        callback(self.work.run(action, **params))

    def settings_changed(self):
        for page in self.pages.values():
            page.invalidate()
            page.activate()

    def note(self, text):
        self.messages.append(text)


@unittest.skipIf(tk is None, "Tk not installed")
class NativeFuelTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.root.destroy)
        self.root.geometry("842x464")
        self.errors = []
        self.root.report_callback_exception = lambda *args: self.errors.append(args)
        self.addCleanup(self.assertEqual, self.errors, [])
        ttk.Style(self.root).theme_use("clam")
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.work = self.enterContext(Workspace(Path(directory), simulate=True))
        self.app = _App(self.root, self.work)
        self.settings = self.app.pages["settings"] = fuel.SettingsPage(self.root, self.app)
        self.backups = self.app.pages["backups"] = fuel.BackupsPage(self.root, self.app)
        self.settings.pack(fill="both", expand=True)
        self.settings.activate()
        self.root.update()

    def _button(self, text, parent=None):
        parent = parent or self.root
        for child in parent.winfo_children():
            if isinstance(child, ttk.Button) and child.cget("text") == text:
                return child
            button = self._button(text, child)
            if button is not None:
                return button

    def _apply(self):
        self.root.update()
        self._button("Apply to simulator").invoke()
        self.root.update()
        self._button("Done").invoke()
        self.root.update()

    def test_edit_one_then_verify_restore_and_report_comparison(self):
        backup = self.work.run("backup")["document"]
        report = self.work.run("report")["text"]
        first, other = "fuel_b.fan.level_2", "fuel_a.startup_fan"
        settings = self.settings
        settings.variables[other].set("125")
        settings.focus_level("B", 2)
        self.root.update()
        settings.variables[first].set("106")
        settings._select(first)
        settings.one.invoke()
        self._apply()
        self.assertEqual(settings.draft, {other: "125"})
        self.assertEqual(settings.fields[first]["value"], 106)
        settings.pack_forget()
        self.backups.pack(fill="both", expand=True)
        self.backups.activate()
        self.root.update()
        with patch.object(fuel, "open_file", return_value=report):
            self.backups.compare.invoke()
        self.assertIn(first, self.backups.comparison["differences"])
        with patch.object(fuel, "open_file", return_value=json.dumps(backup)):
            self.backups.restore.invoke()
        self._apply()
        self.assertEqual(self.work.run("settings")["sha256"], backup["raw_sha256"])
        self.assertEqual(settings.draft, {other: "125"})
        self.assertIsNone(self.backups.comparison)

    def test_invalid_input_and_draft_across_banks(self):
        page = self.settings
        field = "fuel_a.feed.level_1"
        page.variables[field].set("bad")
        page.focus_level("B", 8)
        self.assertIn(field, page.invalid)
        self.assertTrue(page.review.instate(["disabled"]))
        page.focus_level("A", 1)
        self.assertEqual(page.variables[field].get(), "bad")
        page.reset.invoke()
        self.assertFalse(page.draft)
        page.variables[field].set("117")
        page._read()
        self.assertEqual(page.draft[field], "117")
        self.assertTrue(page.review.instate(["!disabled"]))

    def test_read_only_review_has_no_apply_button(self):
        self.app.simulated = False
        self.settings.variables["fuel_a.feed.level_1"].set("117")
        self.settings.review.invoke()
        self.root.update()
        self.assertIsNone(self._button("Apply to simulator"))
        self.assertIsNotNone(self._button("Close"))

    def test_accessible_level_steps_and_option_fields_all_profiles(self):
        for profile, count in (("2.02", 29), ("2.06", 35), ("2.70", 41), ("2.71", 41)):
            with self.subTest(firmware=profile):
                self.app.connection = self.work.run("connect", profile=profile)["connection"]
                page = fuel.SettingsPage(self.root, self.app)
                page.focus_level("B", 8)
                page.activate()
                self.root.update()
                self.assertEqual(page.level.get(), 8)
                self.assertEqual(page.bank.get(), "B")
                self.assertEqual(len([f for f in page.bank_fields if f["editable"]]), count)
                self.assertTrue(all(f["name"] in page.controls for f in page.bank_fields))
                name = "fuel_b.feed.level_8"
                minus, plus = page.steppers[name]
                plus.invoke()
                self.assertEqual(int(page.draft[name]), page.fields[name]["value"] + 1)
                minus.invoke()
                self.assertEqual(page.draft, {})
                page.variables[name].set("255")
                self.assertTrue(plus.instate(["disabled"]))
                page.destroy()

    def test_interrupted_change_recovers_from_original_record(self):
        original = self.work.run("settings")
        result = self.work.run("edit", edits={"fuel_a.feed.level_3": 12}, apply=True)
        # Simulate interruption between the field and checksum updates.
        high, low = bytes.fromhex(original["checksum"]["stored"])
        self.work._demo.registers["A", 0] = high
        self.work._demo.registers["A", 1] = low
        self.backups.activate()
        self.assertFalse(self.backups.data["checksum"]["valid"])
        with patch.object(fuel.messagebox, "askokcancel", return_value=True), patch.object(
            fuel, "open_file", return_value=json.dumps(result["backup_document"]),
        ):
            self.backups.recover.invoke()
        self._apply()
        self.assertEqual(self.backups.data["sha256"], original["sha256"])

    def test_checksum_repair_needs_independent_confirmation(self):
        original = self.work.run("settings")
        self.work._demo.registers["A", 1] ^= 1
        self.backups.activate()
        self.backups.check.invoke()
        self.root.update()
        apply = self._button("Apply to simulator")
        self.assertTrue(apply.instate(["disabled"]))
        check = next(w for w in apply.master.master.winfo_children() if isinstance(w, ttk.Checkbutton))
        check.invoke()
        self.assertTrue(apply.instate(["!disabled"]))
        self._apply()
        self.assertEqual(self.backups.data["sha256"], original["sha256"])
