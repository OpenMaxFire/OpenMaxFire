"""EEPROM address evidence from the archived PIC images and physical readbacks."""

import json
import unittest
from pathlib import Path

from openmaxfire.configuration import ConfigurationImage, configuration_schema
from openmaxfire.profiles import PROFILES_BY_KEY
from tools.firmware_pipeline import parse_ihex
from tools.pic14_emulator import PIC16F877A


ROOT = Path(__file__).resolve().parents[1]
FIRMWARE = ROOT / "reverse-engineering" / "firmware"
LIVE = ROOT / "research" / "live"


def archived_image(path):
    return ConfigurationImage.from_backup_document(json.loads((LIVE / path).read_text()))


def start(image, pc, bank=0, data=None):
    """Enter a bounded fragment with the caller's program and data pages."""
    cpu = PIC16F877A(image, data_eeprom=data)
    cpu.pc = pc
    cpu.ram[0x0A] = (pc >> 8) & 0x18
    cpu.status = 0x18 | (bank << 5)
    return cpu


class ConfigurationFirmwareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fw202 = parse_ihex(
            (FIRMWARE / "2.02/extracted/Bixby_0202_260827_PICkit.hex").read_bytes()
        )
        cls.fw206 = parse_ihex(
            (FIRMWARE / "2.06/extracted/Bixby_02060021_PICkit.hex").read_bytes()
        )
        cls.baseline = archived_image(
            "2026-08-22-fw202-format04/maxfire-fw202-format04-eeprom.json"
        )

    def test_both_format04_backups_match_all_factory_bytes(self):
        cpu = PIC16F877A(self.fw202)
        factory = bytes(cpu.eeprom[i] for i in range(256))
        second = archived_image(
            "2026-08-30-fw202-compatibility/fw202-format04-baseline-backup.json"
        )
        for image in (self.baseline, second):
            self.assertEqual(image.raw, factory)
            self.assertEqual(image.stored_checksum, 0xEFCE)
            self.assertTrue(image.validate(PROFILES_BY_KEY["fw202-format04"]).valid)

    def test_pic_checksum_coverage_and_result(self):
        for firmware, pc, stop, end, checksum in (
            (self.fw202, 0x08B0, 0x08D2, 0x69, 0xEFCE),
            (self.fw206, 0x06FD, 0x0721, 0x9A, 0x7068),
        ):
            cpu = start(firmware, pc)
            cpu.run(12000, until=lambda c: c.pc == stop)
            self.assertEqual(cpu.pc, stop)
            reads = [e.detail for e in cpu.events if e.kind == "eeprom_read"]
            self.assertEqual(reads, [f"EEPROM[0x{i:02X}]" for i in range(2, end + 1)])
            self.assertEqual(int.from_bytes(cpu.ram[0xC3:0xC5], "little"), checksum)
            image = ConfigurationImage.from_bytes(bytes(cpu.eeprom[i] for i in range(256)))
            self.assertEqual(configuration_schema(image.data_format).checksum_end, end)
            self.assertEqual(image.calculated_checksum, checksum)

    def test_all_format04_lookup_callers_match_the_schema(self):
        # Start before each address is constructed. Unique marker bytes expose
        # wrong bank/level selection even where all factory levels are equal.
        callers = (
            (0x06E2, 0, "fan", 8),
            (0x1C51, 0, "feed", 8),
            (0x0D0B, 0, "ash_increment", 8),
            (0x14BB, 1, "startup_fan", 1),
            (0x1A6C, 1, "startup_feed", 1),
            (0x1702, 0, "ash_dump_fan", 1),
            (0x1D69, 1, "ash_dump_feed", 1),
            (0x1AA4, 0, "startup_time_percent", 1),
        )
        fields = configuration_schema(4).by_name
        addresses = set()
        for pc, bank, group, levels in callers:
            for fuel, selector in (("a", 4), ("b", 0)):
                for level in range(levels):
                    suffix = f".level_{level + 1}" if levels > 1 else ""
                    name = f"fuel_{fuel}.{group}{suffix}"
                    with self.subTest(name=name):
                        cpu = start(self.fw202, pc, bank, bytes(range(256)))
                        cpu.ram[0x7E] = 1  # The caller sees validated configuration.
                        cpu.ram[0x50] = selector
                        cpu.ram[0x4C] = 0x40 | level
                        cpu.run(180, until=lambda c: c.pc == 0x04C9)
                        self.assertEqual(cpu.pc, 0x04C9)
                        reads = [e for e in cpu.events if e.kind == "eeprom_read"]
                        self.assertEqual(len(reads), 1)
                        address = fields[name].address
                        self.assertEqual(reads[0].detail, f"EEPROM[0x{address:02X}]")
                        self.assertEqual(reads[0].value, address)
                        addresses.add(address)
        self.assertEqual(addresses, set(range(0x30, 0x6A)))
        self.assertEqual(len(fields), 5 + 58)

    def test_startup_time_factor_scales_a_720_count_interval(self):
        for selector, address in ((4, 0x4C), (0, 0x69)):
            for value, expected in ((0, 0), (50, 359), (100, 720), (200, 1441)):
                cpu = start(self.fw202, 0x1AA4, data={address: value})
                cpu.ram[0x7E] = 1
                cpu.ram[0x50] = selector
                cpu.run(2000, until=lambda c: c.pc == 0x1AB3)
                self.assertEqual(cpu.pc, 0x1AB3)
                self.assertEqual(int.from_bytes(cpu.ram[0x78:0x7A], "little"), expected)

    def test_format04_offline_edits_are_isolated_and_reversible(self):
        image = self.baseline
        self.assertEqual(image.with_edits(image.decoded()), image)
        for address in range(0x30, 0x6A):
            field, = configuration_schema(4).fields_at(address)
            original = image.raw[address]
            with self.subTest(name=field.name):
                self.assertEqual(image.decoded()[field.name], original)
                for new in (0, 255):
                    updated = image.with_edits({field.name: new})
                    expected = bytearray(image.raw)
                    expected[address] = new
                    self.assertEqual(updated.raw[2:], expected[2:])
                    self.assertTrue(updated.validate(PROFILES_BY_KEY["fw202-format04"]).valid)
                    self.assertEqual(updated.with_edits({field.name: original}), image)
                for invalid in (-1, 256, True):
                    with self.assertRaises(ValueError):
                        image.with_edits({field.name: invalid})
        with self.assertRaises(ValueError):
            image.with_edits({"fuel_a.thermostat_heat_level": 1})

    def test_format05_keeps_legacy_thermostat_byte_read_only(self):
        name = "fuel_b.thermostat_heat_level"
        cpu = PIC16F877A(self.fw206)
        self.assertEqual(cpu.eeprom[0x9A], 0xFF)
        repair = "2026-08-30-fw206-compatibility/checksum-repair"
        before = archived_image(f"{repair}/prewrite-eeprom.json")
        after = archived_image(f"{repair}/post-coldboot-eeprom.json")
        self.assertFalse(before.checksum_valid)
        self.assertTrue(after.checksum_valid)
        self.assertEqual(before.raw[2:], after.raw[2:])
        for number in (1, 2):
            image = archived_image(f"2026-09-09-isolated-cable/eeprom-{number:02}.json")
            self.assertEqual(image.raw, after.raw)
            self.assertTrue(image.checksum_valid)
            self.assertEqual(image.stored_checksum, 0x576B)
            self.assertEqual(image.raw[0x9A], 0xFF)
            self.assertEqual(image.decoded()[name], 0xFF)
            self.assertEqual(image.with_edits({name: 255}), image)
            with self.assertRaises(PermissionError):
                image.with_edits({name: 1}, allow_identity=True)
            changed = image.with_edits({"fuel_b.fan.level_1": image.raw[0x70] ^ 1})
            self.assertEqual(changed.raw[0x9A], 0xFF)

    def test_format05_target_selection_does_not_consult_a9a_on_these_paths(self):
        for value in (0, 1, 8, 255):
            for flag in (0, 8):
                for override in (0, 2):
                    cpu = start(self.fw206, 0x1C2E, data={0x9A: value, 0x93: 6})
                    cpu.ram[0x4C] = 0x43 | flag
                    cpu.ram[0x5D] = 7
                    cpu.ram[0x51] = 0  # Fuel B
                    cpu.ram[0x50] = override
                    cpu.ram[0xA0] = 1
                    cpu.run(200, until=lambda c: c.pc == 0x1C4B)
                    self.assertEqual(cpu.pc, 0x1C4B)
                    reads = [e.detail for e in cpu.events if e.kind == "eeprom_read"]
                    if override:
                        self.assertEqual(reads, ["EEPROM[0x93]"] * 2)
                        self.assertEqual(cpu.ram[0x7C], 5)
                    else:
                        self.assertEqual(reads, [])
                        self.assertEqual(cpu.ram[0x7C], 0 if flag else 7)
