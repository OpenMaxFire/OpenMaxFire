"""App-facing monitoring against physical recordings and isolated synthetic input."""

import csv
import io
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from openmaxfire import (
    PROFILES_BY_KEY,
    MonitorState,
    TelemetryRecorder,
    decode_flue_log_fields,
    decode_flue_monitor,
    decode_format04_indicator_mask,
    estimate_time_to_ash_dump,
    load_eeprom_backup,
    replay_capture,
)
from openmaxfire.monitor import format_monitor_summary
from openmaxfire.protocol import parse_response_line


LIVE = Path(__file__).resolve().parents[1] / "research/live"
FW206 = LIVE / "2026-08-30-fw206-compatibility"
PROFILE = PROFILES_BY_KEY["fw271-format07"]


def feed(state, *lines, ns=0):
    for line in lines:
        state.observe(parse_response_line(line), monotonic_ns=ns)
    return state.typed_snapshot(now_monotonic_ns=ns)


class MonitorAppTests(unittest.TestCase):
    def test_real_fault_started_before_identification_and_ended_on_dark_sample(self):
        result = replay_capture(
            LIVE / "2026-08-23-fw202-control-faults/captures/fw202-fault8-traffic.jsonl"
        )
        report = json.loads(json.dumps(result.to_dict(), allow_nan=False))
        self.assertEqual(report["parsed_frames"], 351)
        self.assertEqual(report["trailing_bytes_hex"], "")
        self.assertEqual(report["snapshot"]["telemetry_bytes"]["T08"], "00")
        self.assertEqual(report["snapshot"]["alarms"]["indicator_lights"], [8])
        events = report["alarm_history"]
        self.assertEqual([(e["source"], e["raw"]) for e in events], [("T08", 0), ("T08", 128)])
        self.assertEqual(events[1]["observed_utc"], "2026-08-23T22:18:06.399821+00:00")
        mask = events[1]["indicator_mask"]
        self.assertEqual(decode_format04_indicator_mask(mask).code, "feeder_wheel_failure")

    def test_real_prefill_log_and_estimate_use_the_recorded_clock(self):
        result = replay_capture(FW206 / "live-qualification/accidental-on-off-monitor-traffic.jsonl")
        image = load_eeprom_backup(FW206 / "checksum-repair/post-coldboot-eeprom.json").image
        snapshot = result.typed_snapshot()
        estimate = estimate_time_to_ash_dump(snapshot, image).to_dict()
        self.assertEqual((estimate["display"], estimate["log_value"]), ("30:58", "30.97"))
        fields = (
            "operating_state.phase", "current_heat_level", "telemetry.bixcheck_current_heat_level",
            "telemetry.bixcheck_temperature_c", "telemetry.bixcheck_temperature_f",
            "flue_monitor.adjustment_start_raw", "flue_log_fields.recent_sample_raw",
        )
        stream = io.StringIO()
        with TelemetryRecorder(stream, fields=fields, format="jsonl") as recorder:
            recorder.record(snapshot)
        self.assertEqual(list(json.loads(stream.getvalue()).values()), [
            "prefill", None, 1, 21, 69, 22, None,
        ])

    def test_tx_silence_expires_state_without_creating_an_alarm_transition(self):
        events = [{"event": "session", "metadata": {"name": "synthetic"}}]
        for ns, direction, payload in (
            (1, "rx", b"CR0805\nT1310\nT0943\nbad\nT0A"),
            (10_000_000_001, "tx", b"CR00"),
        ):
            events.append({
                "event": "traffic", "direction": direction,
                "monotonic_ns": ns, "data_hex": payload.hex(),
            })
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "session.jsonl"
            source.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
            seen = []
            report = replay_capture(source, on_snapshot=seen.append).to_dict()
        self.assertEqual(report["session_metadata"], {"name": "synthetic"})
        self.assertEqual((report["traffic_events"], report["rx_chunks"]), (2, 1))
        self.assertEqual((report["parsed_frames"], report["malformed_lines"]), (3, 1))
        self.assertEqual(bytes.fromhex(report["trailing_bytes_hex"]), b"T0A")
        self.assertTrue(seen[-1].fresh)
        self.assertFalse(report["snapshot"]["fresh"])
        self.assertIsNone(report["snapshot"]["operating_state"])
        self.assertIsNone(report["snapshot"]["alarms"]["raw"])
        self.assertEqual(report["snapshot"]["sample_age_seconds"]["T09"], 10)
        self.assertEqual([event["raw"] for event in report["alarm_history"]], [16])

    def test_pending_alarms_do_not_cross_profiles_or_identity_changes(self):
        monitor = MonitorState()
        feed(monitor, "T0880", "T1308", "T1300")
        self.assertFalse(monitor.alarm_history)
        feed(monitor, "CR0805")
        self.assertEqual([event.raw for event in monitor.alarm_history], [8, 0])
        feed(monitor, "CR0B99")
        self.assertFalse(monitor.alarm_history)
        feed(monitor, "CR0804")
        self.assertFalse(monitor.alarm_history)
        feed(monitor, "T08C0")
        self.assertEqual(monitor.alarm_history[0].indicator_mask, 192)
        self.assertFalse(decode_format04_indicator_mask(192).recognized)

    def test_door_warning_does_not_require_a_simultaneous_open_switch(self):
        monitor = MonitorState(profile=PROFILE, stale_after=1)
        feed(monitor, "T1308", "CR0200")
        text = format_monitor_summary(monitor.snapshot(now_monotonic_ns=0))
        self.assertIn("door=closed", text)
        self.assertIn("door-warning=on", text)
        feed(monitor, "CR0200", ns=1_000_000_000)
        text = format_monitor_summary(monitor.snapshot(now_monotonic_ns=1_000_000_000))
        self.assertNotIn("door-warning=on", text)

    def test_rejected_input_cannot_refresh_or_rewind_samples(self):
        monitor = MonitorState(profile=PROFILE, stale_after=1)
        feed(monitor, "T0943", ns=5)
        with self.assertRaises(TypeError):
            monitor.observe(b"T0944", monotonic_ns=1_000_000_005)
        self.assertEqual(monitor.frame_count, 1)
        self.assertFalse(monitor.typed_snapshot(now_monotonic_ns=1_000_000_005).fresh)
        with self.assertRaises(ValueError):
            monitor.typed_snapshot(now_monotonic_ns=4)

    def test_unrecognized_build_cannot_claim_exact_profile(self):
        monitor = MonitorState(profile=replace(PROFILE, version_readback=0x55))
        snapshot = feed(monitor, "T0960", "DW0601", "T1E02")
        self.assertIsNone(snapshot.profile_key)
        self.assertIsNone(snapshot.telemetry.lean_burn_drop_limit)
        self.assertEqual(snapshot.telemetry_bytes[0x1E], 2)
        self.assertEqual(estimate_time_to_ash_dump(snapshot).status, "unavailable")

    def test_flue_api_requires_real_bytes_and_an_integer_address(self):
        for invalid in ({False: 1}, {7: True}, {6: 256}, {1: -1}, {0: "FF"}):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    decode_flue_monitor(PROFILE, invalid)
                with self.assertRaises(ValueError):
                    decode_flue_log_fields(PROFILE, invalid, None)
        with self.assertRaises(ValueError):
            decode_flue_log_fields(PROFILE, {0x18: 0}, 24.0)

    def test_every_advertised_selector_records_missing_and_expired_data(self):
        fields = TelemetryRecorder.available_fields()
        self.assertEqual(fields, tuple(sorted(set(fields))))
        self.assertTrue(set(TelemetryRecorder.DEFAULT_FIELDS).issubset(fields))
        monitor = MonitorState(profile=PROFILE, stale_after=1)
        first = feed(monitor, "T00FE", "DW0600", "DW1F22", "DW18FF", "Istatus")
        last = feed(monitor, "DW0701", ns=1_000_000_000)
        stream = io.StringIO()
        with TelemetryRecorder(stream, format="json", fields=fields) as recorder:
            recorder.record(first)
            recorder.record(last)
        fresh, expired = json.loads(stream.getvalue())
        self.assertEqual(tuple(fresh), fields)
        self.assertEqual(fresh["flue_log_fields.recent_sample_raw"], 255)
        self.assertEqual(fresh["flue_log_fields.sample_maximum_raw"], 0)
        self.assertIsNone(fresh["flue_log_fields.low_temp_count_raw"])
        self.assertEqual(expired["flue_log_fields.low_temp_count_raw"], 1)
        self.assertIsNone(expired["flue_log_fields.recent_sample_raw"])
        self.assertEqual(expired["diagnostic_bytes.DW18"], "FF")
        self.assertEqual(expired["sample_age_seconds.I"], 1)
        self.assertEqual(expired["status_payloads.I"], "status")

    def test_csv_round_trips_on_translating_and_passthrough_streams(self):
        monitor = MonitorState(profile=PROFILE)
        snapshot = feed(monitor, 'Itext, "quoted"')
        for newline in ("", "\r\n"):
            stream = io.StringIO(newline=newline)
            with TelemetryRecorder(stream, fields=("status_payloads.I",)) as recorder:
                recorder.record(snapshot)
            rows = list(csv.reader(io.StringIO(stream.getvalue(), newline="")))
            self.assertEqual(rows, [["status_payloads.I"], ['text, "quoted"']])
