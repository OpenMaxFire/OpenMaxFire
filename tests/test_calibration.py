"""Fuel form selection, field destinations and in-memory image integrity."""

import csv
from dataclasses import replace
import json
from pathlib import Path
import unittest

from openmaxfire.calibration import (
    CalibrationSelection,
    calculate_fuel_preset,
    calibration_choices,
)
from openmaxfire.configuration import ConfigurationImage, configuration_schema
from openmaxfire.profiles import PROFILES_BY_KEY


TABLES = Path(__file__).resolve().parents[1] / "reverse-engineering" / "bixcheck"
V5021 = PROFILES_BY_KEY["fw206-format05"]
V5500 = PROFILES_BY_KEY["fw270-format07"]
V5501 = PROFILES_BY_KEY["fw271-format07"]
HOSTS = ((V5021, "5.0.21"), (V5500, "5.5.00"), (V5501, "5.5.01"))


def image_for(profile):
    raw = bytearray([0xFF] * 256)
    raw[2] = profile.data_format
    return ConfigurationImage(bytes(raw), profile.key).with_checksum()


class CalibrationTests(unittest.TestCase):
    def test_choices_and_edit_destinations_match_archived_tables(self):
        names = {
            "model": "model_settings",
            "altitude": "altitude_settings",
            "fuel": "fuel_settings",
            "fan_curve": "fan_curve_settings",
            "feed_wheel": "feedwheel_settings",
        }
        for profile, version in HOSTS:
            with self.subTest(version=version):
                with (TABLES / version / "data-elements.csv").open(
                    encoding="utf-8", newline=""
                ) as stream:
                    rows = list(csv.DictReader(stream))
                choices = calibration_choices(profile)
                self.assertEqual(set(choices), set(names))
                for name, table in names.items():
                    labels = tuple(row["label"] for row in rows if row["table"] == table)
                    self.assertEqual(labels, choices[name] * (2 if name == "fuel" else 1))

                adjustments = [row for row in rows if row["table"] == "adjustments"]
                fields = configuration_schema(profile.data_format).by_name
                width = 35 if profile == V5021 else 41
                for start, bank in ((0, "A"), (width, "B")):
                    preview = calculate_fuel_preset(
                        image_for(profile), profile, bank, CalibrationSelection.defaults(bank)
                    )
                    self.assertEqual(preview.bixcheck_version, version)
                    self.assertEqual(len(preview.values), width)
                    for index, key in enumerate(preview.values, start):
                        row = adjustments[index]
                        self.assertEqual(fields[key].address, int(row["address"]))
                        if row["display_mode"] == "8":
                            self.assertEqual(fields[key].mask, int(row["length_or_mask"]))
                            self.assertIs(preview.values[key], False)

    def test_model_and_bank_defaults(self):
        self.assertEqual(CalibrationSelection.defaults("A"), CalibrationSelection(0, 0, 0, 0, 0))
        self.assertEqual(CalibrationSelection.defaults("B"), CalibrationSelection(0, 0, 4, 0, 0))
        self.assertEqual(
            CalibrationSelection.defaults("B", model=1), CalibrationSelection(1, 0, 4, 1, 0)
        )

    def test_affected_bytes_checksum_and_idempotence(self):
        for profile, version in HOSTS:
            image = image_for(profile)
            for bank, base in (("A", 0x40), ("B", 0x70)):
                with self.subTest(version=version, bank=bank):
                    selection = CalibrationSelection.defaults(bank)
                    result = calculate_fuel_preset(image, profile, bank, selection)
                    target = result.configuration
                    offsets = {*range(0x1C), *range(0x20, 0x25), 0x28, 0x29}
                    if profile == V5021:
                        self.assertEqual(target.raw[0x9A], 0xFF)
                    else:
                        offsets.update(range(0x2A, 0x2F))
                        self.assertEqual(target.raw[base + 0x2E], 0xFC)
                    self.assertEqual(
                        {change.address for change in result.changes if change.address >= 2},
                        {base + offset for offset in offsets},
                    )
                    self.assertEqual(image, image_for(profile))
                    self.assertEqual(target.source_profile_key, profile.key)
                    self.assertTrue(target.validate(profile).valid)
                    decoded = target.decoded()
                    self.assertEqual(result.values, {k: decoded[k] for k in result.values})
                    again = calculate_fuel_preset(target, profile, bank, selection)
                    self.assertEqual(again.changes, ())
                    self.assertEqual(target, again.configuration)

    def test_format07_does_not_identify_the_fuel_or_lean_defaults(self):
        selection = CalibrationSelection(0, 1, 2, 0, 0)
        for profile, label, levels, startup, lean in (
            (V5500, "2% ash Biomass", (109, 85, 58), (109, 85, 4), "207366"),
            (V5501, "Wheat", (100, 120, 30), (125, 140, 0), "2c8066"),
        ):
            result = calculate_fuel_preset(image_for(profile), profile, "B", selection)
            self.assertEqual(result.labels["fuel"], label)
            raw = result.configuration.raw
            self.assertEqual((raw[0x70], raw[0x78], raw[0x80]), levels)
            self.assertEqual((raw[0x88], raw[0x91], raw[0x93]), startup)
            self.assertEqual(raw[0x9B:0x9E].hex(), lean)

    def test_corn_model_correction_truncates_after_wheel(self):
        selection = CalibrationSelection(1, 2, 0, 0, 1)
        result = calculate_fuel_preset(image_for(V5021), V5021, "A", selection)
        self.assertIn("simulated", result.to_dict()["warnings"][0])
        self.assertEqual(list(result.configuration.raw[0x48:0x50]), [60, 61, 63, 64, 67, 68, 70, 72])
        self.assertEqual(result.values["fuel_a.ash_increment.level_1"], 23)
        result = calculate_fuel_preset(image_for(V5021), V5021, "A", replace(selection, model=0))
        self.assertEqual(result.values["fuel_a.ash_increment.level_1"], 18)

    def test_noncanonical_lean_bytes_are_preserved_if_display_value_matches(self):
        raw = bytearray(image_for(V5501).raw)
        raw[0x6C] = 127  # Also displays zero.
        image = ConfigurationImage.from_bytes(raw).with_checksum()
        result = calculate_fuel_preset(image, V5501, "A", CalibrationSelection.defaults("A"))
        self.assertEqual(result.values["fuel_a.lean_burn_fan_percent"], 0)
        self.assertEqual(result.configuration.raw[0x6C], 127)

    def test_export_is_a_detached_offline_preview(self):
        image = image_for(V5501)
        result = calculate_fuel_preset(image, V5501, "B", CalibrationSelection.defaults("B"))
        document = json.loads(json.dumps(result.to_dict()))
        self.assertTrue(document["offline_only"])
        self.assertFalse(document["execution_supported"])
        self.assertEqual(document["warnings"], [])
        self.assertFalse(document["hardware_verified"])
        self.assertEqual(document["labels"]["fuel"], "Wood - Rich")
        self.assertEqual(document["source_sha256"], image.sha256)
        self.assertEqual(document["target_sha256"], result.configuration.sha256)
        self.assertNotIn("operations", document)
        with self.assertRaises(TypeError):
            result.values["fuel_b.startup_fan"] = 0

    def test_invalid_selection_profile_bank_or_image_rejected(self):
        selection = CalibrationSelection.defaults("A")
        for name, labels in calibration_choices(V5501).items():
            for value in (-1, len(labels), False, 0.0, "0"):
                with self.assertRaisesRegex(ValueError, name):
                    replace(selection, **{name: value})
        image = image_for(V5501)
        for bank in ("", "a", "C", 0):
            with self.assertRaises(ValueError):
                calculate_fuel_preset(image, V5501, bank, selection)
            with self.assertRaises(ValueError):
                CalibrationSelection.defaults(bank)
        for unknown in (PROFILES_BY_KEY["fw202-format04"], replace(V5501, firmware_minor=0)):
            with self.assertRaises(ValueError):
                calibration_choices(unknown)
            with self.assertRaises(ValueError):
                calculate_fuel_preset(image_for(unknown), unknown, "A", selection)
        corrupt = ConfigurationImage.from_bytes(bytes([image.raw[0] ^ 1]) + image.raw[1:])
        for invalid in (corrupt, image_for(V5500), ConfigurationImage.from_bytes(image_for(V5021).raw)):
            with self.assertRaises(ValueError):
                calculate_fuel_preset(invalid, V5501, "A", selection)
