"""Fuel calculator UI checks using an in-memory stove and an optional Tk display."""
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
class PresetsTests(unittest.TestCase):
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
        self.workspace = self.enterContext(Workspace())
        self.requests = []
        self.simulated = self.connected = True

    def call(self, action, callback, on_error=None, **params):
        self.requests.append(params)
        self.assertNotIn("apply", params)
        callback(self.workspace.run(action, **params))

    def page(self, version):
        from openmaxfire.app.desktop.presets import PresetsPage

        self.connection = self.workspace.run("connect", profile=version)["connection"]
        page = PresetsPage(self.root, self)
        page.pack(fill="both", expand=True)
        self.addCleanup(page.destroy)
        page.activate()
        self.root.update()
        return page

    def choose(self, page, key, value):
        combo = page.inputs[key]
        combo.current(value)
        combo.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertFalse(page.table.tree.get_children())
        self.assertTrue(page.reviews["both"].instate(["disabled"]))

    def test_form_and_review_use_only_calculated_choices_and_original_image(self):
        page = self.page("2.71")
        self.assertEqual(page.inputs["fuel_b"]["values"][2], "Wheat")
        self.choose(page, "model", 1)
        self.assertEqual(page.inputs["fan_curve"].current(), 1)
        self.choose(page, "fuel_a", 2)
        self.choose(page, "fuel_b", 0)
        self.choose(page, "altitude", 2)
        page.calculate.invoke()
        self.assertEqual(len(page.table.tree.get_children()), 8)
        self.assertEqual(page.table.tree.item("0", "values"), ("1", "172", "120", "30", "150", "80", "18"))
        source = self.workspace.run("settings")["sha256"]
        with patch("openmaxfire.app.desktop.presets.review_change") as review:
            for bank in ("A", "B", "both"):
                page.reviews[bank].invoke()
                params = review.call_args.args[-1]
                self.assertEqual(params, {"model": 1, "fan_curve": 1, "altitude": 2, "fuel_a": 2,
                                          "fuel_b": 0, "bank": bank, "source_sha256": source})
        self.choose(page, "feed_wheel", 1)
        page.calculate.invoke()
        self.assertTrue(all(btn.instate(["disabled"]) for btn in page.reviews.values()))
        self.assertEqual(self.workspace.run("settings")["sha256"], source)

    def test_setup_and_details_are_separate_from_fuel_plans(self):
        for version in ("2.06", "2.70"):
            with self.subTest(version=version), patch("openmaxfire.app.desktop.presets.show_text") as show:
                page = self.page(version)
                self.assertEqual(page.inputs["fuel_b"]["values"][2], "2% ash Biomass")
                page.details.invoke()
                self.assertIn("Fuel A", show.call_args.args[2])
                page.setup.invoke()
                win = page.grab_current()
                entries = [widget for widget in descendants(win) if isinstance(widget, ttk.Entry)]
                preview = next(widget for widget in descendants(win)
                               if isinstance(widget, ttk.Button) and widget["text"] == "Preview setup")
                entries[0].insert(0, "02292025")
                preview.invoke()
                self.assertTrue(win.winfo_exists())
                entries[0].delete(0, "end")
                entries[0].insert(0, "02292024")
                entries[1].insert(0, "TEST")
                preview.invoke()
                self.assertNotIn("bank", self.requests[-1])
                self.assertEqual(self.requests[-1]["serial_number"], "TEST")
                self.assertIn("Validation passed", show.call_args.args[2])
                self.assertIn("Format preview", show.call_args.args[2])
                page.destroy()

    def test_unpaired_does_not_request_quickcal(self):
        self.page("2.02")
        self.assertEqual(self.requests, [])

    def test_invalidation_ignores_late_results(self):
        page = self.page("2.06")
        with patch.object(self, "call") as pending:
            page.calculate.invoke()
            page.invalidate()
            pending.call_args.args[1](self.workspace.run("calibration"))
        self.assertFalse(page.table.tree.get_children())
        page.activate()
        self.assertEqual(len(page.table.tree.get_children()), 8)
