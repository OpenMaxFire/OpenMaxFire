"""Offline settings workflows using the public library as an application would."""

from datetime import datetime
import json
from pathlib import Path
import tempfile
import unittest

import openmaxfire as api


STAMP = datetime(2026, 10, 17, 10, 32, 10)
FW270 = api.PROFILES_BY_KEY["fw270-format07"]
FW271 = api.PROFILES_BY_KEY["fw271-format07"]


def serialized(value):
    return json.loads(json.dumps(value.to_dict(), allow_nan=False))


class SettingsClientTests(unittest.TestCase):
    def test_two_banks_report_corruption_and_restart_after_failed_recovery(self):
        for profile in api.PROFILES:
            with self.subTest(profile=profile.key), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "original.json"
                with api.ControllerSession.simulated(profile, allow_writes=True) as session:
                    original = session.read_configuration_image()
                    if profile.data_format == 4:
                        with self.assertRaises(ValueError):
                            api.preview_quickcal(original, profile, api.quickcal_settings(model=0))
                        edits = {"fuel_a.fan.level_1": 1, "fuel_b.feed.level_8": 2}
                    else:
                        forms = api.preview_quickcal(
                            original, profile, api.quickcal_settings(model=0, fuel_a=2),
                            production_date=STAMP.date(),
                        )
                        view = serialized(forms)
                        self.assertFalse(view["execution_supported"])
                        self.assertEqual(view["individualization"]["production_date"], "10172026")
                        edits = {**view["fuel_a"]["values"], **view["fuel_b"]["values"]}
                    plan = api.plan_configuration_update(original, edits, profile)
                    self.assertEqual(serialized(plan)["source_sha256"], original.sha256)
                    applied = api.execute_configuration_plan(
                        session, plan, authorize=True, backup_path=path,
                    )
                    self.assertTrue(applied.verified)
                    self.assertEqual(serialized(applied)["observed_sha256"], plan.target.sha256)
                    self.assertEqual(applied.observed.raw[2:0x30], original.raw[2:0x30])
                    backup = api.load_eeprom_backup(path)
                    self.assertEqual(api.parse_eeprom_backup(serialized(backup)), backup)
                    if profile.data_format != 4:
                        text = api.format_configuration_report(applied.observed, profile, run_date=STAMP)
                        report = api.parse_configuration_report(text, profile=profile)
                        self.assertFalse(serialized(report)["is_lossless"])
                        self.assertEqual(api.compare_configuration_report(report, applied.observed, profile), {})
                        diffs = api.compare_configuration_report(report, original, profile)
                        self.assertIn("fuel_a.fan.level_1", diffs)
                        self.assertIn("fuel_b.startup_feed", diffs)
                        # The initial simulator TC points are both zero. A normal
                        # restore rejects them even though rollback can undo the exact edit.
                        review = api.preflight_configuration_restore(applied.observed, backup, profile)
                        self.assertFalse(serialized(review)["valid"])
                        with self.assertRaises(ValueError):
                            api.plan_configuration_restore(applied.observed, backup, profile)
                    damaged = serialized(backup)
                    damaged["simulated_change"]["target_sha256"] = "0" * 64
                    with self.assertRaises(ValueError):
                        api.plan_saved_recovery(applied.observed, api.parse_eeprom_backup(damaged), profile)

                    undo = api.plan_saved_recovery(applied.observed, backup, profile)
                    first = undo.operations[0]
                    device = session.client.transport.controller

                    def fail_after_one_byte():
                        if device.registers["A", first.address] == first.value:
                            raise OSError("simulated client failure during rollback")
                        return False

                    failed = api.execute_configuration_plan(
                        session, undo, authorize=True, cancel=fail_after_one_byte,
                        backup_path=Path(folder) / "failed.json",
                    )
                    self.assertIs(failed.outcome, api.ConfigurationExecutionOutcome.FAILED)
                    self.assertTrue(serialized(failed)["recovery_required"])

                with api.ControllerSession.simulated(controller=device) as reopened:
                    observed = reopened.read_configuration_image()
                    with self.assertRaises(ValueError):
                        api.plan_saved_recovery(observed, api.load_eeprom_backup(failed.backup_path), profile)
                    retry = api.plan_saved_recovery(observed, api.load_eeprom_backup(path), profile)
                    self.assertEqual(retry.operations, undo.operations[1:])
                    restored = api.execute_configuration_plan(
                        reopened, retry, authorize=True, backup_path=Path(folder) / "retry.json",
                    )
                    self.assertTrue(restored.verified)
                    self.assertEqual(restored.observed.raw, original.raw)
                    self.assertEqual(api.load_eeprom_backup(path), backup)

    def test_captured_unknown_identity_cannot_borrow_matching_format(self):
        with api.ControllerSession.simulated(FW271) as session:
            image = session.read_configuration_image()
        unknown = api.StoveIdentity(0, 7, 2, 0x73, 0, 0)
        doc = api.build_eeprom_backup(
            unknown, dict(enumerate(image.raw)), port="SIM0", baudrate=9600,
        )
        backup = api.parse_eeprom_backup(doc)
        self.assertIsNone(backup.identity.profile)
        captured = api.ConfigurationImage.from_backup_document(serialized(backup))
        self.assertEqual(captured.raw, image.raw)
        self.assertTrue(captured.checksum_valid)
        report = api.parse_configuration_report(api.format_configuration_report(image, FW271, run_date=STAMP))
        for source in (captured, captured.with_checksum(), captured.with_edits({"fuel_a.startup_feed": 7})):
            self.assertFalse(source.validate(FW271).valid)
            with self.assertRaises(ValueError):
                api.plan_checksum_repair(source, FW271)
            with self.assertRaises(ValueError):
                api.plan_configuration_update(source, {"fuel_a.startup_feed": 10}, FW271)
            with self.assertRaises(ValueError):
                api.preview_quickcal(source, FW271, api.quickcal_settings(model=0))
            with self.assertRaises(ValueError):
                api.format_configuration_report(source, FW271, run_date=STAMP)
            with self.assertRaises(ValueError):
                api.compare_configuration_report(report, source, FW271)
        # Explicitly unbound bytes remain usable for offline inspection.
        self.assertTrue(api.ConfigurationImage.from_bytes(image.raw).validate(FW271).valid)

    def test_equal_raw_images_with_different_profiles_cannot_exchange_reports(self):
        with api.ControllerSession.simulated(FW270) as session:
            left = session.read_configuration_image()
        with api.ControllerSession.simulated(FW271) as session:
            right = session.read_configuration_image()
        self.assertEqual(left.raw, right.raw)
        text = api.format_configuration_report(left, FW270, run_date=STAMP)
        report = api.parse_configuration_report(text)
        with self.assertRaises(ValueError):
            api.compare_configuration_report(report, right, FW270)
        with self.assertRaises(ValueError):
            api.parse_configuration_report(text, profile=FW271)
        with self.assertRaises(ValueError):
            api.plan_configuration_restore(right, left, FW271)

    def test_different_layouts_compare_addresses_without_mislabeling_them(self):
        with api.ControllerSession.simulated("fw202-format04") as session:
            left = session.read_configuration_image().with_edits({"fuel_a.ash_increment.level_1": 7})
        with api.ControllerSession.simulated(FW270) as session:
            right = session.read_configuration_image()
        # A40 is an ash increment on 04 and a fan setting on 07.
        for first, second in ((left, right), (right, left)):
            change = next(c for c in first.diff(second) if c.address == 0x40)
            self.assertEqual(change.fields, ())

    def test_equal_zero_checksum_is_never_exported_as_a_valid_report(self):
        for profile in api.PROFILES:
            raw = bytearray(256)
            raw[2] = profile.data_format
            # After 48 rotations the format contribution repeats. The next
            # eight adds/rotations reach FF80, then adding 80 wraps to zero.
            raw[51], raw[52], raw[59] = 255 - 2 * profile.data_format, 1, 128
            image = api.ConfigurationImage(raw, profile.key)
            self.assertEqual(image.calculated_checksum, 0)
            self.assertFalse(image.checksum_valid)
            self.assertFalse(image.validate(profile).valid)
            if profile.data_format != 4:
                with self.assertRaisesRegex(ValueError, "zero"):
                    api.format_configuration_report(image, profile, run_date=STAMP)

    def test_edits_do_not_silently_repair_corruption_or_create_zero_checksum(self):
        with api.ControllerSession.simulated(FW271) as session:
            image = session.read_configuration_image()
        damaged = bytearray(image.raw)
        damaged[0x30] ^= 1
        with self.assertRaisesRegex(ValueError, "checksum"):
            api.ConfigurationImage(damaged).with_edits({"fuel_a.startup_feed": 42})

        # AF7 and AFF are eight rotations apart and outside both fuel forms.
        # These two bytes make the default A calculation wrap to a zero sum.
        raw = bytearray(image.raw)
        raw[0xF7], raw[0xFF] = 0xDE, 0x12
        source = api.ConfigurationImage(raw, FW271.key).with_checksum()
        self.assertTrue(source.validate(FW271).valid)
        with self.assertRaisesRegex(ValueError, "zero checksum"):
            api.calculate_fuel_preset(source, FW271, "A", api.CalibrationSelection.defaults("A"))
