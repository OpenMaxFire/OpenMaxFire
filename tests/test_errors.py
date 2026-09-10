import unittest

import openmaxfire
from openmaxfire.errors import (
    CapabilityUnavailableError,
    LoaderUnavailableError,
    OpenMaxFireError,
    UnsupportedControllerError,
    UnsupportedFirmwareError,
)


class ErrorTaxonomyTests(unittest.TestCase):
    def test_public_errors_share_one_catchable_base(self):
        self.assertTrue(issubclass(CapabilityUnavailableError, OpenMaxFireError))
        self.assertTrue(issubclass(LoaderUnavailableError, CapabilityUnavailableError))
        self.assertTrue(issubclass(UnsupportedControllerError, OpenMaxFireError))
        self.assertTrue(
            issubclass(UnsupportedFirmwareError, UnsupportedControllerError)
        )
        self.assertIs(openmaxfire.OpenMaxFireError, OpenMaxFireError)
        self.assertIs(openmaxfire.UnsupportedFirmwareError, UnsupportedFirmwareError)


if __name__ == "__main__":
    unittest.main()
