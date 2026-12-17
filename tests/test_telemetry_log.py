import csv
import io
import json
import unittest

from openmaxfire.monitor import MonitorState
from openmaxfire.profiles import PROFILES_BY_KEY
from openmaxfire.protocol import parse_response_line
from openmaxfire.telemetry_log import TelemetryRecorder


class TelemetryRecorderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state = MonitorState(profile=PROFILES_BY_KEY["fw271-format07"], stale_after=10)
        for raw in (b"CR0807", b"T00FE", b"T094B", b"DW060A", b"Ihello,world"):
            state.observe(
                parse_response_line(raw),
                monotonic_ns=0,
                created_utc="2026-01-01T00:00:00Z",
            )
        cls.fresh = state.typed_snapshot(now_monotonic_ns=0)
        cls.expired = state.typed_snapshot(now_monotonic_ns=11_000_000_000)

    def test_default_csv_preserves_context_and_expiry(self):
        stream = io.StringIO()
        with TelemetryRecorder(stream) as log:
            log.record(self.fresh)
            log.record(self.expired)
        first, last = csv.DictReader(io.StringIO(stream.getvalue()))
        self.assertEqual(tuple(first), TelemetryRecorder.DEFAULT_FIELDS)
        self.assertEqual(first["observed_utc"], "2026-01-01T00:00:00Z")
        self.assertEqual(first["profile_key"], "fw271-format07")
        self.assertEqual(first["data_format"], "07")
        self.assertEqual(first["telemetry.board_temperature_c"], "-2")
        self.assertEqual(last["telemetry.board_temperature_c"], "")
        self.assertEqual(last["fresh"], "False")
        self.assertIn("T00", json.loads(last["stale_fields"]))

    def test_csv_exact_order_nested_objects_escaping_and_absent_fields(self):
        fields = ["status_payloads.I", "physical_inputs.raw", "telemetry_bytes"]
        stream = io.StringIO()
        with TelemetryRecorder(stream, fields=fields) as log:
            selected = tuple(fields)
            fields.clear()
            self.assertEqual(log.fields, selected)
            log.record(self.fresh)
        header, row = csv.reader(io.StringIO(stream.getvalue()))
        self.assertEqual(tuple(header), selected)
        self.assertEqual(row[:2], ["hello,world", ""])
        self.assertEqual(json.loads(row[2]), {"T00": "FE", "T09": "4B"})

    def test_jsonl_keeps_native_values_and_raw_evidence_across_expiry(self):
        fields = (
            "fresh", "controller_registers.CR08", "telemetry_bytes.T00",
            "diagnostic_bytes.DW06", "flue_log_fields.sample_maximum_raw",
            "sample_age_seconds.T00", "sample_monotonic_ns.I",
            "telemetry_sweeps.T00", "diagnostic_bytes.DWFF", "stale_fields",
        )
        stream = io.StringIO()
        with TelemetryRecorder(stream, format="jsonl", fields=fields) as log:
            log.record(self.fresh)
            log.record(self.expired)
        first, last = map(json.loads, stream.getvalue().splitlines())
        self.assertEqual(tuple(first), fields)
        self.assertEqual(list(first.values()), [True, "07", "FE", "0A", 10, 0, 0, 1, None, []])
        self.assertEqual(last["sample_age_seconds.T00"], 11)
        self.assertEqual(last["diagnostic_bytes.DW06"], "0A")
        self.assertIsNone(last["flue_log_fields.sample_maximum_raw"])

    def test_pause_skips_only_selected_records_and_context_finalizes_json(self):
        stream = io.StringIO()
        with TelemetryRecorder(stream, format="json", fields=["fresh"]) as log:
            log.pause()
            self.assertTrue(log.paused)
            self.assertFalse(log.record(self.expired))
            log.resume()
            self.assertTrue(log.record(self.fresh))
            log.pause()
            self.assertFalse(log.record(self.fresh))
            log.resume()
            self.assertTrue(log.record(self.expired))
        log.close()
        self.assertEqual(json.loads(stream.getvalue()), [{"fresh": True}, {"fresh": False}])
        with self.assertRaises(ValueError):
            log.record(self.fresh)

    def test_empty_json_closed_on_error(self):
        stream = io.StringIO()
        with self.assertRaises(TypeError):
            with TelemetryRecorder(stream, format="json") as log:
                log.record(self.fresh.to_dict())
        self.assertEqual(json.loads(stream.getvalue()), [])

    def test_invalid_options_rejected_before_writing(self):
        for fields in (
            [], "fresh", ["fresh", "fresh"], ["fresh", None], ["unknown"],
            ["alarms.no_such_flag"], ["fresh.raw"], ["telemetry_bytes.T0f"],
            ["controller_registers.T01"], ["diagnostic_bytes.DW000"],
            ["status_payloads.Z"], ["sample_age_seconds.CR04.extra"],
        ):
            with self.subTest(fields=fields):
                stream = io.StringIO()
                with self.assertRaises(ValueError):
                    TelemetryRecorder(stream, format="json", fields=fields)
                self.assertEqual(stream.getvalue(), "")
        with self.assertRaises(ValueError):
            TelemetryRecorder(stream, format="xml")
        self.assertEqual(stream.getvalue(), "")
