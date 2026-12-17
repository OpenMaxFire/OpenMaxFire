"""Exercise PIC14 remote-button dispatch separately from selection arithmetic.

The serial test stops at the handler exit. Only the arithmetic test enters
the calculation directly. Neither proves that a physical stove acted.
"""

from pathlib import Path
import unittest

from openmaxfire import MonitorState, PROFILES, RemoteButton
from openmaxfire.protocol import encode_remote_button, parse_response_line
from tools.firmware_pipeline import CW_EXIT_PC, CW_HANDLER_MATRIX, STATE_DISPATCH_PC, parse_ihex
from tools.pic14_emulator import (
    APPLICATION_SPECS,
    PIC16F877A,
    execute_request,
    execute_silent_write,
    execute_telemetry_slot,
    requested_telemetry_line,
    synthetic_controller_eeprom,
)


FIRMWARE = Path(__file__).resolve().parents[1] / "reverse-engineering" / "firmware"
IMAGES = {version: (FIRMWARE / path, fmt) for version, path, fmt in APPLICATION_SPECS}
BUTTON_REQUESTS = {
    RemoteButton.OFF: b"CW0E11",
    RemoteButton.ON: b"CW0E12",
    RemoteButton.UP: b"CW0E14",
    RemoteButton.DOWN: b"CW0E18",
}
# Word addresses at entry, after arithmetic, then after comparison with RAM 4C.
# The last three values identify button RAM, selection RAM and telemetry slot.
ROUTINES = {
    "2.02": (0x0137, 0x0147, 0x0157, 0x51, 0x5C, 0x0B),
    "2.06": (0x0107, 0x0116, 0x0125, 0x52, 0x5D, 0x14),
    "2.70": (0x00ED, 0x00FC, 0x010B, 0x52, 0x5D, 0x14),
    "2.71": (0x00ED, 0x00FC, 0x010B, 0x52, 0x5D, 0x14),
}
EXPECTED_LEVELS = {
    RemoteButton.UP: (2, 3, 4, 5, 6, 7, 8, 8),
    RemoteButton.DOWN: (1, 1, 2, 3, 4, 5, 6, 7),
}


class RemoteDispatchTests(unittest.TestCase):
    def dispatch(self, cpu, version, button, *, previous=0):
        entry, _, _, buttons, selection, _ = ROUTINES[version]
        arithmetic_hits = cpu.pc_hits[entry]
        request = encode_remote_button(button)
        self.assertEqual(request, BUTTON_REQUESTS[button])
        result = execute_silent_write(
            cpu, request, step_limit=20_000,
            handler_pc=CW_HANDLER_MATRIX[version][0x0E], exit_pc=CW_EXIT_PC[version],
        )
        self.assertIsNone(result.error)
        self.assertTrue(result.handler_seen)
        self.assertTrue(result.exit_seen)
        self.assertEqual(result.response, b"")
        self.assertEqual(cpu.pc_hits[entry], arithmetic_hits)
        self.assertIn((buttons, previous, int(button)), result.net_changes)
        if previous == 0:
            self.assertIn((selection, 0, 0x80), result.net_changes)
        self.assertEqual(cpu.ram[selection], 0x80)  # Flag set, selection still 1.
        self.assertFalse(result.eeprom_changes)

    def test_all_four_buttons_through_the_emulated_uart(self):
        for version in ROUTINES:
            image, fmt = IMAGES[version]
            booted = PIC16F877A(
                parse_ihex(image.read_bytes()), data_eeprom=synthetic_controller_eeprom(fmt)
            )
            booted.run(250_000, until=lambda pic: pic.pc == STATE_DISPATCH_PC[version])
            self.assertEqual(booted.pc, STATE_DISPATCH_PC[version])
            if version == "2.02":
                # See the 2.02 startup limitation in tools/pic14_emulator.py.
                booted.ram[0x4C] = 0x20
            for button in BUTTON_REQUESTS:
                with self.subTest(version=version, button=button.name):
                    cpu = booted.clone()
                    self.dispatch(cpu, version, button)
                    if button is RemoteButton.UP:
                        # Fork at the silent exit to exercise two possible next requests.
                        reader = cpu.clone()
                        probe = execute_request(reader, b"CR01", step_limit=20_000)
                        self.assertIsNone(probe.error)
                        self.assertEqual(probe.response, b"CR0100\n")
                        self.assertEqual(reader.ram[ROUTINES[version][3]], RemoteButton.UP)
                        self.dispatch(cpu, version, RemoteButton.DOWN, previous=RemoteButton.UP)


class SelectionFirmwareTests(unittest.TestCase):
    def test_one_step_and_limits_through_real_selection_senders(self):
        profiles = {profile.firmware_version: profile for profile in PROFILES}
        for version, routine in ROUTINES.items():
            entry, after_step, after_compare, buttons, selection, index = routine
            image, _ = IMAGES[version]
            initial = PIC16F877A(parse_ihex(image.read_bytes()))
            for button, levels in EXPECTED_LEVELS.items():
                for start, expected in enumerate(levels, 1):
                    with self.subTest(version=version, button=button.name, level=start):
                        cpu = initial.clone()
                        cpu.pc = entry
                        cpu.ram[buttons] = button
                        cpu.ram[0x4C] = 0x43  # Hold operating level at 4.
                        cpu.ram[selection] = 0x80 | (start - 1)

                        cpu.run(32, until=lambda pic: pic.pc == after_step)
                        self.assertEqual(cpu.pc, after_step)
                        code = expected - 1
                        self.assertEqual(cpu.ram[selection], 0x80 | code)

                        # With bit 4 initially clear the comparison sets it on mismatch.
                        cpu.run(32, until=lambda pic: pic.pc == after_compare)
                        self.assertEqual(cpu.pc, after_compare)
                        flags = 0x80 if expected == 4 else 0x90
                        self.assertEqual(cpu.ram[selection], flags | code)
                        self.assertEqual(cpu.ram[0x4C], 0x43)

                        sent = execute_telemetry_slot(cpu, version, index)
                        self.assertIsNone(sent.error)
                        self.assertTrue(sent.sender_seen)
                        line = requested_telemetry_line(sent.response, index)
                        state = MonitorState(profile=profiles[version])
                        state.observe(parse_response_line(line), monotonic_ns=0)
                        view = state.typed_snapshot(now_monotonic_ns=0)
                        wire_value = code if index == 0x0B else flags | code
                        self.assertEqual(view.telemetry_bytes[index], wire_value)
                        self.assertEqual(view.target_heat_level, expected)
                        self.assertIsNone(view.current_heat_level)
