"""Fault-driven remote button behavior at the simulated wire boundary."""

import unittest

from openmaxfire.simulator import SimulatedController, SimulationFaults


# Profile, operating state slot, selected heat slot.
LAYOUTS = (
    ("fw202-format04", 0x0C, 0x0B),
    ("fw206-format05", 0x09, 0x14),
    ("fw270-format07", 0x09, 0x14),
    ("fw271-format07", 0x09, 0x14),
)


def poll(controller, slot):
    lines = controller.handle(b"CR00").splitlines()
    prefix = f"T{slot:02x}".encode("ascii")
    (reading,) = [line for line in lines if line.startswith(prefix)]
    return int(reading[3:], 16)


class ControlSimulatorTests(unittest.TestCase):
    def test_control_fault_counts_must_be_nonnegative_integers(self):
        for name in ("ignore_remote_buttons", "remote_button_delay_polls", "off_cooldown_polls"):
            for invalid in (-1, True, False, 1.0, "1", None):
                with self.subTest(name=name, invalid=invalid):
                    with self.assertRaisesRegex(ValueError, name):
                        SimulationFaults(**{name: invalid})

    def test_ignored_presses_echo_and_leave_no_delayed_effect(self):
        for profile, state, selected in LAYOUTS:
            with self.subTest(profile=profile):
                controller = SimulatedController(
                    profile, allow_writes=True, telemetry={state: 0x20, selected: 2},
                    faults=SimulationFaults(ignore_remote_buttons=2),
                )
                before = controller.telemetry.copy()
                self.assertEqual(controller.handle(b"CW0E12"), b"CW0e12\n")
                self.assertEqual(controller.handle(b"CW0E14"), b"CW0e14\n")
                self.assertEqual(controller.command_values[("C", 0x0E)], 0x14)
                self.assertEqual(poll(controller, state), 0x20)
                self.assertEqual(controller.telemetry, before)
                expected = f"CW0e12\nT{state:02x}30\n".encode("ascii")
                self.assertEqual(controller.handle(b"CW0E12"), expected)
                self.assertEqual(poll(controller, state), 0x30)

    def test_delayed_level_presses_preserve_order_and_high_bits(self):
        for profile, state, selected in LAYOUTS:
            with self.subTest(profile=profile):
                controller = SimulatedController(
                    profile, allow_writes=True, telemetry={state: 0x52, selected: 0xA7},
                    faults=SimulationFaults(remote_button_delay_polls=1),
                )
                # UP clamps at level eight, then DOWN selects seven.
                self.assertEqual(controller.handle(b"CW0E14"), b"CW0e14\n")
                self.assertEqual(controller.handle(b"CW0E18"), b"CW0e18\n")
                self.assertEqual(poll(controller, selected), 0xA7)
                self.assertEqual(controller.handle(b"CW0E14"), b"CW0e14\n")
                self.assertEqual(poll(controller, selected), 0xA6)
                self.assertEqual(poll(controller, selected), 0xA7)
                self.assertEqual(controller.telemetry[state], 0x52)

    def test_ignored_then_delayed_off_counts_only_successful_cr00_replies(self):
        for profile, state, selected in LAYOUTS:
            with self.subTest(profile=profile):
                faults = SimulationFaults(
                    ignore_remote_buttons=1, remote_button_delay_polls=2, off_cooldown_polls=3
                )
                controller = SimulatedController(
                    profile, allow_writes=True, telemetry={state: 0xC3, selected: 5},
                    faults=faults,
                )
                self.assertEqual(controller.handle(b"CW0E11"), b"CW0e11\n")
                self.assertEqual([poll(controller, state) for _ in range(4)], [0xC3] * 4)
                self.assertEqual(controller.handle(b"CW0E11"), b"CW0e11\n")
                controller.handle(b"CR08")
                controller.handle(b"AR00")
                faults.drop_reads.add(("C", 0))
                self.assertEqual(controller.handle(b"CR00"), b"")
                faults.drop_reads.clear()
                self.assertEqual(
                    [poll(controller, state) for _ in range(7)],
                    [0xC3, 0xC3, 0x10, 0x10, 0x10, 0x20, 0x20],
                )
                self.assertEqual(controller.telemetry[selected], 5)
                if profile == "fw202-format04":
                    self.assertEqual(controller.telemetry[0x09], 0x07)
                    self.assertEqual(controller.telemetry[0x0A], 0)

    def test_immediate_cooldown_repeated_off_and_already_off(self):
        for profile, state, _ in LAYOUTS:
            with self.subTest(profile=profile):
                controller = SimulatedController(
                    profile, allow_writes=True, telemetry={state: 0x30},
                    faults=SimulationFaults(off_cooldown_polls=2),
                )
                expected = f"CW0e11\nT{state:02x}10\n".encode("ascii")
                self.assertEqual(controller.handle(b"CW0E11"), expected)
                self.assertEqual(poll(controller, state), 0x10)
                controller.handle(b"CW0E11")
                self.assertEqual(poll(controller, state), 0x10)
                self.assertEqual(poll(controller, state), 0x20)
                controller.handle(b"CW0E11")
                self.assertEqual(poll(controller, state), 0x20)

    def test_on_during_cooldown_does_not_cancel_pending_off(self):
        controller = SimulatedController(
            allow_writes=True, faults=SimulationFaults(off_cooldown_polls=2)
        )
        controller.handle(b"CW0E11")
        self.assertEqual(poll(controller, 0x09), 0x10)
        controller.handle(b"CW0E12")
        self.assertEqual([poll(controller, 0x09) for _ in range(3)], [0x10, 0x20, 0x20])

    def test_blocked_writes_cannot_schedule_later_changes(self):
        controller = SimulatedController(faults=SimulationFaults(remote_button_delay_polls=1))
        self.assertEqual(controller.handle(b"CW0E11"), b"IWRITE-BLOCKED\n")
        self.assertEqual([poll(controller, 0x09) for _ in range(3)], [0x43] * 3)
        self.assertEqual(controller.command_values, {})
