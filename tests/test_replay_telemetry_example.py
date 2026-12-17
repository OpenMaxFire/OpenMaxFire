"""Exercise the public example against preserved physical traffic."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import runpy
import unittest


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "replay_telemetry.py"


class ReplayTelemetryExampleTests(unittest.TestCase):
    def test_recorded_sessions(self):
        with redirect_stdout(StringIO()) as output:
            runpy.run_path(str(EXAMPLE), run_name="__main__")
        _, control, fault, prefill, cooldown = output.getvalue().strip().split("\n\n")

        self.assertIn("firmware=2.02  format=04", control)
        self.assertLess(control.index("state=Off"), control.index("state=Prefill"))
        self.assertLess(control.index("target=2"), control.rindex("target=1"))
        self.assertIn("current=unknown", control)
        self.assertNotIn("current=2", control)
        self.assertIn("alarm=recent lights 1, 2", control)

        # The light was already flashing. Dark frames must not report a clear.
        self.assertIn("firmware=2.02  format=04", fault)
        self.assertIn("alarm=recent lights 8 (matches Feeder-wheel failure)", fault)
        self.assertEqual(fault.count("alarm="), 1)

        self.assertIn("firmware=2.06  format=05  state=Prefill", prefill)
        self.assertIn("alarm=T13 0x00", prefill)
        self.assertIn("target=1", prefill)
        self.assertNotIn("lights", prefill)
        self.assertIn("firmware=2.06  format=05  state=Cooldown", cooldown)
        gap = cooldown.index("state=unknown  target=unknown  alarm=unknown")
        self.assertLess(cooldown.index("state=Cooldown"), gap)
        self.assertLess(gap, cooldown.index("state=Off"))
        self.assertIn("2026-08-30T23:41:54.722898+00:00  state=Off", cooldown)

    def test_format_only_capture_cannot_identify_firmware(self):
        example = runpy.run_path(str(EXAMPLE))
        capture = ROOT / "research/live/2026-08-22-fw202-format04/captures/CR08.jsonl"
        with redirect_stdout(StringIO()) as output:
            example["report"](capture)
        self.assertIn("No confirmed controller identity", output.getvalue())
        self.assertNotIn("firmware=", output.getvalue())
