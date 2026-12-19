"""Native file workflow. Use only temporary files and synthetic inputs."""
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from openmaxfire import service_images
from openmaxfire.app.workspace import Workspace

try:
    import tkinter as tk
except ImportError:
    tk = None


@unittest.skipIf(tk is None, "Tk unavailable")
class OfflineDesktopTests(unittest.TestCase):
    def setUp(self):
        from openmaxfire.app.desktop.image_builder import ImageBuilderWindow
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.errors = []
        self.root.report_callback_exception = lambda _, exc, tb: self.errors.append(exc)
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        for name in ("app.workspace.list_serial_ports", "app.workspace.SerialTransport",
                     "app.service.Pickit3", "programmer.pickit_dependency", "programmer.find_ipecmd"):
            self.enterContext(patch("openmaxfire." + name, side_effect=AssertionError("No hardware discovery")))
        ws = self.enterContext(Workspace(self.folder, auto_connect=False))
        self.run_action = self.enterContext(patch.object(ws, "run", wraps=ws.run))
        self.ui = ImageBuilderWindow(self.root, ws)
        self.addCleanup(self.ui.shutdown)
        self.run_action.assert_not_called()
        self.file = self.folder / "backup.hex"
        self.raw = service_images.compose_loader(service_images.demo_image("2.02"), "omf1", simulated=True)
        self.file.write_bytes(self.raw)

    def invoke(self, button, path=None):
        self.assertTrue(button.instate(["!disabled"]), button["text"])
        with patch("tkinter.filedialog.askopenfilename", return_value=str(path) if path else ""):
            button.invoke()
        deadline = time.monotonic() + 12
        while True:
            self.root.update()
            if self.errors:
                raise self.errors[0]
            if not self.ui.busy:
                return
            if time.monotonic() > deadline:
                self.fail("Image operation timed out")
            time.sleep(.01)

    def select(self, field, text):
        field.set(text)
        field.event_generate("<<ComboboxSelected>>")
        self.root.update()

    def text(self):
        return self.ui.text.get("1.0", "end")

    def test_standalone_launch_avoids_connection_and_discovery(self):
        from openmaxfire.app.cli import main

        def check(window):
            window.withdraw()
            self.assertIn("Image builder", window.title())
            window.update()

        with patch.object(tk.Tk, "mainloop", check), patch.object(Workspace, "run", side_effect=AssertionError):
            self.assertEqual(main(["--directory", str(self.folder), "image", "desktop"]), 0)

    def test_disconnected_desktop_entry_points(self):
        from openmaxfire.app.desktop.main import Desktop
        from tkinter import ttk
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        app = Desktop(root, self.ui.workspace)
        self.addCleanup(app.shutdown)
        deadline = time.monotonic() + 10
        while app.pending and time.monotonic() < deadline:
            root.update()
            time.sleep(.01)
        self.assertFalse(app.pending)
        self.assertFalse(app.connected)
        page = app.pages["overview"]
        entry = next(w for w in page.winfo_children() if isinstance(w, ttk.Button) and w["text"] == "Image builder…")
        with patch("openmaxfire.app.desktop.main.popup", return_value=root), patch(
                "openmaxfire.app.desktop.image_builder.ImageBuilderWindow") as opened:
            entry.invoke()
            app.pages["service"].builder.invoke()
            self.assertEqual(opened.call_count, 2)
            opened.assert_called_with(root, self.ui.workspace)

    def test_loader_export_verify_and_restore(self):
        ui = self.ui
        self.invoke(ui.open, self.file)
        self.assertTrue(ui.review.instate(["disabled"]))
        self.assertIn("Export blocked", self.text())
        self.invoke(ui.fixture_box)
        self.assertIn("OMF-BL v1.0", self.text())
        self.assertTrue(ui.version.instate(["disabled"]))
        self.assertTrue(ui.export.instate(["disabled"]))
        self.invoke(ui.review)
        self.assertIn("OMF-BL v1.1", self.text())
        self.assertIn("Relocated startup", self.text())
        self.assertIn("Offline fixture", self.text())
        self.invoke(ui.export)
        exported = ui.exported
        self.assertEqual(exported.suffix, ".offline")
        self.assertIn(str(exported), self.text())
        self.assertEqual(self.file.read_bytes(), self.raw)
        self.invoke(ui.compare, exported)
        self.assertIn("separate file", self.text())
        self.assertEqual(ui.exported, exported)
        self.invoke(ui.compare, self.file)
        self.assertFalse(ui.result["matches"])
        self.assertIn("Readback mismatch", ui.title["text"])
        other = self.folder / "separate.hex.offline"
        other.write_bytes(exported.read_bytes())
        self.invoke(ui.compare, other)
        self.assertTrue(ui.result["matches"])
        self.assertFalse(ui.result["hardware_verified"])
        self.assertEqual(ui.result["program_words_compared"], 8192)
        self.invoke(ui.open, exported)
        self.assertIn("OMF-BL v1.1", self.text())
        self.select(ui.operation, "Restore backup")
        self.assertTrue(ui.review.instate(["disabled"]))
        self.invoke(ui.restore_button, self.file)
        self.invoke(ui.review)
        self.assertEqual(ui.preview["target"]["loader"], "omf1")
        self.invoke(ui.export)
        self.invoke(ui.compare, self.file)
        self.assertTrue(ui.result["matches"])
        self.assertTrue(all(c.args[0].startswith("image-") for c in self.run_action.call_args_list))

    def test_preserve_unknown_exact_bytes_and_reject_partial(self):
        ui = self.ui
        damaged = self.raw[:-11] + b"\r\n"
        self.file.write_bytes(damaged)
        self.invoke(ui.open, self.file)
        self.assertTrue(ui.review.instate(["disabled"]))
        self.invoke(ui.preserve)
        self.assertEqual(Path(ui.result["path"]).read_bytes(), damaged)
        partial = Path(__file__).resolve().parents[1] / "firmware/openmaxfire/bootloader.hex"
        self.invoke(ui.open, partial)
        self.assertIn("Partial file", self.text())
        self.assertTrue(ui.export.instate(["disabled"]))
        self.assertTrue(ui.review.instate(["disabled"]))

    def test_combined_and_firmware_changes_require_new_preview(self):
        ui = self.ui
        self.invoke(ui.fixture_box)
        self.invoke(ui.open, self.file)
        self.select(ui.operation, "Firmware + bootloader")
        self.select(ui.version, "2.70")
        self.invoke(ui.review)
        self.assertEqual(ui.preview["target"]["loader"], "omf11")
        self.assertIn("Reset to defaults", self.text())
        for key in ("retained", "reset"):
            row = ui.preview["migration"]["values"][key][0]
            before = "—" if row["before"] is None else row["before"]
            self.assertIn(f"{row['field']}    {before} → {row['after']}", self.text())
        self.assertEqual(ui.preview["target"]["format"], 7)
        self.select(ui.operation, "Firmware only")
        self.assertTrue(ui.export.instate(["disabled"]))
        self.assertTrue(ui.loader.instate(["disabled"]))
        self.invoke(ui.review)
        self.assertEqual(ui.preview["target"]["loader"], "omf1")
        self.invoke(ui.migrate_box)
        self.assertTrue(ui.export.instate(["disabled"]))
        self.invoke(ui.review)
        self.assertIn("migration", self.text())
        self.assertTrue(ui.export.instate(["disabled"]))

    def test_service_review_and_settings_status(self):
        from openmaxfire.app.desktop.service import ServicePage, _review
        from types import SimpleNamespace
        from tkinter import ttk

        migration = {"source_format": 7, "target_format": 5, "copied": 1, "defaulted": 1, "dropped": 1,
                     "values": {"retained": [{"field": "trim", "before": 0, "after": 0}],
                                "reset": [{"field": "added", "before": None, "after": 6}],
                                "dropped": [{"field": "old", "before": 9, "after": None}]}}
        plan = {"loader": "omf11", "route": "j3", "operation": "firmware", "version": "2.06",
                "source": "catalog", "patch": False, "migration": migration}
        report = _review(plan)
        for text in ("trim    0 → 0", "added    — → 6", "old    9 → —"):
            self.assertIn(text, report)
        migration.pop("values")
        migration.update(dropped_fields=["old"])
        self.assertIn("Dropped\nold", _review(plan))
        page = SimpleNamespace(result=ttk.Label(self.root))
        for status, count in (("verified", 256), ("unavailable", 0), ("unverified", 0)):
            data = {"result": {"settings_verification": status, "settings_bytes_verified": count}}
            ServicePage._show_result(page, data, "Check program separately.")
            self.assertIn("Check program separately.", page.result["text"])
            self.assertIn(f"Settings {status}", page.result["text"])
            self.assertIn(f"{count} of 256 bytes verified", page.result["text"])
            self.assertEqual(page.result["style"], "Bold.TLabel" if count else "Warn.TLabel")

    def test_separate_file_and_unchanged_source_required(self):
        ui = self.ui
        self.invoke(ui.fixture_box)
        self.invoke(ui.open, self.file)
        alias = self.folder / "alias.hex"
        alias.hardlink_to(self.file)
        self.invoke(ui.compare, alias)
        self.assertIn("separate file", self.text())
        self.invoke(ui.review)
        self.file.write_bytes(self.raw[:-11])
        self.invoke(ui.export)
        self.assertIn("changed on disk", self.text())
        self.assertTrue(ui.export.instate(["disabled"]))
        self.assertIsNone(ui.exported)
