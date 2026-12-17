"""Offline checks of the independent Checkout link, checksum and format results."""

from dataclasses import replace
import json
from pathlib import Path
import unittest

from openmaxfire import (
    CheckoutOutcome,
    ConfigurationImage,
    StoveIdentity,
    evaluate_checkout_verification,
)
from openmaxfire.profiles import PROFILES_BY_KEY


FW202 = PROFILES_BY_KEY["fw202-format04"]
FW206 = PROFILES_BY_KEY["fw206-format05"]
FW270 = PROFILES_BY_KEY["fw270-format07"]
FW271 = PROFILES_BY_KEY["fw271-format07"]
PROFILES = (FW202, FW206, FW270, FW271)


def identity(profile):
    return StoveIdentity(
        0, profile.data_format, profile.firmware_major, profile.firmware_minor,
        profile.reserved, profile.version_readback,
    )


def image(stored, data_format, extra=None):
    raw = bytearray(256)
    raw[:2] = stored.to_bytes(2, "big")
    raw[2] = data_format
    for address, value in (extra or {}).items():
        raw[address] = value
    return ConfigurationImage(bytes(raw))


def verify(number, profile, configuration=None, probe=None):
    return evaluate_checkout_verification(
        number, identity(profile), profile, configuration=configuration, probe=probe
    )


class CheckoutVerificationTests(unittest.TestCase):
    def test_all_profiles_and_inclusive_checksum_limits(self):
        # A single count in the last included byte adds two after rotation.
        for profile, host, end, expected in (
            (FW202, None, 0x69, 0x0402),
            (FW206, "5.0.21", 0x9A, 0x0A02),
            (FW270, "5.5.00", 0xFF, 0xC003),
            (FW271, "5.5.01", 0xFF, 0xC003),
        ):
            with self.subTest(profile=profile.key):
                extra = {end: 1}
                if end < 0xFF:
                    extra[end + 1] = 0xFF
                backup = image(expected, profile.data_format, extra)
                results = [verify(n, profile, backup, probe=0) for n in (1, 2, 3)]
                for result in results:
                    self.assertEqual(result.outcome, CheckoutOutcome.PASS)
                    self.assertEqual(result.observations["bixcheck_version"], host)
                    self.assertEqual(result.profile_key, profile.key)
                self.assertEqual(results[0].observations["eeprom_bytes"], 256)
                checksum = results[1].observations
                self.assertEqual(checksum["calculated_checksum"], f"{expected:04X}")
                if host:
                    self.assertIs(checksum["vendor_match"], True)
                else:
                    self.assertNotIn("vendor_checksum", checksum)
                    self.assertNotIn("vendor_match", checksum)

    def test_missing_image_or_unusable_probe(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key):
                for number in (1, 2, 3):
                    result = verify(number, profile, probe=0)
                    self.assertEqual(result.outcome, CheckoutOutcome.INDETERMINATE)
                backup = image(0, profile.data_format)
                for probe in (None, False, -1, 256, 0.0, "00"):
                    result = verify(1, profile, backup, probe)
                    self.assertEqual(result.outcome, CheckoutOutcome.INDETERMINATE)
                bad = verify(1, profile, backup, probe=0xFF)
                self.assertEqual(bad.outcome, CheckoutOutcome.FAIL)
                self.assertEqual(bad.observations["CR00"], "FF")

    def test_equal_zero_checksums_fail_without_invalidating_link_or_format(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key):
                fmt = profile.data_format
                # Advance to FF80 after A0A, then adding 80 at A0B wraps to zero.
                backup = image(0, fmt, {3: 255 - 2 * fmt, 4: 1, 11: 128})
                self.assertEqual(verify(1, profile, backup, 0).outcome, CheckoutOutcome.PASS)
                result = verify(2, profile, backup)
                self.assertEqual(result.observations["calculated_checksum"], "0000")
                self.assertIs(result.observations["nonzero"], False)
                self.assertEqual(result.outcome, CheckoutOutcome.FAIL)
                self.assertEqual(verify(3, profile, backup).outcome, CheckoutOutcome.PASS)

    def test_zero_on_only_one_side_is_a_checksum_failure(self):
        for profile in PROFILES:
            for backup in (image(0, profile.data_format), image(0xFFFF, 0)):
                with self.subTest(profile=profile.key, stored=backup.stored_checksum):
                    result = verify(2, profile, backup)
                    self.assertEqual(result.outcome, CheckoutOutcome.FAIL)
                    self.assertNotEqual(
                        result.observations["stored_checksum"],
                        result.observations["calculated_checksum"],
                    )

    def test_5021_reads_original_206_bytes_before_and_after_checksum_repair(self):
        archive = (
            Path(__file__).resolve().parents[1]
            / "research/live/2026-08-30-fw206-compatibility/checksum-repair"
        )
        for name, stored, outcome in (
            ("prewrite-eeprom.json", "D168", CheckoutOutcome.FAIL),
            ("post-coldboot-eeprom.json", "576B", CheckoutOutcome.PASS),
        ):
            with self.subTest(name=name):
                document = json.loads((archive / name).read_text(encoding="utf-8"))
                backup = ConfigurationImage.from_backup_document(document)
                result = verify(2, FW206, backup)
                self.assertEqual(result.outcome, outcome)
                self.assertEqual(result.observations["stored_checksum"], stored)
                self.assertEqual(result.observations["calculated_checksum"], "576B")
                self.assertEqual(result.observations["vendor_checksum"], "576B")
                self.assertEqual(verify(3, FW206, backup).outcome, CheckoutOutcome.PASS)

    def test_checksum_uses_controller_format_when_eeprom_disagrees(self):
        for profile, stored in (
            (FW202, 0xF002), (FW206, 0xE003), (FW270, 0x003E), (FW271, 0x003E),
        ):
            with self.subTest(profile=profile.key):
                end = {4: 0x69, 5: 0x9A, 7: 0xFF}[profile.data_format]
                backup = image(stored, 0xF0, {end: 1})
                result = verify(2, profile, backup)
                self.assertEqual(result.outcome, CheckoutOutcome.PASS)
                self.assertEqual(result.observations["checksum_format"], f"{profile.data_format:02X}")
                for fmt in (0, 0xF0):
                    mismatch = verify(3, profile, image(stored, fmt))
                    self.assertEqual(mismatch.outcome, CheckoutOutcome.FAIL)
                    self.assertEqual(mismatch.observations["eeprom_format"], f"{fmt:02X}")

    def test_valid_format05_backup_does_not_validate_on_format07(self):
        backup = image(0x0A02, 5, {0x9A: 1})
        self.assertTrue(backup.checksum_valid)
        self.assertEqual(verify(1, FW271, backup, 0).outcome, CheckoutOutcome.PASS)
        self.assertEqual(verify(2, FW271, backup).outcome, CheckoutOutcome.FAIL)
        self.assertEqual(verify(3, FW271, backup).outcome, CheckoutOutcome.FAIL)

    def test_55_display_round_trip_cannot_replace_raw_integrity(self):
        # Fixed vectors from the byte conversions in checkout-passive.md.
        for profile in (FW270, FW271):
            for address, value, raw, vendor in (
                (0x6B, 0x7F, 0xCFE1, 0xD001),
                (0x6C, 0x7F, 0xC7F1, 0xC801),
                (0x6D, 0x7F, 0xC3F9, 0xC401),
                (0x9B, 0xFF, 0xDFE1, 0xD721),  # 200% becomes signed -56.
                (0x9C, 0x7F, 0xC7F1, 0xC801),
                (0x9D, 0x7F, 0xC3F9, 0xC401),
            ):
                with self.subTest(profile=profile.key, address=address):
                    for stored in (raw, vendor):
                        backup = image(stored, 7, {address: value})
                        result = verify(2, profile, backup)
                        expected = CheckoutOutcome.PASS if stored == raw else CheckoutOutcome.FAIL
                        self.assertEqual(result.outcome, expected)
                        self.assertEqual(result.observations["calculated_checksum"], f"{raw:04X}")
                        self.assertEqual(result.observations["vendor_checksum"], f"{vendor:04X}")
                        self.assertIs(result.observations["vendor_match"], stored == vendor)
                        self.assertEqual(backup.raw[address], value)

    def test_mixed_identity_and_nonverification_numbers_are_rejected(self):
        for incompatible in (identity(FW270), replace(identity(FW271), data_format=0)):
            with self.assertRaises(ValueError):
                evaluate_checkout_verification(3, incompatible, FW271, configuration=image(0, 0))
        for number in (True, 1.0, 0, 4, 45):
            with self.assertRaises(ValueError):
                verify(number, FW271)


