"""First-run setup uses a real Tk event loop and simulated installation choices."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch

from openmaxfire.programmer import ProgrammerError

try:
    import tkinter as tk
    from tkinter import ttk
except ImportError:
    tk = None


def _children(widget):
    for child in widget.winfo_children():
        yield child
        yield from _children(child)


@unittest.skipIf(tk is None, "Tk unavailable")
class IpeDialogTests(unittest.TestCase):
    def setUp(self):
        from openmaxfire.app.desktop import ipe_setup
        self.dialog = ipe_setup
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.enterContext(patch.object(tk, "Tk", return_value=self.root))
        self.browser = self.enterContext(patch("webbrowser.open_new_tab", return_value=True))
        self.choose = self.enterContext(patch("tkinter.filedialog.askdirectory", return_value=""))
        self.find = self.enterContext(patch.object(ipe_setup, "find_ipecmd"))
        self.tmp = Path(self.enterContext(TemporaryDirectory()))
        self.config = self.tmp / "ipe.json"
        self.enterContext(patch("openmaxfire.programmer._ipe_config_path", return_value=self.config))
        self.save = self.enterContext(patch.object(ipe_setup, "save_ipecmd", wraps=ipe_setup.save_ipecmd))
        self.enterContext(patch.object(ipe_setup, "pickit_dependency", return_value={
            "version": "6.20", "missing": True, "instructions": "Install IPE.",
            "download_url": "https://example.invalid/installer", "archive_url": "https://example.invalid/archive",
        }))

    def drive(self, *buttons):
        errors = []
        self.root.report_callback_exception = lambda _, error, tb: errors.append(error)
        quit_dialog = self.enterContext(patch.object(self.root, "quit", wraps=self.root.quit))

        def click():
            try:
                for name in buttons:
                    self.assertFalse(quit_dialog.called)
                    button = next(w for w in _children(self.root) if isinstance(w, ttk.Button) and w["text"] == name)
                    button.invoke()
                quit_dialog.assert_called_once()
            finally:
                if not quit_dialog.called:
                    self.root.quit()

        self.root.after_idle(click)
        result = self.dialog.prompt_ipe()
        if errors:
            raise errors[0]
        with self.assertRaises(tk.TclError):
            self.root.winfo_exists()
        return result

    def test_chooser_cancel_and_bad_folder_allow_retry_then_save(self):
        from openmaxfire.programmer import find_ipecmd

        install = self.tmp / "Microchip tools" / "v6.20"
        launcher = install / "mplab_platform" / "mplab_ipe" / ("ipecmd.exe" if os.name == "nt" else "ipecmd.sh")
        launcher.parent.mkdir(parents=True)
        launcher.touch(mode=0o700)
        self.choose.side_effect = ["", str(self.tmp), str(install)]
        self.assertEqual(self.drive("Choose folder…", "Choose folder…", "Choose folder…"), launcher)
        self.assertEqual(self.save.call_args_list, [call(self.tmp), call(install)])
        with patch.dict(os.environ, {"OPENMAXFIRE_IPECMD": ""}):
            self.assertEqual(find_ipecmd(), launcher)
        self.browser.assert_not_called()

    def test_check_again_after_install(self):
        launcher = Path("installed") / "ipecmd.sh"
        self.find.side_effect = [ProgrammerError("Missing"), launcher]
        self.assertEqual(self.drive("Check again", "Download MPLAB X 6.20", "Microchip archives", "Check again"),
                         launcher)
        self.assertEqual(self.browser.call_args_list, [call("https://example.invalid/installer"),
                                                      call("https://example.invalid/archive")])
        self.save.assert_not_called()

    def test_exit_cancels_startup(self):
        self.assertIsNone(self.drive("Exit"))
        self.choose.assert_not_called()
        self.save.assert_not_called()
        self.find.assert_not_called()
        self.browser.assert_not_called()
