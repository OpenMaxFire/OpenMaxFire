"""Native Checkout controls on a disposable simulated session, if Tk is available."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from openmaxfire.app.workspace import Workspace

try:
    import tkinter as tk
    from tkinter import ttk
except ImportError:
    tk = None


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


@unittest.skipIf(tk is None, "Tk is unavailable")
class CheckoutPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest(str(exc)) from exc
        cls.addClassCleanup(cls.root.destroy)
        cls.root.geometry("842x464")
        ttk.Style(cls.root).theme_use("clam")

    def setUp(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        self.workspace = self.enterContext(Workspace(directory))
        self.connection = self.workspace.run("connect", profile="2.71")["connection"]
        self.simulated = self.connected = True
        self.status = self.workspace.run("status")
        self.paused = self.failed = False
        self.unit = "F"
        self.requests = []
        self.errors = []
        self.root.report_callback_exception = lambda *exc: self.errors.append(exc)
        self.open_page()

    def open_page(self):
        from openmaxfire.app.desktop.checkout import CheckoutPage

        self.page = CheckoutPage(self.root, self)
        self.page.pack(fill="both", expand=True)
        self.addCleanup(self.page.destroy)
        self.page.activate()
        self.root.update()

    def tearDown(self):
        self.assertFalse(self.errors)

    def call(self, action, callback, on_error=None, **params):
        self.requests.append(params)
        callback(self.workspace.run(action, **params))

    def note(self, text):
        self.last_note = text

    def click(self, text):
        parent = self.root.grab_current() or self.page
        buttons = [w for w in descendants(parent) if isinstance(w, ttk.Button) and w.cget("text") == text]
        self.assertEqual(len(buttons), 1, text)
        self.assertFalse(buttons[0].instate(["disabled"]), text)
        buttons[0].invoke()
        self.root.update()
        self.assertFalse(self.errors)

    def test_guide_examples_resume_and_report(self):
        self.assertEqual(len(self.page.visible), 45)
        self.assertTrue(self.page.reset.winfo_ismapped())
        self.page.operator.set("MQ")
        self.click("Start guide")
        self.assertEqual(self.page.data["counts"]["executed"], 3)
        self.click("Next")
        self.click("Skip")
        self.click("Back")
        self.click("Try example")
        self.click("Pause guide")
        self.click("Continue guide")
        self.assertIn("5 of 45", self.root.grab_current().title())
        for number in range(5, 38):
            self.click("Try example")
            self.assertEqual(self.page.data["rows"][number - 1]["source"], "synthetic")
        self.click("Simulate all eight")
        self.click("Finish")
        with patch("openmaxfire.app.desktop.checkout.show_text") as preview:
            self.click("View report")
            report = preview.call_args.args[2]
            self.assertIn("45 passed", report)
            self.assertIn("Operator   MQ", report)
            self.assertIn("Fan Levels  A", report)
            self.assertIn("Fan Levels  B", report)

    def test_individual_observations_timed_data_filters_and_demo(self):
        self.page.query.set("burn position")
        self.click("Open check")
        self.click("No")
        self.click("Close")
        self.assertEqual(self.page.data["rows"][16]["outcome"], "fail")
        self.click("Clear filters")
        self.page.outcome.set("Failed")
        self.assertEqual(len(self.page.visible), 1)
        self.click("Clear filters")
        self.page.select(18)
        self.click("Open check")
        modal = self.root.grab_current()
        byte, note = [w for w in descendants(modal) if isinstance(w, ttk.Entry)]
        byte.insert(0, "4")
        note.insert(0, "Recorded")
        next(w for w in descendants(modal) if isinstance(w, ttk.Checkbutton)).invoke()
        self.click("Yes")
        self.click("Close")
        self.assertEqual(self.page.data["rows"][17]["outcome"], "pass")
        self.page.select(43)
        self.click("Open check")
        with patch("openmaxfire.app.desktop.checkout.open_file",
                   return_value='[{"elapsed_ms":510,"register":"CR06","value":1,"fresh":true}]'):
            self.click("Load trace...")
        self.click("Grade trace")
        self.assertEqual([r["outcome"] for r in self.page.data["rows"][42:44]], ["pass", "fail"])
        self.click("Close")
        with patch("tkinter.messagebox.askokcancel", return_value=True):
            self.click("Full simulation")
            self.assertEqual(self.page.data["counts"]["executed"], 45)
            with patch("openmaxfire.app.desktop.checkout.save_file") as save:
                self.click("Save JSON")
                self.assertEqual(save.call_args.args[2]["source"], "synthetic")
            self.click("Reset")
        self.assertEqual(self.page.data["counts"]["executed"], 0)

    def test_disconnected_session_retains_inspection_and_export_only(self):
        with patch("tkinter.messagebox.askokcancel", return_value=True):
            self.click("Read inputs")
        self.assertTrue(self.page.data["counts"]["executed"])
        previous = self.page.data["report"]
        self.page.pack_forget()
        self.connection = self.workspace.run("disconnect")["connection"]
        self.connected = self.simulated = False
        self.open_page()
        for button in (self.page.guide, self.page.auto, self.page.read):
            self.assertTrue(button.instate(["disabled"]))
        self.assertIsNone(self.page.demo)
        self.click("Open check")
        self.click("Close")
        with patch("openmaxfire.app.desktop.checkout.save_file") as save:
            self.click("Save JSON")
            self.assertEqual(save.call_args.args[2], previous)
        self.assertFalse(any(p.get("apply") for p in self.requests))
