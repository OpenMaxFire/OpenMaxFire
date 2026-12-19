"""The optional application marker probe uses only two ordinary C-space reads."""

import json
import unittest
from unittest.mock import Mock

from openmaxfire.client import MaxFireClient
from openmaxfire.firmware_patch import detect_firmware_patch
from openmaxfire.profiles import PROFILES
from openmaxfire.protocol import AddressedResponse
from openmaxfire.session import ControllerSession
from openmaxfire.simulator import SimulatedController, SimulatedTransport, SimulationFaults


class FirmwarePatchTests(unittest.TestCase):
    def test_probe_is_explicit_read_only_and_does_not_replace_identity(self):
        for profile in PROFILES:
            with self.subTest(profile=profile.key), ControllerSession.simulated(profile) as session:
                client = session.client
                transport = client.transport
                identity = session.identity
                self.assertEqual(transport.writes,
                                 [b"CR00", b"CR08", b"CR0B", b"CR0C", b"CR0D", b"CR0E"])
                stock = detect_firmware_patch(client)
                self.assertEqual(stock["status"], "absent")
                self.assertIsNone(stock["version"])
                self.assertEqual(stock["marker"], [0, 0])
                transport.controller.registers.update({("C", 0xF0): 0x4F, ("C", 0xF1): 0xA1})
                patched = detect_firmware_patch(client)
                self.assertEqual(patched, {
                    "status": "detected", "version": 1, "marker": [0x4F, 0xA1],
                    "message": "OpenMaxFire patch v1 detected",
                })
                self.assertEqual(json.loads(json.dumps(patched)), patched)
                self.assertEqual(transport.writes[6:], [b"CRF0", b"CRF1"] * 2)
                self.assertFalse(transport.controller.command_values)
                self.assertIs(session.identity, identity)
                self.assertEqual(session.refresh_identity(), identity)

    def test_invalid_markers_and_future_versions_are_not_v1(self):
        for signature, tag in [(0x00, 0xA1), (0x4F, 0), (0xFF, 0xFF), (0x4F, 0xA0),
                               (0x4F, 0xB1), (0x4F, 0xA2), (0x4F, 0xAF)]:
            with self.subTest(signature=signature, tag=tag):
                controller = SimulatedController(controller_registers={0xF0: signature, 0xF1: tag})
                result = detect_firmware_patch(MaxFireClient(SimulatedTransport(controller)))
                self.assertEqual(result["marker"], [signature, tag])
                if tag in (0xA2, 0xAF):
                    self.assertEqual(result["status"], "unrecognized")
                    self.assertEqual(result["version"], tag & 0x0F)
                else:
                    self.assertEqual(result["status"], "unknown")
                    self.assertIsNone(result["version"])

    def test_timeout_and_transport_error_do_not_look_like_an_absent_marker(self):
        for faults, status, marker in [
            (SimulationFaults(drop_reads={("C", 0xF0)}), "timeout", [None, None]),
            (SimulationFaults(drop_reads={("C", 0xF1)}), "timeout", [0, None]),
            (SimulationFaults(disconnect_after_requests=1), "error", [0, None]),
        ]:
            with self.subTest(faults=faults):
                transport = SimulatedTransport(SimulatedController(faults=faults))
                result = detect_firmware_patch(MaxFireClient(transport))
                self.assertEqual(result["status"], status)
                self.assertEqual(result["marker"], marker)
                self.assertIsNone(result["version"])
                self.assertIn("unknown", result["message"])
                self.assertEqual(transport.writes, [b"CRF0"] if marker[0] is None else [b"CRF0", b"CRF1"])

    def test_invalid_or_missing_reply_is_unknown(self):
        for reply in [None, AddressedResponse("C", "R", 0xF0, 0x14F, b""),
                      AddressedResponse("C", "W", 0xF0, 0x4F, b"")]:
            with self.subTest(reply=reply):
                client = Mock(spec=MaxFireClient)
                client.query_register.return_value = reply
                result = detect_firmware_patch(client)
                self.assertEqual(result["status"], "unknown")
                self.assertEqual(result["marker"], [None, None])
                self.assertIsNone(result["version"])
