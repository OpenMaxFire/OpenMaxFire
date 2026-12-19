"""Exercise the application's public dispatch boundary without a physical port."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from openmaxfire import PROFILES, SafetyInterlockError, SerialPortInfo, SimulatedTransportFactory
from openmaxfire.app import workspace


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory())) / "data"
        self.clock = self.enterContext(patch.object(workspace, "time"))
        self.clock.monotonic.return_value = 20.0
        self.app = self.enterContext(workspace.Workspace(self.directory, simulate=True))

    def run_action(self, action, **params):
        result = self.app.run(action, **params)
        self.assertIn("connection", result)
        self.assertIn("session_features", result)
        return json.loads(json.dumps(result, allow_nan=False))

    def test_startup_and_history_never_use_a_port_or_seed_the_audit(self):
        with patch.object(workspace, "SerialTransport") as port:
            with workspace.Workspace(self.directory, simulate=True) as app:
                count = app.session.audit.checkpoint()
                info = app.run("info")
                self.assertEqual(info["connection"]["profile"], "2.06")
                self.assertTrue(info["session_features"]["control"])
                history = info["history"]
                self.assertEqual(len(history), 30)
                self.assertTrue(all(row["elapsed_seconds"] < 0 for row in history))
                self.assertGreater(len({row["exhaust_fan_rpm"] for row in history}), 1)
                history[-1].clear()
                self.assertTrue(app.run("info")["history"][-1])
                self.assertEqual(app.session.audit.checkpoint(), count)
            port.assert_not_called()
            with self.assertRaises(RuntimeError):
                app.run("connect")
        self.assertEqual(list(self.directory.iterdir()), [self.directory / "logs"])

    def test_default_disconnected_no_hardware_discovery(self):
        with patch.object(workspace, "list_serial_ports", side_effect=AssertionError), \
                patch.object(workspace, "SerialTransport", side_effect=AssertionError), \
                workspace.Workspace(self.directory) as app:
            for _ in range(2):
                state = app.run("info")["connection"]
                self.assertFalse(state["connected"] or state["auto_connect"])

    def test_opt_in_hotplug_selects_one_ftdi_and_disconnect_pauses_discovery(self):
        factory = SimulatedTransportFactory("fw202-format04", port="J3")
        ports = [SerialPortInfo("other")]
        cable = SerialPortInfo("J3", vid=0x0403, pid=0x6001)
        with patch.object(workspace, "list_serial_ports", return_value=ports), \
                patch.object(workspace, "SerialTransport", factory), patch("time.sleep"), \
                workspace.Workspace(self.directory, auto_connect=True) as app:
            initial = app.run("info")
            self.assertIsNone(initial["identity"])
            self.assertFalse(initial["connection"]["simulated"])
            self.assertTrue(initial["connection"]["auto_connect"])
            self.assertIsNone(app.session)
            ports.extend([cable, SerialPortInfo("extra", vid=0x0403, pid=0x6001)])
            self.assertFalse(app.run("info")["connection"]["connected"])
            self.assertEqual(len(factory.transports), 0)
            ports.pop()
            fresh = app.run("info")["connection"]
            self.assertTrue(fresh["connected"] and fresh["read_only"])
            self.assertEqual(fresh["profile"], "2.02")
            self.assertNotEqual(initial["connection"]["session_id"], fresh["session_id"])
            app.run("disconnect")
            self.assertFalse(app.run("info")["connection"]["connected"])
            self.assertTrue(app.run("connect", auto=True)["connection"]["connected"])
            self.assertTrue(all(cmd[1:2] == b"R" for t in factory.transports for cmd in t.writes))

    def test_profiles_apply_and_verify_controls_through_real_session(self):
        for p in PROFILES:
            with self.subTest(profile=p.key):
                info = self.run_action("connect", profile=p.firmware_version)
                connection = info["connection"]
                self.assertEqual(connection["profile_key"], p.key)
                self.assertEqual(connection["format"], f"{p.data_format:02X}")
                self.assertEqual(connection["baudrate"], p.baudrates[0])
                self.assertEqual(info["identity"]["profile_key"], p.key)
                self.assertTrue(connection["connected"] and connection["simulated"])
                self.assertFalse(connection["read_only"])
                initial = self.run_action("status")["snapshot"]
                self.assertEqual(initial["current_heat_level"], 4)
                self.assertEqual(initial["target_heat_level"], 4)
                self.assertTrue(initial["fresh"])
                readings = initial["telemetry"]
                self.assertGreater(readings["ash_level"], 0)
                for name in ("exhaust_fan_rpm", "ash_target", "feed_on_seconds"):
                    self.assertEqual(readings[name] is None, p.data_format == 4)
                self.clock.monotonic.return_value += 5
                change = self.run_action("status")["snapshot"]["telemetry"]
                self.assertNotEqual(readings["thermocouple_points"], change["thermocouple_points"])
                plan = self.run_action("control", command="heat", level=1)
                self.assertEqual(len(plan["plan"]["operations"]), 3)
                self.assertFalse(plan["applied"])
                self.assertTrue(all(
                    event.data[1:2] == b"R" for event in self.app.session.audit.events
                    if event.direction == "tx"
                ))
                for command, target in (("up", 5), ("down", 4), ("heat", 8)):
                    result = self.run_action(
                        "control", command=command, apply=True,
                        **({"level": target} if command == "heat" else {}),
                    )["result"]
                    self.assertEqual(result["outcome"], "verified")
                    self.assertEqual(result["after"]["target_heat_level"], target)
                    self.assertEqual(result["source"], "simulated")
                limited = self.run_action("control", command="up", apply=True)
                self.assertEqual(limited["result"]["outcome"], "already_satisfied")
                self.assertFalse(limited["applied"])
                off = self.run_action("control", command="off", apply=True)["result"]
                self.assertEqual(off["after"]["operating_state"]["phase"], "off")
                self.assertEqual(off["after"]["telemetry"]["convection_percent"], 0)
                locked = self.run_action("control", command="down", apply=True)
                self.assertEqual(locked["result"]["outcome"], "rejected")
                self.assertFalse(locked["applied"])
                on = self.run_action("control", command="on", apply=True)["result"]
                self.assertEqual(on["after"]["operating_state"]["phase"], "prefill")
                self.clock.monotonic.return_value += 9
                self.assertEqual(self.run_action("status")["snapshot"]["current_heat_level"], 8)
        self.assertEqual(list(self.directory.iterdir()), [self.directory / "logs"])

    def test_refresh_retains_sample_ages_and_heat_changes_until_new_connection(self):
        first = self.run_action("info")["history"]
        self.clock.monotonic.return_value += 3
        self.run_action("control", command="heat", level=6, apply=True)
        sample = self.run_action("status")["snapshot"]
        self.clock.monotonic.return_value += 15
        history = self.run_action("info")["history"]
        self.assertEqual(len(history), len(first) + 1)
        self.assertEqual(history[0]["elapsed_seconds"], first[0]["elapsed_seconds"] - 18)
        self.assertEqual(history[-1]["elapsed_seconds"], -15)
        self.assertEqual(history[-1]["current_heat_level"], 6)
        self.assertEqual(history[-1]["exhaust_fan_rpm"], sample["telemetry"]["exhaust_fan_rpm"])
        self.assertEqual(self.run_action("info")["history"], history)
        new = self.run_action("connect", profile="2.06")
        self.assertEqual(new["history"], first)

    def test_demo_inputs_propagate_to_the_matching_registers_and_telemetry(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key):
                initial = self.run_action("connect", profile=profile.key)
                self.assertEqual(initial["demo"], {
                    "fuel": "B", "thermostat_demand": True, "door_open": False,
                    "drawer_open": False, "fan_trim": 128, "feed_trim": 128,
                })
                self.assertEqual(initial["panel_led_mask"], 0x0F)
                self.assertEqual(self.run_action("read", address=6)["value"], 3)
                count = self.app.session.audit.checkpoint()
                updated = self.run_action(
                    "demo", fuel="A", thermostat_demand=False, fan_trim=0, feed_trim=255,
                )
                self.assertEqual(self.app.session.audit.checkpoint(), count)
                self.assertEqual(self.run_action("read", address=9)["value"], 0)
                self.assertEqual(self.run_action("read", address=10)["value"], 255)
                status = self.run_action("status")
                self.assertEqual(status["demo"], updated["demo"])
                view = status["snapshot"]
                self.assertTrue(view["physical_inputs"]["fuel_a_corn"])
                self.assertFalse(view["thermostat_demand"])
                self.assertEqual(view["controller_registers"]["CR06"], "07")
                self.assertEqual((view["current_heat_level"], view["target_heat_level"]), (1, 4))
                self.assertEqual(view["telemetry"]["fan_pot_raw"], 0)
                self.assertEqual(view["telemetry"]["feed_pot_raw"], 255)
                self.clock.monotonic.return_value += 2
                self.assertEqual(self.run_action("status")["panel_led_mask"], 0)
                self.run_action("control", command="heat", level=6, apply=True)
                self.run_action("demo", thermostat_demand=True)
                resumed = self.run_action("status")
                self.assertEqual(resumed["snapshot"]["current_heat_level"], 6)
                self.assertEqual(resumed["panel_led_mask"], 0x3F)
                self.assertEqual(resumed["demo"]["feed_trim"], 255)
                self.run_action("control", command="off", apply=True)
                for demand in (False, True):
                    self.run_action("demo", thermostat_demand=demand)
                    self.assertEqual(self.run_action("status")["snapshot"]["operating_state"]["phase"], "off")

    def test_simulated_ash_and_flue_follow_profile_and_configuration(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key):
                self.run_action("connect", profile=profile.key)
                initial = self.run_action("status")
                view = initial["snapshot"]
                fields = view["telemetry"]
                self.assertTrue(view["physical_inputs"]["feeder_wheel_sensor"])
                self.clock.monotonic.return_value += 5
                stopped = self.run_action("status")["snapshot"]
                self.assertFalse(stopped["physical_inputs"]["feeder_wheel_sensor"])
                self.assertEqual(view["controller_registers"]["CR07"], (
                    "0B" if profile.data_format == 4 else "16"
                ))
                if profile.data_format == 4:
                    self.assertEqual(fields["display_led_raw"], 0)
                    self.assertIsNone(view["alarms"]["fault_code"])
                    self.assertEqual(view["diagnostic_bytes"], {})
                    self.assertEqual(initial["ash_estimate"]["status"], "unavailable")
                    self.assertIsNone(fields["fan_trim_percent"])
                    self.assertEqual(fields["format04_feed_on_raw"], 180)
                    continue
                self.assertEqual(fields["display_led_raw"], 15)
                self.assertEqual(fields["fan_trim_percent"], 0.1)
                self.assertTrue(view["flue_monitor"])
                self.assertEqual("T1E" in view["telemetry_bytes"], profile.firmware_version == "2.71")
                self.assertEqual(view["flue_log_fields"] is not None, profile.firmware_version == "2.71")
                self.assertEqual(view["diagnostic_bytes"]["DW03"], "00")
                self.assertNotIn("DW0D", view["diagnostic_bytes"])
                self.assertNotIn("DW10", view["diagnostic_bytes"])
                self.assertIn("DW1F", view["diagnostic_bytes"])
                self.assertEqual(initial["ash_estimate"]["status"], "estimated")
                self.clock.monotonic.return_value += 8
                later = self.run_action("status")
                ash = later["snapshot"]["telemetry"]["ash_level"]
                self.assertEqual(ash - fields["ash_level"], initial["ash_estimate"]["increment"])
                self.assertLess(later["ash_estimate"]["seconds"], initial["ash_estimate"]["seconds"])
                self.run_action("demo", fan_trim=255, feed_trim=255)
                adjusted = self.run_action("status")["snapshot"]["telemetry"]
                self.assertGreater(adjusted["exhaust_target_rpm"], fields["exhaust_target_rpm"])
                self.assertLess(adjusted["feed_cycle_seconds"], fields["feed_cycle_seconds"])
                self.run_action("edit", edits={"fuel_b.ash_increment.level_4": 27}, apply=True)
                self.assertEqual(self.run_action("status")["ash_estimate"]["increment"], 27)
                self.run_action("demo", fuel="A")
                self.assertEqual(self.run_action("status")["ash_estimate"]["fuel"], "A")

    def test_demo_door_drawer_timers_and_control_interlocks(self):
        self.run_action("demo", door_open=True, drawer_open=True)
        self.clock.monotonic.return_value += 16
        status = self.run_action("status")
        view = status["snapshot"]
        self.assertTrue(view["physical_inputs"]["firebox_door_open"])
        self.assertTrue(view["physical_inputs"]["ash_drawer_open"])
        self.assertEqual(view["telemetry"]["fire_door_timer_raw"], 48)
        self.assertEqual(view["telemetry"]["ash_drawer_timer_raw"], 3)
        self.assertEqual(view["alarms"]["raw"], 8)
        with self.assertRaises(SafetyInterlockError):
            self.app.run("control", command="up", apply=True)
        self.assertTrue(self.run_action("control", command="off", apply=True)["applied"])
        self.run_action("demo", door_open=False)
        with self.assertRaises(SafetyInterlockError):
            self.app.run("control", command="on", apply=True)
        self.run_action("demo", drawer_open=False)
        self.assertTrue(self.run_action("control", command="on", apply=True)["applied"])
        for phase in ("prefill", "started", "starting", "ignited", "operating"):
            self.assertEqual(self.run_action("status")["snapshot"]["operating_state"]["phase"], phase)
            self.clock.monotonic.return_value += 2

    def test_demo_rejects_invalid_inputs_atomically(self):
        before = self.run_action("demo")["demo"]
        for params in ({"fuel": "C"}, {"fan_trim": True}, {"feed_trim": 256}, {"fan_trim": -1},
                       {"fan_trim": 3.5}, {"drawer_open": "yes"}, {"door_open": 1},
                       {"thermostat_demand": None}, {"fuel": "A", "unexpected": 3}):
            with self.subTest(params=params), self.assertRaises(ValueError):
                self.app.run("demo", **params)
        self.assertEqual(self.run_action("demo")["demo"], before)
        self.run_action("disconnect")
        with self.assertRaises(ValueError):
            self.app.run("demo", fuel="A")

    def test_invalid_inputs_never_open_a_port_or_send_buttons(self):
        count = self.app.session.audit.checkpoint()
        with patch.object(workspace, "SerialTransport") as port, \
                patch.object(workspace, "list_serial_ports", return_value=[SerialPortInfo("COM2")]):
            for action, cases in {
                "info": [{"path": "secret"}], "firmware": [{}], "ports": [{"open": True}],
                "check-patch": [{"apply": True}, {"address": 0}, {"expected_session_id": "old"}],
                "connect": [{"profile": "2.73"}, {"port": "COM2"}, {"port": "COM2", "ack_live": 1},
                            {"ack_live": True, "port": "COM2", "profile": "2.06"},
                            {"ack_live": True, "port": "COM2", "baudrate": 9600.0},
                            {"ack_live": True, "port": "/tmp/unlisted"}, {"baudrate": 9600}],
                "control": [{"command": "heat", "level": n} for n in (True, "1", 0, 9, 4.5)] + [
                    {"command": "off", "level": None}, {"command": "on", "apply": 1},
                    {"command": "down", "apply": "true"}, {"command": "reset", "apply": True},
                    {"command": "up", "apply": True, "port": "COM2"},
                ],
            }.items():
                for params in cases:
                    with self.subTest(action=action, params=params), self.assertRaises((ValueError, PermissionError)):
                        self.app.run(action, **params)
            port.assert_not_called()
        self.assertEqual(self.app.session.audit.checkpoint(), count)

    def test_serial_path_is_read_only_through_detection_and_all_delegates(self):
        # Replace only the OS adapter. The real connection path and read gate remain in use.
        factory = SimulatedTransportFactory("fw271-format07", port="TEST")
        with patch.object(workspace, "SerialTransport", factory), \
                patch.object(workspace, "list_serial_ports", return_value=[SerialPortInfo("TEST")]), \
                patch("time.sleep"):
            self.assertEqual(self.run_action("ports")["ports"][0]["device"], "TEST")
            self.assertFalse(factory.transports)
            info = self.run_action("connect", port="TEST", ack_live=True)
            self.assertEqual(info["connection"]["baudrate"], 19200)
            self.assertFalse(info["connection"]["simulated"])
            self.assertTrue(info["connection"]["read_only"])
            self.assertFalse(info["session_features"]["control"])
            self.assertNotIn("history", info)
            self.assertNotIn("demo", info)
            marker = self.app.session.audit.checkpoint()
            with self.assertRaises(PermissionError):
                self.app.run("demo", door_open=True)
            self.assertEqual(self.app.session.audit.checkpoint(), marker)
            self.assertNotIn("history", self.run_action("info"))
            port = factory.transports[-1]
            self.assertFalse(any(cmd in (b"CRF0", b"CRF1") for t in factory.transports for cmd in t.writes))
            port.controller.registers.update({("C", 0xF0): 0x4F, ("C", 0xF1): 0xA1})
            before = len(port.writes)
            result = self.run_action("check-patch")
            self.assertEqual(port.writes[before:], [b"CRF0", b"CRF1"])
            self.assertEqual((result["status"], result["version"]), ("detected", 1))
            self.assertTrue(result["connection"]["read_only"])
            self.assertEqual(result["session_features"], info["session_features"])
            port.controller.faults.drop_reads.add(("C", 0xF1))
            self.assertEqual(self.run_action("check-patch")["status"], "timeout")
            port.queue_incoming(b"CR04AA\n")
            port.controller.registers["C", 4] = 35
            marker = self.app.session.audit.checkpoint()
            check = self.run_action("checkout", mode="read", number=25, observed=True)
            self.assertEqual(check["rows"][24]["observations"]["CR04"], 35)
            self.assertEqual(self.app.session.audit.events[marker].data, b"CR04AA\n")
            self.assertEqual(self.run_action("read", address=8)["value"], 7)
            self.assertIn("plan", self.run_action("control", command="off"))
            with self.assertRaises(PermissionError):
                self.app.run("control", command="off", apply=True)
            with self.assertRaises(PermissionError):
                self.app.run("edit", edits={"fuel_a.feed.level_1": 50}, apply=True)
            with self.assertRaises(PermissionError):
                self.app.session.client.write_register(3, 1, unit="A")
            self.run_action("disconnect")
            self.assertTrue(all(t.closed for t in factory.transports))
            self.assertTrue(all(cmd[1:2] == b"R" for t in factory.transports for cmd in t.writes))

    def test_audit_replays_offline_and_sessions_do_not_mix(self):
        self.run_action("log", operation="start")
        current = self.run_action("status")
        first = current["connection"]["session_id"]
        old = self.app.session
        disconnected = self.run_action("disconnect")
        self.assertFalse(disconnected["connection"]["connected"])
        self.assertIsNone(disconnected["session_features"])
        self.assertEqual(self.run_action("log", operation="export")["rows"], 1)
        self.assertTrue(old.closed)
        with self.assertRaises(ValueError):
            self.app.run("status")
        capture = self.run_action("audit")
        self.assertTrue(capture["audit"]["closed"])
        replay = self.run_action("replay", text=capture["jsonl"])
        self.assertGreater(replay["parsed_frames"], 0)
        self.assertEqual(replay["snapshot"]["current_heat_level"], 4)
        self.assertFalse(replay["connection"]["connected"])
        self.run_action("connect", profile="fw202-format04")
        self.assertEqual(self.run_action("log")["rows"], 0)
        with self.assertRaises(ValueError):
            self.app.run("control", command="up", apply=True, expected_session_id=first)
        self.assertEqual(self.run_action("status")["snapshot"]["target_heat_level"], 4)
        self.assertEqual(list(self.directory.iterdir()), [self.directory / "logs"])

    def test_failed_live_open_retires_simulator_instead_of_silently_reusing_it(self):
        token = self.run_action("info")["connection"]["session_id"]
        with patch.object(workspace, "list_serial_ports", return_value=[SerialPortInfo("TEST")]), \
                patch.object(workspace, "SerialTransport", side_effect=OSError("busy")):
            with self.assertRaises(OSError):
                self.app.run("connect", port="TEST", baudrate=9600, ack_live=True)
        info = self.run_action("info")
        self.assertFalse(info["connection"]["connected"])
        self.assertNotEqual(info["connection"]["session_id"], token)
        self.assertNotIn("history", info)
        with self.assertRaises(ValueError):
            self.app.run("control", command="on", apply=True)

    def test_seeded_settings_can_be_restored_after_edit(self):
        original = self.run_action("backup")["document"]
        changed = self.run_action(
            "edit", edits={"fuel_b.convection_tc_100_percent": 120}, apply=True,
        )
        self.assertTrue(changed["applied"])
        self.assertNotEqual(self.run_action("backup")["document"]["raw_sha256"], original["raw_sha256"])
        restored = self.run_action("restore", document=json.dumps(original), apply=True)
        self.assertTrue(restored["applied"])
        self.assertEqual(restored["execution"]["observed_sha256"], original["raw_sha256"])

    def test_stale_tabs_cannot_race_a_switch(self):
        token = self.run_action("info")["connection"]["session_id"]

        def connect(profile):
            try:
                return self.app.run("connect", profile=profile, expected_session_id=token)
            except ValueError:
                return None

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(connect, ("2.70", "2.71")))
        self.assertEqual(results.count(None), 1)
        self.assertIn(self.run_action("info")["connection"]["profile"], ("2.70", "2.71"))

    def test_rotate_between_actions_without_splitting_control_span(self):
        with patch.object(workspace, "_AUDIT_LIMIT", 100):
            first = self.app.session.audit.checkpoint()
            result = self.run_action("control", command="up", apply=True)["result"]
            audit = self.run_action("audit")["audit"]
            self.assertEqual(audit["metadata"]["discarded_events"], first)
            self.assertEqual(audit["span"], result["audit_span"])
            self.assertEqual(result["outcome"], "verified")
            self.assertEqual(audit["session_id"], self.run_action("info")["connection"]["session_id"])


if __name__ == "__main__":
    unittest.main()
