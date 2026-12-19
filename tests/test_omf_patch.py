"""Offline patch invariants. The longer sweep lives in tools.verify_omf_patch."""
from dataclasses import replace
from hashlib import sha256
import json
import shutil
import unittest

from openmaxfire.client import validate_generic_raw_payload
from openmaxfire.errors import SafetyInterlockError
from tools.firmware_pipeline import CW_EXIT_PC
from tools.omf_patch import INTERLOCKS, LAYOUTS, MARKER, MODEL_GATE, SOURCE, assemble, patched_application
from tools.omf_patch_fixture import Reading, instrument, qualified
from tools.omf_patch_sensors import observe_cold
from tools.omf_protocol import ROWS, pack_application
from tools.omf_reachability import reachable
from tools.verify_omf_loader import CASES, FORMATS, application, check_application, expected_flash, new_cpu
from tools.verify_omf_patch import _cold, _fork, _REQUEST, _run_guard, _start, identify, verify_denials


class PatchSafetyTests(unittest.TestCase):
    def test_no_live_command(self):
        for request in (_REQUEST, b"CW0FC4"):
            with self.assertRaises(SafetyInterlockError):
                validate_generic_raw_payload(request)

    def test_no_nearest_firmware_or_unknown_history(self):
        for case in (("factory", "2.02"), ("5215", "2.73"), ("unknown", "2.71")):
            with self.assertRaises(ValueError):
                patched_application(case)

    def test_model_needs_consecutive_fresh_cold_proof(self):
        history = tuple(Reading(i, True, True, True, 5, 21, True) for i in range(1, 5))
        self.assertTrue(qualified(history, 4))
        self.assertFalse(qualified(history, 5))
        self.assertFalse(qualified(history[1:], 4))
        for k, v in dict(fresh_adc=False, fresh_tach=False, off_idle=False,
                         points=0, board=0, tick=0, cold_reference=False).items():
            for pos in range(4):
                bad = replace(history[pos], **{k: v})
                self.assertFalse(qualified((*history[:pos], bad, *history[pos+1:]), 4), k)

    def test_candidate_ranges_excluded_by_stock_flow(self):
        for case in CASES:
            live = reachable(application(case))
            self.assertFalse(live.intersection(range(MARKER, 0x1800)))
            self.assertFalse(live.intersection(range(INTERLOCKS, 0x1E80)))
            if case[1] == "2.02":
                self.assertFalse(live.intersection(range(LAYOUTS[case[1]].handler, MARKER)))

    def test_recorded_sweep_matches_source_and_corpus(self):
        report = json.loads(SOURCE.with_name("verification.json").read_text())
        self.assertEqual(report["guard_asm_sha256"], sha256(SOURCE.read_bytes()).hexdigest())
        self.assertEqual([(c["lineage"], c["firmware"]) for c in report["cases"]], CASES)
        self.assertEqual(report["transfer_tests"]["patched_to_patched"], 49)
        self.assertEqual(report["transfer_tests"]["interrupted_then_recovered_by_full_resend"], 56)
        for c in report["cases"]:
            self.assertEqual(c["marker"], [0x4F, 0xA1])
            self.assertEqual(c["warm_hello"], "b149ffff")
            self.assertEqual(c["warm_reversion"], {
                "row_writes": ROWS + 2, "stock_marker": [0, 0], "words_compared": 8192,
            })
            self.assertEqual(c["interrupt_boundary_denials"], 65)
            self.assertEqual(c["changed_words"], 90 if c["firmware"] == "2.02" else 88)
            self.assertEqual(c["regression"]["cr_identical_replies"], 254)
            if shutil.which("gpasm"):
                image = patched_application((c["lineage"], c["firmware"]))
                self.assertEqual(sha256(pack_application(image)).hexdigest(), c["application_sha256"])


@unittest.skipUnless(shutil.which("gpasm"), "PIC assembler is optional")
class AssembledPatchTests(unittest.TestCase):
    def test_read_probe_and_guard(self):
        for version in FORMATS:
            with self.subTest(version=version):
                case = "5215", version
                stock, patched = application(case), patched_application(case)
                self.assertEqual(stock[:5], patched[:5])
                self.assertLessEqual(len(assemble(version)), 91)
                self.assertEqual(expected_flash(stock)[0x1E84:], expected_flash(patched)[0x1E84:])
                pic = instrument(patched, version)
                pic.pc = 0x1E84
                pic.ram[10] = 0x18
                check_application(pic, version)
                self.assertEqual(identify(pic, "detected"), [0x4F, 0xA1])
                c = _start(pic, _REQUEST)
                self.assertEqual(c.pc, LAYOUTS[version].handler)
                _cold(c)
                observe_cold(c)
                verify_denials(c)
                # Use a normal PIC emulator without the virtual instrument.
                # Even the exact fixture state cannot unlock recovery there.
                ordinary = new_cpu(expected_flash(patched), bytes(c.eeprom[i] for i in range(256)))
                ordinary.pc, ordinary.w = c.pc, c.w
                ordinary.ram[:] = c.ram
                ordinary.run(5000, until=lambda p: p.pc in (0, CW_EXIT_PC[version]))
                self.assertEqual(ordinary.pc, CW_EXIT_PC[version])
                self.assertEqual(ordinary.pc_hits[MODEL_GATE], 1)
                self.assertFalse(ordinary.flash_writes)
                self.assertEqual(identify(ordinary, "detected"), [0x4F, 0xA1])
                stale = _fork(c)
                stale.tick += 1
                _run_guard(stale, False, "expired evidence")
                _run_guard(c, True, "virtual cold witness")
