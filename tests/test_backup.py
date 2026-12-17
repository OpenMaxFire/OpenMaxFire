import hashlib
import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from openmaxfire.backup import (
    EepromBackup, build_eeprom_backup, load_eeprom_backup, parse_eeprom_backup, save_json_document,
)
from openmaxfire.client import StoveIdentity
from openmaxfire.profiles import PROFILES
from openmaxfire.protocol import calculate_configuration_checksum
from openmaxfire.simulator import default_eeprom


ROOT = Path(__file__).resolve().parents[1]


class BackupTests(unittest.TestCase):
    def fixture(self):
        values = {address: 0 for address in range(0x100)}
        values[0x02] = 0x07
        for first, raw in (
            (0x03, b"00005215"),
            (0x0B, b"20051201"),
            (0x13, b"MAXFIRE 115     "),
        ):
            for offset, value in enumerate(raw):
                values[first + offset] = value
        checksum = calculate_configuration_checksum(7, values)
        values[0x00] = checksum >> 8
        values[0x01] = checksum & 0xFF
        identity = StoveIdentity(0, 7, 2, 0x71, 0, 0)
        return identity, values

    def test_complete_backup_is_lossless_and_checksum_verified(self):
        identity, values = self.fixture()
        backup = build_eeprom_backup(
            identity,
            values,
            port="COM7",
            baudrate=19200,
            created_utc="2026-08-21T00:00:00+00:00",
        )
        self.assertTrue(backup["checksum"]["matches"])
        self.assertEqual(backup["individualization"]["serial_number"], "00005215")
        self.assertEqual(backup["eeprom"]["AFF"], "00")
        self.assertEqual(len(backup["raw_hex"]), 512)

    def test_ff_padding_matches_display_while_original_legacy_exports_still_load(self):
        identity, values = self.fixture()
        values[0x0A] = 0xFF
        document = build_eeprom_backup(identity, values, port="SIM0", baudrate=19200)
        image = parse_eeprom_backup(document).image
        self.assertEqual(document["individualization"]["serial_number"], "0000521")
        self.assertEqual(image.decoded()["serial_number"], "0000521")
        document["individualization"]["serial_number"] = r"0000521\xff"
        with self.assertRaises(ValueError):
            parse_eeprom_backup(document)
        del document["raw_sha256"]
        self.assertEqual(parse_eeprom_backup(document).image.raw, image.raw)

    def test_incomplete_backup_is_rejected(self):
        identity, values = self.fixture()
        del values[0x80]
        with self.assertRaisesRegex(ValueError, "A80"):
            build_eeprom_backup(identity, values, port="COM7", baudrate=19200)

    def test_backup_writer_refuses_silent_replacement(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "backup.json"
            save_json_document({"first": True}, path)
            with self.assertRaises(FileExistsError):
                save_json_document({"second": True}, path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"first": True})

    def document(self):
        identity, values = self.fixture()
        return build_eeprom_backup(identity, values, port="COM7", baudrate=19200)

    def test_round_trip_and_digest_for_each_exact_controller(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key), tempfile.TemporaryDirectory() as directory:
                raw = default_eeprom(profile)
                identity = StoveIdentity(
                    0, profile.data_format, profile.firmware_major, profile.firmware_minor,
                    profile.reserved, profile.version_readback,
                )
                document = build_eeprom_backup(
                    identity, dict(enumerate(raw)), port="SIM0", baudrate=profile.baudrates[0]
                )
                expected = hashlib.sha256(raw).hexdigest()
                self.assertEqual(document["raw_sha256"], expected)
                path = save_json_document(document, Path(directory) / "subdir" / "image.json")
                result = load_eeprom_backup(path)
                self.assertIsInstance(result, EepromBackup)
                self.assertEqual(result.identity, identity)
                self.assertEqual(result.image.raw, raw)
                self.assertEqual(result.image.source_profile_key, profile.key)
                self.assertEqual(result.sha256, expected)
                self.assertEqual(result.to_dict(), document)
                self.assertEqual(parse_eeprom_backup(document), result)

    def test_original_document_and_export_cannot_mutate_validated_object(self):
        document = self.document()
        saved = deepcopy(document)
        backup = parse_eeprom_backup(document)
        document["eeprom"]["A01"] = "FF"
        document["controller_identity"].clear()
        backup.to_dict()["checksum"].clear()
        self.assertEqual(backup.to_dict(), saved)
        self.assertEqual(backup.sha256, saved["raw_sha256"])

    def test_preserved_documents_include_legacy_profile_and_checksum_diagnostics(self):
        captures = ROOT / "research/live"
        for path, profile, valid in (
            ("2026-08-22-fw202-format04/maxfire-fw202-format04-eeprom.json", "fw202-format04", True),
            ("2026-08-30-fw206-compatibility/checksum-repair/prewrite-eeprom.json", "fw206-format05", False),
            ("2026-09-09-isolated-cable/eeprom-01.json", "fw206-format05", True),
        ):
            with self.subTest(path=path):
                original = json.loads((captures / path).read_text(encoding="utf-8"))
                artifact = load_eeprom_backup(captures / path)
                self.assertNotIn("raw_sha256", original)
                self.assertEqual(artifact.to_dict(), original)
                self.assertEqual(artifact.identity.profile.key, profile)
                self.assertEqual(artifact.image.source_profile_key, profile)
                self.assertIs(artifact.image.checksum_valid, valid)
                self.assertEqual(artifact.sha256, hashlib.sha256(artifact.image.raw).hexdigest())

    def test_bad_checksum_and_format_mismatch_are_preserved_without_repair(self):
        identity, values = self.fixture()
        values[2] = 5
        document = build_eeprom_backup(identity, values, port="SIM0", baudrate=19200)
        backup = parse_eeprom_backup(document)
        self.assertEqual(backup.image.raw, bytes(values.values()))
        self.assertFalse(document["individualization"]["controller_and_eeprom_format_match"])
        self.assertFalse(document["checksum"]["matches"])
        self.assertFalse(backup.image.checksum_valid)

    def test_raw_and_map_are_both_required_and_must_agree_exactly(self):
        for key in ("raw_hex", "eeprom", "checksum", "individualization", "controller_identity"):
            with self.subTest(key=key):
                document = self.document()
                del document[key]
                with self.assertRaises(ValueError):
                    parse_eeprom_backup(document)
        for key, value in (("AFF", "FF"), ("A0", "00"), ("A100", "00"), ("A04", 0)):
            with self.subTest(key=key, value=value):
                document = self.document()
                document.pop("raw_sha256")
                document["eeprom"][key] = value
                with self.assertRaises(ValueError):
                    parse_eeprom_backup(document)

    def test_digest_covers_bytes_outside_the_controller_checksum(self):
        path = ROOT / "research/live/2026-09-09-isolated-cable/eeprom-01.json"
        document = load_eeprom_backup(path).to_dict()
        raw = bytearray.fromhex(document["raw_hex"])
        document["raw_sha256"] = hashlib.sha256(raw).hexdigest()
        raw[-1] ^= 1  # Format 05's controller checksum stops at A9A.
        document["raw_hex"] = raw.hex().upper()
        document["eeprom"]["AFF"] = f"{raw[-1]:02X}"
        with self.assertRaises(ValueError):
            parse_eeprom_backup(document)

    def test_inconsistent_identity_or_metadata_is_rejected(self):
        changes = (
            ("schema", "unrecognized"),
            ("created_utc", "unknown"),
            ("connection.baudrate", True),
            ("controller_identity.firmware_version", "2.70"),
            ("controller_identity.registers.CR0C", "70"),
            ("controller_identity.registers.CR0D", "000"),
            ("controller_identity.registers.CR0E", "01"),
            ("controller_identity.registers.CR00", " 0"),
            ("controller_identity.data_format", "05"),
            ("controller_identity.profile_key", "fw270-format07"),
            ("controller_identity.probe_ok", 1),
            ("controller_identity.recognized_static_pairing", False),
            ("controller_identity.support.profile_key", "fw270-format07"),
            ("checksum.stored", "ZZZZ"),
            ("checksum.calculated", None),
            ("checksum.matches", 1),
            ("individualization.controller_and_eeprom_format_match", 1),
            ("individualization.serial_number", "5215"),
            ("individualization.production_date", "20051202"),
            ("individualization.model_name", "UNKNOWN"),
            ("individualization.data_format", "05"),
            ("raw_sha256", None),
            ("raw_sha256", "0" * 64),
        )
        for field, changed in changes:
            with self.subTest(field=field):
                document = self.document()
                target = document
                *parents, key = field.split(".")
                for parent in parents:
                    target = target[parent]
                target[key] = changed
                with self.assertRaises(ValueError):
                    parse_eeprom_backup(document)

    def test_loader_rejects_duplicate_keys_including_nested_and_escaped(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "backup.json"
            original = json.dumps(self.document())
            for key, duplicate in (("schema", "schema"), ("A00", r"A0\u0030"), ("CR00", "CR00")):
                path.write_text(
                    original.replace(f'"{key}":', f'"{duplicate}": "00", "{key}":', 1),
                    encoding="utf-8",
                )
                with self.assertRaisesRegex(ValueError, "duplicate"):
                    load_eeprom_backup(path)


class AtomicPersistenceTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "backup.json"

    def test_sync_failure_never_exposes_partial_bytes_or_replaces_an_existing_file(self):
        for replace in (False, True):
            if replace:
                self.path.write_bytes(b"original")
            with patch("openmaxfire.backup.os.fsync", side_effect=OSError("disk full")):
                with self.assertRaisesRegex(OSError, "disk full"):
                    save_json_document({"new": 1}, self.path, overwrite=replace)
            self.assertEqual(list(self.path.parent.iterdir()), [self.path] if replace else [])
            if replace:
                self.assertEqual(self.path.read_bytes(), b"original")

    def test_nonfinite_values_and_truthy_overwrite_flags_cannot_replace_backup(self):
        save_json_document({"original": True}, self.path)
        original = self.path.read_bytes()
        for document, flag in (({"bad": float("nan")}, True), ({"new": True}, "false")):
            with self.assertRaises(ValueError):
                save_json_document(document, self.path, overwrite=flag)
            self.assertEqual(self.path.read_bytes(), original)
        save_json_document({"new": True}, self.path, overwrite=True)
        self.assertEqual(json.loads(self.path.read_bytes()), {"new": True})
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_concurrent_creators_publish_exactly_one_complete_document(self):
        def write(number):
            try:
                save_json_document({"number": number}, self.path)
            except FileExistsError:
                return None
            return number

        with ThreadPoolExecutor(max_workers=4) as workers:
            winners = [n for n in workers.map(write, range(10)) if n is not None]
        self.assertEqual(len(winners), 1)
        self.assertEqual(json.loads(self.path.read_bytes()), {"number": winners[0]})
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    @unittest.skipUnless(os.name == "posix", "POSIX directory sync and symlink semantics")
    def test_destination_symlink_is_never_followed_and_publication_is_synced(self):
        target = self.path.with_name("original.json")
        target.write_bytes(b"original")
        self.path.symlink_to(target)
        with self.assertRaises(FileExistsError):
            save_json_document({"new": True}, self.path)
        with patch("openmaxfire.backup.os.fsync", wraps=os.fsync) as sync:
            save_json_document({"new": True}, self.path, overwrite=True)
        self.assertEqual(sync.call_count, 2)
        self.assertFalse(self.path.is_symlink())
        self.assertEqual(target.read_bytes(), b"original")


if __name__ == "__main__":
    unittest.main()
