"""Offline end-to-end exercises with independently chosen operator and signal fixtures."""

import json
from pathlib import Path
import runpy
import unittest
from dataclasses import replace

from openmaxfire import (
    PROFILES, AuditTrail, CheckoutOutcome, ControllerSession, ReadOnlyCheckoutRunner,
)


class CheckoutIntegration(unittest.TestCase):
    def test_synthetic_complete_run_every_profile(self):
        example = Path(__file__).parents[1] / "examples" / "simulate_checkout.py"
        simulate = runpy.run_path(str(example))["simulate"]
        for profile in PROFILES:
            with self.subTest(profile=profile.key):
                result = simulate(profile.key)
                self.assertEqual(result.source, "synthetic")
                self.assertEqual(result.counts["executed"], 45)
                self.assertEqual(result.counts["fail"], 0)
                unresolved = [r.test_number for r in result.results
                              if r.outcome is CheckoutOutcome.INDETERMINATE]
                if profile.data_format == 4:
                    self.assertEqual(unresolved, [*range(26, 32), *range(38, 46)])
                    self.assertFalse(result.passed)
                else:
                    self.assertEqual(unresolved, [])
                    self.assertTrue(result.passed)
                json.dumps(result.to_dict(), allow_nan=False)

    def test_preexisting_button_reply_cannot_validate_fresh_press(self):
        for audit in (None, AuditTrail()):
            with ControllerSession.simulated(audit=audit) as session:
                wire = session.client.transport
                sim = wire.transport if audit else wire
                sim.controller.registers["C", 1] = 2
                session.client.read_register(1)
                sim.controller.registers["C", 1] = 0
                runner = ReadOnlyCheckoutRunner(session)
                row = runner.run_test(5)
                self.assertEqual(row.outcome, CheckoutOutcome.FAIL)
                self.assertEqual(row.observations["CR01"], "00")
                self.assertFalse(sim.incoming)
                session.connection = replace(session.connection, simulated=False)
                with self.assertRaises(ValueError):
                    runner.report([row])
