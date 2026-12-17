"""Exercise the public normal-control boundary on in-memory transports only."""

import unittest
from unittest.mock import patch

from openmaxfire import (
    PROFILES,
    AuditTrail,
    ControlOutcome,
    ControllerSession,
    SimulatedController,
    execute_control,
)
from openmaxfire.errors import CapabilityUnavailableError, SafetyInterlockError
from openmaxfire.simulator import SimulatedTransport
from openmaxfire.transport import RecordingTransport


UP = b"CW0E14"
DOWN = b"CW0E18"
UNKNOWN = ControlOutcome.INDETERMINATE


def slots(profile):
    return (0x0C, 0x0B) if profile.data_format == 4 else (0x09, 0x14)


def fixture(profile, *, off=False, writable=True):
    state, selection = slots(profile)
    active = 0x30 if profile.data_format == 4 else 0x43
    return SimulatedController(
        profile, allow_writes=writable, telemetry={state: 0x20 if off else active, selection: 3}
    )


def writes(transport):
    """Include every attempted packet other than a register read."""
    return tuple(p for p in transport.writes if len(p) != 4 or p[1:2] != b"R")


def after_button(device, callback):
    """Change the fixture after the controller handled a press, before verification."""
    handle = device.handle
    count = 0

    def respond(packet):
        nonlocal count
        response = handle(packet)
        if packet.startswith(b"CW0E"):
            count += 1
            callback(count)
        return response

    return patch.object(device, "handle", side_effect=respond)


class PretendSimulator:
    """A foreign transport with a misleading tag and a working memory backend."""

    simulation_only = True

    def __init__(self, backend):
        self.controller = backend.controller
        self.read = backend.read
        self.read_available = backend.read_available
        self.write = backend.write
        self.close = backend.close


