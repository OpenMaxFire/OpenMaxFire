"""Physical PIC image layout, offline catalog and service import regression tests."""
from __future__ import annotations

from hashlib import sha256
import json
import os
import shutil
import unittest
from unittest.mock import patch

from openmaxfire.configuration import ConfigurationImage
from openmaxfire.firmware import FirmwareImage, FirmwareImageError, FirmwareVariant
from openmaxfire.firmware_catalog import FIRMWARE_CORPUS
from openmaxfire.pickit import serialize_intel_hex
from openmaxfire.service_images import (
    _catalog, application_hex, compose_custom, compose_image, compose_loader,
    compose_program, compose_restore, custom_application, demo_image, inspect_dump,
    inspect_program, inspect_supplied, is_stock_application, loader_hex, logical_application,
    parse_dump, program_bytes, program_hex, replace_program, replace_settings,
    require_custom_application, split_dump, template,
)
from tools.verify_omf_loader import CASES, FORMATS, ROOT, application, expected_flash


def _alter(source: bytes, updates: dict[int, int | None]) -> bytes:
    raw = dict(FirmwareImage.parse(source).intel_hex.memory)
    for word, value in updates.items():
        if value is None:
            del raw[2 * word], raw[2 * word + 1]
        else:
            raw[2 * word], raw[2 * word + 1] = value & 255, value >> 8
    return serialize_intel_hex(raw).encode("ascii")


def _logical_hex(words: tuple[int, ...]) -> bytes:
    raw = b"".join(w.to_bytes(2, "little") for w in words)
    return serialize_intel_hex(dict(enumerate(raw))).encode("ascii")


def synthetic_custom_hex() -> bytes:
    """Dense idle fixture for tests. This contains no stove control code."""
    words = [0] * 0x1E80
    words[:4] = (0x3018, 0x008A, 0x2800, 0)
    words[0x1800] = 0x2800
    return _logical_hex(tuple(words))


def _expected_omf(app, loader):
    words = expected_flash(app)
    if loader == "omf1":
        legacy = FirmwareImage.load(ROOT / "firmware/openmaxfire/v1.0/bootloader.hex")
        for addr, word in legacy.program_words.items():
            words[addr] = word
    return dict(enumerate(words))


class ServiceImageTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("gpasm"), "Catalog rebuild requires gpasm")
    def test_catalog_matches_archived_applications_and_verified_patches(self):
        from tools.build_service_catalog import build
        from openmaxfire.service_images import _CATALOG_DIGEST
        self.assertEqual(sha256(build()).hexdigest(), _CATALOG_DIGEST)

    def test_catalog_hash_failure_blocks_generation_but_not_raw_backup(self):
        demo = demo_image("2.02")
        _catalog.cache_clear()
        with patch("openmaxfire.service_images._CATALOG_DIGEST", "unverified"):
            with self.assertRaisesRegex(FirmwareImageError, "catalog checksum"):
                demo_image("2.02")
            self.assertEqual(split_dump(demo)[0], template("2.02"))

    def test_every_known_history_with_and_without_loader_change_and_patch(self):
        report = json.loads((ROOT / "firmware/openmaxfire/patch/verification.json").read_bytes())
        digests = {(c["lineage"], c["firmware"]): c["application_sha256"] for c in report["cases"]}
        for case in CASES:
            lineage, version = case
            base = demo_image("2.02" if lineage == "5215" else "2.06")
            target = template(version)
            self.assertTrue(ConfigurationImage(target).checksum_valid)
            self.assertEqual(target[3:11], b"SIM00001")
            stock = application(case)
            for loader, patched in (("stock", False), ("omf1", False), ("omf1", True),
                                    ("omf11", False), ("omf11", True)):
                with self.subTest(case=case, loader=loader, patched=patched):
                    image = compose_image(base, version, loader, patched, target, simulated=True)
                    tag = inspect_dump(image)
                    self.assertEqual(tag["lineage"], lineage)
                    self.assertEqual(tag["version"], version)
                    self.assertEqual(tag["loader"], loader)
                    self.assertTrue(tag["loader_valid"])
                    self.assertEqual(tag["patch"], 1 if patched else None)
                    self.assertEqual(tag["format"], FORMATS[version])
                    self.assertEqual(split_dump(image)[0], target)
                    app = logical_application(image)
                    if patched:
                        self.assertEqual(tag["application_sha256"], digests[case])
                    else:
                        self.assertEqual(app, stock)
                    if loader != "stock":
                        self.assertEqual(dict(parse_dump(image).program_words), _expected_omf(app, loader))
                    else:
                        old = parse_dump(base).program_words
                        expected = dict(old)
                        expected.update(dict(enumerate(stock[4:], 4)))
                        expected.update(dict(enumerate(stock[:4], 0x1E84)))
                        self.assertEqual(parse_dump(image).program_words, expected)

    def test_supplied_downloader_and_complete_dumps_do_not_replace_board_data(self):
        base = _alter(demo_image("2.02"), {
            0x2000: 9, 0x2001: 8, 0x2002: 7, 0x2003: 6, 0x2006: 0x0E23, 0x2007: 0x3F76,
        })
        for entry in FIRMWARE_CORPUS:
            with self.subTest(entry=entry.filename):
                supplied = (ROOT / entry.relative_path).read_bytes()
                v = entry.firmware_version
                self.assertEqual(inspect_supplied(supplied), v)
                result = compose_image(base, v, "omf1", False, template(v), supplied=supplied)
                info = inspect_dump(result)
                self.assertEqual(info["version"], v)
                self.assertEqual(info["loader"], "omf1")
                factory = entry.variant == FirmwareVariant.PICKIT and v == "2.06"
                self.assertEqual(info["lineage"], "factory" if factory else "5215")
                parsed = parse_dump(result)
                self.assertEqual(parsed.user_id_words, parse_dump(base).user_id_words)
                self.assertEqual(parsed.configuration_word, 0x3F76)
                self.assertIsNone(parsed.device_id_word)
                self.assertEqual(split_dump(result)[0], template(v))
                self.assertEqual(inspect_supplied(result), v)
                other = "2.71" if v != "2.71" else "2.70"
                with self.assertRaises(FirmwareImageError):
                    compose_image(base, other, "stock", False, template(other), supplied=supplied)
                with self.assertRaises(FirmwareImageError):
                    compose_image(base, v, "stock", False, template(v), supplied=_alter(supplied, {5: 7}))

    def test_corruption_and_unknown_firmware_do_not_disable_archival(self):
        base = demo_image("2.73")
        tag = inspect_dump(base)
        self.assertIsNone(tag["version"])
        self.assertIsNone(inspect_supplied(base))
        self.assertEqual(tag["format"], 7)
        image = compose_image(base, "2.71", "omf1", True, template("2.71"), simulated=True)
        self.assertIsNone(inspect_supplied(image))
        for location, loader, version in (
            (0, "unknown", "2.71"), (0x1FFF, "unknown", "2.71"),
            (0x1E80, "omf1", "2.71"), (0x1E84, "omf1", None), (0x1400, "omf1", None),
        ):
            with self.subTest(location=location):
                word = parse_dump(image).program_words[location]
                bad = _alter(image, {location: word ^ 1})
                details = inspect_dump(bad)
                self.assertEqual(details["loader"], loader)
                self.assertFalse(details["loader_valid"])
                self.assertEqual(details["version"], version)
                self.assertEqual(details["patch"], 1 if version else None)
                self.assertIsNone(inspect_supplied(bad))
                raw, partial = split_dump(bad)
                self.assertEqual(raw, template("2.71"))
                expected = {a: w for a, w in parse_dump(bad).program_words.items()
                            if a < 4 or a >= 0x1E80}
                self.assertEqual(FirmwareImage.parse(partial).intel_hex.words, expected)
                with self.assertRaises(FirmwareImageError):
                    parse_dump(partial)

    def test_protection_incomplete_extra_words_and_wrong_device_rejected(self):
        base = demo_image("2.06")
        for updates in ({0: None}, {0x2000: None}, {0x2007: None}, {0x21F8: None},
                        {0x2200: 0}, {0x2100: 0x1234}, {0x2000: 0xFFFF},
                        {0x2006: 0x1000}, {0x2007: 0x1F32}, {0x2007: 0x3E32}):
            with self.subTest(updates=updates), self.assertRaises(FirmwareImageError):
                parse_dump(_alter(base, updates))
        with self.assertRaises(FirmwareImageError):
            parse_dump(base[:-16])

    def test_patch_choices_and_configuration_require_exact_inputs(self):
        base = demo_image("2.71")
        raw = template("2.71")
        for loader, flag, simulated in (("stock", True, True), ("omf1", True, False),
                                        ("omf1", 1, True), ("omf1", True, "true"), ("other", False, False)):
            with self.subTest(loader=loader, flag=flag, simulated=simulated):
                with self.assertRaises(FirmwareImageError):
                    compose_image(base, "2.71", loader, flag, raw, simulated=simulated)
        for bad in (raw[:-1], raw[:5] + bytes([raw[5] ^ 1]) + raw[6:], template("2.06")):
            with self.assertRaises(FirmwareImageError):
                compose_image(base, "2.71", "stock", False, bad)
        with self.assertRaises(FirmwareImageError):
            compose_image(base, "2.73", "stock", False, raw)
        preserved = replace_settings(base, bytes(range(256)))
        self.assertEqual(split_dump(preserved)[0], bytes(range(256)))
        self.assertEqual(parse_dump(preserved).program_words, parse_dump(base).program_words)


class CustomImageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.logical = synthetic_custom_hex()
        cls.stock = demo_image("2.71")
        cls.base = _alter(compose_image(cls.stock, "2.71", "omf1", False, template("2.71")),
                          {0x2006: 0x0E24, 0x2000: 7, 0x2007: 0x3F76})

    def test_logical_custom_image_and_relocated_dump_round_trip(self):
        words = custom_application(self.logical)
        self.assertFalse(is_stock_application(words))
        self.assertEqual(len(words), 7808)
        donor = compose_custom(self.base, self.logical)
        self.assertEqual(custom_application(donor), words)
        self.assertIsNone(inspect_supplied(donor))
        original = parse_dump(self.base)
        result = parse_dump(donor)
        self.assertEqual(result.program_words, _expected_omf(words, "omf1"))
        for address, value in original.intel_hex.words.items():
            if address < 4 or address >= 0x1E88:
                self.assertEqual(result.intel_hex.words[address], value, hex(address))
        details = inspect_dump(donor)
        self.assertIsNone(details["version"])
        self.assertIsNone(details["patch"])
        self.assertEqual(details["loader"], "omf1")
        self.assertTrue(details["loader_valid"])
        other = _alter(self.logical, {2: 0x2825, 0x1825: 0x2825})
        ported = compose_custom(donor, other)
        self.assertEqual(logical_application(ported), custom_application(other))
        self.assertEqual(split_dump(ported)[0], split_dump(self.base)[0])
        payload = b"".join(w.to_bytes(2, "little") for w in words)
        self.assertEqual(sha256(payload).hexdigest(), details["application_sha256"])

    def test_donor_settings_ids_and_loader_are_always_ignored(self):
        stock_source = _alter(demo_image("2.02"), {0x1800: 0x2800})
        omf_source = _alter(compose_custom(self.base, self.logical), {0x2100: 255, 0x2000: 2})
        for supplied in (stock_source, omf_source):
            with self.subTest(source=inspect_dump(supplied)["loader"]):
                image = compose_custom(self.base, supplied)
                self.assertEqual(logical_application(image), logical_application(supplied))
                self.assertEqual(split_dump(image)[0], split_dump(self.base)[0])
                self.assertEqual(inspect_dump(image)["loader"], "omf1")
                self.assertTrue(inspect_dump(image)["loader_valid"])
                self.assertEqual(parse_dump(image).user_id_words, parse_dump(self.base).user_id_words)
                self.assertEqual(parse_dump(image).configuration_word, parse_dump(self.base).configuration_word)

    def test_loader_must_be_intact_and_target_must_already_run_omf1(self):
        donor = compose_custom(self.base, self.logical)
        for target in (self.stock, _alter(self.base, {0x1E88: 0}), _alter(self.base, {0: 1})):
            with self.assertRaises(FirmwareImageError):
                compose_custom(target, self.logical)
        for updates in ({0: 1}, {0x1E80: 0}, {0x1E88: 0}, {0x2007: None},
                        {0x2100: None}, {0x1100: 2}):
            with self.subTest(updates=updates), self.assertRaises(FirmwareImageError):
                custom_application(_alter(donor, updates))

    def test_omf1_recovery_distinguishes_target_damage_from_donor_damage(self):
        valid = compose_custom(self.base, self.logical)
        words = parse_dump(valid).program_words
        for updates in (
            dict.fromkeys(range(0x1E80, 0x1E84), 0),  # invalidated before the first row
            {0x1E83: words[0x1E83] ^ 1},             # stale checksum
            {0x1E84: 0x3FFF},                       # broken relocated startup
            {0x100: words[0x100] ^ 1},               # damaged application
        ):
            with self.subTest(updates=updates):
                bad = _alter(valid, updates)
                info = inspect_dump(bad)
                self.assertEqual(info["loader"], "omf1")
                self.assertFalse(info["loader_valid"])
                self.assertEqual(compose_custom(bad, self.logical), valid)
                self.assertEqual(compose_custom(bad, valid), valid)
                with self.assertRaises(FirmwareImageError):
                    compose_custom(self.base, bad)
        for address in (0, 3, 0x1E88, 0x1FFF):
            with self.subTest(address=address):
                bad = _alter(valid, {0x1E80: 0, address: words[address] ^ 1})
                with self.assertRaisesRegex(FirmwareImageError, "intact OMF1"):
                    compose_custom(bad, self.logical)

    def test_sparse_extra_oversize_and_invalid_instructions_rejected(self):
        for updates in ({4: None}, {0x1E7F: None}, {0x1E80: 1}, {0x2007: 0x3F32},
                        {0x2100: 0}, {0x2000: 1}, {8: 0x4000}, {1: 0}, {2: 0x2810},
                        {4: None, 0x1E88: 0}):
            with self.subTest(updates=updates), self.assertRaises(FirmwareImageError):
                custom_application(_alter(self.logical, updates))
        data = FirmwareImage.parse(self.logical).intel_hex.memory
        alternate = serialize_intel_hex(data, start_linear=0x1200).encode("ascii")
        orphan = serialize_intel_hex({**data, 0x4001: 0}).encode("ascii")
        for raw in (alternate, orphan, self.logical[:-25], b" " * 524289):
            with self.assertRaises(FirmwareImageError):
                custom_application(raw)
        self.assertFalse(is_stock_application((0,)))

    def test_stock_cannot_be_reclassified_and_overlay_remains_simulated(self):
        for case in CASES:
            with self.subTest(case=case):
                self.assertTrue(is_stock_application(application(case)))
                with self.assertRaisesRegex(FirmwareImageError, "stock firmware"):
                    require_custom_application(application(case))
        for source in (self.stock, self.base, _logical_hex(logical_application(self.stock))):
            with self.assertRaisesRegex(FirmwareImageError, "stock firmware"):
                custom_application(source)
        lab = compose_image(self.stock, "2.71", "omf1", True, template("2.71"), simulated=True)
        words = logical_application(lab)
        self.assertFalse(is_stock_application(words))
        for source in (lab, _logical_hex(words), _alter(_logical_hex(words), {0x1251: 0})):
            with self.assertRaisesRegex(FirmwareImageError, "simulation only"):
                compose_custom(self.base, source)

    @unittest.skipUnless(os.getenv("OPENMAXFIRE_J3_PIC_TESTS") == "1" and shutil.which("cc")
                         and os.name == "posix", "optional C interpreter transfer")
    def test_omf1_custom_transfer_interruption_resend_and_restore(self):
        from pathlib import Path
        import subprocess
        import sys
        from tempfile import TemporaryDirectory

        from openmaxfire.j3_service import J3Loader, J3TransferError
        from openmaxfire.transport import SerialSettings
        from tools.omf_sweep import Interpreter

        class Port:
            settings = SerialSettings("virtual", 9600, exclusive=True)
            pending = b""
            requests = 0

            def write(self, data):
                reply = pic.exchange(data)
                self.requests += 1
                if self.requests == 978:  # HELLO, BEGIN and half the program
                    raise OSError("simulated disconnect during a custom transfer")
                self.pending = reply

            def set_timeout(self, seconds):
                pass

            def read_available(self):
                return self.pending

            def read(self, size):
                part, self.pending = self.pending[:size], self.pending[size:]
                return part

        with TemporaryDirectory() as tmp:
            lib = Path(tmp) / "loader.so"
            subprocess.run(["cc", "-std=c99", "-O3", "-fPIC",
                            "-dynamiclib" if sys.platform == "darwin" else "-shared",
                            str(ROOT / "tools/omf_fast.c"), "-o", str(lib)], check=True)
            pic = Interpreter(lib)
            original = list(parse_dump(self.base).program_words.values())
            expected = compose_custom(self.base, self.logical)
            pic.reset(original)
            loader = J3Loader(Port())
            app = custom_application(self.logical)
            with self.assertRaises(J3TransferError):
                loader.program("omf1", app)
            interrupted = pic.snapshot()
            pic.stays_in_recovery(interrupted)
            partial = _alter(self.base, dict(enumerate(interrupted)))
            self.assertFalse(inspect_dump(partial)["loader_valid"])
            resend = compose_custom(partial, self.logical)
            self.assertEqual(resend, expected)
            with self.assertRaises(FirmwareImageError):
                custom_application(partial)
            result = loader.program("omf1", logical_application(resend))
            self.assertEqual(result["application_sha256"], inspect_dump(expected)["application_sha256"])
            self.assertEqual(list(pic.snapshot()), list(parse_dump(expected).program_words.values()))
            self.assertEqual(pic.run(steps=4_000_000), (0x1800, b""))
            pic.reset(pic.snapshot())
            loader.program("omf1", logical_application(self.base))
            self.assertEqual(list(pic.snapshot()), original)
            self.assertEqual(pic.run(steps=4_000_000), (0x1825, b""))


class ServiceModeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = _alter(demo_image("2.02"), {0x2000: 7, 0x2006: 0x0E24})
        cls.current = compose_loader(cls.base, "omf11")
        cls.raw = program_bytes(cls.current)

    def test_v11_readback_archives_restore_without_board_data(self):
        self.assertEqual(len(self.raw), 16384)
        self.assertEqual(inspect_program(self.raw), {**inspect_dump(self.current), "format": None})
        self.assertEqual(loader_hex(self.raw), split_dump(self.current)[1])
        self.assertEqual(FirmwareImage.parse(program_hex(self.raw)).intel_hex.words,
                         parse_dump(self.current).program_words)
        self.assertEqual(application_hex(self.raw), _logical_hex(logical_application(self.current)))
        for damaged in (self.raw[:-1], self.raw + b"\x00", b"\xff\xff" + self.raw[2:]):
            with self.assertRaises(FirmwareImageError):
                inspect_program(damaged)
        for archived in (application_hex(self.raw), program_hex(self.raw)):
            self.assertEqual(inspect_supplied(archived), "2.02")
            with self.assertRaises(FirmwareImageError):
                parse_dump(archived)
            custom = compose_program(self.raw, "custom", supplied=synthetic_custom_hex())
            self.assertEqual(replace_program(self.current, custom),
                             compose_custom(self.current, synthetic_custom_hex()))
            self.assertEqual(compose_program(custom, "2.02", supplied=archived), self.raw)
            self.assertEqual(program_bytes(compose_image(self.base, "2.02", "omf11", False,
                                                        template("2.02"), supplied=archived)), self.raw)
        damaged = program_bytes(_alter(self.current, {0x1E80: 0}))
        self.assertFalse(inspect_program(damaged)["loader_valid"])
        self.assertEqual(compose_program(damaged, "2.02"), self.raw)
        with self.assertRaises(FirmwareImageError):
            compose_program(self.raw, "2.02", supplied=program_hex(damaged))
        for unsafe in (self.base, compose_loader(self.base, "omf1"), _alter(self.current, {0x1FFF: 0})):
            with self.assertRaises(FirmwareImageError):
                compose_program(program_bytes(unsafe), "2.02")

    def test_loader_only_rebuilds_target_startup_and_validity_row(self):
        donor = compose_loader(demo_image("2.71"), "omf11")
        assembler = (ROOT / "firmware/openmaxfire/bootloader.hex").read_bytes()
        for supplied in (assembler, donor, split_dump(donor)[1]):
            self.assertEqual(compose_loader(self.base, "omf11", supplied=supplied), self.current)
        legacy = (ROOT / "firmware/openmaxfire/v1.0/bootloader.hex").read_bytes()
        old = compose_loader(self.current, "omf1", supplied=legacy)
        self.assertEqual(inspect_dump(old)["loader"], "omf1")
        stock_dir = ROOT / "reverse-engineering/firmware/stock-bootloader"
        stock = (stock_dir / "Bixby_MaxFire_stock_bootloader_1E80-1FFF.hex").read_bytes()
        self.assertEqual(compose_loader(old, "stock", supplied=stock), self.base)
        for malformed in (legacy, _alter(assembler, {0x1E88: 0}), _alter(assembler, {0x2007: 0x3F32}),
                          _alter(donor, {0x1E80: 0}), application_hex(self.raw)):
            with self.assertRaises(FirmwareImageError):
                compose_loader(self.base, "omf11", supplied=malformed)
        for original in (_alter(self.current, {0x1E80: 0}), demo_image("2.73"),
                         compose_custom(self.current, synthetic_custom_hex())):
            with self.assertRaises(FirmwareImageError):
                compose_loader(original, "stock")

    def test_j5_restore_requires_verified_application_and_matching_board(self):
        old = compose_image(self.base, "2.71", "stock", False, template("2.71"))
        restored = compose_restore(self.current, old, simulated=True)
        self.assertEqual(program_bytes(restored), program_bytes(old))
        self.assertEqual(split_dump(restored)[0], template("2.71"))
        self.assertEqual(parse_dump(restored).device_id_word, 0x0E24)
        with self.assertRaisesRegex(FirmwareImageError, "Simulated"):
            compose_restore(self.current, old)
        patched = compose_image(self.base, "2.71", "omf11", True, template("2.71"), simulated=True)
        with self.assertRaisesRegex(FirmwareImageError, "simulated"):
            compose_restore(self.current, patched)
        for updates in ({0x2000: 2}, {0x2006: 0x0E26}, {0x2007: 0x3F76},
                        {0x2100: 0, 0x2101: 0}, {0x1E88: 0}, {0x1800: 0x3FFF}):
            with self.subTest(updates=updates), self.assertRaises(FirmwareImageError):
                compose_restore(self.current, _alter(old, updates), simulated=True)
        other = bytearray(template("2.71"))
        other[3:11] = b"SIM00002"
        for raw in (ConfigurationImage(bytes(other)).with_checksum().raw, template("2.02")):
            with self.assertRaises(FirmwareImageError):
                compose_restore(self.current, replace_settings(old, raw), simulated=True)
