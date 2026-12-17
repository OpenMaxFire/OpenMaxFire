import json
import struct
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from zipfile import ZipFile

from openmaxfire.checkout import CheckoutOutcome
from openmaxfire.checkout_sequences import CheckoutObservation, evaluate_checkout_sequence
from openmaxfire.profiles import PROFILES_BY_KEY
from tools.analyze_bixcheck import PEImage, VERSIONS


PACKAGES = Path(__file__).resolve().parents[1] / "preservation/original/vendor-packages"
FW206 = PROFILES_BY_KEY["fw206-format05"]
FW270 = PROFILES_BY_KEY["fw270-format07"]
FW271 = PROFILES_BY_KEY["fw271-format07"]
PASS = CheckoutOutcome.PASS
FAIL = CheckoutOutcome.FAIL
UNKNOWN = CheckoutOutcome.INDETERMINATE


def timed_igniter(scans, result=3, read_ms=510):
    steps = [CheckoutObservation(i * 1000, "SCAN", v) for i, v in enumerate(scans, 1)]
    for _ in range(60):
        steps.append(CheckoutObservation(steps[-1].elapsed_ms + 1000, "CR03", 0))
    steps.append(CheckoutObservation(steps[-1].elapsed_ms + 100 + read_ms, "CR06", result))
    return steps


def feed(values, read_ms=510):
    return [CheckoutObservation(i * read_ms, "CR07", v) for i, v in enumerate(values, 1)]


def outcomes(number, profile, trace):
    return tuple(r.outcome for r in evaluate_checkout_sequence(number, profile, trace))


