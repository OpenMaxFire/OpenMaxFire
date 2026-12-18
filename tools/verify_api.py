"""Run the non-flashing OpenMaxFire regression suite and installed public examples.

Use python -m tools.verify_api from a checkout with the package installed.
Serial integration uses a Linux kernel virtual port only. The existing general
suite remains separate. It also covers programming and preservation tools.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import openmaxfire as api


ROOT = Path(__file__).resolve().parents[1]
# Keep parser refusal and command isolation tests. Exclude programming tools,
# flashing sessions, loader execution, PICkit, and firmware image composition.
EXCLUDED_MODULES = {
    "test_bench_write_test", "test_bench_readback",
    "test_cli_flash_safety_lock", "test_firmware", "test_firmware_catalog",
    "test_firmware_pipeline", "test_flash_audit_safety", "test_flash_session_analyzer",
    "test_flashing", "test_loader", "test_manual_flash", "test_offline_flash_tool",
    "test_pickit_composition", "test_pickit_recovery_builder", "test_preservation",
    "test_runtime_safety", "test_stock_bootloader", "test_pic14_flash",
    "test_omf_images", "test_omf_loader", "test_omf_protocol", "test_omf_timing",
}
EXCLUDED_TESTS = {
    "test_real_pickit_loader_executes_identify_path",
    "test_recovered_202_pickit_loader_executes_identify_path",
    "test_loader_ea_ed_rehearsal_returns_eb_e4_without_eeprom_write",
    "test_all_derived_pickit_images_boot_and_answer_cr00",
    "test_full_flash_results_are_explicitly_simulation_only",
}


def _cases(item):
    if isinstance(item, unittest.TestSuite):
        for child in item:
            yield from _cases(child)
    elif item.id().split(".")[-1] not in EXCLUDED_TESTS:
        yield item


def suite():
    tests = unittest.TestSuite()
    loader = unittest.TestLoader()
    for path in sorted((ROOT / "tests").glob("test_*.py")):
        if path.stem not in EXCLUDED_MODULES:
            tests.addTests(_cases(loader.discover(str(path.parent), pattern=path.name)))
    if loader.errors:
        raise RuntimeError("\n".join(loader.errors))
    if not tests.countTestCases():
        raise RuntimeError("no tests discovered")
    return tests


def run_examples():
    count = 0
    with TemporaryDirectory(prefix="OpenMaxFire checks ") as temporary:
        examples = (
            "replay_checkout", "replay_configuration", "replay_control", "replay_telemetry",
            "simulate_checkout", "simulate_configuration", "simulate_control", "simulate_diagnostics",
        )
        for example in examples:
            path = ROOT / "examples" / f"{example}.py"
            simulations = path.name.startswith("simulate_")
            for profile in api.PROFILES if simulations else (None,):
                args = ["--profile", profile.key] if profile else []
                if path.name == "simulate_configuration.py":
                    args += ["--directory", temporary, "--json"]
                elif path.name in ("simulate_control.py", "replay_configuration.py", "replay_checkout.py"):
                    args.append("--json")
                output = subprocess.run(
                    [sys.executable, str(path), *args], cwd=ROOT, check=True,
                    env={**os.environ, "PYTHONIOENCODING": "utf-8"}, stdout=subprocess.PIPE,
                    timeout=180, encoding="utf-8",
                ).stdout
                if not output.strip():
                    raise RuntimeError(f"empty example output from {path.name}")
                if "--json" in args or path.name in ("simulate_checkout.py", "simulate_diagnostics.py"):
                    json.dumps(json.loads(output), allow_nan=False)
                count += 1
                print("PASS", path.name, profile.key if profile else "recording", flush=True)
    if not count:
        raise RuntimeError("no examples discovered")
    print(f"Passed {count} example runs", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--tests-only", action="store_true")
    mode.add_argument("--examples-only", action="store_true")
    args = parser.parse_args()
    print(sys.version, sys.platform, api.__version__, api.__file__, flush=True)
    if not args.examples_only:
        result = unittest.TextTestRunner(verbosity=2).run(suite())
        if not result.wasSuccessful():
            return 1
    if not args.tests_only:
        run_examples()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
