"""Check factory output evidence and simulator boundaries without a serial port."""

import unittest
from dataclasses import replace

from openmaxfire import (
    CHECKOUT_TESTS, PROFILES, AuditTrail, CheckoutKind,
    CheckoutObservation, CheckoutOutcome, ControllerSession, SimulatedController,
    checkout_test, evaluate_checkout_output, evaluate_checkout_sequence,
    execute_simulated_checkout, plan_checkout_test,
)
from openmaxfire.errors import CapabilityUnavailableError, SafetyInterlockError

EARLY, OLD, NEW, LATEST = PROFILES
PASS, FAIL = CheckoutOutcome.PASS, CheckoutOutcome.FAIL
UNKNOWN = CheckoutOutcome.INDETERMINATE


def batches(number, profile, values):
    delay = 270 if profile == OLD else 510
    return [CheckoutObservation(delay * n, "CR05", value) for n, value in enumerate(values, 1)]


def exhaust(number, profile, values):
    return evaluate_checkout_sequence(number, profile, batches(number, profile, values))[0]


class OutputRules(unittest.TestCase):
    def test_stop_samples_require_known_host(self):
        test = checkout_test(40)
        for raw in (0, 1, 3, 4, 255, -1, 256, True, None):
            sample = {("C", 5): raw}
            self.assertIs(test.evaluate(sample), UNKNOWN)
            for profile in (*PROFILES, replace(LATEST, firmware_minor=0x72)):
                with self.subTest(value=raw, profile=profile.key):
                    expected = UNKNOWN
                    if type(raw) is int and 0 <= raw <= 255 and profile in (OLD, NEW, LATEST):
                        expected = PASS if raw <= (3 if profile == OLD else 0) else FAIL
                    self.assertIs(test.evaluate(sample, profile=profile), expected)
                    self.assertIs(plan_checkout_test(40, profile).test.evaluate(sample), expected)
        self.assertIs(test.evaluate({}, profile=NEW), UNKNOWN)

    def test_fixed_batches_grade_only_the_final_reading(self):
        for n, count, low, high in ((38, 90, 120, 255), (39, 120, 56, 72), (40, 30, 0, 3)):
            for value in {0, 1, 3, 4, 55, 56, 72, 73, 119, 120, 255}:
                with self.subTest(n=n, value=value):
                    values = [low] * (count - 1) + [value]
                    result = exhaust(n, OLD, values)
                    self.assertIs(result.outcome, PASS if low <= value <= high else FAIL)
                    self.assertEqual(result.observations["bixcheck_version"], "5.0.21")
                    self.assertIs(exhaust(n, OLD, values[:-1]).outcome, UNKNOWN)
            self.assertIs(exhaust(n, OLD, [255 - low] * (count - 1) + [low]).outcome, PASS)

    def test_streak_resets_and_boundary(self):
        for profile in (NEW, LATEST):
            for n, good, bad in ((38, 120, 119), (39, 72, 73), (39, 56, 55), (40, 0, 1)):
                with self.subTest(profile=profile.key, n=n):
                    self.assertIs(exhaust(n, profile, [good] * 50).outcome, UNKNOWN)
                    self.assertIs(exhaust(n, profile, [good] * 51).outcome, PASS)
                    self.assertIs(exhaust(n, profile, [good] * 52).outcome, UNKNOWN)
                    self.assertIs(exhaust(n, profile, [bad] * 309 + [good] * 51).outcome, PASS)
                    short = [bad] * 259 + [good] * 50 + [bad] + [good] * 50
                    result = exhaust(n, profile, short)
                    self.assertEqual(result.observations["longest_run"], 50)
                    self.assertIs(result.outcome, FAIL)

    def test_stale_missing_wrong_or_early_samples_cannot_pass(self):
        sequence = batches(40, NEW, [0] * 51)
        for change in ({"value": None}, {"fresh": False}, {"register": "CR03"}, {"elapsed_ms": 1}):
            trace = sequence.copy()
            trace[3] = replace(trace[3], **change)
            self.assertIs(evaluate_checkout_sequence(40, NEW, trace)[0].outcome, UNKNOWN)
        self.assertIs(evaluate_checkout_sequence(40, EARLY, sequence)[0].outcome, UNKNOWN)
        cancelled = evaluate_checkout_sequence(40, NEW, sequence, cancelled=True)[0]
        self.assertTrue(cancelled.cancelled)
        self.assertIs(cancelled.outcome, UNKNOWN)

    def test_plate_is_observed_and_has_no_assumed_stop(self):
        self.assertIs(evaluate_checkout_output(15, NEW, observed=None, cr03=2).outcome, UNKNOWN)
        for observed, expected in ((True, PASS), (False, FAIL)):
            row = evaluate_checkout_output(15, NEW, observed=observed, cr03=0, fresh=True)
            self.assertIs(row.outcome, expected)
            self.assertEqual(row.source, "offline_observation")
        with self.assertRaises(ValueError):
            evaluate_checkout_output(45, NEW, observed=True)
        with self.assertRaises(ValueError):
            evaluate_checkout_output(9, NEW, observed=1)

    def test_pump_requires_both_kinds_of_evidence(self):
        for n, ok, wrong in ((18, 0xFF, 0xFB), (19, 0xFB, 0xFF)):
            for observed, status, fresh, expected in (
                (True, ok, True, PASS), (None, ok, True, UNKNOWN), (True, ok, False, UNKNOWN),
                (True, wrong, True, UNKNOWN), (False, wrong, True, FAIL),
                (False, ok, True, UNKNOWN), (True, None, True, UNKNOWN),
            ):
                row = evaluate_checkout_output(n, NEW, observed=observed, cr03=status, fresh=fresh)
                self.assertIs(row.outcome, expected)


