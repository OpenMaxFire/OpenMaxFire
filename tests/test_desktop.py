"""Native GUI integration with one shared Workspace and no physical devices."""
import tempfile
from pathlib import Path
import time
import unittest
from unittest.mock import patch

from openmaxfire import SerialPortInfo, SimulatedTransportFactory
from openmaxfire.app import workspace
from openmaxfire.compatibility import FIRMWARE_ISSUE_URL

try:
    import tkinter as tk
    from tkinter import ttk
except ImportError:
    tk = None


def descendants(parent):
    for widget in parent.winfo_children():
        yield widget
        yield from descendants(widget)


@unittest.skipIf(tk is None, "Tk not installed")
class DesktopCase(unittest.TestCase):
    simulate = True
    workspace_options = {}

    def setUp(self):
        from openmaxfire.app.desktop.main import Desktop
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.root.destroy)
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.ports = self.enterContext(patch.object(workspace, "list_serial_ports", return_value=[]))
        self.ws = self.enterContext(workspace.Workspace(
            Path(directory), simulate=self.simulate, **self.workspace_options))
        self.errors = []
        self.root.report_callback_exception = lambda _, e, tb: self.errors.append(e)
        self.enterContext(patch("tkinter.messagebox.showerror", side_effect=AssertionError))
        self.app = Desktop(self.root, self.ws)
        self.addCleanup(self.app.shutdown)
        self.wait()

    def wait(self):
        end = time.monotonic()+8
        while time.monotonic() < end:
            self.root.update()
            if self.errors:
                raise self.errors[0]
            if not self.app.pending:
                return
            time.sleep(.005)
        self.fail("Desktop requests did not complete")

    def click(self, name):
        self.root.update()
        dialog = self.root.grab_current()
        self.assertIsNotNone(dialog)
        for item in descendants(dialog):
            if isinstance(item, ttk.Button) and item["text"] == name:
                item.invoke()
                self.wait()
                return
        self.fail(f"Missing button {name}")


class DesktopDisconnectedTests(DesktopCase):
    simulate = False

    def test_default_launch_does_not_discover_or_poll(self):
        self.assertEqual(self.app.active, "overview")
        self.assertFalse(self.app.connected)
        self.assertFalse(self.app.waiting)
        self.assertIsNone(self.app.status)
        self.ports.assert_not_called()
        self.ports.return_value = [SerialPortInfo("TEST", vid=0x0403, pid=0x6001)]
        with patch.object(workspace, "SerialTransport") as transport:
            for _ in range(2):
                self.app._next = 0
                self.root.after_cancel(self.app._timer)
                self.app._timer_tick()
                self.assertFalse(self.app.pending)
                self.assertFalse(self.app._scanning)
                self.assertFalse(self.app._polling)
            self.ports.assert_not_called()
            transport.assert_not_called()


