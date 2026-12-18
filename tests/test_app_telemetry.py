"""App actions against the library's simulator and archived wire traffic."""

import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from openmaxfire import ControllerSession, PROFILES, SimulatedController, TelemetryRecorder
from openmaxfire.app.telemetry import Telemetry, _alarm_summary, _flue
from openmaxfire.protocol import parse_response_line


LIVE = Path(__file__).resolve().parents[1] / "research/live"


def readings(result):
    return {row["key"]: row for row in result["readings"]}


class AppTelemetryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.telemetry = Telemetry()
        self.addCleanup(self.telemetry.close)
        self.device = SimulatedController(
            "fw206-format05",
            telemetry={
                0x00: 21, 0x01: 5, 0x04: 127,
                0x09: 0x43, 0x0A: 0, 0x0B: 100, 0x0C: 1, 0x0D: 24,
                0x0E: 0, 0x0F: 120, 0x10: 4, 0x11: 56, 0x13: 8, 0x14: 5,
            },
        )
        self.session = self.enterContext(ControllerSession.simulated(controller=self.device))
        self.device.requests.clear()

    def call(self, action, **params):
        result = self.telemetry.handle(self.session, action, params, self.root)
        return json.loads(json.dumps(result, allow_nan=False))

    def tearDown(self):
        self.assertTrue(all(req.opcode == "R" for req in self.device.requests))
        self.assertEqual(list(self.root.iterdir()), [])

    def test_status_has_distinct_current_and_target_and_one_explicit_poll(self):
        self.assertFalse(self.device.requests)
        report = self.call("status")
        self.assertEqual([(r.unit, r.address) for r in self.device.requests],
                         [("C", i) for i in range(15)])
        self.assertEqual(report["snapshot"]["current_heat_level"], 4)
        self.assertEqual(report["snapshot"]["target_heat_level"], 6)
        self.assertEqual(report["alarm_history"][0]["raw"], 8)
        rows = readings(report)
        self.assertEqual(rows["telemetry.exhaust_fan_rpm"]["value"], 3048)
        self.assertEqual(rows["telemetry.exhaust_fan_rpm"]["unit"], "rpm")
        cycle = rows["telemetry.feed_cycle_seconds"]
        self.assertEqual((cycle["source"], cycle["raw"]), ("T0E/T0F/T10/T11", "00 78 04 38"))
        self.assertEqual((cycle["value"], cycle["unit"]), (10, "s"))
        self.assertIsInstance(cycle["age_seconds"], float)
        self.assertFalse(cycle["stale"])
        self.assertEqual(report["log"]["state"], "idle")

    def test_ash_display_and_selected_log_use_same_validated_settings(self):
        self.assertEqual(self.call("status")["ash_estimate"]["reason"], "missing_configuration")
        self.call("diagnostics")
        self.call("log", operation="start", format="json", fields=["ash_estimate.log_value"])
        self.device.requests.clear()
        self.assertEqual(self.call("status")["ash_estimate"]["display"], "00:30")
        self.assertEqual(len(self.device.requests), 15)
        first, = json.loads(self.call("log", operation="export")["text"])
        self.assertEqual(first["ash_estimate.log_value"], "00.50")
        self.device.registers["A", 1] ^= 0xFF
        self.call("diagnostics")
        self.assertEqual(self.call("status")["ash_estimate"]["reason"], "invalid_configuration")

    def test_flue_monitor_keeps_slot_addresses_unknowns_and_expiration(self):
        for frame in (b"DW0001", b"DW0600", b"DW070C", b"DW17FF", b"DW190A", b"DW1803"):
            self.session.monitor.observe(parse_response_line(frame))
        first = self.call("status")
        f = first["flue"]
        self.assertEqual(len(f["fields"]), 16)
        self.assertEqual(f["fields"][7]["label"], "Sample timer")
        self.assertIsNone(f["fields"][13]["value"])
        self.assertEqual(f["warning_history"], [None] * 7 + [255])
        self.assertEqual(f["normal_history"], [3, 10] + [None] * 6)
        self.assertEqual(f["samples"][0]["history_maximum_raw"], 0)
        self.assertEqual(first["alarm_summary"]["title"], "Flue warning")
        self.assertEqual(len(self.call("status")["flue"]["samples"]), 2)
        monitor = self.session.monitor
        expired = monitor.typed_snapshot(now_monotonic_ns=monitor.last_monotonic_ns + 11_000_000_000)
        stale = _flue(expired)
        self.assertTrue(stale["fields"][0]["stale"])
        self.assertIsNone(stale["fields"][0]["value"])
        self.assertEqual(stale["alerts"], [])
        self.assertIsNone(_alarm_summary(expired, stale)["active"])

    def test_flue_profile_boundaries_and_latest_271_arrival(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key), ControllerSession.simulated(profile) as session:
                for frame in (b"DW0300", b"DW070C", b"DW1F33", b"DW180B"):
                    session.monitor.observe(parse_response_line(frame))
                status = Telemetry().handle(session, "status", {}, self.root)
                flue = status["flue"]
                if profile.data_format == 4:
                    self.assertFalse(flue["supported"])
                    self.assertEqual(flue["fields"], [])
                    self.assertEqual(flue["samples"], [])
                    continue
                self.assertTrue(flue["supported"])
                if profile.data_format == 7:
                    self.assertIn("constant zero", flue["fields"][3]["note"])
                if profile.firmware_version == "2.71":
                    self.assertEqual(flue["fields"][7]["label"], "Low temperature count")
                    self.assertEqual(status["snapshot"]["flue_log_fields"]["recent_sample_raw"], 11)
                else:
                    self.assertEqual(flue["fields"][7]["label"], "Sample timer")

    def test_owner_alarm_hints_keep_other_alarm_bits_and_switches_separate(self):
        first = self.call("status")
        self.assertEqual(first["alarm_summary"]["title"], "Firebox door warning")
        self.assertEqual(first["alarm_history"][0]["title"], "Firebox door warning")
        self.device.telemetry[0x13] = 0x10
        second = self.call("status")
        self.assertIn("multiple causes", second["alarm_summary"]["hint"])
        self.assertIsNone(second["snapshot"]["alarms"]["ash_drawer_warning"])
        self.device.telemetry[0x13] = 0
        last = self.call("status")
        self.assertFalse(last["alarm_summary"]["active"])
        self.assertEqual(last["alarm_history"][-1]["title"], "Clear reading")

    def test_profile_specific_sources_follow_the_typed_api(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key), ControllerSession.simulated(profile) as session:
                report = Telemetry().handle(session, "status", {}, self.root)
                rows = readings(report)
                early = profile.data_format == 4
                self.assertEqual(rows["operating_state.label"]["source"], "T0C" if early else "T09")
                self.assertEqual(rows["target_heat_level"]["source"], "T0B" if early else "T14")
                self.assertEqual(rows["telemetry.board_temperature_c"]["source"], "CR04")
                self.assertEqual(rows["telemetry.exhaust_fan_count"]["source"], "CR05")
                self.assertEqual("telemetry.exhaust_fan_rpm" in rows, not early)

    def test_diagnostics_performs_complete_read_and_exposes_invalid_checksum(self):
        result = self.call("diagnostics")
        self.assertEqual(result["source"], "simulated")
        self.assertEqual([check["outcome"] for check in result["checks"]], ["pass"] * 3)
        self.assertEqual(result["ash_estimate"]["display"], "00:30")
        self.assertEqual(result["ash_estimate"]["log_value"], "00.50")
        self.assertEqual([r.address for r in self.device.requests if r.unit == "A"], list(range(256)))
        self.device.registers["A", 1] ^= 0xFF
        result = self.call("diagnostics")
        self.assertFalse(result["configuration"]["validation"]["valid"])
        self.assertIsNone(result["configuration"]["fields"])
        self.assertIn("fail", [check["outcome"] for check in result["checks"]])
        self.assertEqual(result["ash_estimate"]["reason"], "invalid_configuration")

    def test_register_reads_and_unknown_parameters(self):
        for unit, address in (("C", 2), ("A", 255), ("D", 5)):
            row = self.call("read", address=address, unit=unit)
            self.assertEqual(row["register"], f"{unit}R{address:02X}")
            self.assertEqual(row["hex"], f"{row['value']:02X}")
        for params in ({"address": True}, {"address": -1}, {"address": 256},
                       {"address": 0, "unit": "CW"}, {"address": 1, "value": 3}, {}):
            with self.assertRaises(ValueError):
                self.call("read", **params)
        with self.assertRaises(ValueError):
            self.call("status", path="../output")
        self.assertEqual(len(self.device.requests), 3)

    def test_json_log_pause_resume_and_export_do_not_initiate_traffic(self):
        fields = ["target_heat_level", "telemetry.board_temperature_c", "telemetry_bytes.T14"]
        options = self.call("log", operation="fields")
        self.assertEqual(options["available_fields"], list(TelemetryRecorder.available_fields()))
        self.call("log", operation="start", format="json", fields=fields)
        self.assertEqual(json.loads(self.call("log", operation="export")["text"]), [])
        self.assertFalse(self.device.requests)
        self.assertEqual(self.call("status")["log"]["rows"], 1)
        self.call("log", operation="pause")
        self.device.telemetry[0x14] = 1
        self.assertEqual(self.call("status")["log"]["rows"], 1)
        first, = json.loads(self.call("log", operation="export")["text"])
        self.assertEqual(list(first), fields)
        self.assertEqual(list(first.values()), [6, 21, "05"])
        self.call("log", operation="resume")
        self.assertEqual(self.call("status")["log"]["rows"], 2)
        self.assertEqual(self.call("log", operation="stop")["state"], "stopped")
        self.assertEqual(len(self.device.requests), 45)
        self.call("status")
        export = self.call("log", operation="export")
        self.assertEqual(export["rows"], 2)
        self.assertEqual(json.loads(export["text"])[1]["target_heat_level"], 2)
        with self.assertRaises(ValueError):
            self.call("log", operation="start", fields=["not_a_field"])
        self.assertEqual(self.call("log", operation="export"), export)

    def test_csv_and_jsonl_restart_only_after_stopping(self):
        for fmt in ("csv", "jsonl"):
            self.call("log", operation="start", format=fmt, fields=["target_heat_level"])
            with self.assertRaises(ValueError):
                self.call("log", operation="start")
            self.call("status")
            self.call("log", operation="stop")
            export = self.call("log", operation="export")
            self.assertEqual(export["rows"], 1)
            if fmt == "csv":
                self.assertEqual(list(csv.reader(io.StringIO(export["text"]))),
                                 [["target_heat_level"], ["6"]])
            else:
                self.assertEqual(json.loads(export["text"]), {"target_heat_level": 6})
            with self.assertRaises(ValueError):
                self.call("log", operation="export", path="arbitrary.json")

    def test_large_active_log_can_continue_after_export(self):
        self.call("log", operation="start", format="jsonl",
                  fields=list(TelemetryRecorder.available_fields()))
        for _ in range(16):
            self.telemetry.handle(self.session, "status", {}, self.root)
        first = self.call("log", operation="export")["text"]
        self.assertGreater(len(first), 1 << 20)
        self.device.telemetry[0x14] = 1
        self.call("status")
        self.call("log", operation="stop")
        final = self.call("log", operation="export")["text"]
        self.assertTrue(final.startswith(first))
        self.assertEqual(json.loads(final[len(first):])["target_heat_level"], 2)

    def test_replay_early_alarm_has_no_effect_on_session_or_log(self):
        path = LIVE / "2026-08-23-fw202-control-faults/captures/fw202-fault8-traffic.jsonl"
        self.call("log", operation="start")
        report = self.call("replay", text=path.read_text(encoding="utf-8"))
        self.assertEqual(report["snapshot"]["profile_key"], "fw202-format04")
        self.assertEqual([e["indicator_mask"] for e in report["alarm_history"]], [0, 128])
        self.assertEqual(report["alarm_history"][-1]["title"], "Feeder-wheel failure")
        self.assertEqual(readings(report)["alarms.indicator_active_mask"]["raw"], "00")
        self.assertEqual(report["history"][-1]["alarm"], 128)
        self.assertFalse(self.device.requests)
        self.assertEqual(self.call("log", operation="status")["rows"], 0)
        self.assertEqual(self.session.monitor.alarm_history, ())

    def test_real_cooldown_without_connection(self):
        folder = LIVE / "2026-08-30-fw206-compatibility/live-qualification"
        text = (folder / "checksum-valid-cooldown-traffic.jsonl").read_text(encoding="utf-8")
        result = self.telemetry.handle(None, "replay", {"text": text}, self.root / "missing")
        self.assertEqual(result["parsed_frames"], 10595)
        self.assertIn("cooldown", {point["phase"] for point in result["history"]})
        last = result["history"][-1]
        self.assertEqual((last["phase"], last["target_heat_level"]), ("off", 1))
        self.assertGreater(last["elapsed_seconds"], 800)
        self.assertTrue(readings(result)["flue_monitor.warning_raw"]["source"].startswith("DW"))

    def test_replay_stale_evidence_missing_bytes_and_malformed_input(self):
        events = [
            {"event": "traffic", "direction": direction, "monotonic_ns": ns, "data_hex": raw.hex()}
            for ns, direction, raw in (
                (0, "rx", b"CR0805\nT0943\nT0A01\nbad\nT0B02\nT0D"),
                (11_000_000_000, "tx", b"CR00"),
            )
        ]
        result = self.call("replay", text="\ufeff" + "\r\n".join(map(json.dumps, events)))
        self.assertEqual(result["malformed_lines"], 1)
        self.assertEqual(bytes.fromhex(result["trailing_bytes_hex"]), b"T0D")
        self.assertFalse(result["history"][-1]["fresh"])
        row = readings(result)["telemetry.ash_level"]
        self.assertEqual(row["raw"], "01 02")
        self.assertTrue(row["stale"])
        self.assertIsNone(row["value"])
        for params in ({"path": "capture.jsonl"}, {"text": "not json"}, {"text": None}):
            with self.assertRaises(ValueError):
                self.call("replay", **params)
        self.assertFalse(self.device.requests)

    def test_dense_untimed_replay_preserves_endpoints_without_inventing_elapsed_time(self):
        lines = [b"CR0805", *(b"T0943" if i % 2 else b"T0920" for i in range(4502))]
        data = b"\n".join(lines) + b"\n"
        text = json.dumps({"event": "traffic", "direction": "rx", "data_hex": data.hex()})
        result = self.call("replay", text=text)
        self.assertTrue(result["history_sampled"])
        self.assertEqual(result["parsed_frames"], len(lines))
        self.assertEqual(len(result["history"]), 1024)
        self.assertTrue(all(p["elapsed_seconds"] is None for p in result["history"]))
        self.assertIsNone(result["history"][0]["phase"])
        self.assertEqual(result["history"][-1]["phase"], "operating")
