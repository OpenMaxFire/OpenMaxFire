"""Offline settings constraints, provenance, execution and recovery after restart."""

from dataclasses import replace
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from openmaxfire import (
    PROFILES, PROFILES_BY_KEY, CapabilityUnavailableError, ConfigurationExecutionOutcome,
    ConfigurationImage, ControllerSession, SafetyInterlockError, SimulatedController,
    VerificationError, configuration_schema, execute_configuration_plan, execute_control,
    load_eeprom_backup, parse_eeprom_backup, plan_checksum_repair, plan_configuration_restore,
    plan_configuration_update, plan_saved_recovery, preflight_configuration_restore,
)
from openmaxfire.simulator import SimulatedTransport
from tools.firmware_pipeline import parse_ihex
from tools.pic14_emulator import APPLICATION_SPECS, PIC16F877A


ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / "research/live"
FW271 = PROFILES_BY_KEY["fw271-format07"]


def changed(image, values):
    raw = bytearray(image.raw)
    for address, value in values.items():
        raw[address] = value
    return replace(image, raw=bytes(raw)).with_checksum()


def writable_session(profile=FW271):
    return ControllerSession.simulated(profile, allow_writes=True)


class AdjustmentPolicyTests(unittest.TestCase):
    def test_actual_programs_enforce_the_same_point_limits_in_both_banks(self):
        # The first instruction and first instruction after each clamp.
        fragments = {
            "2.06": (0xC41, 0xC76, 0xCC),
            "2.70": (0xCB0, 0xCD6, 0xCA),
            "2.71": (0xD02, 0xD28, 0xCA),
        }
        for version, path, fmt in APPLICATION_SPECS:
            if version not in fragments:
                continue
            entry, stop, result = fragments[version]
            image = parse_ihex((ROOT / "reverse-engineering/firmware" / path).read_bytes())
            profile = next(p for p in PROFILES if p.firmware_version == version)
            original = ConfigurationImage(bytes((0, 0, fmt)) + bytes(253)).with_checksum()
            for bank, flag, address in (("a", 4, 0x68), ("b", 0, 0x98)):
                for low, high in ((0, 40), (0, 39), (1, 42), (50, 170), (130, 170),
                                  (130, 169), (131, 200), (255, 255), (255, 0)):
                    with self.subTest(version=version, bank=bank, low=low, high=high):
                        cpu = PIC16F877A(image, data_eeprom={address: low, address + 1: high})
                        cpu.pc = entry
                        cpu.ram[0x0A] = 8
                        cpu.ram[0x51] = flag
                        cpu.ram[0x7E] = cpu.ram[0xA0] = 1
                        cpu.run(240, until=lambda c: c.pc == stop)
                        self.assertEqual(cpu.pc, stop)
                        self.assertEqual([e.detail for e in cpu.events if e.kind == "eeprom_read"],
                                         [f"EEPROM[0x{i:02X}]" for i in (address, address+1)])
                        effective = tuple(cpu.ram[result:result+2])
                        self.assertEqual(effective, (min(130, low), max(high, min(130, low) + 40)))
                        edits = {f"fuel_{bank}.convection_tc_25_percent": low,
                                 f"fuel_{bank}.convection_tc_100_percent": high}
                        if effective == (low, high):
                            plan = plan_configuration_update(original, edits, profile)
                            self.assertEqual(tuple(plan.target.raw[address:address + 2]), effective)
                        else:
                            with self.assertRaisesRegex(ValueError, "40 points"):
                                plan_configuration_update(original, edits, profile)

    def test_identity_preview_never_bypasses_adjustment_checks(self):
        with writable_session() as session:
            source = session.read_configuration_image()
        with self.assertRaises(TypeError):
            source.with_edits({}, allow_identity=1)
        with self.assertRaisesRegex(ValueError, "40 points"):
            source.with_edits({"serial_number": "EXAMPLE", "fuel_b.convection_tc_25_percent": 131},
                              allow_identity=True)

    def test_manual_limit_and_preservation_of_legacy_ash_target(self):
        for profile in PROFILES:
            if profile.data_format == 4:
                continue
            with writable_session(profile) as session:
                source = session.read_configuration_image()
            for bank, address in (("a", 0x64), ("b", 0x94)):
                name = f"fuel_{bank}.ash_dump_target_percent"
                source.with_edits({name: 100})
                with self.assertRaises(ValueError):
                    source.with_edits({name: 101})
                old = changed(source, {address: 222})
                self.assertEqual(old.with_edits({name: 222}), old)
                updated = old.with_edits({f"fuel_{bank}.feed.level_1": 1})
                self.assertEqual(updated.raw[address], 222)
                self.assertFalse(preflight_configuration_restore(source, old, profile).valid)

    def test_all_lean_byte_values_preserve_the_exact_original_on_display_noop(self):
        with writable_session() as session:
            initial = session.read_configuration_image()
        for address in (0x6B, 0x6C, 0x6D, 0x9B, 0x9C, 0x9D):
            field, = configuration_schema(7).fields_at(address)
            for raw in range(256):
                original = changed(initial, {address: raw})
                edit = {field.name: field.decode(original.raw)}
                self.assertEqual(original.with_edits(edit).raw, original.raw)

    def test_only_changed_flag_is_named_and_reserved_bits_remain_protected(self):
        with writable_session() as session:
            initial = session.read_configuration_image()
        for address, bank in ((0x6E, "a"), (0x9E, "b")):
            for bit, label in ((1, "ratio_ash_trimpot_mode"), (2, "disable_auto_restart")):
                name = f"fuel_{bank}.{label}"
                before = changed(initial, {address: 0xFC})
                edited = before.with_edits({name: True})
                self.assertEqual(edited.raw[address], 0xFC | bit)
                self.assertEqual(before.diff(edited)[-1].fields, (name,))
                self.assertTrue(preflight_configuration_restore(before, edited, FW271).valid)
                bad = changed(before, {address: 0x7C | bit})
                self.assertFalse(preflight_configuration_restore(before, bad, FW271).valid)
                with self.assertRaises(ValueError):
                    plan_configuration_restore(before, bad, FW271)

    def test_images_are_immutable_and_identity_padding_survives_decoded_round_trips(self):
        raw = bytearray(256)
        raw[2] = 5
        raw[3:11] = b"12\0 \xff\xff\xff\xff"
        before = ConfigurationImage(raw).with_checksum()
        raw[3] = 99
        self.assertEqual(before.decoded()["serial_number"], "12")
        self.assertEqual(before.with_edits(before.decoded()), before)
        with self.assertRaises(PermissionError):
            before.with_edits({"individualization_spare": "reserved"}, allow_identity=True)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_exact_restore_on_every_profile_reopens_original_backup(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key), writable_session(profile) as session:
                before = session.read_configuration_image()
                plan = plan_configuration_update(before, {
                    "fuel_a.fan.level_1": 1, "fuel_b.feed.level_8": 2,
                }, profile)
                result = execute_configuration_plan(
                    session, plan, authorize=True, backup_path=self.folder / (profile.key + ".json")
                )
                self.assertTrue(result.verified)
                backup = load_eeprom_backup(result.backup_path)
                self.assertEqual(backup.image, before)
                self.assertTrue(preflight_configuration_restore(result.observed, backup, profile).valid)
                restore = plan_configuration_restore(result.observed, backup, profile)
                restored = execute_configuration_plan(
                    session, restore, authorize=True,
                    backup_path=self.folder / (profile.key + "-restore.json"),
                )
                self.assertTrue(restored.verified)
                self.assertEqual(restored.observed.raw, before.raw)
                self.assertEqual(restored.observed.sha256, before.sha256)

    def test_270_and_271_share_format_but_must_not_exchange_settings(self):
        with writable_session("fw270-format07") as session:
            doc = session.configuration_backup_document()
        other = parse_eeprom_backup(doc)
        with writable_session() as session:
            current = session.read_configuration_image()
        self.assertEqual(current.data_format, other.image.data_format)
        for target in (other, ConfigurationImage.from_backup_document(doc), other.image.with_checksum(),
                       other.image.with_edits({"fuel_a.fan.level_1": 1}), ConfigurationImage(current.raw)):
            review = preflight_configuration_restore(current, target, FW271)
            self.assertFalse(review.valid)
            json.dumps(review.to_dict())
            with self.assertRaises(ValueError):
                plan_configuration_restore(current, target, FW271)

    def test_protected_identity_reserved_tail_or_invalid_field_blocks_restore(self):
        with writable_session() as session:
            source = session.read_configuration_image()
        for address, value in ((3, 1), (0x23, 77), (0x30, 2), (0xFC, 88), (0x63, 9),
                               (0x9A, 9), (0x6B, 255), (0x6D, 250), (0x68, 90)):
            with self.subTest(address=address):
                target = changed(source, {address: value})
                self.assertTrue(target.checksum_valid)
                self.assertFalse(preflight_configuration_restore(source, target, FW271).valid)
                with self.assertRaises((ValueError, PermissionError)):
                    plan_configuration_restore(source, target, FW271)
        with self.assertRaises(PermissionError):
            plan_configuration_restore(source, source, FW271, allow_identity_changes=True)

    def test_separate_checksum_repair_reproduces_cold_boot_and_both_later_backups(self):
        repair = LIVE / "2026-08-30-fw206-compatibility/checksum-repair"
        before = load_eeprom_backup(repair / "prewrite-eeprom.json")
        profile = before.identity.profile
        with self.assertRaises(ValueError):
            plan_configuration_update(before.image, {"fuel_a.fan.level_1": 11}, profile)
        plan = plan_checksum_repair(before.image, profile)
        self.assertEqual([(op.unit, op.address, op.value) for op in plan.operations], [("C", 1, 0)])
        self.assertEqual(plan.target.raw[2:], before.image.raw[2:])
        device = SimulatedController(profile, eeprom=before.image.raw, allow_writes=True)
        with ControllerSession.simulated(controller=device) as session:
            result = execute_configuration_plan(
                session, plan, authorize=True, backup_path=self.folder / "invalid-original.json"
            )
            self.assertTrue(result.verified)
            self.assertFalse(load_eeprom_backup(result.backup_path).image.checksum_valid)
            noop = execute_configuration_plan(session, plan_checksum_repair(result.observed, profile))
            self.assertIs(noop.outcome, ConfigurationExecutionOutcome.NO_CHANGES)
        self.assertEqual(result.observed.stored_checksum, 0x576B)
        for name in (repair / "post-coldboot-eeprom.json",
                     LIVE / "2026-09-09-isolated-cable/eeprom-01.json",
                     LIVE / "2026-09-09-isolated-cable/eeprom-02.json"):
            self.assertEqual(load_eeprom_backup(name).image, result.observed)

    def test_restart_without_in_memory_plan_can_recover_but_tampered_target_cannot(self):
        with writable_session() as session:
            device = session.client.transport.controller
            original = session.read_configuration_image()
            result = execute_configuration_plan(
                session, plan_configuration_update(
                    original, {"fuel_b.fan.level_1": 1, "fuel_b.feed.level_1": 2}, session.profile
                ), authorize=True, backup_path=self.folder / "before.json",
                cancel=lambda: device.registers["A", 0x70] == 1,
            )
            self.assertTrue(result.recovery_required)
        backup = load_eeprom_backup(result.backup_path)
        with ControllerSession.simulated(controller=device) as reopened:
            observed = reopened.read_configuration_image()
            tampered = backup.to_dict()
            tampered["simulated_change"]["target_hex"] = original.raw.hex()
            with self.assertRaises(ValueError):
                plan_saved_recovery(observed, parse_eeprom_backup(tampered), reopened.profile)
            recovery = plan_saved_recovery(observed, backup, reopened.profile)
            self.assertEqual(recovery.target, original)
            forged = replace(recovery, current=changed(observed, {3: 0x30}))
            with self.assertRaises(VerificationError):
                execute_configuration_plan(reopened, forged, authorize=True)
            restored = execute_configuration_plan(
                reopened, recovery, authorize=True, backup_path=self.folder / "interrupted.json"
            )
            self.assertTrue(restored.verified)
            self.assertEqual(restored.observed, original)

    def test_unsupported_transport_plan_auth_and_changed_controller_are_refused(self):
        with writable_session() as session:
            endpoint = session.client.transport
            before = session.read_configuration_image()
            plan = plan_configuration_update(before, {"fuel_a.fan.level_1": 15}, FW271)
            for auth in (False, 1, "yes"):
                with self.assertRaises(PermissionError):
                    execute_configuration_plan(session, plan, authorize=auth)
            forged = replace(plan, operations=(replace(plan.operations[0], unit="C", address=14),))
            for invalid in (forged, replace(plan, verify_addresses=()), replace(plan, prewrite_backup_required=False)):
                with self.assertRaises(VerificationError):
                    execute_configuration_plan(session, invalid, authorize=True)
            session.connection = replace(session.connection, simulated=False)
            with self.assertRaises(CapabilityUnavailableError):
                execute_configuration_plan(session, plan, authorize=True)
            session.connection = replace(session.connection, simulated=True)
            endpoint.controller.registers["C", 12] ^= 1
            with self.assertRaises(VerificationError):
                execute_configuration_plan(session, plan, authorize=True)
            self.assertFalse(any(req.opcode == "W" for req in endpoint.controller.requests))

    def test_reentrancy_and_transport_swap_stop_without_writes(self):
        with writable_session() as session:
            original = session.client.transport
            plan = plan_configuration_update(
                session.read_configuration_image(), {"fuel_a.fan.level_1": 1}, FW271
            )
            def swap():
                with self.assertRaises(SafetyInterlockError):
                    execute_control(session, "up", authorize=True)
                session.client.transport = SimulatedTransport(SimulatedController(allow_writes=True))
                return False
            with self.assertRaises(VerificationError):
                execute_configuration_plan(session, plan, authorize=True, cancel=swap)
            self.assertFalse(original.controller.command_values)
            self.assertFalse(session.client.transport.writes)

    def test_controller_read_override_cannot_conceal_a_stale_backup(self):
        with writable_session("fw206-format05") as session:
            device = session.client.transport.controller
            plan = plan_configuration_update(
                session.read_configuration_image(), {"fuel_a.fan.level_1": 3}, session.profile,
            )
            # Format 05 doesn't cover AFF, so both apparent checksums can pass.
            device.registers["A", 255] = 123
            device.faults.read_overrides["A", 255] = 0
            with self.assertRaises(VerificationError):
                execute_configuration_plan(session, plan, authorize=True, backup_path=self.folder / "stale")
            self.assertFalse(any(req.opcode == "W" for req in device.requests))

    def test_backup_disappearing_during_recheck_prohibits_first_write(self):
        with writable_session() as session:
            file = self.folder / "before.json"
            device = session.client.transport.controller
            plan = plan_configuration_update(
                session.read_configuration_image(), {"fuel_a.fan.level_1": 3}, session.profile,
            )
            handle = device.handle

            def inject(command):
                response = handle(command)
                if command == b"ARFF" and file.exists():
                    file.write_bytes(b"")
                return response

            with patch.object(device, "handle", side_effect=inject):
                result = execute_configuration_plan(session, plan, authorize=True, backup_path=file)
            self.assertIs(result.outcome, ConfigurationExecutionOutcome.FAILED)
            self.assertFalse(any(req.opcode == "W" for req in device.requests))

    def test_interrupted_rollback_shortens_the_original_prefix(self):
        with writable_session() as session:
            device = session.client.transport.controller
            original = session.read_configuration_image()
            plan = plan_configuration_update(original, {
                "fuel_a.fan.level_1": 1, "fuel_a.fan.level_2": 2, "fuel_b.feed.level_1": 3,
            }, session.profile)
            path = self.folder / "original.json"
            applied = execute_configuration_plan(session, plan, authorize=True, backup_path=path)
            self.assertTrue(applied.verified)
            backup = load_eeprom_backup(path)
            for number, address in enumerate((0x78, 0x41, 0x40)):
                image = session.read_configuration_image()
                undo = plan_saved_recovery(image, backup, session.profile)
                self.assertEqual(undo.operations[0].address, address)
                result = execute_configuration_plan(
                    session, undo, authorize=True, backup_path=self.folder / f"undo-{number}.json",
                    cancel=lambda: device.registers["A", address] == 0,
                )
                self.assertIs(result.outcome, ConfigurationExecutionOutcome.CANCELLED)
                self.assertTrue(result.recovery_required)
            undo = plan_saved_recovery(session.read_configuration_image(), backup, session.profile)
            self.assertEqual([op.unit for op in undo.operations], ["C"])
            result = execute_configuration_plan(
                session, undo, authorize=True, backup_path=self.folder / "final.json",
            )
            self.assertTrue(result.verified)
            self.assertEqual(result.observed, original)