class VerificationTransferTests(unittest.TestCase):
    def test_retry_discards_partial_transfer_and_reads_new_bank(self):
        from unittest.mock import patch
        from openmaxfire import ControllerSession, ReadOnlyCheckoutRunner

        with ControllerSession.simulated(FW206) as session:
            read = session.read_register
            device = session.client.transport.controller
            first = True

            def interrupted(address, *, unit="C"):
                nonlocal first
                if unit == "A" and first and address == 4:
                    first = False
                    device.registers["A", 3] = ord("X")
                    raise TimeoutError("first transfer interrupted")
                return read(address, unit=unit)

            with patch.object(session, "read_register", interrupted):
                report = ReadOnlyCheckoutRunner(session).run_report([1, 2, 3])
            self.assertEqual(report.results[0].observations["transfer_attempts"], 2)
            self.assertEqual(report.configuration_identity["serial_number"], "XIM00001")
            self.assertEqual([r.outcome for r in report.results[:3]], [
                CheckoutOutcome.PASS, CheckoutOutcome.FAIL, CheckoutOutcome.PASS
            ])
            self.assertTrue(all(r.opcode == "R" for r in device.requests))

    def test_missing_config_and_changed_controller_are_never_accepted(self):
        from unittest.mock import patch
        from openmaxfire import ControllerSession, ReadOnlyCheckoutRunner

        with ControllerSession.simulated(FW271) as session:
            runner = ReadOnlyCheckoutRunner(session)
            device = session.client.transport.controller
            device.faults.drop_reads.add(("A", 7))
            report = runner.run_report([1, 2, 3])
            self.assertIsNone(report.configuration_backup_sha256)
            self.assertEqual(report.results[0].observations["eeprom_bytes"], 7)
            self.assertEqual(report.counts["indeterminate"], 3)
            device.faults.drop_reads.clear()
            read = session.read_register
            samples = iter((5, 7))

            def switched(address, *, unit="C"):
                if address == 8 and unit == "C":
                    return next(samples)
                return read(address, unit=unit)

            with patch.object(session, "read_register", switched):
                result = runner.run_test(3)
            self.assertIs(result.outcome, CheckoutOutcome.INDETERMINATE)
            self.assertEqual(result.observations["CR08_samples"], ["05", "07"])
