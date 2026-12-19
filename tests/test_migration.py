"""Settings migration and same-controller recovery. No live transport."""
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from openmaxfire.backup import build_eeprom_backup, load_eeprom_backup
from openmaxfire.client import StoveIdentity
from openmaxfire.configuration import ConfigurationImage, configuration_schema
from openmaxfire.migration import (
    migrate_settings, migrate_with_backup, model115_bench_migration, simulation_template,
)
from openmaxfire.service_images import split_dump
from openmaxfire.profiles import PROFILES
from tools.verify_configuration import BACKUPS


def _edit(raw, changes):
    patched = bytearray(raw)
    for index, value in changes.items():
        patched[index] = value
    return ConfigurationImage(patched).with_checksum().raw


def _fixture(version="2.70", serial=b"00005215"):
    raw = bytearray(simulation_template(version))
    raw[3:11] = serial.ljust(8, b"\x00")
    raw[11:19] = b"01022007"
    raw[19:35] = b"Bixby Model 115\0"
    return ConfigurationImage(raw).with_checksum().raw


def _document(raw, version="2.70", port="J5/PICkit 3"):
    p = next(p for p in PROFILES if p.firmware_version == version)
    identity = StoveIdentity(
        0, p.data_format, p.firmware_major, p.firmware_minor, p.reserved, p.version_readback,
    )
    return build_eeprom_backup(identity, dict(enumerate(raw)), port=port, baudrate=p.baudrates[0])


