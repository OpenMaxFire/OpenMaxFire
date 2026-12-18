"""Application settings actions against real sessions backed by in-memory devices."""

from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from openmaxfire import ControllerSession, PROFILES, load_eeprom_backup, parse_eeprom_backup
from openmaxfire.app.settings import handle


class AppSettingsTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory())) / "backups"

    def call(self, session, action, **params):
        result = handle(session, action, params, self.directory)
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        self.assertEqual(result["simulated"], session.simulated_backend)
        self.assertEqual(result["profile_key"], session.profile.key)
        self.assertEqual(result["data_format"], f"{session.profile.data_format:02X}")
        return result

    def test_rehearsal_does_not_expose_a_restore_target_or_change_the_session(self):
        for p in PROFILES:
            if p.data_format == 4:
                continue
            with self.subTest(profile=p.key), ControllerSession.simulated(p, allow_writes=True) as session:
                original = self.call(session, "settings")
                result = self.call(session, "calibration", production_date="02292024", serial_number="PREVIEW")
                rehearsal = result["rehearsal"]
                self.assertTrue(rehearsal["validation"]["valid"])
                self.assertTrue(rehearsal["disposable"])
                self.assertNotIn("plan", result)
                self.assertNotIn("document", rehearsal)
                changes = {c["name"]: c["after"] for c in rehearsal["field_changes"]}
                self.assertEqual(changes["serial_number"], "PREVIEW")
                self.assertEqual(original, self.call(session, "settings"))
        self.assertFalse(self.directory.exists())

    def test_settings_and_backup_cover_both_banks_and_protected_bytes(self):
        for p in PROFILES:
            with self.subTest(profile=p.key), ControllerSession.simulated(p) as session:
                state = self.call(session, "settings")
                document = self.call(session, "backup")["document"]
                image = parse_eeprom_backup(document).image
                self.assertEqual(state["sha256"], image.sha256)
                self.assertEqual(state["checksum"]["stored"], document["checksum"]["stored"])
                self.assertTrue(state["validation"]["valid"])
                fields = {f["name"]: f for f in state["fields"]}
                self.assertEqual(fields["serial_number"]["raw"], image.raw[3:11].hex().upper())
                self.assertFalse(fields["serial_number"]["editable"])
                for bank in "AB":
                    count = sum(f["editable"] and f["bank"] == bank for f in fields.values())
                    self.assertEqual(count, {4: 29, 5: 35, 7: 41}[p.data_format])
                if p.data_format == 4:
                    self.assertEqual(fields["fuel_b.fan.level_1"]["address"], "A4D")
                    self.assertIsNone(state["calibration_choices"])
                else:
                    self.assertEqual(fields["fuel_a.ash_dump_target_percent"]["maximum"], 100)
                    self.assertEqual(fields["fuel_b.convection_tc_100_percent"]["minimum"], 40)
                    self.assertEqual(fields["fuel_b.convection_tc_25_percent"]["maximum"], 130)
                if p.data_format == 5:
                    self.assertFalse(fields["fuel_b.thermostat_heat_level"]["editable"])
                if p.data_format == 7:
                    flag = fields["fuel_b.disable_auto_restart"]
                    self.assertEqual((flag["address"], flag["mask"]), ("A9E", 2))
                    self.assertIs(flag["value"], False)
        self.assertFalse(self.directory.exists())

    def test_preview_apply_reopen_and_restore_all_profiles(self):
        for p in PROFILES:
            with self.subTest(profile=p.key), ControllerSession.simulated(p, allow_writes=True) as session:
                original = self.call(session, "backup")["document"]
                edits = {"fuel_a.feed.level_1": 29, "fuel_b.startup_feed": 101}
                if p.data_format == 7:
                    edits["fuel_b.disable_auto_restart"] = True
                preview = self.call(session, "edit", edits=edits)
                self.assertIsNone(preview["execution"])
                self.assertFalse(preview["applied"])
                self.assertEqual(session.read_configuration_image().sha256, original["raw_sha256"])
                applied = self.call(
                    session, "edit", edits=edits, apply=True, source_sha256=preview["source_sha256"],
                )
                self.assertTrue(applied["applied"])
                self.assertEqual(applied["plan"], preview["plan"])
                path = Path(applied["execution"]["backup_path"])
                self.assertEqual(path.parent, self.directory)
                self.assertEqual(load_eeprom_backup(path).sha256, original["raw_sha256"])
                self.assertEqual(applied["backup_document"], load_eeprom_backup(path).to_dict())
                with self.assertRaisesRegex(ValueError, "changed"):
                    self.call(session, "edit", edits=edits, apply=True, source_sha256=preview["source_sha256"])
                noop = self.call(session, "edit", edits=edits, apply=True)
                self.assertEqual(noop["execution"]["outcome"], "no_changes")
                self.assertIsNone(noop["execution"]["backup_path"])
                document = json.dumps(original)
                review = self.call(session, "restore", document=document)
                self.assertTrue(review["preflight"]["valid"])
                self.assertIsNone(review["execution"])
                restored = self.call(session, "restore", document=document, apply=True)
                self.assertTrue(restored["applied"])
                self.assertNotEqual(Path(restored["execution"]["backup_path"]), path)
                self.assertEqual(restored["execution"]["observed_sha256"], original["raw_sha256"])

    def test_saved_record_recovers_after_interruption_and_bad_checksum(self):
        with ControllerSession.simulated(allow_writes=True) as session:
            device = session.client.transport.controller
            original = device.handle

            def interrupt(packet):
                response = original(packet)
                if packet.startswith(b"AW"):
                    raise TimeoutError("lost reply")
                return response

            with patch.object(device, "handle", side_effect=interrupt):
                result = self.call(
                    session, "edit", apply=True, edits={"fuel_a.fan.level_1": 11, "fuel_b.startup_feed": 7},
                )
            self.assertFalse(result["applied"])
            self.assertTrue(result["execution"]["recovery_required"])
            document = json.dumps(result["backup_document"])

        with ControllerSession.simulated(controller=device) as session:
            partial = self.call(session, "settings")
            self.assertFalse(partial["checksum"]["valid"])
            self.assertFalse(any(f["editable"] for f in partial["fields"]))
            blocked = self.call(session, "restore", document=document, apply=True)
            self.assertFalse(blocked["preflight"]["valid"])
            self.assertIsNone(blocked["execution"])
            preview = self.call(session, "restore", document=document, recover=True)
            self.assertEqual(preview["plan"]["intent"], "recover")
            self.assertFalse(preview["applied"])
            recovered = self.call(
                session, "restore", document=document, recover=True, apply=True,
                source_sha256=partial["sha256"],
            )
            self.assertTrue(recovered["applied"])
            self.assertEqual(recovered["execution"]["observed_sha256"], result["source_sha256"])

    def test_only_simulator_apply_can_change_settings(self):
        with ControllerSession.simulated(allow_writes=True) as session:
            device = session.client.transport.controller
            doc = json.dumps(self.call(session, "backup")["document"])
            session.connection = replace(session.connection, simulated=False)
            for action, params in (
                ("edit", {"edits": {"fuel_a.fan.level_8": 2}}),
                ("restore", {"document": doc}),
                ("restore", {"document": doc, "recover": True}),
            ):
                count = len(device.requests)
                with self.assertRaisesRegex(PermissionError, "Hardware"):
                    self.call(session, action, **params, apply=True)
                self.assertEqual(len(device.requests), count)
                self.assertIsNone(self.call(session, action, **params)["execution"])
            self.assertFalse(any(r.opcode == "W" for r in device.requests))
            self.assertFalse(self.directory.exists())

    def test_restore_rejects_ambiguous_json_bad_digests_and_other_07_build(self):
        with ControllerSession.simulated("fw270-format07") as old:
            other = self.call(old, "backup")["document"]
        with ControllerSession.simulated("fw271-format07", allow_writes=True) as session:
            own = self.call(session, "backup")["document"]
            text = json.dumps(own)
            for bad in (own, "../prior.json", "[]", text.replace('"AFF":', '"AFF":"00","AFF":'),
                        text.replace(own["raw_sha256"], "0" * 64)):
                with self.assertRaises(ValueError):
                    self.call(session, "restore", document=bad, apply=True)
            for document, recover in ((json.dumps(other), False), (text, True)):
                result = self.call(session, "restore", document=document, recover=recover, apply=True)
                self.assertFalse(result["preflight"]["valid"])
                self.assertTrue(result["preflight"]["issues"])
                self.assertIsNone(result["plan"])
                self.assertIsNone(result["execution"])
            self.assertFalse(self.directory.exists())

    def test_bad_format_preserves_a_readable_backup_without_inventing_fields(self):
        with ControllerSession.simulated() as session:
            device = session.client.transport.controller
            device.registers["A", 2] = 0xFE
            info = self.call(session, "settings")
            self.assertEqual(info["image_format"], "FE")
            self.assertIsNone(info["checksum"]["calculated"])
            self.assertFalse(info["validation"]["valid"])
            self.assertEqual(info["fields"], [])
            backup = self.call(session, "backup")["document"]
            self.assertEqual(parse_eeprom_backup(backup).image.data_format, 0xFE)

    def test_report_export_and_comparison_use_vendor_units(self):
        for p in PROFILES:
            with self.subTest(profile=p.key), ControllerSession.simulated(p, allow_writes=True) as session:
                if p.data_format == 4:
                    with self.assertRaises(ValueError):
                        self.call(session, "report")
                    continue
                exported = self.call(session, "report")
                self.assertFalse(exported["compared"])
                self.assertIn("\r\n", exported["text"])
                self.assertFalse(exported["report"]["is_lossless"])
                edits = {"fuel_b.startup_feed": 12}
                if p.data_format == 7:
                    edits["fuel_a.lean_burn_fan_percent"] = 0
                self.call(session, "edit", edits=edits, apply=True)
                compared = self.call(session, "report", text=exported["text"])
                self.assertTrue(compared["compared"])
                self.assertEqual(compared["differences"]["fuel_b.startup_feed"], [0, 12])
                if p.data_format == 7:
                    self.assertEqual(compared["differences"]["fuel_a.lean_burn_fan_percent"], [0, -128])
                with self.assertRaises(ValueError):
                    self.call(session, "report", text="not a report")

    def test_calibration_previews_both_wheels_without_changing_the_image(self):
        for p in PROFILES:
            with self.subTest(profile=p.key), ControllerSession.simulated(p, allow_writes=True) as session:
                if p.data_format == 4:
                    with self.assertRaises(ValueError):
                        self.call(session, "calibration")
                    continue
                result = self.call(
                    session, "calibration", model=1, fuel_a=2, feed_wheel=1,
                    production_date="02292024", serial_number="A004",
                )
                self.assertEqual(result["choices"]["fuel"][2],
                                 "Wheat" if p.firmware_version == "2.71" else "2% ash Biomass")
                self.assertEqual(result["quickcal"]["settings"]["fan_curve"], 1)
                self.assertEqual(result["quickcal"]["individualization"]["serial_number"], "A004")
                self.assertEqual(result["quickcal"]["format_impact"]["full_zero_pass"], p.data_format == 7)
                for key in ("fuel_a", "fuel_b"):
                    self.assertEqual(result[key]["selection"]["feed_wheel"], 1)
                    self.assertEqual(result["quickcal"][key]["selection"]["feed_wheel"], 0)
                    self.assertTrue(result[key]["warnings"])
                self.assertFalse(any(r.opcode == "W" for r in session.client.transport.controller.requests))
                self.assertFalse(self.directory.exists())

    def test_rejects_unknown_actions_paths_unsafe_flags_and_protected_fields(self):
        with ControllerSession.simulated(allow_writes=True) as session:
            edits = {"fuel_a.startup_feed": 120}
            for action, params in (
                ("format", {}), ("backup", {"path": "other.json"}),
                ("edit", {"apply": True, "edits": edits, "backup_path": "out.json"}),
                ("edit", {"apply": 1, "edits": edits}), ("edit", {"apply": "false", "edits": edits}),
                ("edit", {"apply": True, "edits": {"serial_number": "X"}}),
                ("edit", {"apply": True, "edits": {"fuel_a.convection_tc_25_percent": 1}}),
                ("restore", {"recover": "no"}), ("calibration", {"apply": True}),
                ("calibration", {"feed_wheel": False}), ("calibration", {"model": -1}),
            ):
                with self.subTest(action=action, params=params), self.assertRaises((ValueError, PermissionError)):
                    self.call(session, action, **params)
            self.assertFalse(any(r.opcode == "W" for r in session.client.transport.controller.requests))
            self.assertFalse(self.directory.exists())

    def test_preset_apply_verifies_only_requested_banks_and_preserves_identity(self):
        for profile in PROFILES:
            if profile.data_format == 4:
                continue
            for bank in ("A", "B", "both"):
                with self.subTest(profile=profile.key, bank=bank), ControllerSession.simulated(
                    profile, allow_writes=True,
                ) as session:
                    original = session.read_configuration_image()
                    params = dict(bank=bank, fuel_a=3, fuel_b=2)
                    preview = self.call(session, "calibration", **params)
                    self.assertFalse(preview["applied"])
                    self.assertEqual(preview["source_sha256"], original.sha256)
                    self.assertTrue(preview["field_changes"])
                    self.assertEqual(session.read_configuration_image().sha256, original.sha256)
                    selected = "ab" if bank == "both" else bank.lower()
                    expected = {}
                    for key in selected:
                        expected.update(preview[f"fuel_{key}"]["values"])
                    result = self.call(
                        session, "calibration", **params, apply=True, source_sha256=preview["source_sha256"],
                    )
                    self.assertTrue(result["applied"])
                    self.assertEqual(result["execution"]["outcome"], "verified")
                    self.assertEqual(result["backup_document"]["raw_sha256"], original.sha256)
                    current = session.read_configuration_image()
                    self.assertEqual(current.sha256, original.with_edits(expected).sha256)
                    self.assertEqual(current.raw[2:0x30], original.raw[2:0x30])
                    with self.assertRaisesRegex(ValueError, "changed"):
                        self.call(session, "calibration", **params, apply=True, source_sha256=original.sha256)

    def test_calibration_rejects_identity_experimental_wheel_or_hardware_apply(self):
        with ControllerSession.simulated(allow_writes=True) as session:
            for params in (
                {"apply": True}, {"bank": "all"}, {"bank": False}, {"bank": "A", "apply": 1},
                {"bank": "both", "feed_wheel": 1}, {"bank": "B", "production_date": "01022000"},
                {"bank": "A", "serial_number": "12345"},
            ):
                with self.subTest(params=params), self.assertRaises(ValueError):
                    self.call(session, "calibration", **params)
            session.connection = replace(session.connection, simulated=False)
            with self.assertRaises(PermissionError):
                self.call(session, "calibration", bank="both", apply=True)
            with self.assertRaises(PermissionError):
                self.call(session, "settings", checksum_review=True, apply=True)
            self.assertFalse(any(r.opcode == "W" for r in session.client.transport.controller.requests))

    def test_checksum_repair_changes_only_checksum_bytes(self):
        with ControllerSession.simulated(allow_writes=True) as session:
            valid = session.read_configuration_image()
            with self.assertRaises(ValueError):
                self.call(session, "settings", apply=True)
            device = session.client.transport.controller
            device.registers["A", 0] ^= 1
            pending = self.call(session, "settings", checksum_review=True)
            self.assertFalse(pending["applied"])
            self.assertEqual(pending["plan"]["intent"], "repair_checksum")
            self.assertFalse(pending["field_changes"])
            self.assertFalse(session.read_configuration_image().checksum_valid)
            result = self.call(session, "settings", checksum_review=True, apply=True,
                               source_sha256=pending["source_sha256"])
            self.assertTrue(result["applied"])
            self.assertEqual(session.read_configuration_image().sha256, valid.sha256)

    def test_descriptions_units_and_decoded_flag_changes(self):
        for profile in PROFILES:
            with ControllerSession.simulated(profile) as session:
                readings = self.call(session, "settings")
                fields = {f["name"]: f for f in readings["fields"]}
                self.assertTrue(all(f["description"] for f in fields.values()))
                self.assertEqual(fields["fuel_a.feed.level_3"]["unit"], "raw" if profile.data_format == 4 else "%")
                if profile.data_format == 7:
                    self.assertEqual(fields["fuel_b.ash_increment.level_4"]["unit"], "counts/feed")
                    edits = {"fuel_a.ratio_ash_trimpot_mode": True, "fuel_a.disable_auto_restart": True}
                    data = self.call(session, "edit", edits=edits)
                    self.assertEqual({f["name"] for f in data["field_changes"]}, set(edits))
                    self.assertTrue(all(f["after"] is True for f in data["field_changes"]))
