"""App-facing control requests over the four in-memory controller profiles."""

import json
import unittest
from unittest.mock import patch

from openmaxfire import (
    PROFILES, PROFILES_BY_KEY, AuditTrail, ControllerSession, ControlOutcome,
    SafetyInterlockError, SimulatedController, execute_control,
)


def slots(profile):
    return (0x0C, 0x0B) if profile.data_format == 4 else (0x09, 0x14)


def device_at_four(profile):
    state, selection = slots(profile)
    return SimulatedController(profile, allow_writes=True, telemetry={state: 0x43, selection: 3})


class AppControlTests(unittest.TestCase):
    def test_hidden_jump_on_second_press_stops_and_preserves_first_confirmation(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key):
                device = device_at_four(profile)
                _, selected = slots(profile)
                handle = device.handle
                writes = []

                def respond(request):
                    reply = handle(request)
                    if request.startswith(b"CW"):
                        writes.append(request)
                        if len(writes) == 2:
                            # A jump to 8 followed by the expected 6 in one poll.
                            device.faults.malformed_prefix_once = f"T{selected:02X}07\n".encode()
                    return reply

                with ControllerSession.simulated(controller=device, audit=AuditTrail()) as stove:
                    with patch.object(device, "handle", side_effect=respond):
                        result = execute_control(
                            stove, "set_level", target_level=7, authorize=True, minimum_interval=0
                        )
                self.assertEqual(writes, [b"CW0E14"] * 2)
                self.assertEqual(result.requests, tuple(writes))
                self.assertIs(result.outcome, ControlOutcome.INDETERMINATE)
                self.assertEqual(
                    [step.outcome for step in result.steps],
                    [ControlOutcome.VERIFIED, ControlOutcome.INDETERMINATE],
                )
                self.assertTrue(result.transmitted)
                self.assertGreater(result.audit_span.rx_bytes, 0)
                json.dumps(result.to_dict(), allow_nan=False)

    def test_conflicting_state_does_not_establish_an_on_noop(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key):
                device = device_at_four(profile)
                state, _ = slots(profile)
                with ControllerSession.simulated(controller=device) as stove:
                    device.faults.malformed_prefix_once = f"T{state:02X}20\n".encode()
                    result = execute_control(stove, "on")
                self.assertIs(result.outcome, ControlOutcome.INDETERMINATE)
                self.assertFalse(result.transmitted)

    def test_selection_flag_changes_do_not_count_as_a_jump(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key):
                device = device_at_four(profile)
                _, selected = slots(profile)
                with ControllerSession.simulated(controller=device) as stove:
                    device.faults.malformed_prefix_once = f"T{selected:02X}93\n".encode()
                    result = execute_control(stove, "up", authorize=True)
                self.assertIs(result.outcome, ControlOutcome.VERIFIED)
                self.assertEqual(result.after.target_heat_level, 5)

    def test_current_panel_or_switch_conflict_blocks_a_press(self):
        for profile in PROFILES:
            for frame in (b"CR0101\n", b"CR0220\n", b"CR0240\n"):
                with self.subTest(profile=profile.key, frame=frame):
                    device = device_at_four(profile)
                    with ControllerSession.simulated(controller=device) as stove:
                        device.faults.malformed_prefix_once = frame
                        result = execute_control(stove, "up", authorize=True)
                    self.assertIs(result.outcome, ControlOutcome.INDETERMINATE)
                    self.assertFalse(any(request.opcode == "W" for request in device.requests))

    def test_t13_door_warning_applies_only_to_later_profiles(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key):
                device = device_at_four(profile)
                device.telemetry[0x13] = 0
                with ControllerSession.simulated(controller=device) as stove:
                    device.faults.malformed_prefix_once = b"T1308\n"
                    result = execute_control(stove, "up", authorize=True)
                # T13 contributes to the feed timer on format 04.
                if profile.data_format == 4:
                    self.assertIs(result.outcome, ControlOutcome.VERIFIED)
                else:
                    self.assertIs(result.outcome, ControlOutcome.INDETERMINATE)
                    self.assertFalse(result.transmitted)

    def test_unrecognized_combination_does_not_hide_specific_panel_warnings(self):
        for mask in (0x14, 0x84):
            with self.subTest(mask=mask):
                device = device_at_four(PROFILES_BY_KEY["fw202-format04"])
                device.telemetry[8] = mask
                with ControllerSession.simulated(controller=device) as stove:
                    self.assertIsNone(stove.poll_snapshot().alarms.fault_code)
                    with self.assertRaises(SafetyInterlockError):
                        execute_control(stove, "down", authorize=True)
                    shutdown = execute_control(stove, "off", authorize=True, poll_interval=0)
                self.assertIs(shutdown.outcome, ControlOutcome.VERIFIED)
                self.assertEqual(shutdown.requests, (b"CW0E11",))

    def test_cancellation_during_last_poll_cannot_report_a_successful_noop(self):
        for profile in PROFILES:
            for action, target, polls in (("set_level", 4, 1), ("on", None, 2)):
                with self.subTest(profile=profile.key, action=action):
                    device = device_at_four(profile)
                    with ControllerSession.simulated(controller=device) as stove:
                        device.requests.clear()

                        def cancelled():
                            return sum(r.address == 0x0E for r in device.requests) >= polls

                        result = execute_control(stove, action, target_level=target, cancel=cancelled)
                    self.assertTrue(result.cancelled)
                    self.assertIs(result.outcome, ControlOutcome.INDETERMINATE)
                    self.assertFalse(result.transmitted)