class SettingsMigrationTests(unittest.TestCase):
    def test_model115_bench_mapping_matches_archived_pic_and_live_captures(self):
        original = load_eeprom_backup(BACKUPS["2.02"]).image.raw
        result = model115_bench_migration(original, 5)
        self.assertEqual(result.report["defaulted"], 13)
        self.assertEqual(result.report["copied"], 58)
        self.assertFalse(result.report["safe"])  # Changed calibration always needs review.
        self.assertEqual(result.report["checksum"], "8CC5")
        self.assertEqual(result.data[0x9A], 0xFF)
        root = Path(__file__).resolve().parents[1]
        pic = root / "reverse-engineering/firmware/2.06/extracted/Bixby_02060021_PICkit.hex"
        for target in (split_dump(pic.read_bytes())[0], load_eeprom_backup(BACKUPS["2.06"]).image.raw,
                       load_eeprom_backup(BACKUPS["2.06"].with_name("eeprom-02.json")).image.raw):
            self.assertEqual(result.data, migrate_settings(original, target).data)
            self.assertEqual(model115_bench_migration(target, 4).data, migrate_settings(target, original).data)
        self.assertEqual(model115_bench_migration(result.data, 4).data[:0x6A], original[:0x6A])
        for target in (4, 7):
            self.assertIsNone(model115_bench_migration(original, target))
        self.assertIsNone(model115_bench_migration(_edit(original, {0x21: ord('0')}), 5))
        with self.assertRaisesRegex(ValueError, "checksum"):
            model115_bench_migration(b"\0\0" + original[2:], 5)

    def test_model115_07_defaults_from_paired_bixcheck_and_pic_checksum_reference(self):
        root = Path(__file__).resolve().parents[1]
        matrix = json.loads((root / "docs/app/migration-matrix.json").read_bytes())
        vendor = json.loads((root / "tests/fixtures/vendor-calculator.json").read_bytes())
        builds = {"2.70": ("5.5.00", "01207366"), "2.71": ("5.5.01", "012C8066")}
        for version, filepath in BACKUPS.items():
            original = load_eeprom_backup(filepath).image.raw
            for wrong in (None, "2.06", "2.73"):
                self.assertIsNone(model115_bench_migration(original, 7, target_version=wrong))
            for target, (host, encoded) in builds.items():
                with self.subTest(source=version, target=target), patch(
                    "openmaxfire.migration.default_eeprom", side_effect=AssertionError("simulated calibration")
                ):
                    result = model115_bench_migration(original, 7, target_version=target)
                    case = next(c for c in matrix["cases"] if c["source"] == version and c["target"] == target)
                    self.assertEqual(result.report["result_sha256"], case["sha256"])
                    self.assertEqual(result.report["checksum"], case["checksum"])
                    self.assertEqual(result.report["target_version"], target)
                    self.assertFalse(result.report["safe"])
                    self.assertIn(host, result.report["warnings"][0])
                    self.assertEqual(result.data[3:0x30], original[3:0x30])
                    self.assertEqual(result.report["defaulted"], 24 if original[2] == 4 else 12)
                    for addr in (0x6A, 0x9A):
                        self.assertEqual(result.data[addr:addr + 4], bytes.fromhex(encoded))
                        self.assertEqual(result.data[addr + 4], original[addr + 4] & 0xFC)
                        # All x86 reference selectors have the same six 07-only controls.
                        fields = sorted((field for field in configuration_schema(7).fields
                                         if addr <= field.address <= addr + 4),
                                        key=lambda field: (field.address, field.mask))
                        for values in vendor[host]["samples"].values():
                            self.assertEqual([int(f.decode(result.data)) for f in fields], values[-6:])
                    restored = model115_bench_migration(result.data, original[2], target_version=version)
                    self.assertEqual(restored.data[3:0x30], original[3:0x30])
                    self.assertTrue(ConfigurationImage(restored.data).checksum_valid)
                    for field in configuration_schema(original[2]).fields:
                        if field.name.startswith("fuel_"):
                            self.assertEqual(field.decode(restored.data), field.decode(original))

    def test_every_version_pair_with_version_specific_examples(self):
        counts = {4: 58, 5: 71, 7: 82}
        for a, b in product(PROFILES, repeat=2):
            with self.subTest(source=a.key, target=b.key):
                source = simulation_template(a.firmware_version)
                target = simulation_template(b)
                x = migrate_settings(source, target)
                self.assertTrue(ConfigurationImage(x.data).validate(b).valid)
                self.assertEqual(x.data[3:0x30], source[3:0x30])
                self.assertEqual(x.report["safe"], a.data_format == b.data_format)
                self.assertEqual(x.report["copied"] + x.report["defaulted"], counts[b.data_format])
                self.assertEqual(x.report["copied"] + x.report["dropped"], counts[a.data_format])
                self.assertEqual(json.loads(json.dumps(x.report)), x.report)
                if a.data_format == b.data_format:
                    self.assertEqual(x.data, source)
                    self.assertEqual(x.report["changed_bytes"], 0)
                else:
                    self.assertTrue(x.report["warnings"])
        self.assertNotEqual(simulation_template("2.70"), simulation_template("2.71"))
        with self.assertRaises(ValueError):
            simulation_template("2.73")

    def test_04_to_later_and_back_remaps_both_banks_without_overlap(self):
        src = _edit(simulation_template("2.02"), dict(zip(range(0x30, 0x6A), range(1, 59))))
        for version in ("2.06", "2.70", "2.71"):
            target = simulation_template(version)
            forward = migrate_settings(src, target)
            for old, new in ((0x30, 0x40), (0x4D, 0x70)):
                self.assertEqual(forward.data[new:new+26], src[old:old+26])
                self.assertEqual(forward.data[new+26], src[old+28])
                self.assertEqual(forward.data[new+32:new+34], src[old+26:old+28])
                self.assertEqual(forward.data[new+27], target[new+27])
            self.assertEqual(forward.report["copied"], 58)
            restored = migrate_settings(forward.data, src)
            self.assertEqual(restored.data[:0x6A], src[:0x6A])
            self.assertGreater(restored.report["dropped"], 0)

    def test_archived_05_to_07_does_not_promote_unresolved_thermostat(self):
        src = load_eeprom_backup(BACKUPS["2.06"]).image.raw
        self.assertEqual(src[0x9A], 0xFF)
        for v in ("2.70", "2.71"):
            target = _edit(simulation_template(v), {0x6E: 1, 0x9E: 2})
            result = migrate_settings(src, target)
            self.assertEqual(result.report["copied"], 70)
            self.assertEqual(result.report["dropped_fields"], ["fuel_b.thermostat_heat_level"])
            self.assertEqual(result.data[0x9A], 1)
            self.assertIn("A6A", result.report["repurposed_addresses"])
            self.assertEqual(result.data[0x6A:0x6E], target[0x6A:0x6E])
            self.assertEqual(result.data[0x9A:0x9E], target[0x9A:0x9E])
            self.assertEqual((result.data[0x6E], result.data[0x9E]), (0xFD, 0xFE))
            self.assertEqual(result.data[0x9F:], src[0x9F:])
            down = migrate_settings(result.data, src)
            self.assertEqual(down.data[0x9A], 0xFF)
            self.assertEqual(down.report["defaulted_fields"], ["fuel_b.thermostat_heat_level"])

    def test_lean_burn_and_reserved_bytes_survive_same_format(self):
        raw = _edit(_fixture(), {0x6C: 129, 0x6E: 0xA7, 0xD0: 0x56})
        result = migrate_settings(raw, simulation_template("2.71"))
        self.assertEqual(result.data, raw)
        self.assertTrue(result.report["warnings"])
        self.assertEqual(result.report["origin"], "unchanged")

    def test_bad_input_and_zero_result_checksum(self):
        original = simulation_template("2.02")
        for bad in (original[:-1], original + b"\xff", bytes(256),
                    b"\0\0" + original[2:], _edit(original, {2: 3})):
            with self.assertRaises(ValueError):
                migrate_settings(original, bad)
            with self.assertRaises(ValueError):
                migrate_settings(bad, original)
        # Format 07 includes these previously uncovered bytes, yielding a zero sum.
        with self.assertRaisesRegex(ValueError, "unusable checksum"):
            migrate_settings(_edit(original, {0xA7: 11, 0xFF: 60}), simulation_template("2.70"))


