import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from openmaxfire.audit import AuditTrail
from openmaxfire.cli import main
from openmaxfire.monitor import MONITOR_LOG_SCHEMA, MonitorState, replay_capture
from openmaxfire.transport import JsonlTrafficRecorder


EVIDENCE = (
    Path(__file__).resolve().parents[1]
    / "research" / "live" / "2026-09-09-isolated-cable"
)


def traffic(data, **fields):
    return {"event": "traffic", "direction": "rx", "data_hex": data.hex(), **fields}


class ReplayFormatTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "input.jsonl"

    def replay(self, *events):
        self.path.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
        return replay_capture(self.path)

    def test_both_serial_recorders_replay_split_lines_and_ignore_tx(self):
        for recorder_type in (JsonlTrafficRecorder, AuditTrail):
            with self.subTest(recorder=recorder_type.SCHEMA):
                path = self.path.with_name(recorder_type.SCHEMA)
                recorder = recorder_type(path, metadata={"baudrate": 9600})
                try:
                    recorder.record("rx", b"CR08")
                    recorder.record("tx", b"CR0804\n")
                    recorder.record("rx", b"05\r\nT09")
                finally:
                    recorder.close()
                result = replay_capture(path)
                self.assertEqual(result.session_metadata, {"baudrate": 9600})
                self.assertEqual(result.traffic_events, 3)
                self.assertEqual(result.rx_chunks, 2)
                self.assertEqual(result.parsed_frames, 1)
                self.assertEqual(result.state.controller, {0x08: 5})
                self.assertEqual(result.trailing_bytes, b"T09")

    def test_empty_session_is_distinct_from_empty_input(self):
        result = self.replay({"event": "session", "schema": JsonlTrafficRecorder.SCHEMA})
        self.assertEqual(result.traffic_events, 0)
        self.assertEqual(result.parsed_frames, 0)
        tx_only = self.replay(traffic(b"CR08", direction="tx", monotonic_ns=1))
        self.assertEqual(tx_only.traffic_events, 1)
        self.assertEqual(tx_only.rx_bytes, 0)
        self.assertIsNone(tx_only.last_monotonic_ns)
        with self.assertRaisesRegex(ValueError, "empty"):
            self.replay()

    def test_legacy_untimed_traffic_does_not_use_the_replay_clock(self):
        with mock.patch("openmaxfire.monitor.time.perf_counter_ns", side_effect=AssertionError):
            result = self.replay(traffic(b"CR0805\r"), traffic(b"T0920\n"))
        self.assertEqual(result.parsed_frames, 2)
        self.assertIsNone(result.last_monotonic_ns)
        self.assertEqual(result.state.last_monotonic_ns, 0)
        self.assertIsNone(result.state.last_observed_utc)

    def test_replay_utc_comes_only_from_the_last_complete_frame(self):
        utc = "2026-09-09T09:00:00+00:00"
        first = traffic(b"CR0805\n", created_utc=utc)
        self.assertEqual(self.replay(first, traffic(b"T09")).state.last_observed_utc, utc)
        self.assertIsNone(self.replay(first, traffic(b"T0920\n")).state.last_observed_utc)

    def test_rejects_decoded_snapshots_including_header_only_and_mixed_files(self):
        for event in (
            {"event": "session", "schema": MONITOR_LOG_SCHEMA},
            {"event": "snapshot", "snapshot": {}},
            MonitorState().snapshot(),
        ):
            with self.subTest(kind=event.get("event")):
                with self.assertRaisesRegex(ValueError, "snapshot.*raw serial capture"):
                    self.replay(event)
                with self.assertRaisesRegex(ValueError, "snapshot.*line 2"):
                    self.replay(traffic(b"CR0805\n"), event)

    def test_different_schemas_or_sessions_cannot_share_a_replay(self):
        header = {"event": "session", "schema": JsonlTrafficRecorder.SCHEMA}
        with self.assertRaisesRegex(ValueError, "mixed.*line 2"):
            self.replay(header, traffic(b"CR0805\n", schema=AuditTrail.SCHEMA))
        with self.assertRaisesRegex(ValueError, "session.*line 3"):
            self.replay(header, traffic(b"CR0"), header, traffic(b"805\n"))

    def test_malformed_jsonl_events_fail_with_line_number(self):
        with self.assertRaisesRegex(ValueError, "metadata.*line 1"):
            self.replay({"event": "session", "metadata": []})
        first = traffic(b"CR0805\n", sequence=1, monotonic_ns=9)
        for event in (
            [], None, {}, {"event": "other"},
            traffic(b"T0920\n", schema="openmaxfire.flash-journal.v1"),
            traffic(b"T0920\n", schema=[]),
            traffic(b"T0920\n", direction="other"),
            traffic(b"T0920\n", data_hex=12),
            traffic(b"T0920\n", data_hex="XX"),
            traffic(b"T0920\n", byte_count=3),
            traffic(b"X", byte_count=True),
            traffic(b"T0920\n", sequence=4),
            traffic(b"T0920\n", monotonic_ns=True),
            traffic(b"T0920\n", monotonic_ns=8),
        ):
            with self.subTest(event=event), self.assertRaisesRegex(ValueError, "line 2"):
                self.replay(first, event)

    def test_bad_wire_line_breaks_a_word_without_losing_the_next_frame(self):
        result = self.replay(traffic(b"T0A01\ninvalid\nT0BFF\nCR0805\nT0C01\nT0D02\n"))
        self.assertEqual(result.malformed_lines, 1)
        self.assertEqual(result.parsed_frames, 5)
        self.assertEqual(result.state.controller[8], 5)
        snapshot = result.state.snapshot(now_monotonic_ns=0)
        self.assertNotIn("T0A/T0B", snapshot["telemetry_words"])
        self.assertEqual(snapshot["telemetry_words"]["T0C/T0D"]["hex"], "0102")

    def test_september_monitor_files_and_cli_rejection_before_output(self):
        raw = EVIDENCE / "initial-monitor-traffic.jsonl"
        decoded = EVIDENCE / "initial-monitor-snapshots.jsonl"
        self.assertEqual(replay_capture(raw).parsed_frames, 332)
        errors = io.StringIO()
        with mock.patch("openmaxfire.cli._connect", side_effect=AssertionError):
            with contextlib.redirect_stderr(errors):
                code = main(["replay", str(decoded), "--output", str(self.path)])
        self.assertEqual(code, 4)
        self.assertIn("--traffic-log", errors.getvalue())
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