class CheckoutSequenceTests(unittest.TestCase):
    def test_both_igniter_pairs_use_separate_side_bits_and_ignore_thermostat(self):
        for profile, duration in ((FW206, 2700), (FW270, 510), (FW271, 510)):
            for raw in range(8):
                fixture = timed_igniter([0x49] + [0] * 5, raw, duration)
                expected = (PASS if raw & 1 else FAIL, PASS if raw & 2 else FAIL)
                for number in (41, 42, 43, 44):
                    with self.subTest(profile=profile.key, raw=raw, number=number):
                        check = [CheckoutObservation(duration, "CR06", raw)]
                        trace = fixture if number <= 42 else check
                        rows = evaluate_checkout_sequence(number, profile, trace)
                        self.assertEqual(tuple(r.outcome for r in rows), expected)
                        pair = [41, 42] if number <= 42 else [43, 44]
                        self.assertEqual([r.test_number for r in rows], pair)
                        self.assertEqual([r.observations["mask"] for r in rows], [1, 2])
                        for row in rows:
                            self.assertEqual(row.profile_key, profile.key)
                            self.assertEqual(row.source, "offline_sequence")
                            json.dumps(row.to_dict(), allow_nan=False)

    def test_scan_resets_on_i_and_stops_at_exact_cap_or_five_misses(self):
        for scans in ([0] * 4 + [0x49] + [0] * 5, [0x49] * 270):
            rows = evaluate_checkout_sequence(41, FW271, timed_igniter(scans))
            self.assertEqual([r.outcome for r in rows], [PASS, PASS])
            self.assertEqual(rows[0].observations["scan_count"], len(scans))
        for scans in ([0] * 5, [0x49] * 269, [0x49] * 271, [0x49] + [0] * 6):
            self.assertEqual(outcomes(42, FW271, timed_igniter(scans)), (UNKNOWN, UNKNOWN))

    def test_incomplete_or_bad_timing_cannot_validate_an_idle_cr06(self):
        normal = timed_igniter([0x49] + [0] * 5)
        for trace in (normal[-1:], normal[:-1], normal[:6] + normal[7:], normal + normal[-1:]):
            self.assertEqual(outcomes(41, FW271, trace), (UNKNOWN, UNKNOWN))
        for index in (0, 5, 6, -2, -1):
            step = normal[index]
            changes = (dict(elapsed_ms=step.elapsed_ms - 1), dict(value=None), dict(fresh=False))
            for change in changes:
                altered = normal.copy()
                altered[index] = replace(step, **change)
                self.assertEqual(outcomes(42, FW271, altered), (UNKNOWN, UNKNOWN))
        for profile, duration in ((FW206, 2700), (FW270, 510), (FW271, 510)):
            early = CheckoutObservation(duration - 1, "CR06", 3)
            self.assertEqual(outcomes(43, profile, [early]), (UNKNOWN, UNKNOWN))
            self.assertEqual(outcomes(44, profile, normal), (UNKNOWN, UNKNOWN))

    def test_feed_window_consecutive_count_and_final_iteration(self):
        for profile, duration in ((FW206, 270), (FW270, 510), (FW271, 510)):
            for values, expected in (
                ([16] * 50, UNKNOWN),
                ([16] * 51, PASS),
                ([104] * 51, PASS),
                ([15] * 120, FAIL),
                ([105] * 120, FAIL),
                ([16] * 50 + [15] + [104] * 49 + [105] + [16] * 19, FAIL),
                ([15] * 69 + [16] * 51, PASS),
                ([15] * 70 + [16] * 50, FAIL),
                ([16] * 52, UNKNOWN),
                ([15] * 121, UNKNOWN),
            ):
                with self.subTest(profile=profile.key, n=len(values), expected=expected):
                    self.assertEqual(outcomes(45, profile, feed(values, duration)), (expected,))
            self.assertEqual(outcomes(45, profile, feed([16] * 51, duration - 1)), (UNKNOWN,))

    def test_stale_missing_out_of_order_or_wrong_register_cannot_pass(self):
        normal = feed([20] * 51)
        for invalid in (
            normal[9],
            normal[8],
            replace(normal[10], fresh=False),
            replace(normal[10], value=None),
            replace(normal[10], register="CR06"),
        ):
            trace = normal.copy()
            trace[10] = invalid
            self.assertEqual(outcomes(45, FW271, trace), (UNKNOWN,))

    def test_unsupported_cancelled_and_empty_attempts(self):
        for number, steps in (
            (41, timed_igniter([0x49] * 270)),
            (44, [CheckoutObservation(510, "CR06", 3)]),
            (45, feed([32] * 51)),
        ):
            rows = evaluate_checkout_sequence(number, FW271, steps, cancelled=True)
            self.assertTrue(all(row.cancelled and row.outcome is UNKNOWN for row in rows))
            unpaired = PROFILES_BY_KEY["fw202-format04"], replace(FW271, firmware_minor=0x72)
            for profile in unpaired:
                self.assertEqual(outcomes(number, profile, steps), (UNKNOWN,) * len(rows))
            self.assertEqual(outcomes(number, FW271, []), (CheckoutOutcome.NOT_RUN,) * len(rows))

    def test_invalid_inputs(self):
        for args in (
            (1, "CR06", True), (1, "CR06", -1), (1, "CR06", 256), (1, "CR06", 3.0),
            (-1, "SCAN", 0), (True, "SCAN", 0), (0, "CR04", 20), (0, "CR07", 16, 1),
        ):
            with self.assertRaises(ValueError):
                CheckoutObservation(*args)
        for number in (37, 46, True, 45.0):
            with self.assertRaises(ValueError):
                evaluate_checkout_sequence(number, FW271, [])
        with self.assertRaises(TypeError):
            evaluate_checkout_sequence(45, FW271, [32])
        with self.assertRaises(ValueError):
            evaluate_checkout_sequence(45, FW271, [], cancelled=1)

    def test_original_host_dispatch_and_predicates(self):
        # Read PE bytes only. Verify jump targets omitted by linear disassembly.
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "host.bin"
            for spec in VERSIONS:
                with self.subTest(host=spec.version):
                    with ZipFile(PACKAGES / spec.archive) as archive:
                        path.write_bytes(archive.read(spec.member))
                    image = PEImage(path)
                    self.assertEqual(image.metadata()["sha256"], spec.sha256)
                    early = spec.version == "5.0.21"

                    def read(va, size):
                        for section in image.sections:
                            offset = va - image.image_base - section.virtual_address
                            if 0 <= offset < section.raw_size:
                                return image.section_data(section.name, offset, size)
                        raise ValueError(hex(va))

                    def targets(jump):
                        table, = struct.unpack("<I", read(jump + 3, 4))
                        return struct.unpack("<8I", read(table, 32))[3:]

                    self.assertEqual(
                        targets(0x403862),
                        (0x4038E0, 0x403924, 0x4038E0, 0x403935, 0x403869),
                    )
                    self.assertEqual(
                        targets(0x403EB4 if early else 0x403D74),
                        (0x403EF0, 0x403F59, 0x403EF0, 0x40423B, 0x403EBB) if early else
                        (0x403DAE, 0x403EF5, 0x403DAE, 0x4041DB, 0x403D7B),
                    )
                    analyzer = targets(0x403C84 if early else 0x403B74)
                    self.assertEqual(analyzer[0], analyzer[2])
                    for start in (analyzer[1], analyzer[3]):
                        self.assertEqual(read(start + 0x17, 2), bytes.fromhex("a8 01"))
                        self.assertEqual(read(start + 0x3E, 2), bytes.fromhex("a8 02"))
                    self.assertEqual(read(analyzer[4] + 0x17, 2), bytes.fromhex("3c 68"))
                    for old, later, expected in (
                        (0x403E73, 0x403D27, "3c 0f"),           # CR07 > 15
                        (0x4042C7, 0x4042F0, "83 fb 77"),        # Loop through 120
                        (0x4043AA, 0x4043D7, "32"),              # Streak > 50
                        (0x403FE6, 0x403F82, "3c 49"),           # I status
                        (0x403FF1, 0x403F8D, "80 7d e7 04"),     # Fifth miss ends scan
                        (0x403FFB, 0x403F97, "0d 01 00 00"),     # Loop through 270
                        (0x404091, 0x404031, "3b"),              # Wait through 60
                    ):
                        data = bytes.fromhex(expected)
                        self.assertEqual(read(old if early else later, len(data)), data)
