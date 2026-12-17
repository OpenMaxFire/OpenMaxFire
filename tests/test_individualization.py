"""QuickCal form previews and explicit boundaries around vendor Format."""

import csv
from dataclasses import replace
from datetime import date, datetime
import json
from pathlib import Path
import unittest

from openmaxfire.calibration import CalibrationSelection
from openmaxfire.configuration import ConfigurationImage
from openmaxfire.individualization import (
    preview_format_impact, preview_individualization, preview_quickcal, quickcal_settings,
)
from openmaxfire.profiles import PROFILES_BY_KEY
from openmaxfire.simulator import default_eeprom


ROOT = Path(__file__).resolve().parents[1]
FW202 = PROFILES_BY_KEY["fw202-format04"]
FW206 = PROFILES_BY_KEY["fw206-format05"]
FW270 = PROFILES_BY_KEY["fw270-format07"]
FW271 = PROFILES_BY_KEY["fw271-format07"]
PAIRS = ((FW206, "5.0.21"), (FW270, "5.5.00"), (FW271, "5.5.01"))


def image(profile, changes=None):
    raw = bytearray(default_eeprom(profile))
    for addr, value in (changes or {}).items():
        raw[addr] = value
    return ConfigurationImage(bytes(raw)).with_checksum()


class IndividualizationTests(unittest.TestCase):
    def test_documented_identity_preview_matches_the_recorded_placeholder_and_padding(self):
        path = ROOT / "research/live/2026-09-09-isolated-cable/eeprom-01.json"
        source = ConfigurationImage.from_backup_document(json.loads(path.read_text(encoding="utf8")))
        result = preview_individualization(source, FW206, model=0, production_date=date(2026, 8, 28))
        self.assertEqual(source.raw[3:35], b"Unknown\x0008282026Bixby Model 115\x00")
        self.assertEqual(result.production_date, "08282026")
        self.assertEqual(result.serial_number, "Unknown")
        self.assertEqual(result.changes, ())
        self.assertIn("placeholder", result.warnings[0])
        self.assertEqual(source.stored_checksum, 0x576B)
        impact = preview_format_impact(source, FW206)
        self.assertEqual(result.to_dict()["source_sha256"], source.sha256)
        self.assertEqual(impact.to_dict()["source_sha256"], source.sha256)
        self.assertFalse(impact.full_zero_pass)
        self.assertEqual(impact.fuel_controls, (35, 35))
        self.assertEqual(impact.to_dict()["unrepresented_nonzero_bits"]["A9A"], "FF")

    def test_individualize_never_changes_a_reserved_byte_or_any_fuel(self):
        source = image(FW271, {0x23: 0xFB, 0x30: 6, 0x40: 50, 0xFF: 50})
        result = preview_individualization(
            source, FW271, model=1, production_date="02292024", serial_number="12 34",
        )
        proposal = bytearray(source.raw)
        for change in result.changes:
            self.assertIn(change.address, (*range(2), *range(3, 0x23)))
            proposal[change.address] = change.after
        self.assertEqual(proposal[3:11], b"12 34\0\0\0")
        self.assertEqual(proposal[11:19], b"02292024")
        self.assertEqual(proposal[19:35], b"Bixby Model 110\0")
        self.assertTrue(ConfigurationImage.from_bytes(proposal).checksum_valid)
        self.assertEqual(source.raw[3:11], b"SIM00001")
        self.assertEqual(len(result.warnings), 3)
        self.assertFalse(result.to_dict()["execution_supported"])

    def test_blank_or_existing_serial_and_unrepresentable_text(self):
        source = image(FW206)
        for raw, expected in (
            (b"\xff" * 8, "Unknown"), (b"\0" * 8, "Unknown"),
            (b"ABCD1234", "ABCD1234"), (b"2060\0\0\0\0", "2060"),
        ):
            current = ConfigurationImage(source.raw[:3] + raw + source.raw[11:]).with_checksum()
            preview = preview_individualization(current, FW206, model=0, production_date="01012000")
            self.assertEqual(preview.serial_number, expected)
        for bad in (1, b"5215", "α", "abcd\0", "A\tB", "", "   ", "123456789"):
            with self.assertRaises(ValueError):
                preview_individualization(
                    source, FW206, model=1, production_date="02292000", serial_number=bad
                )
        with self.assertRaises(ValueError):
            preview_individualization(image(FW206, {4: 0xFF}), FW206, model=0, production_date="01012024")

    def test_malformed_dates_and_selection_indices_are_rejected(self):
        for value in (
            "02292023", "20071230", "00202000", "10199", "１２３１２０００",
            True, 12345678, None, datetime(2024, 2, 29),
        ):
            with self.assertRaises(ValueError):
                preview_individualization(image(FW206), FW206, model=0, production_date=value)
        for options in (
            dict(model=True), dict(model=115), dict(model=0, altitude=3), dict(model=0, fuel_a=-1),
            dict(model=0, fuel_b=5), dict(model=1, fan_curve=2), dict(model=0, fuel_a=False),
        ):
            with self.assertRaises(ValueError):
                quickcal_settings(**options)

    def test_expert_previews_require_a_valid_image_and_exact_pairing(self):
        source = image(FW206)
        damaged = ConfigurationImage(bytes([source.raw[0] ^ 1]) + source.raw[1:])
        for current, profile in (
            (source, FW271), (damaged, FW206), (image(FW202), FW202),
            (source, replace(FW206, firmware_minor=7)),
            (replace(image(FW270), source_profile_key=FW270.key), FW271),
        ):
            with self.assertRaises(ValueError):
                preview_quickcal(current, profile, quickcal_settings(model=0))
            with self.assertRaises(ValueError):
                preview_individualization(current, profile, model=0, production_date="01012024")
        with self.assertRaises(ValueError):
            preview_quickcal(source, FW206, quickcal_settings(model=1), serial_number="1234")


