"""Independent comparisons of the emulator's logical application words."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
import unittest
from unittest.mock import patch

from tools.firmware_pipeline import IHexImage, parse_ihex
from tools.omf_images import factory_application, stock_application
from tools.pic14_emulator import PIC16F877A


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "reverse-engineering/firmware/derived-pickit/manifest.json"


class ApplicationImageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        cls.inputs = cls.manifest["authenticated_inputs"]
        cls.serial = {v: stock_application(v) for v in ("2.02", "2.06", "2.70", "2.71")}
        cls.factory = {v: factory_application(v) for v in ("2.06", "2.70", "2.71")}

    def _reference(self, record):
        raw = (ROOT / record["path"]).read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), record["sha256"])
        # Use the analysis pipeline's parser independently of FirmwareImage.
        return parse_ihex(raw).words

    def test_all_words_match_the_two_original_and_five_derived_pickit_images(self):
        references = {
            ("2.02", "2.02"): self.inputs["2.02-pickit"],
            ("2.06", "2.06"): self.inputs["2.06-pickit"],
        }
        for item in self.manifest["images"]:
            pair = item["base"]["firmware_version"], item["output"]["firmware_version"]
            references[pair] = item["output"]
        self.assertEqual(len(references), 7)
        for base, lineage in (("2.02", self.serial), ("2.06", self.factory)):
            for version, actual in lineage.items():
                with self.subTest(base=base, version=version):
                    reference = self._reference(references[base, version])
                    self.assertIsInstance(actual, tuple)
                    self.assertEqual(len(actual), 7808)
                    self.assertTrue(all(0 <= word <= 0x3FFF for word in actual))
                    self.assertEqual(actual[:4], tuple(reference[i] for i in range(0x1E84, 0x1E88)))
                    self.assertEqual(actual[4:], tuple(reference[i] for i in range(4, 0x1E80)))
                    self.assertNotEqual(actual[:4], tuple(reference[i] for i in range(4)))

    def test_sparse_downloads_replace_only_the_supplied_words(self):
        serial = self.serial["2.02"]
        factory = self.factory["2.06"]
        for version, count, differences in (
            ("2.06", 7599, 111), ("2.70", 7681, 53), ("2.71", 7755, 11),
        ):
            source = self._reference(self.inputs[version + "-downloader"])
            supplied = {i: word for i, word in source.items() if i < 0x2000}
            self.assertEqual(len(supplied), count)
            self.assertTrue(set(range(4)) <= supplied.keys())
            missing = set(range(7808)) - supplied.keys()
            for old, new in ((serial, self.serial[version]), (factory, self.factory[version])):
                self.assertEqual({i: new[i] for i in supplied}, supplied)
                self.assertEqual({i: new[i] for i in missing}, {i: old[i] for i in missing})
            serial, factory = self.serial[version], self.factory[version]
            self.assertEqual(sum(a != b for a, b in zip(serial, factory)), differences)

    def test_emulated_reset_branches_to_application_without_touching_eeprom(self):
        for lineage in (self.serial, self.factory):
            for version, words in lineage.items():
                memory = dict(enumerate(pack("<7808H", *words)))
                image = IHexImage(memory, Counter(), ())
                sentinel = dict(enumerate(range(256)))
                cpu = PIC16F877A(image, data_eeprom=sentinel)
                self.assertEqual(words[3], 0)
                cpu.run(3)
                self.assertEqual(cpu.pc, 0x1825 if version == "2.71" else 0x1800)
                self.assertEqual(cpu.eeprom, sentinel)

    def test_rejects_reencoded_source_even_when_hex_records_still_parse(self):
        original_read = Path.read_bytes

        def reencoded(path):
            return original_read(path).lower()

        with patch.object(Path, "read_bytes", reencoded):
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                stock_application("2.02")

    def test_rejects_unavailable_version_or_lineage(self):
        for version in ("2.73", "2.7", "unknown", None, 2.71):
            with self.assertRaises(ValueError):
                stock_application(version)
        with self.assertRaises(ValueError):
            factory_application("2.02")