class DesktopStartupTests(DesktopCase):
    simulate = False
    workspace_options = {"auto_connect": True}

    def test_waiting_during_native_combobox_grab(self):
        from openmaxfire.app.desktop.widgets import modal_owner
        if self.root.tk.call("tk", "windowingsystem") != "x11":
            self.skipTest("The Tcl combobox popdown under test is an X11 widget")
        self.app.connection_dialog()
        self.wait()
        dialog = self.root.grab_current()
        speed = next(w for w in descendants(dialog) if isinstance(w, ttk.Combobox)
                     and w.get() == "Auto baud")
        self.app._next = 0
        speed.tk.call("ttk::combobox::Post", speed)
        try:
            self.root.update()
            owner = str(self.root.tk.call("grab", "current", self.root))
            self.assertTrue(owner.startswith(str(speed) + "."))
            self.assertIs(modal_owner(self.root), dialog)
            event = tk.Event()
            event.widget, event.keysym, event.state = owner, "F1", 0
            self.assertIsNone(self.app._key(event))
            for _ in range(2):
                self.root.after_cancel(self.app._timer)
                self.app._timer_tick()
                self.assertFalse(self.app.pending)
            self.assertEqual(str(self.root.tk.call("grab", "current", self.root)), owner)
        finally:
            speed.tk.call("ttk::combobox::Unpost", speed)
            self.wait()
        self.assertIs(self.root.grab_current(), dialog)
        self.click("Cancel")
        self.assertIsNone(self.root.grab_current())
        self.root.after_cancel(self.app._timer)
        self.app._timer_tick()
        self.assertTrue(self.app._scanning)
        self.wait()

    def test_waiting_and_explicit_simulator(self):
        self.assertTrue(self.app.waiting)
        self.assertFalse(self.app.connection["simulated"])
        self.assertIsNone(self.app.status)
        self.app.connection_dialog()
        self.wait()
        dialog = self.root.grab_current()
        tabs = next(w for w in descendants(dialog) if isinstance(w, ttk.Notebook))
        self.assertEqual(tabs.tab("current", "text"), "Serial (read only)")
        tabs.select(1)
        self.click("Connect")
        self.assertTrue(self.app.simulated)
        self.assertEqual(self.app.connection["profile"], "2.06")

    def test_auto_connect_on_overview_only(self):
        transport = SimulatedTransportFactory("fw271-format07", port="TEST")
        self.app.show("service")
        self.wait()
        self.ports.return_value = [SerialPortInfo("TEST", vid=0x0403, pid=0x6001)]
        with patch.object(workspace, "SerialTransport", transport):
            self.app._next = 0
            self.root.after_cancel(self.app._timer)
            self.app._timer_tick()
            self.assertFalse(self.app.pending)
            self.app.show("overview")
            self.root.after_cancel(self.app._timer)
            self.app._timer_tick()
            self.wait()
        self.assertTrue(self.app.connected)
        self.assertFalse(self.app.simulated)
        self.assertEqual(self.app.connection["profile"], "2.71")
        self.assertTrue(self.app.connection["read_only"])
        self.assertIsNotNone(self.app.status)


