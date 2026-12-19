"""Offline proof. A distinct application readback must still come from hardware."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from struct import pack
from zlib import crc32

from openmaxfire import service_images as si
from openmaxfire.app.workspace import Workspace
from openmaxfire.configuration import ConfigurationImage
from openmaxfire.firmware import FirmwareImage

ROOT = Path(__file__).resolve().parents[1]


def alter(raw, updates):
    words = dict(si.parse_dump(raw).intel_hex.words)
    for addr, value in updates.items():
        if value is None:
            del words[addr]
        else:
            words[addr] = value
    return si._encode(words)


def fixture(version):
    return si.compose_loader(si.demo_image(version), "omf1", simulated=True)


class FileWorkflow(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.app = self.enterContext(Workspace(self.root, auto_connect=False))
        for name in ("service.Pickit3", "service.SerialTransport", "workspace.list_serial_ports"):
            self.enterContext(patch("openmaxfire.app."+name, side_effect=AssertionError))
        self.base = fixture("2.02")

    def build(self, base, **opts):
        params = dict(source=base, fixture=True, **opts)
        plan = self.app.run("image-preview", **params)
        final = self.app.run("image-export", preview_id=plan["preview_id"], **params)
        path = Path(final["path"])
        self.assertTrue(path.name.endswith(".offline"))
        self.assertEqual((path.parent/"source.hex.original").read_bytes(), base)
        report = json.loads((path.parent/"report.json").read_text())
        self.assertEqual(report["target"]["sha256"], final["sha256"])
        self.assertFalse(report["hardware_verified"])
        return path.read_bytes(), plan

    def test_first_proof_and_restore(self):
        base = self.base
        target, preview = self.build(base, operation="bootloader", loader="omf11")
        self.assertEqual(preview["target"]["loader"], "omf11")
        delta = Path(preview["delta_path"]).read_text().splitlines()
        self.assertEqual(len(delta)-1, preview["changes"]["resident"]["changed"])
        self.assertTrue(all(line.startswith("resident,") for line in delta[1:]))
        self.assertEqual(preview["target"]["version"], "2.02")
        self.assertEqual(preview["source"]["loader"], "omf1")
        reopened = self.app.run("image-inspect", source=target, fixture=True)["source"]
        self.assertEqual(preview["target"], reopened)
        self.assertEqual(si.logical_application(base), si.logical_application(target))
        old = si.parse_dump(base)
        new = si.parse_dump(target)
        self.assertEqual(old.eeprom_words, new.eeprom_words)
        self.assertEqual(old.user_id_words, new.user_id_words)
        self.assertEqual(old.configuration_word, new.configuration_word)
        expected = dict(old.program_words)
        code = FirmwareImage.load(ROOT/"firmware/openmaxfire/bootloader.hex")
        self.assertEqual([code.program_words[i] for i in range(4)], [expected[i] for i in range(4)])
        for i in range(0x1E88,0x2000):
            expected[i] = code.program_words.get(i,0x3FFF)
        crc = crc32(pack("<7808H", *si.logical_application(base)))
        for i,b in enumerate(crc.to_bytes(4,"little")):
            expected[0x1E80+i] = b | 0x2A00
        self.assertEqual(len(expected),8192)
        self.assertEqual(new.program_words,expected)
        readback = alter(target, {0x2006:0x0e23, 0x2100:new.eeprom_words[0]|0xff00})
        check = self.app.run("image-compare", source=target, readback=readback, fixture=True)
        self.assertTrue(check["matches"])
        self.assertEqual(check["program_words_compared"],8192)
        restored,_=self.build(target, operation="restore",restore=base)
        self.assertEqual(si.parse_dump(restored).intel_hex.words, old.intel_hex.words)

    def test_reject_mutations_and_mismatch(self):
        orig = si.parse_dump(self.base).intel_hex.words
        for i in (0, 4, 0x1e80, 0x1e84, 0x1fff, 0x2100):
            bad=alter(self.base,{i:orig[i]^1})
            with self.subTest(address=i):
                with self.assertRaises(ValueError):
                    self.build(bad,operation="bootloader",loader="omf11")
                self.assertFalse(self.app.run("image-compare",source=self.base,
                                              readback=bad,fixture=True)["matches"])
        for file in (alter(self.base,{0x2007:0x2100}),alter(self.base,{0x2006:0x1000}),
                     alter(self.base,{0x21ff:None}),self.base[:-7],
                     self.base.splitlines(keepends=True)[1]+self.base,
                     (ROOT/"firmware/openmaxfire/bootloader.hex").read_bytes(),
                     si.demo_image("2.73"),si.program_hex(si.program_bytes(self.base))):
            with self.assertRaises(ValueError):
                self.build(file,operation="bootloader",loader="omf11")
            saved=self.app.run("image-preserve",source=file)
            self.assertEqual(Path(saved["path"]).read_bytes(),file)
            self.assertTrue(saved["source"]["blockers"])

    def test_all_apps_and_loaders(self):
        for ver in ("2.02","2.06","2.70","2.71"):
            src=fixture(ver)
            for loader in ("stock","omf11"):
                planned=self.app.run("image-preview",source=src,fixture=True,operation="bootloader",loader=loader)
                self.assertEqual(planned["target"]["loader"],loader)
                self.assertEqual(any("ADC selection" in w for w in planned["warnings"]),
                                 loader == "omf11")
                for region in ("startup","reset","eeprom","application","configuration","user_ids"):
                    self.assertEqual(planned["changes"][region]["changed"],0)
        both,plan=self.build(self.base,operation="both",version="2.70",loader="omf11")
        self.assertEqual(plan["target"]["format"],7)
        self.assertTrue(plan["migration"]["reset"])
        fw,plan=self.build(both,operation="firmware",version="2.71")
        self.assertEqual(si.split_dump(fw)[0],si.split_dump(both)[0])
        with self.assertRaises(ValueError):
            self.build(fw,operation="firmware",version="2.02",migrate=False)
        with self.assertRaises(ValueError):
            self.build(fw,operation="restore",restore=alter(self.base,{0x2000:7}))

    def test_strict_fixture_and_token_policy(self):
        args=dict(source=self.base,operation="bootloader",loader="omf11")
        with self.assertRaisesRegex(ValueError,"fixture"):
            self.app.run("image-preview",**args)
        plan=self.app.run("image-preview",fixture=True,**args)
        with self.assertRaisesRegex(ValueError,"Preview"):
            self.app.run("image-export",fixture=True,preview_id=plan["preview_id"],
                         **dict(args,loader="stock"))
        for f in (ROOT/"reverse-engineering/firmware").glob("*/extracted/*PICkit.hex"):
            self.assertTrue(self.app.run("image-inspect",source=f.read_bytes())["source"]["fixture"])
            with self.assertRaises(ValueError):
                self.app.run("image-preview",**dict(args,source=f.read_bytes()))

    def test_preserve_when_catalog_is_damaged(self):
        with patch.object(si, "_catalog", side_effect=ValueError("damaged catalog")):
            result = self.app.run("image-preserve", source=self.base)
        self.assertEqual(Path(result["path"]).read_bytes(), self.base)
        self.assertIn("damaged catalog", result["source"]["blockers"])

    def test_placeholder_id_can_be_analyzed_but_cannot_match_a_layout_change(self):
        from openmaxfire import migration
        raw = si.split_dump(self.base)[0]
        raw = ConfigurationImage(raw[:3] + b"UNKNOWN\0" + raw[11:19] +
                                 b"Bixby Model 115\0" + raw[35:]).with_checksum().raw
        self.assertEqual(migration.model115_bench_migration(raw, 5).data[2], 5)
        src = si.replace_settings(self.base, raw)
        with self.assertRaisesRegex(ValueError, "non-placeholder"):
            self.app.run("image-preview", source=src, operation="firmware", version="2.06")
        plan = self.app.run("image-preview", source=src, operation="bootloader", loader="omf11")
        self.assertEqual(plan["changes"]["eeprom"]["changed"], 0)

    def test_physical_format_file_only(self):
        # Synthetic unique identity to exercise the physical-format input path.
        raw=si.split_dump(self.base)[0]
        raw=ConfigurationImage(raw[:3]+b"00123456"+raw[11:19]+b"Bixby Model 115"+bytes(1)+raw[35:]).with_checksum().raw
        src=alter(si.replace_settings(self.base,raw),{0x2006:0x0e23})
        opts=dict(source=src,operation="bootloader",loader="omf11")
        plan=self.app.run("image-preview",**opts)
        target=self.app.run("image-export",**opts,preview_id=plan["preview_id"])
        marked = si.FIXTURE_MARK + target["hex"].encode()
        with self.assertRaisesRegex(ValueError, "Simulated"):
            si.compose_restore(src, marked)
        with self.assertRaisesRegex(ValueError, "individualization"):
            changed = bytearray(raw)
            changed[0x26] ^= 1
            si.compose_restore(src, si.replace_settings(src, ConfigurationImage(changed).with_checksum().raw))
        self.assertIsNone(si.parse_dump(target["hex"].encode()).device_id_word)
        self.assertFalse(target["fixture"])
        self.assertEqual(Path(target["path"]).name,"target.hex")
        self.assertEqual(Path(target["path"]).read_bytes(),target["hex"].encode())
        self.assertFalse(self.app.run("image-compare",source=src,
                          readback=alter(src,{0x2006:0x0e24}))["matches"])
