"""Compare the Python presets with isolated BixCheck x86 arithmetic.

The reference comes from tools/verify_calculator.py. Normal tests use only
the saved values and digests, so neither Windows nor Unicorn is required.
"""

import hashlib
from itertools import product
import json
from pathlib import Path
import unittest

from openmaxfire import ConfigurationImage, PROFILES_BY_KEY, configuration_schema
from openmaxfire.calibration import CalibrationSelection, calculate_fuel_preset


FIXTURE = Path(__file__).parent / "fixtures" / "vendor-calculator.json"
BUILDS = {
    "5.0.21": "fw206-format05",
    "5.5.00": "fw270-format07",
    "5.5.01": "fw271-format07",
}


class VendorCalculatorTests(unittest.TestCase):
    def test_every_selector_combination_in_both_banks(self):
        reference = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual(reference.keys(), BUILDS.keys())
        for version, key in BUILDS.items():
            profile = PROFILES_BY_KEY[key]
            raw = bytes((0, 0, profile.data_format)) + b"\xff" * 253
            source = ConfigurationImage(raw).with_checksum()
            schema = configuration_schema(profile.data_format)
            for bank in "AB":
                # Vendor edit indices follow byte address, then bit mask. 5.0.21
                # leaves B's thermostat (A9A) outside its 35-element output loop.
                fields = sorted(
                    (
                        field for field in schema.fields
                        if field.name.startswith(f"fuel_{bank.lower()}.")
                        and not (version == "5.0.21" and field.address == 0x9A)
                    ),
                    key=lambda field: (field.address, field.mask),
                )
                names = [field.name for field in fields]
                rows = {}
                for args in product(range(2), range(3), range(5), range(2), range(2)):
                    selector = "".join(map(str, args))
                    with self.subTest(version=version, bank=bank, selector=selector):
                        preview = calculate_fuel_preset(
                            source, profile, bank, CalibrationSelection(*args)
                        )
                        self.assertEqual(preview.bixcheck_version, version)
                        self.assertEqual(preview.values.keys(), set(names))
                        row = [int(preview.values[name]) for name in names]
                        rows[selector] = row
                        if selector in reference[version]["samples"]:
                            self.assertEqual(row, reference[version]["samples"][selector])
                        image = preview.configuration
                        self.assertTrue(image.checksum_valid)
                        self.assertEqual([int(f.decode(image.raw)) for f in fields], row)
                        if version == "5.0.21":
                            self.assertEqual(image.raw[0x9A], source.raw[0x9A])
                # The two emulated banks produced identical values at distinct edit indices.
                payload = json.dumps(rows, separators=(",", ":"), sort_keys=True).encode("ascii")
                self.assertEqual(
                    hashlib.sha256(payload).hexdigest(), reference[version]["sha256"],
                    (version, bank),
                )