class SavedTargetSettingsTests(unittest.TestCase):
    def test_full_simulator_backup_settings_json_round_trip(self):
        from openmaxfire.app.service_files import capture
        from openmaxfire.service_images import demo_image

        with TemporaryDirectory() as folder:
            saved = capture(Path(folder), simulated=True, image=demo_image("2.71"))
            saved.validate()
            json_data = (saved.path / "settings.json").read_text(encoding="utf-8")
            source = simulation_template("2.02")
            with self.assertRaises(ValueError):
                migrate_with_backup(source, json_data, "2.71")
            restored = migrate_with_backup(source, json_data, "2.71", simulated=True)
            self.assertEqual(restored.data, (saved.path / "settings.bin").read_bytes())

    def test_complete_matching_capture_restores_all_bytes_even_after_damage(self):
        src = _fixture("2.06")
        saved = _edit(_fixture(), {0x70: 0x55, 0x6E: 0xE1, 0x2F: 0xC0, 0xFE: 0xAC})
        doc = json.dumps(_document(saved))
        for current, warning in ((src, None), (b"\0\0" + src[2:], "checksum"),
                                 (src[:2] + b"\x08" + src[3:], "unsupported")):
            result = migrate_with_backup(current, doc, "2.70")
            self.assertEqual(result.data, saved)
            self.assertEqual(result.report["origin"], "saved-backup")
            self.assertTrue(result.report["safe"])
            self.assertEqual(result.report["defaulted"], 0)
            if warning:
                self.assertIn(warning, " ".join(result.report["warnings"]))

    def test_wrong_profile_untrusted_checksum_or_mismatched_identity_rejected(self):
        source = _fixture("2.06")
        target = _fixture()
        for bad in (source, b"\0\0" + target[2:], *(_edit(target, {i: 88}) for i in (3, 11, 19))):
            with self.assertRaises(ValueError):
                migrate_with_backup(source, json.dumps(_document(bad)), "2.70")
        for version in ("2.71", "2.73", "2.06"):
            with self.assertRaises(ValueError):
                migrate_with_backup(source, json.dumps(_document(target)), version)
        with self.assertRaisesRegex(ValueError, "editor limits"):
            migrate_with_backup(source, json.dumps(_document(_edit(target, {0x9A: 255}))), "2.70")

    def test_reject_duplicate_keys_inconsistent_addresses_or_tampering(self):
        document = _document(_fixture())
        raw = json.dumps(document)
        for bad in (raw.replace('"A03":', '"A03":"00","A03":'),
                    json.dumps(dict(document, raw_sha256="f" * 64)),
                    json.dumps(dict(document, eeprom={})), "[]", "null", ""):
            with self.assertRaises(ValueError):
                migrate_with_backup(_fixture(), bad, "2.70")

    def test_missing_placeholder_and_simulation_identities(self):
        for serial in (b"", b"123\0X", b"unknown", b"00000000", b"N/A", b"sim00001", b"\xff"):
            image = _fixture(serial=serial)
            with self.assertRaises(ValueError):
                migrate_with_backup(image, json.dumps(_document(image)), "2.70")
        for port in ("SIM0", "simulator", "Demo"):
            doc = json.dumps(_document(_fixture(), port=port))
            with self.assertRaises(ValueError):
                migrate_with_backup(_fixture(), doc, "2.70")
        simulated = simulation_template("2.70")
        doc = json.dumps(_document(simulated, port="SIM0"))
        with self.assertRaises(TypeError):
            migrate_with_backup(simulated, doc, "2.70", simulated=1)
        result = migrate_with_backup(simulation_template("2.06"), doc, "2.70", simulated=True)
        self.assertEqual(result.data, simulated)
