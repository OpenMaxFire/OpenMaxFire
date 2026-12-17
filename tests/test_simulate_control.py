"""The public demonstration must keep shutdown, selection and no-ops separate."""

import json
from pathlib import Path
import runpy
import unittest

from openmaxfire import ControlOutcome, PROFILES


class ControlExampleTests(unittest.TestCase):
    def test_scenarios_and_exact_transmissions(self):
        example = Path(__file__).parents[1] / "examples" / "simulate_control.py"
        simulate = runpy.run_path(str(example))["simulate"]
        for profile in PROFILES:
            with self.subTest(profile=profile.key):
                rows = simulate(profile.key)
                expected = (
                    (ControlOutcome.VERIFIED, "prefill", 4, (b"CW0E12",)),
                    (ControlOutcome.ALREADY_SATISFIED, "prefill", 4, ()),
                    (ControlOutcome.VERIFIED, "prefill", 5, (b"CW0E14",)),
                    (ControlOutcome.VERIFIED, "prefill", 4, (b"CW0E18",)),
                    (ControlOutcome.VERIFIED, "prefill", 7, (b"CW0E14",) * 3),
                    (ControlOutcome.ALREADY_SATISFIED, "prefill", 7, ()),
                    (ControlOutcome.ACCEPTED, "cooldown", 7, (b"CW0E11",)),
                    (ControlOutcome.ACCEPTED, "cooldown", 7, ()),
                    (ControlOutcome.ALREADY_SATISFIED, "off", 7, ()),
                    (ControlOutcome.TIMED_OUT, "prefill", 4, (b"CW0E11",)),
                )
                self.assertEqual(len(rows), len(expected))
                for result, (outcome, phase, selection, requests) in zip(rows.values(), expected):
                    self.assertIs(result.outcome, outcome)
                    self.assertEqual(result.after.operating_state.phase, phase)
                    self.assertEqual(result.after.target_heat_level, selection)
                    self.assertIsNone(result.after.current_heat_level)
                    self.assertEqual(result.requests, requests)
                    json.dumps(result.to_dict(), allow_nan=False)
