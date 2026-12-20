"""Check the published evidence against the current OpenMaxFire field definitions."""
import os
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]


class EepromEvidenceTests(unittest.TestCase):
    def test_field_map_and_manifest_match(self):
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "src"), str(ROOT), env.get("PYTHONPATH", "")])
        result = subprocess.run(
            [sys.executable, "-B", "reverse-engineering/eeprom/index.py", "--check"],
            cwd=ROOT, env=env, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