class QuickCalTests(unittest.TestCase):
    def test_defaults_and_model_names_match_the_three_versioned_tables(self):
        for profile, version in PAIRS:
            path = ROOT / "reverse-engineering/bixcheck" / version / "data-elements.csv"
            with path.open(encoding="utf-8") as stream:
                rows = list(csv.DictReader(stream))
            table = {(row["table"], int(row["index"])): row["label"] for row in rows}
            for model in (0, 1):
                with self.subTest(version=version, model=model):
                    source = image(profile)
                    preview = preview_quickcal(
                        source, profile, quickcal_settings(model=model), production_date="01012024",
                    )
                    self.assertEqual(preview.individualization.model_name, table["model_settings", model])
                    self.assertEqual(preview.individualization.bixcheck_version, version)
                    for bank, obj, index in (("A", preview.fuel_a, 0), ("B", preview.fuel_b, 9)):
                        self.assertEqual(obj.selection, CalibrationSelection.defaults(bank, model=model))
                        self.assertEqual(obj.labels["fuel"], table["fuel_settings", index])
                        self.assertEqual(obj.labels["altitude"], table["altitude_settings", 0])
                        self.assertEqual(obj.labels["fan_curve"], table["fan_curve_settings", model])
                        self.assertEqual(obj.labels["feed_wheel"], table["feedwheel_settings", 0])
                        self.assertEqual(source.raw[2:0x40], obj.configuration.raw[2:0x40])
                        self.assertTrue(obj.configuration.checksum_valid)
                    self.assertEqual(preview.fuel_a.configuration.raw[0x70:], source.raw[0x70:])
                    self.assertEqual(preview.fuel_b.configuration.raw[2:0x70], source.raw[2:0x70])
                    document = json.loads(json.dumps(preview.to_dict(), allow_nan=False))
                    self.assertFalse(document["execution_supported"])
                    self.assertFalse(document["format_impact"]["execution_supported"])

    def test_fuel_radio_choices_are_independent_and_share_the_same_altitude_and_fan(self):
        settings = quickcal_settings(model=1, altitude=2, fan_curve=0, fuel_a=2, fuel_b=0)
        for profile, version in PAIRS:
            preview = preview_quickcal(image(profile), profile, settings)
            self.assertIsNone(preview.individualization)
            self.assertEqual(preview.fuel_a.selection, CalibrationSelection(1, 2, 2, 0, 0))
            self.assertEqual(preview.fuel_b.selection, CalibrationSelection(1, 2, 0, 0, 0))
            label = "Wheat" if version == "5.5.01" else "2% ash Biomass"
            self.assertEqual(preview.fuel_a.labels["fuel"], label)
            self.assertEqual(preview.fuel_b.labels["fuel"], "Corn")

    def test_format_preservation_risks_include_only_unrepresented_bits(self):
        for profile in (FW270, FW271):
            current = image(profile, {
                0x23: 0x01, 0x40: 0x42, 0x6E: 0xA7, 0x9A: 0x01, 0x9E: 0x03, 0xFF: 0xFF,
            })
            result = preview_format_impact(current, profile)
            self.assertEqual(result.fuel_controls, (41, 41))
            self.assertTrue(result.full_zero_pass)
            self.assertEqual(
                result.to_dict()["unrepresented_nonzero_bits"],
                {"A23": "01", "A6E": "A4", "AFF": "FF"},
            )
