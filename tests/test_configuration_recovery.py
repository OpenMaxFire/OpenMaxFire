"""Offline interruption and recovery checks for the in-memory EEPROM executor."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openmaxfire.audit import AuditTrail
from openmaxfire.backup import build_eeprom_backup, load_eeprom_backup
from openmaxfire.configuration import (
    ConfigurationImage,
    plan_configuration_recovery,
    plan_configuration_update,
)
from openmaxfire.errors import VerificationError
from openmaxfire.services import ConfigurationExecutionOutcome as Outcome
from openmaxfire.services import execute_configuration_plan
from openmaxfire.session import ControllerSession
from openmaxfire.simulator import SimulatedController


class ConfigurationRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "before.json"
        self.device = SimulatedController("fw206-format05", allow_writes=True)
        self.session = self.enterContext(
            ControllerSession.simulated(controller=self.device, audit=AuditTrail())
        )
        self.profile = self.session.profile
        self.before = self.session.read_configuration_image()
        self.plan = plan_configuration_update(
            self.before, {"fuel_a.fan.level_1": 0x42, "fuel_a.fan.level_2": 0x43},
            self.profile,
        )

    def _execute(self, *, cancel=None):
        return execute_configuration_plan(
            self.session, self.plan, authorize=True, backup_path=self.path, cancel=cancel
        )

    def _writes(self):
        return [
            (r.unit, r.address, r.value) for r in self.device.requests if r.opcode == "W"
        ]

    def _inject_after(self, command, effect):
        """Inject a fault after an actual simulated request, independent of read counts."""
        handle = self.device.handle

        def inject(payload):
            response = handle(payload)
            if payload == command:
                effect()
            return response

        self.enterContext(patch.object(self.device, "handle", side_effect=inject))

    def test_durable_original_is_available_before_first_write_and_all_bytes_are_read_back(self):
        original = self.device.handle
        captures = []

        def inspect(payload):
            if payload.startswith(b"AW") and not captures:
                captures.append(load_eeprom_backup(self.path))
            return original(payload)

        with patch.object(self.device, "handle", side_effect=inspect):
            result = self._execute()
        self.assertIs(result.outcome, Outcome.VERIFIED)
        self.assertTrue(result.verified)
        self.assertFalse(result.recovery_required)
        self.assertEqual(Path(result.backup_path), self.path)
        self.assertEqual(result.observed, self.plan.target)
        self.assertEqual(captures, [load_eeprom_backup(self.path)])
        self.assertEqual(captures[0].identity, self.session.identity)
        self.assertEqual(captures[0].image, self.before)
        self.assertEqual(captures[0].sha256, result.prewrite_backup_sha256)
        self.assertEqual(self._writes(), [("A", 0x40, 0x42), ("A", 0x41, 0x43), ("C", 1, 0)])
        requests = self.device.requests
        last_write = max(i for i, r in enumerate(requests) if r.opcode == "W")
        readback = {r.address for r in requests[last_write + 1:] if r.unit == "A" and r.opcode == "R"}
        self.assertEqual(readback, set(range(256)))
        self.assertGreater(result.audit_span.event_count, 0)
        json.dumps(result.to_dict(), allow_nan=False)

    def test_existing_backup_is_preserved_and_failed_save_blocks_every_write(self):
        self.path.write_bytes(b"do not replace")
        result = self._execute()
        self.assertIs(result.outcome, Outcome.FAILED)
        self.assertFalse(result.recovery_required)
        self.assertEqual(self.path.read_bytes(), b"do not replace")
        self.assertFalse(self._writes())

    def test_executor_checks_the_persisted_image_before_writing(self):
        # Substitute a valid document for the same controller containing different bytes.
        other = build_eeprom_backup(
            self.session.identity, dict(enumerate(self.plan.target.raw)),
            port="SIM0", baudrate=9600,
        )

        def substitute(directory):
            self.path.write_text(json.dumps(other), encoding="utf-8")

        with patch("openmaxfire.backup._sync_directory", side_effect=substitute):
            result = self._execute()
        self.assertIs(result.outcome, Outcome.FAILED)
        self.assertFalse(result.recovery_required)
        self.assertFalse(self._writes())

    def test_changed_controller_while_saving_aborts_even_if_the_checksum_still_matches(self):
        def change_controller(directory):
            self.device.registers["A", 0xFF] ^= 1

        with patch("openmaxfire.backup._sync_directory", side_effect=change_controller):
            with self.assertRaisesRegex(VerificationError, "changed"):
                self._execute()
        self.assertEqual(load_eeprom_backup(self.path).image, self.before)
        self.assertFalse(self._writes())

    def test_cancellation_before_writing_needs_no_recovery(self):
        result = self._execute(cancel=lambda: True)
        self.assertIs(result.outcome, Outcome.CANCELLED)
        self.assertFalse(result.recovery_required)
        self.assertFalse(self._writes())

    def _interrupt(self):
        result = self._execute(cancel=lambda: bool(self._writes()))
        self.assertIs(result.outcome, Outcome.CANCELLED)
        self.assertTrue(result.recovery_required)
        self.assertEqual(self._writes(), [("A", 0x40, 0x42)])
        partial = self.session.read_configuration_image()
        expected = bytearray(self.before.raw)
        expected[0x40] = 0x42
        self.assertEqual(partial.raw, expected)
        self.assertFalse(partial.checksum_valid)
        return partial, load_eeprom_backup(self.path)

    def test_cancel_after_one_byte_then_recover_exact_original_from_disk(self):
        partial, backup = self._interrupt()
        plan = plan_configuration_recovery(partial, backup, self.plan, self.profile)
        self.assertEqual(plan.intent, "recover")
        self.assertEqual(plan.target.raw, self.before.raw)
        recovery_path = self.path.with_name("interrupted.json")
        result = execute_configuration_plan(
            self.session, plan, authorize=True, backup_path=recovery_path
        )
        self.assertIs(result.outcome, Outcome.VERIFIED)
        self.assertFalse(result.recovery_required)
        self.assertEqual(result.observed.raw, self.before.raw)
        self.assertEqual(load_eeprom_backup(recovery_path).image, partial)
        self.assertEqual(load_eeprom_backup(self.path), backup)
        self.assertEqual(self._writes()[1:], [("A", 0x40, self.before.raw[0x40]), ("C", 1, 0)])

    def test_recovery_rejects_unknown_bytes_reordered_writes_and_wrong_original(self):
        partial, backup = self._interrupt()
        for altered in ({0xFF: 1}, {0x40: 0x44}, {0x40: 0, 0x41: 0x43}):
            with self.subTest(altered=altered):
                raw = bytearray(partial.raw)
                for address, value in altered.items():
                    raw[address] = value
                with self.assertRaises(ValueError):
                    plan_configuration_recovery(
                        ConfigurationImage(raw), backup, self.plan, self.profile
                    )
        other = plan_configuration_update(
            self.plan.target, {"fuel_a.fan.level_1": 0x44}, self.profile
        )
        with self.assertRaises(ValueError):
            plan_configuration_recovery(partial, backup, other, self.profile)
        self.assertEqual(self._writes(), [("A", 0x40, 0x42)])

    def test_recovery_accepts_only_old_or_new_checksum_bytes_after_all_data(self):
        _, backup = self._interrupt()
        raw = bytearray(self.plan.target.raw)
        raw[0] = self.before.raw[0]
        recovery = plan_configuration_recovery(
            ConfigurationImage(raw), backup, self.plan, self.profile
        )
        self.assertEqual(recovery.target, self.before)
        raw[0] = next(value for value in range(256) if value not in (raw[0], self.plan.target.raw[0]))
        with self.assertRaises(ValueError):
            plan_configuration_recovery(ConfigurationImage(raw), backup, self.plan, self.profile)

    def test_disconnection_after_first_write_leaves_recovery_evidence(self):
        def disconnect():
            self.device.faults.disconnect_after_requests = len(self.device.requests)

        self._inject_after(b"AW4042", disconnect)
        result = self._execute()
        self.assertIs(result.outcome, Outcome.FAILED)
        self.assertTrue(result.recovery_required)
        self.assertIsNone(result.observed)
        self.assertEqual(self._writes(), [("A", 0x40, 0x42)])
        self.assertEqual(load_eeprom_backup(self.path).image, self.before)

    def test_wrong_first_byte_readback_stops_before_next_write_and_checksum(self):
        def mismatch():
            # A matching response was queued before the verification request.
            self.session.client.transport.transport.queue_incoming(b"AR4042\n")
            self.device.faults.read_overrides["A", 0x40] = self.before.raw[0x40]

        self._inject_after(b"AW4042", mismatch)
        result = self._execute()
        self.assertIs(result.outcome, Outcome.FAILED)
        self.assertTrue(result.recovery_required)
        self.assertEqual(self._writes(), [("A", 0x40, 0x42)])
        self.assertEqual(load_eeprom_backup(self.path).image, self.before)

    def test_even_a_matching_checksum_cannot_hide_a_changed_uncovered_byte(self):
        def corrupt_tail():
            self.device.registers["A", 0xFF] ^= 1

        self._inject_after(b"CW0100", corrupt_tail)
        result = self._execute()
        self.assertIs(result.outcome, Outcome.FAILED)
        self.assertTrue(result.recovery_required)
        self.assertTrue(result.observed.checksum_valid)  # Format 05 covers only through A9A.
        self.assertEqual(result.observed.raw[:-1], self.plan.target.raw[:-1])
        self.assertNotEqual(result.observed.raw[-1], self.plan.target.raw[-1])
        with self.assertRaises(ValueError):
            plan_configuration_recovery(
                result.observed, load_eeprom_backup(self.path), self.plan, self.profile
            )
