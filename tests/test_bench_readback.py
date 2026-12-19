"""Offline PICkit readback tests with synthetic changes to complete dumps."""

from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from openmaxfire.firmware import FirmwareImage
from openmaxfire.pickit import serialize_intel_hex
from tools.extract_stock_bootloader import ORIGINAL, ROOT
from tools.verify_bench_readback import verify
from tools.verify_omf_loader import blank_flash, expected_flash


class BenchReadbackTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.before = ROOT / ORIGINAL
        self.memory = dict(FirmwareImage.load(self.before).intel_hex.memory)
        self.idle = dict(self.memory)
        self.idle.update(enumerate(pack("<4H", 0x3018, 0x008A, 0x0064, 0x2E86), 2 * 0x1E84))

    def export(self, memory, name="after.hex"):
        output = self.root / name
        output.write_text(serialize_intel_hex(memory), encoding="ascii")
        return output

    def test_stock_matches_only_changed_startup(self):
        after = self.export(self.idle)
        self.assertEqual(verify("stock", self.before, after)["changed_program_words"], 2)
        with self.assertRaisesRegex(ValueError, "unchanged"):
            verify("stock", after, after)
        with self.assertRaisesRegex(ValueError, "resident code"):
            verify("omf1", self.before, after)

    def test_stock_full_checks_pattern_and_preserves_loader(self):
        full = dict(self.idle)
        for address in range(4, 0x1E80):
            full[2 * address] = address & 0xFF
            full[2 * address + 1] = 0x30
        after = self.export(full)
        self.assertTrue(verify("stock", self.before, after, full=True)["matched_expected_readback"])
        with self.assertRaisesRegex(ValueError, "unexpected readback"):
            verify("stock", self.before, after)
        with self.assertRaisesRegex(ValueError, "unexpected readback"):
            verify("stock", self.before, self.export(self.idle), full=True)
        for word in (4, 0x1E7F, 0x1E80, 0x1E84):
            altered = dict(full)
            altered[2 * word] ^= 1
            with self.assertRaisesRegex(ValueError, f"0x{word:04X}"):
                verify("stock", self.before, self.export(altered), full=True)

    def test_rejects_changed_memory_and_incomplete_exports(self):
        for word in (0, 4, 0x1E80, 0x1E86, 0x1E88, 0x2000, 0x2007, 0x2100):
            with self.subTest(word=word):
                altered = dict(self.idle)
                altered[word * 2] ^= 1
                with self.assertRaises(ValueError):
                    verify("stock", self.before, self.export(altered))
                for offset in (0, 1):
                    del altered[word * 2 + offset]
                with self.assertRaises(ValueError):
                    verify("stock", self.before, self.export(altered))

    def omf_idle_pair(self):
        original = dict(self.memory)
        original.update(enumerate(pack("<8192H", *blank_flash())))
        before = self.export(original, "before.hex")
        app = [0] * 7808
        app[:4] = [0x3018, 0x008A, 0x2800, 0]
        app[0x1800:0x1802] = [0x0064, 0x2800]
        final = dict(original)
        final.update(enumerate(pack("<8192H", *expected_flash(app))))
        return before, final

    def test_omf1_requires_correct_crc_and_full_idle_application(self):
        # The fixed idle diagnostic pins v1.0, while the build helper defaults to v1.1.
        with patch("tools.verify_omf_loader.HEX", ROOT / "firmware/openmaxfire/v1.0/bootloader.hex"):
            before, final = self.omf_idle_pair()
        self.assertTrue(verify("omf1", before, self.export(final))["matched_expected_readback"])
        with self.assertRaisesRegex(ValueError, "--full"):
            verify("omf1", before, self.export(final), full=True)
        for word in (0x1800, 0x1E80, 0x1E84):
            altered = dict(final)
            altered[word * 2] ^= 1
            with self.assertRaisesRegex(ValueError, "unexpected readback"):
                verify("omf1", before, self.export(altered))

    def test_omf1_rejects_v11_even_with_correct_idle_application(self):
        before, final = self.omf_idle_pair()
        with self.assertRaisesRegex(ValueError, "resident code does not match omf1"):
            verify("omf1", before, self.export(final))
