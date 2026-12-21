"""Check the published evidence against the current OpenMaxFire field definitions."""

import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class EepromEvidenceTests(unittest.TestCase):
    def test_field_map_and_manifest_match(self):
        self.check_audit("index.py")

    def test_operating_selectors_match_emulator_addresses(self):
        self.check_audit("references/references.py")

    def check_audit(self, script):
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "src"), str(ROOT), env.get("PYTHONPATH", "")])
        result = subprocess.run(
            [sys.executable, "-B", f"reverse-engineering/eeprom/{script}", "--check"],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
