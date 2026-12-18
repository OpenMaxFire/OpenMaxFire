"""Raw button windows, bounded execution and no retry after uncertainty."""

from dataclasses import replace
import json
import unittest
from unittest.mock import patch

from openmaxfire import (
    PROFILES, ControlOutcome, ControlSample, ControllerSession, SimulatedController,
    evaluate_control_step, execute_control, plan_control,
)
from openmaxfire.errors import SafetyInterlockError


def slots(profile):
    return (12, 11) if profile.data_format == 4 else (9, 20)


def control(session, action, **options):
    return execute_control(session, action, authorize=True, minimum_interval=0, poll_interval=0, **options)


class RecordedControlTests(unittest.TestCase):
    def test_shutdown_confirmation_needs_distinct_samples_and_survives_only_consistent_data(self):
        for profile in PROFILES:
            state, _ = slots(profile)
            before = ControlSample(90, state, 0x31)
            cases = (
                ((), ControlOutcome.INDETERMINATE),
                ((0x20,), ControlOutcome.INDETERMINATE),
                ((0x30, 0x30), ControlOutcome.TIMED_OUT),
                ((0x30, 0x10), ControlOutcome.INDETERMINATE),
                ((0x10, 0x98), ControlOutcome.ACCEPTED),
                ((0x10, 0x20), ControlOutcome.ACCEPTED),
                ((0x30, 0x10, 0x20, 0xA0), ControlOutcome.VERIFIED),
                ((0x20, 0x10), ControlOutcome.INDETERMINATE),
                ((0x10, 0x10, 0x30), ControlOutcome.INDETERMINATE),
                ((0x20, 0x70, 0x20), ControlOutcome.INDETERMINATE),
            )
            for values, expected in cases:
                with self.subTest(profile=profile.key, values=values):
                    readings = [ControlSample(i, state, v) for i, v in enumerate(values, 101)]
                    result = evaluate_control_step(
                        "off", profile, before, readings, sent_ns=100, timed_out=True
                    )
                    self.assertIs(result.outcome, expected)
                    self.assertEqual(len(result.to_dict()["samples"]), len(readings))

    def test_invalid_time_field_or_baseline_is_never_confirmation(self):
        for profile in PROFILES:
            state, selected = slots(profile)
            baseline = ControlSample(10, state, 0x20)
            first = ControlSample(21, state, 0x30)
            second = ControlSample(22, state, 0x31)
            for before, samples in (
                (None, [first, second]),
                (replace(baseline, monotonic_ns=20), [first, second]),
                (replace(baseline, index=selected), [first, second]),
                (replace(baseline, value=0x10), [first, second]),
                (baseline, [first, first]),
                (baseline, [second, first]),
                (baseline, [replace(first, monotonic_ns=20), second]),
                (baseline, [first, replace(second, index=selected)]),
                (baseline, [first, replace(second, value=0x34)]),
            ):
                self.assertIs(
                    evaluate_control_step("on", profile, before, samples, sent_ns=20).outcome,
                    ControlOutcome.INDETERMINATE,
                )
            for samples, expected in (
                ([], ControlOutcome.SENT), ([first], ControlOutcome.SENT),
                ([first, second], ControlOutcome.VERIFIED),
            ):
                self.assertIs(
                    evaluate_control_step("on", profile, baseline, samples, sent_ns=20).outcome,
                    expected,
                )

    def test_selection_uses_only_three_bits_and_exactly_one_step(self):
        for profile in PROFILES:
            _, index = slots(profile)
            for sequence, expected in (
                ([0x93, 0x94], ControlOutcome.VERIFIED),
                ([0x83, 0x93], ControlOutcome.TIMED_OUT),
                ([5], ControlOutcome.INDETERMINATE),
                ([2, 4], ControlOutcome.INDETERMINATE),
                ([4, 3], ControlOutcome.INDETERMINATE),
            ):
                result = evaluate_control_step(
                    "up", profile, ControlSample(1, index, 0x83),
                    [ControlSample(i, index, v) for i, v in enumerate(sequence, 3)],
                    sent_ns=2, timed_out=True,
                )
                self.assertIs(result.outcome, expected)

    def test_input_validation(self):
        for invalid in ((True, 9, 3), (-1, 9, 3), (1, True, 3), (1, 9, 256), (1, 9, -1)):
            with self.assertRaises(ValueError):
                ControlSample(*invalid)
        with self.assertRaises(ValueError):
            evaluate_control_step("set_level", PROFILES[0], None, [], sent_ns=5)


