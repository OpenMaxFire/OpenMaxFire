import hashlib
import json
import tempfile
import unittest
import zipfile
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from openmaxfire.configuration import ConfigurationImage, configuration_schema
from openmaxfire.configuration_report import (
    compare_configuration_report,
    format_configuration_report,
    parse_configuration_report,
    read_configuration_report,
    write_configuration_report,
)
from openmaxfire.profiles import PROFILES_BY_KEY
from tools.analyze_bixcheck import PEImage, RECORD_SIZE, VERSIONS, decode_data_element


ROOT = Path(__file__).resolve().parents[1]
FW206 = PROFILES_BY_KEY["fw206-format05"]
FW270 = PROFILES_BY_KEY["fw270-format07"]
FW271 = PROFILES_BY_KEY["fw271-format07"]
STAMP = datetime(2025, 9, 12, 4, 5, 6)
# Original GenerateReport WriteFile output in isolated emulation. See
# docs/reverse-engineering/configuration-reports.md for inputs and stubs.
MONITOR_SHA256 = {
    "5.5.00": "632a7a1ce4fbf7961ae13a89ded3e4e61c942785581d94bf2636641424dd196a",
    "5.5.01": "bfd82df8fa103b9e65b6f9ddbecdc832c9aa5604da8b60244356fabacbd07131",
}


def sample(profile=FW271):
    raw = bytearray(range(256))
    raw[2] = profile.data_format
    raw[3:35] = b"12345678" + b"09122025" + b"Bixby Model 115\0"
    raw[0x6B:0x6F] = bytes([4, 128, 255, 0xFD])
    raw[0x9B:0x9F] = bytes([201, 127, 131, 0xFE])
    return ConfigurationImage(raw).with_checksum()


