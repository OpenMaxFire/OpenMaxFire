import unittest

import openmaxfire
from openmaxfire.client import StoveIdentity
from openmaxfire.compatibility import (
    FIRMWARE_ISSUE_URL,
    PROJECT_CONTACT_EMAIL,
    PROJECT_URL,
    ControllerSupportStatus,
    assess_controller_support,
    firmware_version_is_known_unsupported,
    require_supported_profile,
)
from openmaxfire.errors import UnsupportedControllerError, UnsupportedFirmwareError


class ControllerCompatibilityTests(unittest.TestCase):
    def test_identity_fields_are_strict_bytes(self):
        for value in (-1, 0x100, True, "02"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    StoveIdentity(value, 4, 2, 2, 0, 0)

    def test_exact_profile_is_supported(self):
        identity = StoveIdentity(0, 4, 2, 2, 0, 0)
        decision = assess_controller_support(identity)
        self.assertEqual(decision.status, ControllerSupportStatus.SUPPORTED)
        self.assertEqual(require_supported_profile(identity).key, "fw202-format04")
        self.assertIs(openmaxfire.assess_controller_support, assess_controller_support)

    def test_273_is_known_unsupported_with_contact_and_project_guidance(self):
        identity = StoveIdentity(0, 7, 2, 0x73, 0, 0)
        decision = assess_controller_support(identity)
        self.assertEqual(
            decision.status, ControllerSupportStatus.KNOWN_UNSUPPORTED
        )
        self.assertEqual(decision.code, "firmware_2_73_not_preserved")
        self.assertEqual(decision.contact_email, PROJECT_CONTACT_EMAIL)
        self.assertEqual(decision.project_url, PROJECT_URL)
        self.assertIn(PROJECT_CONTACT_EMAIL, decision.message)
        self.assertIn(PROJECT_URL, decision.message)
        self.assertIn(FIRMWARE_ISSUE_URL, decision.message)
        with self.assertRaises(UnsupportedFirmwareError):
            require_supported_profile(identity)

    def test_every_other_unknown_identity_has_the_same_recovery_guidance(self):
        identity = StoveIdentity(0, 7, 9, 0x99, 0xAA, 0x55)
        decision = assess_controller_support(identity)
        self.assertEqual(decision.status, ControllerSupportStatus.UNSUPPORTED)
        self.assertEqual(decision.code, "no_exact_profile")
        self.assertIn(PROJECT_CONTACT_EMAIL, decision.message)
        self.assertIn(PROJECT_URL, decision.message)
        self.assertIn(FIRMWARE_ISSUE_URL, decision.message)
        with self.assertRaises(UnsupportedControllerError) as raised:
            require_supported_profile(identity)
        self.assertNotIsInstance(raised.exception, UnsupportedFirmwareError)

    def test_known_unsupported_version_parser_is_exact(self):
        self.assertTrue(firmware_version_is_known_unsupported("2.73"))
        self.assertTrue(firmware_version_is_known_unsupported("02.73"))
        for value in ("2.71", "2.73.00.00", "2.730", None):
            with self.subTest(value=value):
                self.assertFalse(firmware_version_is_known_unsupported(value))


if __name__ == "__main__":
    unittest.main()