class ExecutionTests(unittest.TestCase):
    def test_fresh_samples_are_distinct_with_a_coarse_windows_clock(self):
        device = SimulatedController("fw206-format05", allow_writes=True,
                                     telemetry={9: 0x43, 20: 0x83})
        with patch("time.monotonic_ns", return_value=16_000_000):
            with ControllerSession.simulated(controller=device) as session:
                noop = control(session, "set_level", target_level=4)
                result = control(session, "set_level", target_level=2)
        self.assertIs(noop.outcome, ControlOutcome.ALREADY_SATISFIED)
        self.assertIs(result.outcome, ControlOutcome.VERIFIED)
        self.assertEqual(result.requests, (b"CW0E18", b"CW0E18"))

    def test_readings_tied_with_the_poll_start_cannot_authorize_a_press(self):
        device = SimulatedController("fw206-format05", allow_writes=True,
                                     telemetry={9: 0x43, 20: 0x83})
        with patch("time.perf_counter_ns", return_value=16_000_000):
            with ControllerSession.simulated(controller=device) as session:
                result = control(session, "set_level", target_level=2)
        self.assertIs(result.outcome, ControlOutcome.INDETERMINATE)
        self.assertEqual(result.requests, ())
        self.assertFalse(any(request.opcode == "W" for request in device.requests))

    def test_all_256_selected_to_target_pairs_include_zero_and_seven_press_cases(self):
        for profile in PROFILES:
            state, selected = slots(profile)
            for start in range(1, 9):
                for target in range(1, 9):
                    with self.subTest(profile=profile.key, start=start, target=target):
                        device = SimulatedController(
                            profile, allow_writes=True,
                            telemetry={state: 0x43, selected: 0x80 | (start - 1)},
                        )
                        with ControllerSession.simulated(controller=device) as session:
                            result = control(session, "set_level", target_level=target)
                        expected = (ControlOutcome.VERIFIED if start != target
                                    else ControlOutcome.ALREADY_SATISFIED)
                        self.assertIs(result.outcome, expected)
                        self.assertEqual(result.after.target_heat_level, target)
                        self.assertEqual(result.after.operating_state.raw, 0x43)
                        self.assertEqual(result.target_level, target)
                        count = abs(target - start)
                        self.assertEqual(result.requests, (b"CW0E14" if start < target else b"CW0E18",) * count)
                        self.assertEqual(len(result.steps), count)
                        self.assertTrue(all(step.outcome is ControlOutcome.VERIFIED for step in result.steps))
                        self.assertEqual(result.transmitted, count > 0)
                        for previous, step in zip(result.steps, result.steps[1:]):
                            self.assertGreater(step.before.monotonic_ns, previous.samples[-1].monotonic_ns)
                            self.assertEqual(step.before.value, previous.samples[-1].value)

    def test_delay_and_ignored_press_never_trigger_a_retransmission(self):
        for profile in PROFILES:
            state, selected = slots(profile)
            for action in ("on", "off", "set_level"):
                for ignored in (0, 1):
                    with self.subTest(profile=profile.key, action=action, ignored=ignored):
                        device = SimulatedController(
                            profile, allow_writes=True,
                            telemetry={state: 0x20 if action == "on" else 0x30, selected: 3},
                        )
                        device.faults.ignore_remote_buttons = ignored
                        device.faults.remote_button_delay_polls = 2
                        target = 6 if action == "set_level" else None
                        with ControllerSession.simulated(controller=device) as session:
                            result = control(session, action, target_level=target, max_polls=4)
                        if ignored:
                            self.assertIs(result.outcome, ControlOutcome.TIMED_OUT)
                            self.assertEqual(len(result.requests), 1)
                            self.assertEqual(len(result.steps[0].samples), 4)
                        else:
                            self.assertIs(result.outcome, ControlOutcome.VERIFIED)
                            self.assertEqual(len(result.requests), 2 if target else 1)
                            for step in result.steps:
                                self.assertEqual(len(step.samples), 3 if target else 4)
                        json.dumps(result.to_dict(), allow_nan=False)

    def test_shutdown_accepted_during_cooldown_no_extra_command_until_off(self):
        for profile in PROFILES:
            state, _ = slots(profile)
            device = SimulatedController(profile, allow_writes=True, telemetry={state: 0x30})
            device.faults.off_cooldown_polls = 5
            with ControllerSession.simulated(controller=device) as session:
                first = control(session, "off")
                self.assertIs(first.outcome, ControlOutcome.ACCEPTED)
                self.assertEqual(first.after.operating_state.phase, "cooldown")
                second = control(session, "off")
                self.assertIs(second.outcome, ControlOutcome.ACCEPTED)
                self.assertFalse(second.transmitted)
                self.assertIs(control(session, "on").outcome, ControlOutcome.REJECTED)
                last = control(session, "off")
                self.assertIs(last.outcome, ControlOutcome.ALREADY_SATISFIED)
                self.assertEqual(last.after.operating_state.phase, "off")
                self.assertEqual([r.value for r in device.requests if r.opcode == "W"], [0x11])

    def test_late_level_change_cannot_verify_a_second_press_or_overshoot(self):
        for profile in PROFILES:
            state, selection = slots(profile)
            device = SimulatedController(
                profile, allow_writes=True, telemetry={state: 0x43, selection: 3}
            )
            device.faults.remote_button_delay_polls = 2
            with ControllerSession.simulated(controller=device) as session:
                first = control(session, "set_level", target_level=5, max_polls=1)
                self.assertIs(first.outcome, ControlOutcome.TIMED_OUT)
                second = control(session, "set_level", target_level=5, max_polls=1)
                self.assertIs(second.outcome, ControlOutcome.INDETERMINATE)
                self.assertFalse(second.transmitted)
                self.assertTrue(device.remote_button_pending)
                self.assertEqual(session.poll_snapshot().target_heat_level, 5)
                self.assertFalse(device.remote_button_pending)
                same = control(session, "set_level", target_level=5)
                self.assertIs(same.outcome, ControlOutcome.ALREADY_SATISFIED)
                self.assertEqual(session.poll_snapshot().target_heat_level, 5)
                self.assertEqual(sum(r.opcode == "W" for r in device.requests), 1)

    def test_pending_start_prevents_false_off_noop(self):
        device = SimulatedController(allow_writes=True, telemetry={9: 0x20})
        device.faults.remote_button_delay_polls = 4
        with ControllerSession.simulated(controller=device) as session:
            first = control(session, "on", max_polls=1)
            self.assertIs(first.outcome, ControlOutcome.TIMED_OUT)
            stop = control(session, "off")
            self.assertIs(stop.outcome, ControlOutcome.INDETERMINATE)
            self.assertFalse(stop.transmitted)
            self.assertEqual([session.poll_snapshot().operating_state.phase for _ in range(3)],
                             ["off", "off", "prefill"])

    def test_one_off_sample_is_insufficient_even_if_received_immediately(self):
        for budget in ({"timeout_seconds": 0}, {"max_polls": 1}):
            with ControllerSession.simulated(allow_writes=True) as session:
                result = control(session, "off", **budget)
                self.assertIs(result.outcome, ControlOutcome.INDETERMINATE)
                self.assertEqual(result.after.operating_state.phase, "off")
                self.assertEqual(len(result.steps[0].samples), 1)
                self.assertTrue(result.transmitted)

    def test_locked_states_and_panel_inputs(self):
        for raw in (0x00, 0x10, 0x34, 0x60, 0x70):
            with self.subTest(raw=raw):
                device = SimulatedController(allow_writes=True, telemetry={9: raw})
                with ControllerSession.simulated(controller=device) as session:
                    for action in ("on", "up", "down", "set_level"):
                        target = 8 if action == "set_level" else None
                        result = control(session, action, target_level=target)
                        self.assertIn(result.outcome, (ControlOutcome.INDETERMINATE, ControlOutcome.REJECTED))
                        self.assertFalse(result.transmitted)
                self.assertFalse(device.command_values)
        with ControllerSession.simulated(allow_writes=True) as session:
            device = session.client.transport.controller
            device.registers["C", 1] = 0x01
            with self.assertRaises(SafetyInterlockError):
                control(session, "down")
            device.registers["C", 2] = 0x60
            self.assertIs(control(session, "off").outcome, ControlOutcome.VERIFIED)

    def test_state_specific_missing_conflicting_and_stale_evidence(self):
        for profile in PROFILES:
            state, selected = slots(profile)
            device = SimulatedController(profile, telemetry={state: 0x43, selected: 3})
            with ControllerSession.simulated(controller=device) as session:
                view = session.poll_snapshot()
            for sample in (
                None, replace(view, operating_state=None), replace(view, firmware_version="3.01"),
                replace(view, data_format=9), replace(view, stale_fields=(f"T{state:02X}",)),
                replace(view, stale_fields=(f"T{selected:02X}",)),
                replace(view, telemetry_bytes={state: 0x20, selected: 3}),
                replace(view, target_heat_level=5), replace(view, controller_registers={8: 9}),
            ):
                plan = plan_control("set_level", profile, sample, target_level=4)
                self.assertFalse(plan.operations)
                self.assertFalse(plan.already_satisfied)
                self.assertFalse(plan.executable)

    def test_preflight_and_postsend_loss_are_distinguishable(self):
        for sent in (False, True):
            with ControllerSession.simulated(allow_writes=True) as session:
                device = session.client.transport.controller
                device.faults.disconnect_after_requests = len(device.requests) + (16 if sent else 0)
                result = control(session, "up")
                self.assertEqual(result.transmitted, sent)
                self.assertEqual(result.before is not None, sent)
                self.assertIsNone(result.after)
                self.assertIs(result.outcome, ControlOutcome.INDETERMINATE)
                self.assertEqual(len(result.steps), int(sent))

    def test_cancellation_after_the_first_verified_press_preserves_partial_progress(self):
        with ControllerSession.simulated(allow_writes=True) as session:
            device = session.client.transport.controller
            device.requests.clear()

            def cancelled():
                return sum(r.address == 0 and r.opcode == "R" for r in device.requests) >= 3

            result = control(session, "set_level", target_level=8, cancel=cancelled)
            self.assertTrue(result.cancelled)
            self.assertIs(result.outcome, ControlOutcome.INDETERMINATE)
            self.assertEqual(result.requests, (b"CW0E14",))
            self.assertEqual(result.steps[0].outcome, ControlOutcome.VERIFIED)
            self.assertEqual(result.after.target_heat_level, 5)

    def test_rate_limit_applies_to_each_press_and_between_calls(self):
        with ControllerSession.simulated(allow_writes=True) as session:
            result = execute_control(session, "set_level", target_level=6, authorize=True, minimum_interval=.01)
            self.assertGreaterEqual(result.steps[1].sent_ns - result.steps[0].sent_ns, 10_000_000)
            with self.assertRaises(SafetyInterlockError):
                execute_control(session, "up", authorize=True, minimum_interval=60)

    def test_new_selection_between_presses_aborts_without_reversing(self):
        with ControllerSession.simulated(allow_writes=True) as session:
            original = session.poll_snapshot
            polls = 0

            def poll(**kwargs):
                nonlocal polls
                polls += 1
                if polls == 3:  # Second preflight
                    session.client.transport.controller.telemetry[0x14] = 7
                return original(**kwargs)

            with patch.object(session, "poll_snapshot", side_effect=poll):
                result = control(session, "set_level", target_level=6)
            self.assertIs(result.outcome, ControlOutcome.INDETERMINATE)
            self.assertEqual(result.requests, (b"CW0E14",))

    def test_fault_and_door_warning_block_normal_presses_but_leave_shutdown_possible(self):
        for profile in PROFILES:
            state, _ = slots(profile)
            alarm = 8 if profile.data_format == 4 else 0x13
            device = SimulatedController(profile, allow_writes=True, telemetry={state: 0x30, alarm: 8})
            with ControllerSession.simulated(controller=device) as session:
                with self.assertRaises(SafetyInterlockError):
                    control(session, "up")
                self.assertIs(control(session, "off").outcome, ControlOutcome.VERIFIED)

    def test_bounded_unsolicited_frames_do_not_refresh_control(self):
        with ControllerSession.simulated(allow_writes=True) as session:
            device = session.client.transport.controller
            device.faults.malformed_prefix_once = b"T0920\n" * 129
            result = control(session, "on")
            self.assertIs(result.outcome, ControlOutcome.INDETERMINATE)
            self.assertFalse(result.transmitted)
            self.assertIs(control(session, "on").outcome, ControlOutcome.ALREADY_SATISFIED)

    def test_simultaneous_calls_on_the_same_session_are_refused(self):
        with ControllerSession.simulated(allow_writes=True) as session:
            def cancel():
                with self.assertRaises(SafetyInterlockError):
                    control(session, "up")
                return True

            result = control(session, "off", cancel=cancel)
            self.assertTrue(result.cancelled)
            self.assertFalse(result.transmitted)
            self.assertFalse(session.client.transport.controller.command_values)

    def test_invalid_execution_options_and_early_cancel_do_not_touch_wire(self):
        with ControllerSession.simulated(allow_writes=True) as session:
            initial = session.client.transport.writes.copy()
            for options in (
                {"minimum_interval": True}, {"timeout_seconds": float("inf")},
                {"poll_interval": -1}, {"max_polls": False}, {"max_polls": 0},
                {"max_polls": 1_000_000}, {"target_level": False},
            ):
                with self.assertRaises(ValueError):
                    execute_control(session, "up", authorize=True, **options)
            self.assertTrue(control(session, "up", cancel=lambda: True).cancelled)
            self.assertEqual(session.client.transport.writes, initial)
