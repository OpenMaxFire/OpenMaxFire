"""Check BixCheck preset columns and plots through the app's public API."""

import json
import tempfile
import unittest
from pathlib import Path

from openmaxfire import PROFILES
from openmaxfire.app.log_review import POINT_LIMIT, review_log
from openmaxfire.app.workspace import Workspace


class LogPresetTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.app = self.enterContext(Workspace(folder, simulate=True))

    def log(self, operation, **params):
        return self.app.run("log", operation=operation, **params)

    def test_preset_recording_by_profile(self):
        for profile in PROFILES:
            self.app.run("connect", profile=profile.firmware_version)
            presets = self.log("fields")["presets"]
            expected = {"essentials", "fuel", "safety"}
            if profile.data_format != 4:
                expected.update(("flue", "bixcheck"))
            self.assertEqual(set(presets), expected)
            for key, fields in presets.items():
                with self.subTest(profile=profile.key, preset=key):
                    self.log("start", fields=fields, format="json")
                    status = self.app.run("status")
                    self.log("stop")
                    row, = json.loads(self.log("export")["text"])
                    self.assertEqual(list(row), fields)
                    self.assertEqual(row["current_heat_level"], status["snapshot"]["current_heat_level"])
                    self.assertEqual(row["firmware_version"], profile.firmware_version)
                    if key == "bixcheck":
                        self.assertEqual(row["ash_estimate.log_value"], status["ash_estimate"]["log_value"])
                        self.assertIsNotNone(row["ash_estimate.seconds"])
                        self.assertEqual(row["telemetry.feed_cycle_ticks"],
                                         row["telemetry.feed_on_ticks"] + row["telemetry.feed_off_ticks"])
                        for name in ("telemetry.lean_burn_drop_limit", "flue_log_fields.sample_maximum_raw",
                                     "flue_log_fields.low_temp_count_raw", "flue_log_fields.recent_sample_raw"):
                            self.assertEqual(name in row, profile.firmware_version == "2.71")

    def test_review_during_recording_does_not_add_traffic(self):
        for fmt in ("csv", "json", "jsonl"):
            with self.subTest(fmt=fmt):
                self.log("start", fields=self.log("fields")["presets"]["essentials"], format=fmt)
                self.app.run("status")
                self.log("pause")
                self.app.run("status")
                self.log("resume")
                self.app.run("status")
                checkpoint = self.app.session.audit.checkpoint()
                data = self.log("review", text=self.log("export")["text"], field="current_heat_level")
                self.assertEqual(data["format"], fmt.upper())
                self.assertEqual(data["summary"]["count"], 2)
                self.assertTrue(all(p["time"] is not None for p in data["points"]))
                self.assertEqual(self.app.session.audit.checkpoint(), checkpoint)
                self.app.run("status")
                self.assertEqual(self.log("stop")["rows"], 3)

    def test_legacy_log_with_trailing_delimiter_and_missing_readings(self):
        text = ("\ufeffDate, Time, Temp C, TC Points, TtAD,\r\n"
                "Tuesday April 24 2007,16:10:09,27,4,Undefined: 01,\r\n"
                "Tuesday April 24 2007,16:11:19,27,5,14.76,\r\n")
        self.app.run("disconnect")
        data = self.log("review", text=text, field="TtAD")
        self.assertEqual(data["measures"], ["Temp C", "TC Points", "TtAD"])
        self.assertEqual([p["value"] for p in data["points"]], [None, 14.76])
        self.assertIsNone(data["points"][0]["time"])
        self.assertEqual(self.log("review", text=text)["summary"]["average"], 27)

    def test_sparse_values_and_raw_hex(self):
        text = "telemetry_bytes.T01,physical_inputs.firebox_door_open\n10,False\n,\nFF,True\n"
        data = review_log(text)
        self.assertEqual([p["value"] for p in data["points"]], [16, None, 255])
        self.assertEqual(review_log(text, "physical_inputs.firebox_door_open")["summary"]["average"], .5)

    def test_downsampled_chart_retains_endpoints_and_full_statistics(self):
        rows = POINT_LIMIT * 2
        data = review_log("Temp C\n" + "\n".join(str(i) for i in range(rows)))
        self.assertEqual(len(data["points"]), POINT_LIMIT)
        self.assertTrue(data["sampled"])
        self.assertEqual(data["points"][0]["index"], 1)
        self.assertEqual(data["points"][-1]["index"], rows)
        self.assertEqual(data["summary"], {"count": rows, "minimum": 0,
                                           "maximum": rows - 1, "average": (rows - 1) / 2})

    def test_reject_traffic_or_invalid_records(self):
        with self.assertRaisesRegex(ValueError, "Replay"):
            self.log("review", text=self.app.run("audit")["jsonl"])
        for text in ("", "{}", "x,x\n1,2", "x,y\n1", "abc\nInfinity", '{"a":1,"a":2}',
                     '[{"x":1},{"y":2}]', "x\nNaN", "Temp C,Time\n,12:10:02"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                review_log(text)
        with self.assertRaises(ValueError):
            review_log("Temp C\n1", "other")