class SimulatedOutputTests(unittest.TestCase):
    def test_every_output_stays_blocked_on_non_simulated_connection(self):
        for profile in PROFILES:
            controller = SimulatedController(profile, allow_writes=True)
            with ControllerSession.simulated(controller=controller) as session:
                session.connection = replace(session.connection, simulated=False)
                for test in CHECKOUT_TESTS:
                    if test.kind != CheckoutKind.ACTUATOR:
                        continue
                    self.assertTrue(test.state_changing)
                    self.assertFalse(plan_checkout_test(test.number, profile).executable)
                    with self.assertRaises(CapabilityUnavailableError):
                        execute_simulated_checkout(session, test.number, authorize=True)
            self.assertFalse(any(request.opcode == "W" for request in controller.requests))

    def test_no_implicit_authorization_and_no_unproven_cleanup(self):
        with ControllerSession.simulated() as session:
            with self.assertRaises(SafetyInterlockError):
                execute_simulated_checkout(session, 9, authorize=True)
        with ControllerSession.simulated(allow_writes=True) as session:
            for number in (15, 41, 42, 43, 44, 45):
                with self.assertRaises((SafetyInterlockError, CapabilityUnavailableError)):
                    execute_simulated_checkout(session, number, authorize=True)
            for value in (False, 1, "yes"):
                with self.assertRaises(PermissionError):
                    execute_simulated_checkout(session, 9, authorize=value)
            self.assertFalse(session.client.transport.controller.command_values)
        with ControllerSession.simulated(EARLY, allow_writes=True) as session:
            with self.assertRaises(CapabilityUnavailableError):
                execute_simulated_checkout(session, 40, authorize=True)
            self.assertFalse(session.client.transport.controller.command_values)

    def test_all_reconstructed_simulator_actions_have_an_observation_and_cleanup(self):
        for profile in (OLD, NEW, LATEST):
            device = SimulatedController(profile, allow_writes=True)
            with ControllerSession.simulated(controller=device, audit=AuditTrail()) as session:
                for number in (9, 10, 18, 19, 20, 21, 22, 23, 24, 38, 39, 40):
                    with self.subTest(profile=profile.key, number=number):
                        device.registers["C", 5] = {38: 120, 39: 64}.get(number, 0)
                        result = execute_simulated_checkout(
                            session, number, authorize=True, observation_provider=lambda n: True,
                        )
                        self.assertIs(result.outcome, PASS)
                        self.assertEqual(result.source, "simulated")
                        self.assertGreater(result.audit_span.event_count, 0)
                        self.assertTrue(result.observations["cleanup_command_recorded"])
                        self.assertEqual(len(result.observations["cleanup_requests"]), 1)
                        if number >= 38:
                            count = {38: 90, 39: 120, 40: 30}[number] if profile is OLD else 51
                            self.assertEqual(len(result.observations["trace"]), count)
                        if number in (18, 19):
                            self.assertEqual(device.registers["C", 3] & 4, 0)

    def test_cancel_before_and_during_a_simulated_action(self):
        device = SimulatedController(LATEST, allow_writes=True)
        with ControllerSession.simulated(controller=device) as session:
            first = execute_simulated_checkout(session, 9, authorize=True, cancel=lambda: True)
            self.assertTrue(first.cancelled)
            self.assertFalse(device.command_values)
            cancelled = execute_simulated_checkout(
                session, 38, authorize=True,
                cancel=lambda: len([r for r in device.requests if r.address == 5]) >= 7,
            )
            self.assertTrue(cancelled.cancelled)
            self.assertIs(cancelled.outcome, UNKNOWN)
            self.assertEqual(device.command_values["C", 9], 0)
            self.assertEqual(len(cancelled.observations["trace"]), 1)
            self.assertTrue(cancelled.observations["cleanup_command_recorded"])

    def test_lost_feedback_and_cleanup_failure_override_success(self):
        device = SimulatedController(NEW, allow_writes=True)
        with ControllerSession.simulated(controller=device) as session:
            device.faults.drop_reads.add(("C", 5))
            result = execute_simulated_checkout(session, 39, authorize=True)
            self.assertIs(result.outcome, UNKNOWN)
            self.assertEqual(device.command_values["C", 9], 0)
            self.assertTrue(result.observations["cleanup_command_recorded"])

            def disconnect(number):
                device.faults.disconnect_after_requests = len(device.requests)
                return True

            result = execute_simulated_checkout(
                session, 9, authorize=True, observation_provider=disconnect,
            )
            self.assertIs(result.outcome, UNKNOWN)
            self.assertTrue(result.observations["cleanup_errors"])
            self.assertFalse(result.observations["cleanup_command_recorded"])

    def test_queued_pump_status_does_not_replace_missing_feedback(self):
        device = SimulatedController(NEW, allow_writes=True)
        with ControllerSession.simulated(controller=device) as session:
            session.client.transport.queue_incoming(b"CR0304\n")
            device.faults.drop_reads.add(("C", 3))
            result = execute_simulated_checkout(
                session, 18, authorize=True, observation_provider=lambda _: True,
            )
            self.assertIs(result.outcome, UNKNOWN)
            self.assertIs(result.observations["operator"], True)
            self.assertTrue(result.observations["cleanup_command_recorded"])
            self.assertFalse(result.observations["physical_stop_verified"])

    def test_preserve_completed_batch_after_feedback_failure(self):
        from unittest.mock import patch

        device = SimulatedController(NEW, allow_writes=True)
        with ControllerSession.simulated(controller=device) as session:
            samples = [120] * 7 + [TimeoutError("interrupted")]
            with patch.object(session, "read_register", side_effect=samples):
                result = execute_simulated_checkout(session, 38, authorize=True)
            self.assertIs(result.outcome, UNKNOWN)
            self.assertEqual(len(result.observations["trace"]), 1)
            self.assertEqual(result.observations["read_error"], "interrupted")
            self.assertTrue(result.observations["cleanup_command_recorded"])