class ConfigurationReportTests(unittest.TestCase):
    def test_monitor_matches_original_generator_and_loader_order_matches_all_exes(self):
        packages = ROOT / "preservation" / "original" / "vendor-packages"
        for spec, profile in zip(VERSIONS, (FW206, FW270, FW271), strict=True):
            with self.subTest(version=spec.version):
                with zipfile.ZipFile(packages / spec.archive) as archive:
                    pe = PEImage(zipfile.Path(archive, spec.member))
                self.assertEqual(hashlib.sha256(pe.data).hexdigest(), spec.sha256)
                image = sample(profile)
                schema = configuration_schema(profile.data_format)
                records = [
                    decode_data_element(pe.section_data(
                        ".data", 0x4CE0 + RECORD_SIZE * index, RECORD_SIZE
                    ))
                    for index in range(spec.adjustment_count)
                ]
                grouped = format_configuration_report(image, profile, layout="loader", run_date=STAMP)
                report = parse_configuration_report(grouped)
                self.assertEqual(report.layout, "loader")
                self.assertEqual(report.to_dict()["bixcheck_version"], spec.version)
                self.assertEqual(compare_configuration_report(report, image, profile), {})
                self.assertEqual(len(report.omitted_adjustments), spec.adjustment_count - 70)
                stride = 35 if profile == FW206 else 41
                expected = {}
                for bank in (0, 1):
                    for index in range(bank * stride, bank * stride + 35):
                        addr = records[index]["address"]
                        field, = schema.fields_at(addr)
                        expected[field.name] = image.raw[addr]
                self.assertEqual(dict(report.reported_values), expected)
                self.assertIn("Startup Adjustments  A:  88,  89\r\n", grouped)
                self.assertIn("Ash Dump Adjustments A:  90,  91\r\n", grouped)
                self.assertIn("Other Adjustments    B: 144, 145, 146, 147, 148, 152, 153", grouped)
                if profile == FW206:
                    self.assertNotIn(b"Monitor data File Save", pe.data)
                    with self.assertRaises(ValueError):
                        format_configuration_report(image, profile, layout="monitor", run_date=STAMP)
                    continue
                text = format_configuration_report(image, profile, com_port=3, run_date=STAMP)
                digest = hashlib.sha256(text.encode("ascii")).hexdigest()
                self.assertEqual(digest, MONITOR_SHA256[spec.version])
                report = parse_configuration_report(text)
                self.assertEqual(report.layout, "monitor")
                self.assertEqual(report.omitted_adjustments, ())
                self.assertEqual(len(report.reported_values), 82)
                self.assertEqual((report.com_port, report.run_date), (3, STAMP))
                self.assertEqual(compare_configuration_report(report, image, profile), {})
                for row in records:
                    addr = row["address"]
                    fields = schema.fields_at(addr)
                    if row["type"] == 10:
                        mask = row["length_or_mask"]
                        field = next(f for f in fields if f.mask == mask)
                        value = bool(image.raw[addr] & mask)
                    else:
                        field, = fields
                        value = int.from_bytes(image.raw[addr:addr+1], signed=row["type"] == 2)
                    self.assertEqual(report.reported_values[field.name], value)
                    if (addr - 0x40) % 0x30 >= 24:
                        self.assertIn(f"{row['label']} {'A' if addr < 0x70 else 'B'}:", text)

    def test_grouped_identity_section_needs_a_profile_and_preserves_legacy_omission(self):
        path = ROOT / "research/live/2026-09-09-isolated-cable/eeprom-01.json"
        image = ConfigurationImage.from_backup_document(json.loads(path.read_text(encoding="utf8")))
        text = format_configuration_report(image, FW206, run_date=STAMP)
        section = text[text.index("Serial Number: "):]
        with self.assertRaises(ValueError):
            parse_configuration_report(section)
        report = parse_configuration_report(section, profile=FW206)
        self.assertEqual((report.serial_number, report.production_date), ("Unknown", "08282026"))
        self.assertIsNone(report.stored_checksum)
        self.assertIsNone(report.run_date)
        self.assertEqual(image.raw[0x9A], 255)
        self.assertEqual(report.omitted_adjustments, ("fuel_b.thermostat_heat_level",))
        self.assertEqual(compare_configuration_report(report, image, FW206), {})

    def test_only_reported_values_are_compared_and_cannot_form_a_backup(self):
        image = sample()
        text = format_configuration_report(image, FW271, run_date=STAMP)
        report = parse_configuration_report(text)
        self.assertFalse(report.is_lossless)
        self.assertEqual(report.reported_values["fuel_a.lean_burn_threshold_percent"], 4)
        self.assertNotEqual(image.decoded()["fuel_a.lean_burn_threshold_percent"], 4)
        self.assertIn("LB fan adjustment A: -128", text)
        self.assertIn("LB feed adjustment B: -125", text)
        self.assertIs(report.reported_values["fuel_b.disable_auto_restart"], True)
        self.assertIs(report.reported_values["fuel_b.ratio_ash_trimpot_mode"], False)
        with self.assertRaises(TypeError):
            report.reported_values["fuel_a.startup_fan"] = 2
        with self.assertRaises(ValueError):
            ConfigurationImage.from_backup_document(json.loads(json.dumps(report.to_dict())))
        changed = bytearray(image.raw)
        changed[3] = ord("9")
        changed[0x6E] ^= 2
        changed[0x9C] = 255
        other = ConfigurationImage(changed).with_checksum()
        self.assertEqual(compare_configuration_report(report, other, FW271), {
            "serial_number": ("12345678", "92345678"),
            "stored_checksum": (image.stored_checksum, other.stored_checksum),
            "fuel_a.disable_auto_restart": (False, True),
            "fuel_b.lean_burn_fan_percent": (127, -1),
        })
        # Two unused bytes can change without affecting the sum or the text.
        hidden = bytearray(image.raw)
        hidden[0x30], hidden[0x31] = hidden[0x31], hidden[0x30]
        self.assertNotEqual(hidden, image.raw)
        self.assertEqual(compare_configuration_report(report, ConfigurationImage(hidden), FW271), {})

    def test_rejects_corrupt_incomplete_and_unrelated_content(self):
        text = format_configuration_report(sample(), FW271, run_date=STAMP)
        for before, after in (
            ("COM 0", "COM 256"), ("5.5.01", "5.5.00"), ("Friday", "Sunday"),
            ("02.71.00.00", "02.71.00.01"), ("Checksum: ", "Checksum: g"),
            ("Format: 07", "Format: 05"), ("12345678", "123456789"),
            ("Model: ", "Model: \0"), ("Model: ", "Model: ú"),
            ("Fan Levels  A:", "Fan Levels A:"), ("  64,", " 256,"),
            ("  64,", ""), ("  64,", "  64,  64,"), ("  64,", " 064,"),
            ("-128", "-129"), ("LB fan adjustment B: 127", "LB fan adjustment B: 128"),
            (" Checked", " 1"), ("Unchecked", "Indeterminate"),
            ("Startup fan A:", "Startup feed A:"), ("Feed Levels B:", "Feed Levels A:"),
            ("\r\n", "\n"), ("\r\n", "\r"),
        ):
            with self.subTest(before=before, after=after):
                self.assertIn(before, text)
                with self.assertRaises(ValueError):
                    parse_configuration_report(text.replace(before, after, 1))
        for malformed in ("", b"\xff", text[:-8], text + text, text + "\r\n", "x" * 5000):
            with self.assertRaises(ValueError):
                parse_configuration_report(malformed)
        self.assertEqual(parse_configuration_report(text.replace("\r\n", "\n").rstrip("\n")),
                         parse_configuration_report(text))

    def test_no_guessing_same_format_identity_and_invalid_source(self):
        image = sample()
        text = format_configuration_report(image, FW271, run_date=STAMP)
        with self.assertRaises(ValueError):
            parse_configuration_report(text, profile=FW270)
        with self.assertRaises(ValueError):
            compare_configuration_report(parse_configuration_report(text), image, FW270)
        for profile in (FW206, PROFILES_BY_KEY["fw202-format04"], replace(FW271, reserved=1)):
            with self.assertRaises(ValueError):
                format_configuration_report(image, profile, run_date=STAMP)
        bad = bytearray(image.raw)
        bad[3] = 10
        for invalid in (ConfigurationImage(bad), ConfigurationImage(bad).with_checksum(),
                        replace(image, source_profile_key=FW270.key)):
            with self.assertRaises(ValueError):
                format_configuration_report(invalid, FW271, run_date=STAMP)

    def test_file_roundtrip_size_bound_and_explicit_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.txt"
            write_configuration_report(path, sample(), FW271, run_date=STAMP)
            original = path.read_bytes()
            self.assertEqual(original.count(b"\r\n"), 50)
            self.assertEqual(read_configuration_report(path), parse_configuration_report(original))
            with self.assertRaises(FileExistsError):
                write_configuration_report(path, sample(), FW271, run_date=STAMP)
            with self.assertRaises(TypeError):
                write_configuration_report(path, sample(), FW271, run_date=STAMP, overwrite="yes")
            with self.assertRaises(ValueError):
                write_configuration_report(path, sample(), FW270, run_date=STAMP,
                                           overwrite=True, com_port=-1)
            self.assertEqual(path.read_bytes(), original)
            write_configuration_report(path, sample(), FW271, layout="loader",
                                       run_date=STAMP, overwrite=True)
            self.assertEqual(read_configuration_report(path).layout, "loader")
            path.write_bytes(original + b" " * 4096)
            with self.assertRaises(ValueError):
                read_configuration_report(path)