class DesktopTests(DesktopCase):
    def test_help_displays_modification_risks_and_copyable_support_contacts(self):
        self.app.help()
        self.wait()
        dialog = self.root.grab_current()
        labels = " ".join(w["text"] for w in descendants(dialog) if isinstance(w, ttk.Label))
        self.assertIn("bricked controller, fire", labels)
        self.assertIn("contact@openmaxfire.com", labels)
        with patch.object(dialog, "clipboard_clear"), patch.object(dialog, "clipboard_append") as copy:
            self.click("Copy support email")
            copy.assert_called_once_with("contact@openmaxfire.com")
            self.click("Copy issue link")
            copy.assert_called_with(FIRMWARE_ISSUE_URL)
        self.click("Done")

    def test_front_panel_review_and_profiles(self):
        self.assertEqual(self.app.active, "overview")
        for version in ("2.06", "2.02", "2.70", "2.71"):
            if self.app.connection["profile"] != version:
                self.app.switch("connect", profile=version)
                self.wait()
            panel = self.app.pages["overview"]
            self.assertEqual(panel.level, 4)
            self.assertFalse(panel.receipts)
            self.app.toggle_pause()
            self.assertTrue(panel.off.instate(["disabled"]))
            self.app.toggle_pause()
            self.wait()
            panel.levels[7].invoke()
            self.wait()
            self.assertEqual(panel.level, 8)
            self.assertTrue(panel.up.instate(["disabled"]))
            panel.down.invoke()
            self.wait()
            self.assertEqual(panel.level, 7)
            self.app.review = True
            panel.off.invoke()
            self.wait()
            self.assertEqual(self.app.status["snapshot"]["operating_state"]["phase"], "operating")
            self.click("Apply to simulator")
            self.assertTrue(panel.on.instate(["!disabled"]))
            self.assertTrue(panel.levels[4].instate(["disabled"]))
            self.app.review = False
            panel.on.invoke()
            self.wait()
            self.assertEqual(panel.receipts[0]["result"]["outcome"], "verified")
            del panel

    def test_inputs_tuning_and_tab_sync(self):
        panel = self.app.pages["overview"]
        for widget, index in zip(panel.states, (0, 1)):
            widget.current(index)
            widget.event_generate("<<ComboboxSelected>>")
            self.wait()
        self.assertEqual(panel.bank, "A")
        self.assertEqual(panel.level, 4)
        self.assertEqual(self.app.status["snapshot"]["current_heat_level"], 1)
        self.assertEqual(panel.steps[0][1]["text"], "70%")
        panel.steps[0][2].invoke()
        self.click("Save to simulator")
        self.assertTrue(panel.last_backup)
        self.assertEqual(panel.steps[0][1]["text"], "71%")
        panel.all_settings.invoke()
        self.wait()
        settings = self.app.pages["settings"]
        self.assertEqual(settings.bank.get(), "A")
        self.assertEqual(settings.level.get(), 4)
        self.assertEqual(settings.fields["fuel_a.fan.level_4"]["value"], 71)
        self.app.show("overview")
        panel._demo(door_open=True)
        self.wait()
        self.assertTrue(panel.up.instate(["disabled"]))
        self.assertTrue(panel.off.instate(["!disabled"]))
        panel.faults.invoke()
        self.wait()
        self.assertEqual(self.app.active, "monitor")

    def test_tabs_logging_and_disconnected_review(self):
        self.root.geometry("890x622")
        for key in self.app.pages:
            self.app.show(key)
            self.wait()
            self.assertEqual(self.app.active, key)
        self.app.show("logs")
        logs = self.app.pages["logs"]
        logs.start.invoke()
        self.wait()
        self.assertEqual(self.app.log["state"], "recording")
        self.app.show("overview")
        self.app.pages["overview"].up.invoke()
        self.wait()
        self.assertGreaterEqual(self.app.log["rows"], 2)
        self.app.show("logs")
        logs.stop.invoke()
        self.wait()
        self.assertEqual(self.app.log["state"], "stopped")
        self.app.switch("disconnect")
        self.wait()
        self.assertFalse(self.app.connected)
        for name in ("logs", "checkout"):
            self.app.show(name)
            self.wait()

    def test_patch_result_cleared_on_switch_and_failed_open(self):
        page = self.app.pages["monitor"]
        initial = page.patch_result["text"]
        page.check_patch.invoke()
        self.wait()
        self.assertNotEqual(page.patch_result["text"], initial)
        self.app.switch("connect", profile="2.71")
        self.wait()
        page = self.app.pages["monitor"]
        self.assertEqual(page.patch_result["text"], initial)
        page.check_patch.invoke()
        self.wait()
        with patch.object(workspace, "SerialTransport", side_effect=OSError("busy")), patch.object(
                workspace, "list_serial_ports", return_value=[SerialPortInfo("TEST")]):
            self.app.switch("connect", port="TEST", ack_live=True)
            self.wait()
        self.assertFalse(self.app.connected)
        self.assertNotIn("monitor", self.app.pages)
        self.assertFalse(page.patch_result.winfo_exists())

    def test_live_is_preview_only_and_no_simulator_inputs(self):
        transport = SimulatedTransportFactory("fw271-format07", port="TEST")
        with patch.object(workspace, "SerialTransport", transport), patch.object(
                workspace, "list_serial_ports", return_value=[SerialPortInfo("TEST")]):
            self.app.switch("connect", port="TEST", ack_live=True)
            self.wait()
            self.assertFalse(self.app.simulated)
            panel = self.app.pages["overview"]
            self.assertFalse(hasattr(panel, "inputs"))
            panel.control("off")
            self.wait()
            dialog = self.root.grab_current()
            self.assertIsNotNone(dialog)
            self.assertFalse(any(isinstance(w, ttk.Button) and "Apply" in w["text"]
                                 for w in descendants(dialog)))
            dialog.destroy()
            self.assertTrue(all(cmd[1:2] == b"R" for port in transport.transports for cmd in port.writes))

    def test_overview_receives_readings_without_a_tab_change_event(self):
        self.app.book.unbind("<<NotebookTabChanged>>")
        self.app.switch("connect", profile="2.71")
        self.wait()
        self.assertEqual(self.app.active, "overview")
        panel = self.app.pages["overview"]
        self.assertEqual(panel.level, 4)
        self.assertTrue(panel.off.instate(["!disabled"]))
        self.app.toggle_pause()
        self.assertTrue(panel.off.instate(["disabled"]))
        self.app.toggle_pause()
        self.wait()
        self.assertTrue(panel.off.instate(["!disabled"]))

    def test_read_failure_halts_controls_until_recovery(self):
        with patch.object(self.ws, "run", side_effect=OSError("Lost connection")):
            self.app.refresh()
            self.wait()
        panel = self.app.pages["overview"]
        self.assertTrue(self.app.failed)
        self.assertTrue(panel.off.instate(["disabled"]))
        self.app.toggle_pause()
        self.wait()
        self.assertFalse(self.app.failed)
        self.assertTrue(panel.off.instate(["!disabled"]))
