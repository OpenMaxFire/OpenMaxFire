"""One Workspace serializes J3 and programmer activity. All transports are in memory."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from openmaxfire import SerialPortInfo, SimulatedTransportFactory
from openmaxfire.app import cli, service, workspace
from openmaxfire.service_images import demo_image
from openmaxfire.simulator import SimulatedLoaderTransport, SimulatedTransport

PORT = "MEMORY-J3"


class SequentialServiceTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.cables = [SerialPortInfo(PORT, vid=0x0403, pid=0x6001)]
        self.ports = Mock(return_value=self.cables)
        self.monitor = SimulatedTransportFactory("fw206-format05", port=PORT)
        self.loaders = []
        self.device = Mock(power_5v=False)
        self.device.read.return_value = demo_image("2.06")
        self.device.program.side_effect = AssertionError("No programming in handoff tests")
        self.factory = Mock(side_effect=self.open_programmer)
        for module in (workspace, service):
            self.enterContext(patch.object(module, "list_serial_ports", self.ports))
        self.enterContext(patch.object(workspace, "SerialTransport", self.monitor))
        self.enterContext(patch.object(service, "SerialTransport", self.open_loader))
        self.enterContext(patch("openmaxfire.programmer.find_ipecmd", side_effect=AssertionError))
        self.enterContext(patch("time.sleep"))

    def app(self, *, auto=False):
        return self.enterContext(workspace.Workspace(self.root, auto_connect=auto,
                                                      programmer_factory=self.factory))

    def assert_serial_idle(self):
        self.assertTrue(all(link.closed for link in self.monitor.transports + self.loaders),
                        "A previous serial handle is still open")

    def open_programmer(self, *, power_5v):
        # An alternate backend may claim its interface during construction.
        self.assert_serial_idle()
        self.device.power_5v = power_5v
        return self.device

    def open_loader(self, settings):
        self.assert_serial_idle()
        link = SimulatedLoaderTransport()
        link.settings = settings
        link.set_timeout = lambda timeout: None
        self.loaders.append(link)
        return link

    def test_shell_monitor_then_pickit_then_monitor(self):
        app = self.app()
        script = (f"connect {PORT} --baud 9600 --ack-live\n"
                  "service pickit --bench\nservice backup\ninfo\n"
                  f"connect {PORT} --baud 9600 --ack-live\nexit\n")
        with patch("sys.stdin", StringIO(script)), redirect_stdout(StringIO()), redirect_stderr(StringIO()) as err:
            self.assertEqual(cli._shell(app, False), 0, err.getvalue())
        first, second = self.monitor.transports
        self.assertTrue(first.closed)
        self.assertFalse(second.closed)
        self.assertTrue(all(frame[1:2] == b"R" for link in (first, second) for frame in link.writes))
        self.assertEqual(self.device.read.call_count, 2)
        self.assertFalse(app.run("service-info")["can_flash"])

    def test_failed_programmer_open_disarms_auto_discovery(self):
        app = self.app(auto=True)
        self.factory.side_effect = OSError("programmer unavailable")
        with self.assertRaisesRegex(OSError, "unavailable"):
            app.run("service-open", mode="pickit", ack=True)
        for _ in range(2):
            state = app.run("info")["connection"]
            self.assertFalse(state["auto_connect"] or state["connected"])
        self.ports.assert_not_called()
        self.assertFalse(self.monitor.transports)

    def test_invalid_programmer_request_does_not_close_active_monitor(self):
        app = self.app()
        old = app.run("connect", port=PORT, baudrate=9600, ack_live=True)["connection"]
        link, = self.monitor.transports
        for options in ({"ack": False}, {"ack": True, "power_5v": True}):
            with self.assertRaises(PermissionError):
                app.run("service-open", mode="pickit", **options)
            self.assertFalse(link.closed)
            self.assertEqual(app.run("info")["connection"]["session_id"], old["session_id"])
        self.factory.assert_not_called()

    def test_failed_j3_switch_retires_programmer_session(self):
        app = self.app()
        old = app.run("service-open", mode="pickit", ack=True)["connection"]["session_id"]
        with patch.object(workspace, "SerialTransport", side_effect=OSError("J3 busy")):
            with self.assertRaisesRegex(OSError, "J3 busy"):
                app.run("connect", port=PORT, baudrate=9600, ack_live=True)
        state = app.run("info")["connection"]
        self.assertFalse(state["connected"])
        self.assertNotEqual(state["session_id"], old)
        with self.assertRaisesRegex(ValueError, "Connection changed"):
            app.run("service-open", mode="pickit", ack=True, expected_session_id=old)
        self.device.read.assert_called_once()

    def test_failed_read_after_auto_monitor_does_not_reopen_port(self):
        app = self.app(auto=True)
        old = app.run("info")["connection"]
        self.assertTrue(old["connected"])
        self.ports.reset_mock()
        self.device.read.side_effect = OSError("missing target voltage")
        with self.assertRaisesRegex(OSError, "missing target voltage"):
            app.run("service-open", mode="pickit", ack=True)
        self.assert_serial_idle()
        new = app.run("info")["connection"]
        self.assertFalse(new["auto_connect"] or new["connected"])
        self.assertNotEqual(old["session_id"], new["session_id"])
        self.ports.assert_not_called()
        self.factory.assert_called_once_with(power_5v=False)
        self.device.read.assert_called_once()

    def test_failed_close_blocks_a_second_attempt_while_handle_is_still_open(self):
        app = self.app()
        app.run("connect", port=PORT, baudrate=9600, ack_live=True)
        link, = self.monitor.transports
        with patch.object(link, "close", side_effect=OSError("serial close failed")):
            for _ in range(2):
                with self.assertRaisesRegex(OSError, "serial close failed"):
                    app.run("service-open", mode="pickit", ack=True)
                self.assertFalse(link.closed)
                self.factory.assert_not_called()
                self.device.read.assert_not_called()
        # A deliberate new request can proceed once release succeeds.
        app.run("service-open", mode="pickit", ack=True)
        self.assertTrue(link.closed)
        self.device.read.assert_called_once()

    def test_disconnect_retries_release_after_a_failed_service_switch(self):
        app = self.app()
        app.run("connect", port=PORT, baudrate=9600, ack_live=True)
        link, = self.monitor.transports
        with patch.object(link, "close", side_effect=OSError("serial close failed")):
            with self.assertRaisesRegex(OSError, "serial close failed"):
                app.run("service-open", mode="pickit", ack=True)
            with self.assertRaisesRegex(OSError, "serial close failed"):
                app.run("disconnect")
            self.assertFalse(link.closed)
        self.assertFalse(app.run("disconnect")["connection"]["connected"])
        self.assertTrue(link.closed)
        self.factory.assert_not_called()

    def test_loader_probe_releases_port_before_programmer(self):
        app = self.app()
        app.run("connect", port=PORT, baudrate=9600, ack_live=True)
        opened = app.run("service-open", mode="loader", port=PORT, ack=True)
        self.assertEqual(opened["loader"], "stock")
        self.assertEqual(self.loaders[0].writes, [b"\xea"])
        self.assert_serial_idle()
        app.run("service-open", mode="pickit", ack=True)
        self.device.read.assert_called_once()

    def test_loader_close_failure_never_yields_an_open_handle_to_programmer(self):
        app = self.app()
        with patch.object(SimulatedLoaderTransport, "close", side_effect=OSError("loader close failed")):
            with self.assertRaisesRegex(OSError, "loader close failed"):
                app.run("service-open", mode="loader", port=PORT, ack=True)
            link, = self.loaders
            self.assertFalse(link.closed)
            with self.assertRaisesRegex(OSError, "loader close failed"):
                app.run("service-open", mode="pickit", ack=True)
            self.factory.assert_not_called()
            self.device.read.assert_not_called()
        app.run("service-open", mode="pickit", ack=True)
        self.assertTrue(link.closed)
        self.assertEqual(link.writes, [b"\xea"])
        self.device.read.assert_called_once()

    def test_failed_baud_probe_close_blocks_programmer_until_released(self):
        app = self.app()
        # With no fixed baud, detection uses a temporary port before any session exists.
        with patch.object(SimulatedTransport, "close", side_effect=OSError("probe close failed")):
            with self.assertRaisesRegex(OSError, "probe close failed"):
                app.run("connect", port=PORT, ack_live=True)
            probe, = self.monitor.transports
            self.assertFalse(probe.closed)
            frames = list(probe.writes)
            with self.assertRaisesRegex(OSError, "probe close failed"):
                app.run("service-open", mode="pickit", ack=True)
            self.factory.assert_not_called()
        app.run("service-open", mode="pickit", ack=True)
        self.assertTrue(probe.closed)
        self.assertEqual(probe.writes, frames)
        self.device.read.assert_called_once()

    def test_socket_power_blocks_j3_plan_then_explicit_new_connection_is_external(self):
        app = self.app()
        app.run("service-open", mode="pickit", power_5v=True, socket_only=True, ack=True)
        app.run("service-backup")
        with self.assertRaisesRegex(PermissionError, "socket"):
            app.run("service-plan", route="j3", version="2.06", loader="stock", port=PORT)
        self.ports.assert_not_called()
        self.assertFalse(self.loaders)
        self.assertFalse(self.monitor.transports)
        app.run("disconnect")
        # The test models a new, externally powered setup after manual changes.
        new = app.run("service-open", mode="pickit", ack=True)
        self.assertFalse(new["power_5v"] or new["can_flash"])
        self.factory.assert_called_with(power_5v=False)

    def test_stale_auto_request_waiting_on_programmer_cannot_open_j3(self):
        app = self.app()
        token = app.run("info")["connection"]["session_id"]
        reading, requested, resume = Event(), Event(), Event()

        def read():
            reading.set()
            self.assertTrue(resume.wait(5))
            self.ports.assert_not_called()
            return self.device.read.return_value

        def reconnect():
            requested.set()
            return app.run("connect", auto=True, expected_session_id=token)

        self.device.read.side_effect = read
        with ThreadPoolExecutor(max_workers=2) as workers:
            opening = workers.submit(app.run, "service-open", mode="pickit", ack=True, expected_session_id=token)
            try:
                self.assertTrue(reading.wait(5))
                pending = workers.submit(reconnect)
                self.assertTrue(requested.wait(5))
            finally:
                resume.set()
            self.assertEqual(opening.result()["mode"], "pickit")
            with self.assertRaisesRegex(ValueError, "Connection changed"):
                pending.result()
        self.ports.assert_not_called()
        self.assertFalse(self.monitor.transports)