class ControlBoundaries(unittest.TestCase):
    def test_confirmed_presses_have_exact_write_and_audit_evidence(self):
        for profile in PROFILES:
            for action, target, expected in (
                ("on", None, (b"CW0E12",)),
                ("off", None, (b"CW0E11",)),
                ("up", None, (UP,)),
                ("down", None, (DOWN,)),
                ("set_level", 6, (UP, UP)),
                ("set_level", 2, (DOWN, DOWN)),
            ):
                with self.subTest(profile=profile.key, action=action, target=target):
                    device = fixture(profile, off=action == "on")
                    audit = AuditTrail()
                    with ControllerSession.simulated(controller=device, audit=audit) as session:
                        endpoint = session.client.transport.transport
                        result = execute_control(
                            session, action, target_level=target, authorize=True,
                            minimum_interval=0,
                        )
                    self.assertIs(result.outcome, ControlOutcome.VERIFIED)
                    self.assertEqual(result.requests, expected)
                    self.assertEqual(writes(endpoint), expected)
                    self.assertGreater(result.audit_span.event_count, 0)
                    sent = tuple(
                        e.data for e in audit.events if e.direction == "tx" and e.data[1:2] == b"W"
                    )
                    self.assertEqual(sent, expected)
                    if target is not None:
                        self.assertEqual(result.after.target_heat_level, target)

    def test_off_when_already_off_sends_nothing(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key):
                with ControllerSession.simulated(controller=fixture(profile, off=True)) as session:
                    result = execute_control(session, "off", authorize=True)
                    self.assertIs(result.outcome, ControlOutcome.ALREADY_SATISFIED)
                    self.assertEqual(result.requests, ())
                    self.assertEqual(writes(session.client.transport), ())

    def test_authorization_must_be_literal_true(self):
        for profile in PROFILES:
            for invalid in (None, False, 0, 1, "yes", object()):
                with self.subTest(profile=profile.key, authorization=invalid):
                    with ControllerSession.simulated(controller=fixture(profile)) as session:
                        with self.assertRaises(PermissionError):
                            execute_control(session, "up", authorize=invalid, minimum_interval=0)
                        self.assertEqual(writes(session.client.transport), ())

    def test_disabled_writes_or_initial_open_switch_stop_before_any_press(self):
        for profile in PROFILES:
            for writable, switch in ((False, 0), (True, 0x20), (True, 0x40)):
                with self.subTest(profile=profile.key, writable=writable, switch=switch):
                    device = fixture(profile, writable=writable)
                    device.registers["C", 2] = switch
                    with ControllerSession.simulated(controller=device) as session:
                        with self.assertRaises(SafetyInterlockError):
                            execute_control(session, "up", authorize=True, minimum_interval=0)
                        self.assertEqual(writes(session.client.transport), ())

    def test_session_flag_or_recorder_cannot_turn_foreign_transport_into_simulator(self):
        for profile in PROFILES:
            for wrapped in (False, True):
                with self.subTest(profile=profile.key, wrapped=wrapped):
                    with ControllerSession.simulated(controller=fixture(profile)) as session:
                        backend = session.client.transport
                        fake = PretendSimulator(backend)
                        session.client.transport = (
                            RecordingTransport(fake, AuditTrail()) if wrapped else fake
                        )
                        self.assertTrue(session.connection.simulated)
                        with self.assertRaises(CapabilityUnavailableError):
                            execute_control(session, "up", authorize=True, minimum_interval=0)
                        self.assertEqual(writes(backend), ())

    def test_queued_poll_with_closed_door_cannot_mask_a_now_open_door(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key):
                device = fixture(profile)
                with ControllerSession.simulated(controller=device) as session:
                    # Send-only reads leave a whole old poll, including plausible
                    # telemetry, ahead of the next poll's replies.
                    for address in range(15):
                        session.client.read_register(address)
                    self.assertIn(b"CR0200\n", session.client.transport.incoming)
                    device.registers["C", 2] = 0x20
                    with self.assertRaises(SafetyInterlockError):
                        execute_control(session, "up", authorize=True, minimum_interval=0)
                    self.assertEqual(writes(session.client.transport), ())

    def test_current_selection_does_not_refresh_an_old_operating_state(self):
        for profile in PROFILES:
            for target in (4, 6):
                with self.subTest(profile=profile.key, target=target):
                    device = fixture(profile)
                    with ControllerSession.simulated(controller=device) as session:
                        self.assertIsNotNone(session.poll_snapshot().operating_state)
                        del device.telemetry[slots(profile)[0]]
                        result = execute_control(
                            session, "set_level", target_level=target, authorize=True,
                            minimum_interval=0,
                        )
                        self.assertIs(result.outcome, UNKNOWN)
                        self.assertEqual(result.requests, ())
                        self.assertEqual(writes(session.client.transport), ())

    def test_changed_identity_before_a_press_is_indeterminate(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key):
                device = fixture(profile)
                with ControllerSession.simulated(controller=device) as session:
                    device.registers["C", 0x0C] ^= 1
                    result = execute_control(session, "up", authorize=True, minimum_interval=0)
                    self.assertIs(result.outcome, UNKNOWN)
                    self.assertEqual(result.requests, ())
                    self.assertEqual(writes(session.client.transport), ())

    def test_fresh_selection_without_post_write_state_stops_the_sequence(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key):
                device = fixture(profile)

                def remove_state(_count):
                    device.telemetry.pop(slots(profile)[0], None)

                with ControllerSession.simulated(controller=device) as session:
                    with after_button(device, remove_state):
                        result = execute_control(
                            session, "set_level", target_level=6, authorize=True,
                            minimum_interval=0,
                        )
                    self.assertIs(result.outcome, UNKNOWN)
                    self.assertEqual(result.requests, (UP,))
                    self.assertEqual(writes(session.client.transport), (UP,))

    def test_door_opening_after_either_press_invalidates_even_a_matching_final_level(self):
        for profile in PROFILES:
            for stop_at in (1, 2):
                with self.subTest(profile=profile.key, stop_at=stop_at):
                    device = fixture(profile)

                    def open_door(count):
                        if count == stop_at:
                            device.registers["C", 2] = 0x20

                    with ControllerSession.simulated(controller=device) as session:
                        with after_button(device, open_door):
                            result = execute_control(
                                session, "set_level", target_level=6, authorize=True,
                                minimum_interval=0,
                            )
                        self.assertIs(result.outcome, UNKNOWN)
                        self.assertEqual(result.requests, (UP,) * stop_at)
                        self.assertEqual(writes(session.client.transport), (UP,) * stop_at)

    def test_same_profile_replacement_cannot_verify_or_receive_a_following_press(self):
        for profile in PROFILES:
            for swap_transport in (False, True):
                with self.subTest(profile=profile.key, swap_transport=swap_transport):
                    original = fixture(profile)
                    replacement = fixture(profile)
                    replacement.telemetry[slots(profile)[1]] = 4
                    with ControllerSession.simulated(controller=original) as session:
                        endpoint = session.client.transport
                        self.addCleanup(endpoint.close)

                        def swap(_count):
                            if swap_transport:
                                session.client.transport = SimulatedTransport(replacement)
                            else:
                                endpoint.controller = replacement

                        with after_button(original, swap):
                            result = execute_control(
                                session, "set_level", target_level=6, authorize=True,
                                minimum_interval=0,
                            )
                        self.assertIs(result.outcome, UNKNOWN)
                        self.assertEqual(result.requests, (UP,))
                        self.assertEqual(writes(endpoint), (UP,))
                        if swap_transport:
                            self.assertEqual(writes(session.client.transport), ())
                        self.assertFalse(any(r.opcode == "W" for r in replacement.requests))

    def test_matching_echo_and_fresh_selection_without_a_recorded_press_are_insufficient(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key):
                device = fixture(profile)
                selection = slots(profile)[1]
                handle = device.handle

                def respond(packet):
                    if packet == UP:
                        device.telemetry[selection] = 4
                        return f"CW0e14\nT{selection:02x}04\n".encode("ascii")
                    return handle(packet)

                with ControllerSession.simulated(controller=device) as session:
                    with patch.object(device, "handle", side_effect=respond):
                        result = execute_control(
                            session, "set_level", target_level=6, authorize=True,
                            minimum_interval=0,
                        )
                    self.assertIs(result.outcome, UNKNOWN)
                    self.assertEqual(writes(session.client.transport), (UP,))
                    self.assertFalse(any(r.opcode == "W" for r in device.requests))
                    self.assertFalse(device.command_values)

    def test_disconnect_after_first_press_preserves_receipt_and_stops_sequence(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key):
                device = fixture(profile)

                def disconnect(_count):
                    device.faults.disconnect_after_requests = len(device.requests)

                with ControllerSession.simulated(controller=device, audit=AuditTrail()) as session:
                    endpoint = session.client.transport.transport
                    with after_button(device, disconnect):
                        result = execute_control(
                            session, "set_level", target_level=6, authorize=True,
                            minimum_interval=0,
                        )
                    self.assertIs(result.outcome, UNKNOWN)
                    self.assertEqual(result.requests, (UP,))
                    self.assertEqual(writes(endpoint), (UP,))
                    self.assertGreater(result.audit_span.event_count, 0)
