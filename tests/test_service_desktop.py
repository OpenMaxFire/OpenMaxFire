"""Desktop firmware service workflows on a private Tk display with no devices."""

import json
import os
import tempfile
from pathlib import Path
import time
import unittest
from unittest.mock import patch

try:
    import tkinter as tk
    from tkinter import ttk
except ImportError:
    tk = None


def _walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from _walk(child)


def _find(widget, kind, text=None):
    return next(w for w in _walk(widget) if isinstance(w, kind) and (text is None or w["text"] == text))


@unittest.skipIf(tk is None, "Tk unavailable")
class DesktopServiceTests(unittest.TestCase):
    def setUp(self):
        from openmaxfire.app.desktop.main import Desktop
        from openmaxfire.app.workspace import Workspace
        try:
            root = self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        self.errors = []
        root.report_callback_exception = lambda _, e, tb: self.errors.append(e)
        self.enterContext(patch("tkinter.messagebox.showerror", side_effect=AssertionError))
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("openmaxfire.programmer._ipe_config_path", return_value=self.tmp / "ipe.json"))
        self.ws = self.enterContext(Workspace(self.tmp, simulate=True))
        self.app = Desktop(root, self.ws)
        self.addCleanup(self.app.shutdown)
        root.geometry("840x580")
        self.wait()
        self.app.show("service")
        self.wait()

    def wait(self):
        end = time.monotonic() + 12
        while time.monotonic() < end:
            self.root.update()
            if self.errors:
                raise self.errors[0]
            if not self.app.pending:
                return
            time.sleep(0.005)
        self.fail("Desktop action timed out")

    @property
    def page(self):
        return self.app.pages["service"]

    def choose_pickit(self):
        self.page.connect.invoke()
        dialog = self.root.grab_current()
        _find(dialog, ttk.Radiobutton, "Read the whole chip with PICkit 3").invoke()
        self.wait()
        return dialog

    def test_no_discovery_on_open_or_j3_selection(self):
        dependency = self.enterContext(patch("openmaxfire.app.desktop.service.pickit_dependency"))
        ports = self.enterContext(patch("openmaxfire.app.workspace.list_serial_ports", return_value=[]))
        self.page.connect.invoke()
        self.wait()
        dialog = self.root.grab_current()
        self.assertTrue(_find(dialog, ttk.Button, "Connect").instate(["disabled"]))
        self.assertFalse(any(w.instate(["selected"]) for w in _walk(dialog) if isinstance(w, ttk.Radiobutton)))
        self.assertFalse(_find(dialog, ttk.Checkbutton).winfo_ismapped())
        self.assertFalse(_find(dialog, ttk.Button, "Scan ports").winfo_ismapped())
        _find(dialog, ttk.Radiobutton, "Identify a bootloader already running on J3").invoke()
        self.wait()
        labels = " ".join(w["text"] for w in _walk(dialog) if isinstance(w, ttk.Label))
        self.assertIn("Both cables may stay attached only if the fixture is qualified for both", labels)
        self.assertIn("stop PICkit operations and confirm reset is released", labels)
        self.assertTrue(_find(dialog, ttk.Button, "Scan ports").winfo_ismapped())
        self.assertFalse(_find(dialog, ttk.Button, "Choose IPECMD…").winfo_ismapped())
        dependency.assert_not_called()
        ports.assert_not_called()
        with patch("tkinter.messagebox.showinfo"):
            _find(dialog, ttk.Button, "Scan ports").invoke()
            self.wait()
        ports.assert_called_once()
        dependency.assert_not_called()
        _find(dialog, ttk.Button, "Cancel").invoke()

    def simulate_current_plan(self, operation):
        p = self.page
        p.preview.invoke()
        self.wait()
        self.assertTrue(p.plan and p.plan["allowed"], p.result["text"])
        self.assertEqual(p.plan["operation"], operation)
        p.write.invoke()
        dialog = self.root.grab_current()
        _find(dialog, ttk.Entry).insert(0, p.plan["confirm"])
        _find(dialog, ttk.Button, "Apply to simulator").invoke()
        self.wait()
        self.assertFalse(self.page.data["can_flash"])

    def test_pickit_prompt_opens_download_only_on_request_and_rechecks(self):
        self.enterContext(patch.dict(os.environ, {"OPENMAXFIRE_IPECMD": ""}))
        self.enterContext(patch("platform.machine", return_value="x86_64"))
        launcher = self.tmp / ("ipecmd.exe" if os.name == "nt" else "ipecmd.sh")
        self.enterContext(patch("openmaxfire.programmer._default_ipecmd_paths", return_value=(launcher,)))
        browser = self.enterContext(patch("webbrowser.open_new_tab", return_value=True))
        read = self.enterContext(patch("openmaxfire.programmer.Pickit3.read", side_effect=AssertionError))
        dialog = self.choose_pickit()
        get = _find(dialog, ttk.Button, "Download MPLAB X 6.20")
        self.assertTrue(get.winfo_ismapped())
        browser.assert_not_called()
        get.invoke()
        self.assertTrue(browser.call_args.args[0].startswith("https://ww1.microchip.com/"))
        _find(dialog, ttk.Button, "Microchip archives").invoke()
        self.assertIn("/archives/mplab-ecosystem", browser.call_args.args[0])
        launcher.touch(mode=0o700)
        _find(dialog, ttk.Button, "Auto-detect").invoke()
        self.wait()
        self.assertFalse(get.winfo_ismapped())
        self.assertTrue(_find(dialog, ttk.Button, "Read PICkit 3").instate(["!disabled"]))
        self.assertFalse(_find(dialog, ttk.Checkbutton).instate(["selected"]))
        _find(dialog, ttk.Button, "Cancel").invoke()
        read.assert_not_called()
        self.assertEqual(self.page.data["mode"], "sim")

    def test_pickit_socket_power_is_explicit_and_resets_on_source_change(self):
        launcher = self.tmp / ("ipecmd.exe" if os.name == "nt" else "ipecmd.sh")
        launcher.touch(mode=0o700)
        self.ws.ipecmd = launcher
        run = self.enterContext(patch.object(self.page, "_run"))
        ask = self.enterContext(patch("tkinter.messagebox.askokcancel", side_effect=[False, True]))
        label = "Power target from PICkit 3 at 5.0 V"
        dialog = self.choose_pickit()
        consent = _find(dialog, ttk.Checkbutton)
        power = _find(dialog, ttk.Checkbutton, label)
        submit = _find(dialog, ttk.Button, "Read PICkit 3")
        self.assertFalse(power.instate(["selected"]))
        consent.invoke()
        power.invoke()
        self.assertFalse(consent.instate(["selected"]))
        consent.invoke()
        submit.invoke()
        self.assertEqual(ask.call_args.kwargs["default"], "cancel")
        self.assertIn("Unplug PICkit USB", ask.call_args.args[1])
        run.assert_not_called()
        self.assertFalse(power.instate(["selected"]))
        self.assertFalse(consent.instate(["selected"]))
        power.invoke()
        consent.invoke()
        submit.invoke()
        run.assert_called_once_with("service-open", mode="pickit", ack=True, power_5v=True, socket_only=True)
        run.reset_mock()
        dialog = self.choose_pickit()
        power = _find(dialog, ttk.Checkbutton, label)
        self.assertFalse(power.instate(["selected"]))
        power.invoke()
        pickit, loader, _ = [w for w in _walk(dialog) if isinstance(w, ttk.Radiobutton)]
        loader.invoke()
        self.assertFalse(power.winfo_manager())
        pickit.invoke()
        self.assertFalse(power.instate(["selected"]))
        _find(dialog, ttk.Checkbutton).invoke()
        _find(dialog, ttk.Button, "Read PICkit 3").invoke()
        run.assert_called_once_with("service-open", mode="pickit", ack=True)
        self.assertEqual(ask.call_count, 2)

    def test_socket_session_identifies_power_and_locks_out_j3(self):
        p = self.page
        p.backup.invoke()
        self.wait()
        p.preview.invoke()
        self.wait()
        p.load(dict(p.data, mode="pickit", simulated=False, power_5v=True, plan=p.plan), reviewed=True)
        self.assertIn("5.0 V", p.heading["text"])
        self.assertTrue(p.inputs[0].instate(["disabled"]))
        self.assertIn("socket", p.route.get())
        with patch("tkinter.messagebox.askokcancel", return_value=False) as ask:
            p.backup.invoke()
            self.assertIn("5.0 V", ask.call_args.args[1])
        p.write.invoke()
        dialog = self.root.grab_current()
        self.assertTrue(any("Unplug PICkit USB" in w["text"] for w in _walk(dialog) if isinstance(w, ttk.Label)))
        _find(dialog, ttk.Button, "Cancel").invoke()

    def test_j5_review_then_j3_update_then_j5_readback_prompts(self):
        p = self.page
        p.backup.invoke()
        self.wait()
        p.inputs[0].current(1)
        p.preview.invoke()
        self.wait()
        plan = dict(p.plan, port="TEST")
        p.load(dict(p.data, mode="pickit", simulated=False))
        p.inputs[0].current(1)
        p.port.set("TEST")
        with patch.object(p, "_run") as run, patch("tkinter.messagebox.askokcancel", return_value=False) as ask:
            p.preview.invoke()
            review = ask.call_args.args[1]
            self.assertIn("Stop J3 traffic before using J5", review)
            self.assertIn("PICkit can hold the PIC in reset", review)
            p.load(dict(p.data, plan=plan), reviewed=True)
            self.assertIn("reset is released", p.warning["text"])
            p.write.invoke()
            dialog = self.root.grab_current()
            prompt = " ".join(w["text"] for w in _walk(dialog) if isinstance(w, ttk.Label))
            self.assertIn("stop PICkit operations and confirm reset is released", prompt)
            _find(dialog, ttk.Button, "Cancel").invoke()
            p.load(dict(p.data, verification_pending=True, can_flash=False))
            p.detect.invoke()
            readback = ask.call_args.args[1]
            self.assertIn("same controller used for the J3 update", readback)
            self.assertIn("Stop J3 traffic", readback)
            for text in (review, prompt, readback):
                self.assertIn("no mains or loads", text)
                self.assertIn("Disconnect all power and USB", text)
                self.assertIn("Keep PICkit target power off", text)
                self.assertIn("Use one interface at a time", text)
            run.assert_not_called()

    def test_pickit_failed_read_shows_vendor_output_without_another_read(self):
        import subprocess
        launcher = self.tmp / ("ipecmd.exe" if os.name == "nt" else "ipecmd.sh")
        launcher.touch(mode=0o700)
        self.ws.ipecmd = launcher
        dialog = self.choose_pickit()
        _find(dialog, ttk.Checkbutton).invoke()
        with patch("openmaxfire.programmer.subprocess.run", return_value=subprocess.CompletedProcess(
                [], 2, b"Programmer not found\nOperation Failed.")) as run:
            _find(dialog, ttk.Button, "Read PICkit 3").invoke()
            self.wait()
        run.assert_called_once()
        self.assertTrue(run.call_args.args[0][-1].startswith("-GF"))
        self.assertTrue(run.call_args.args[0][-1].endswith("read.hex"))
        self.assertIn("Programmer not found", self.app.top_alert["text"])
        report = next(w for w in _walk(self.root) if isinstance(w, tk.Toplevel) and w.title() == "PICkit 3 diagnostics")
        content = _find(report, tk.Text).get("1.0", "end")
        self.assertIn("IPECMD exit 2", content)
        self.assertIn("Operation Failed.", content)
        self.assertFalse(self.ws.service.status()["can_flash"])
        report.destroy()

    def test_pickit_launcher_is_checked_before_read_and_scoped_to_desktop(self):
        from openmaxfire.programmer import Pickit3
        from openmaxfire.service_images import demo_image

        self.enterContext(patch.dict(os.environ, {"OPENMAXFIRE_IPECMD": "", "OPENMAXFIRE_PICKIT_SERIAL": ""}))
        self.enterContext(patch("openmaxfire.programmer._default_ipecmd_paths", return_value=()))
        read = self.enterContext(patch.object(Pickit3, "read", autospec=True, return_value=demo_image("2.06")))
        dialog = self.choose_pickit()
        submit = _find(dialog, ttk.Button, "Read PICkit 3")
        choose = _find(dialog, ttk.Button, "Choose IPECMD…")
        consent = _find(dialog, ttk.Checkbutton)
        self.assertTrue(submit.instate(["disabled"]))
        self.assertTrue(any("IPECMD not found" in w["text"] for w in _walk(dialog) if isinstance(w, ttk.Label)))
        launcher = self.tmp / ("ipecmd.exe" if os.name == "nt" else "ipecmd.sh")
        launcher.touch(mode=0o700)
        with patch("tkinter.filedialog.askopenfilename", side_effect=[str(self.tmp), str(launcher), str(launcher)]):
            choose.invoke()
            self.assertTrue(submit.instate(["disabled"]))
            consent.invoke()
            choose.invoke()
            self.assertTrue(submit.instate(["!disabled"]))
            self.assertFalse(consent.instate(["selected"]))
            _find(dialog, ttk.Button, "Auto-detect").invoke()
            self.assertTrue(submit.instate(["disabled"]))
            choose.invoke()
        submit.invoke()
        read.assert_not_called()
        self.assertIsNone(self.ws.ipecmd)
        self.assertEqual(self.page.data["mode"], "sim")
        consent.invoke()
        submit.invoke()
        self.wait()
        read.assert_called_once()
        self.assertEqual(read.call_args.args[0]._command[0], str(launcher))
        self.assertEqual(self.page.data["mode"], "pickit")
        self.assertEqual(os.environ["OPENMAXFIRE_IPECMD"], "")
        dialog = self.choose_pickit()
        self.assertTrue(_find(dialog, ttk.Button, "Read PICkit 3").instate(["!disabled"]))
        _find(dialog, ttk.Button, "Cancel").invoke()
        read.assert_called_once()

    def test_j5_bootloader_only_then_j3_program_backup_and_j5_restore(self):
        p = self.page
        p.backup.invoke()
        self.wait()
        original = Path(p.data["backup_path"]) / "controller.hex"
        p.to_flash.invoke()
        p.operation.set("Bootloader only")
        self.assertTrue(p.inputs[1].instate(["disabled"]))
        self.assertTrue(p.calibration.instate(["disabled"]))
        p.loader.set("OMF-BL v1.1")
        self.simulate_current_plan("bootloader")
        p = self.page
        self.assertEqual((p.data["loader"], p.data["version"]), ("omf11", "2.06"))
        self.assertTrue(p.program_backup.winfo_ismapped())
        p.program_backup.invoke()
        self.wait()
        p = self.page
        self.assertEqual(p.data["backup_kind"], "program", p.result["text"])
        folder = Path(p.data["backup_path"])
        for name in ("program.hex", "loader.hex", "application.hex"):
            self.assertTrue((folder / name).is_file())
        self.assertFalse((folder / "controller.hex").exists())
        p.to_flash.invoke()
        self.assertTrue(p.j3)
        self.assertTrue(p.inputs[0].instate(["disabled"]))
        self.assertTrue(p.inputs[2].instate(["disabled"]))
        self.assertTrue(p.operation_box.instate(["disabled"]))
        self.assertTrue(p.update_format.get())
        p.version.set("2.70")
        self.simulate_current_plan("firmware")
        p = self.page
        self.assertEqual((p.data["loader"], p.data["version"]), ("omf11", "2.70"))
        p.backup.invoke()
        self.wait()
        p.to_flash.invoke()
        p.operation.set("Restore backup")
        self.assertTrue(p.preview.instate(["disabled"]))
        with patch("tkinter.filedialog.askopenfilename", return_value=str(original)):
            p.file.invoke()
        self.simulate_current_plan("restore")
        p = self.page
        self.assertEqual((p.data["loader"], p.data["version"], p.data["format"]), ("stock", "2.06", 5))
        events = [json.loads(line) for line in (self.tmp / "logs/activity.jsonl").read_text().splitlines()]
        writes = [e for e in events if e["action"] == "service-flash" and e["outcome"] == "completed"]
        self.assertEqual([e["operation"] for e in writes], ["bootloader", "firmware", "restore"])
        self.assertEqual(writes[1]["program_words_compared"], 8192)
        self.assertTrue(all("token" not in e and "confirm" not in e for e in events))

    def test_direct_readback_without_settings_locks_migration(self):
        p = self.page
        p.load({**p.data, "mode": "loader", "phase": "bootloader", "loader": "omf11", "simulated": False,
                "port": "COM7", "backup_kind": "program", "settings_available": False, "can_flash": True})
        self.assertFalse(p.update_format.get())
        self.assertTrue(p.calibration.instate(["disabled"]))
        self.assertTrue(p.format_toggle.instate(["disabled"]))
        self.assertTrue(p.inputs[0].instate(["disabled"]))
        self.assertEqual(p.operation.get(), "Firmware only")
        with patch.object(p, "_run") as run:
            p.preview.invoke()
            run.assert_called_once_with("service-plan", operation="firmware", route="j3", version="2.06",
                                        loader="omf11", patch=False, update_format=False)

    def test_backup_review_and_update(self):
        p = self.page
        self.assertTrue(p.preview.instate(["disabled"]))
        self.assertTrue(p.write.instate(["disabled"]))
        self.assertEqual(str(p.book.tab(p.tabs["flash"], "state")), "disabled")
        p.backup.invoke()
        self.wait()
        self.assertTrue(p.data["can_flash"])
        self.assertTrue(Path(p.data["backup_path"]).is_dir())
        p.to_flash.invoke()
        self.root.update()
        self.assertEqual(p.book.select(), str(p.tabs["flash"]))
        self.assertTrue(p.write.winfo_ismapped())
        p.version.set("2.71")
        p.loader.set("OMF-BL v1.0")
        p.patch.set(True)
        p.preview.invoke()
        self.wait()
        self.assertTrue(p.plan and p.plan["allowed"], p.result["text"])
        self.assertIn("05 → 07", p.change["text"])
        p.version.set("2.70")
        self.assertTrue(p.write.instate(["disabled"]))
        self.assertIsNone(p.plan)
        p.preview.invoke()
        self.wait()
        p.write.invoke()
        dialog = self.root.grab_current()
        self.assertIsNotNone(dialog)
        _find(dialog, ttk.Entry).insert(0, p.plan["confirm"])
        _find(dialog, ttk.Button, "Apply to simulator").invoke()
        self.wait()
        p = self.page
        self.assertEqual(self.app.active, "service")
        self.assertEqual(p.data["version"], "2.70")
        self.assertEqual(p.data["patch"], 1)
        self.assertEqual(p.data["loader"], "omf1")
        self.assertFalse(p.data["can_flash"])
        self.assertTrue(p.preview.instate(["disabled"]))
        self.app.show("overview")
        self.wait()
        self.assertIsNotNone(self.app.status)
        self.app.show("service")
        self.wait()
        p.backup.invoke()
        self.wait()
        p.book.select(p.tabs["loader"])
        self.assertTrue(p.enter.instate(["!disabled"]))
        p.enter.invoke()
        self.wait()
        p = self.page
        self.assertEqual(set(self.app.pages), {"service"})
        self.assertEqual(p.data["phase"], "bootloader")
        p.detect.invoke()
        self.wait()
        self.assertEqual(p.data["loader"], "omf1")
        p.to_flash.invoke()
        p.inputs[0].current(1)
        self.assertIn("Custom", p.inputs[1].cget("values"))
        p.version.set("Custom")
        self.assertFalse(p.format_toggle.winfo_manager())
        self.assertTrue(p.calibration.instate(["disabled"]))
        self.assertFalse(p.patch.get())
        self.assertTrue(p.preview.instate(["disabled"]))
        self.assertTrue(p.apply_patch.instate(["disabled"]))
        p.version.set("2.71")
        p.preview.invoke()
        self.wait()
        self.assertEqual(p.plan["route"], "j3")
        self.assertEqual(p.plan["loader"], "omf1")
        self.assertTrue(p.plan["allowed"])
        # A complete idle application contains no stove control code.
        from openmaxfire.pickit import serialize_intel_hex
        idle = bytearray(2 * 0x1E80)
        idle[:6] = bytes.fromhex("18 30 8A 00 00 28")
        idle[0x3000:0x3002] = bytes.fromhex("00 28")
        image = self.tmp / "idle.hex"
        image.write_text(serialize_intel_hex(dict(enumerate(idle))), encoding="ascii")
        p.version.set("Custom")
        with patch("tkinter.filedialog.askopenfilename", return_value=str(image)):
            p.file.invoke()
        p.preview.invoke()
        self.wait()
        self.assertTrue(p.plan["allowed"], p.result["text"])
        with patch("openmaxfire.app.desktop.service.show_text") as show:
            p.report.invoke()
            self.assertIn("Custom application", show.call_args.args[2])
            self.assertNotIn(p.plan["token"], show.call_args.args[2])
        p.write.invoke()
        dialog = self.root.grab_current()
        _find(dialog, ttk.Entry).insert(0, p.plan["confirm"])
        _find(dialog, ttk.Checkbutton).invoke()
        _find(dialog, ttk.Button, "Apply to simulator").invoke()
        self.wait()
        self.assertEqual(set(self.app.pages), {"service"})
        self.assertTrue(self.page.data["unsupported"])
        self.assertTrue(self.page.backup.instate(["!disabled"]))
        self.assertTrue(self.page.preview.instate(["disabled"]))

    def test_supplied_files_preview_reset_and_route_limits(self):
        p = self.page
        p.backup.invoke()
        self.wait()
        p.to_flash.invoke()
        p.preview.invoke()
        self.wait()
        self.assertTrue(p.plan, p.result["text"])
        path = self.tmp / "settings.json"
        path.write_text("{}", encoding="utf-8")
        with patch("tkinter.filedialog.askopenfilename", return_value=str(path)):
            p.calibration.invoke()
            self.assertIsNone(p.plan)
            self.assertEqual(p.settings_backup, "{}")
            p.file.invoke()
            self.assertEqual(p.supplied, "{}")
        p.inputs[0].current(1)
        self.assertTrue(p.j3)
        self.assertNotIn("Custom", p.inputs[1].cget("values"))
        self.assertEqual(p.settings_backup, "{}")
        self.assertTrue(p.calibration.instate(["!disabled"]))
        self.assertTrue(p.inputs[2].instate(["disabled"]))
        p.format_toggle.invoke()
        self.assertIsNone(p.settings_backup)
        self.assertTrue(p.calibration.instate(["disabled"]))
        p.clear.invoke()
        self.assertIsNone(p.supplied)

    def test_format_default_and_opt_out_on_both_routes(self):
        p = self.page
        p.backup.invoke()
        self.wait()
        p.to_flash.invoke()
        self.root.update()
        self.assertTrue(p.format_toggle.winfo_ismapped())
        self.assertTrue(p.update_format.get())
        for route in (0, 1):
            p.inputs[0].current(route)
            with patch.object(p, "_run") as run:
                p.preview.invoke()
                self.assertIs(run.call_args.kwargs["update_format"], True)
                p.format_toggle.invoke()
                self.assertFalse(p.update_format.get())
                self.assertIn("Unchanged", p.origin["text"])
                p.preview.invoke()
                self.assertIs(run.call_args.kwargs["update_format"], False)
                p.format_toggle.invoke()
            p.preview.invoke()
            self.wait()
            self.assertTrue(p.plan["allowed"])
            p.format_toggle.invoke()
            self.assertIsNone(p.plan)
            self.assertTrue(p.write.instate(["disabled"]))
            p.format_toggle.invoke()

    def test_failed_review_revokes_authorization(self):
        p = self.page
        p.backup.invoke()
        self.wait()
        p.to_flash.invoke()
        p.preview.invoke()
        self.wait()
        self.assertTrue(p.plan["allowed"])
        p.supplied = "bad firmware"
        p.preview.invoke()
        self.wait()
        self.assertIsNone(p.plan)
        self.assertTrue(p.write.instate(["disabled"]))
        self.assertEqual(p.result["style"], "Warn.TLabel")

    def test_restricted_firmware_and_disconnected_access(self):
        self.page.connect.invoke()
        dialog = self.root.grab_current()
        _find(dialog, ttk.Radiobutton, "Try unsupported firmware 2.73 in the simulator").invoke()
        _find(dialog, ttk.Checkbutton).invoke()
        _find(dialog, ttk.Button, "Start demo").invoke()
        self.wait()
        self.assertEqual(set(self.app.pages), {"service"})
        p = self.page
        self.assertTrue(p.contact.winfo_ismapped())
        for key in ("loader", "settings", "flash"):
            self.assertEqual(str(p.book.tab(p.tabs[key], "state")), "disabled")
        p.backup.invoke()
        self.wait()
        self.assertEqual(str(p.book.tab(p.tabs["flash"], "state")), "normal")
        self.assertTrue(p.enter.instate(["disabled"]))
        self.app.switch("disconnect")
        self.wait()
        self.app.show("service")
        self.wait()
        self.assertTrue(self.page.connect.instate(["!disabled"]))
        self.assertTrue(self.page.backup.instate(["disabled"]))
