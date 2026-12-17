"""Offline vectors derived from the three BixCheck telemetry routines."""

from dataclasses import replace
import json
from pathlib import Path
import unittest

from openmaxfire import AshEstimate, estimate_time_to_ash_dump
from openmaxfire.configuration import ConfigurationImage
from openmaxfire.monitor import MonitorState, replay_capture
from openmaxfire.profiles import PROFILES_BY_KEY
from openmaxfire.protocol import parse_response_line


def configuration(data_format=5, *, a=3, b=4):
    raw = bytearray(256)
    raw[2] = data_format
    raw[0x50:0x58] = bytes([a] * 8)
    raw[0x80:0x88] = bytes([b] * 8)
    return ConfigurationImage.from_bytes(raw).with_checksum()


def sweep(*, profile="fw206-format05", state=0x43, fuel=4, level=100,
          target=1181, on=120, off=1080, skip=()):
    monitor = MonitorState(profile=PROFILES_BY_KEY[profile])
    if fuel is not None:
        monitor.observe(parse_response_line(f"CR02{fuel:02X}"), monotonic_ns=0)
    values = bytearray(0x1E)
    values[9] = state
    values[0x14] = 6  # selected heat level 7, distinct from T09
    for address, value in ((10, level), (12, target), (14, on), (16, off)):
        values[address:address + 2] = value.to_bytes(2, "big")
    for index, value in enumerate(values):
        if index not in skip:
            monitor.observe(
                parse_response_line(f"T{index:02X}{value:02X}"), monotonic_ns=index + 1
            )
    return monitor


def snapshot(**options):
    return sweep(**options).typed_snapshot(now_monotonic_ns=100)


class AshEstimateTests(unittest.TestCase):
    def test_recorded_prefill_inputs_from_206(self):
        # These are physical inputs. No BixCheck display was recorded.
        base = (
            Path(__file__).resolve().parents[1]
            / "research/live/2026-08-30-fw206-compatibility"
        )
        capture = replay_capture(
            base / "live-qualification/accidental-on-off-monitor-traffic.jsonl"
        )
        sample = capture.state.typed_snapshot(now_monotonic_ns=capture.last_monotonic_ns)
        backup = base / "checksum-repair/post-coldboot-eeprom.json"
        image = ConfigurationImage.from_backup_document(
            json.loads(backup.read_text(encoding="utf-8"))
        )
        result = estimate_time_to_ash_dump(sample, image)
        self.assertIsInstance(result, AshEstimate)
        self.assertEqual(result.status, "estimated")
        self.assertEqual((result.fuel, result.level, result.increment), ("B", 1, 9))
        self.assertEqual(result.remaining_cycles, 1766)
        self.assertEqual((result.display, result.log_value), ("30:58", "30.97"))

    def test_profiles_and_fuel_tables_use_state_level_not_target(self):
        for profile, fmt in (("fw206-format05", 5), ("fw270-format07", 7),
                             ("fw271-format07", 7)):
            image = configuration(fmt).with_edits({
                "fuel_a.ash_increment.level_4": 6,
                "fuel_b.ash_increment.level_4": 9,
            })
            for fuel, bank, increment, display, log in (
                (0x24, "A", 6, "00:30", "00.50"),
                (0x20, "B", 9, "00:20", "00.33"),
            ):
                with self.subTest(profile=profile, fuel=fuel):
                    estimate = estimate_time_to_ash_dump(
                        snapshot(profile=profile, fuel=fuel), image
                    )
                    self.assertEqual(estimate.status, "estimated")
                    self.assertEqual((estimate.fuel, estimate.level), (bank, 4))
                    self.assertEqual(estimate.increment, increment)
                    self.assertEqual(estimate.display, display)
                    self.assertEqual(estimate.log_value, log)

    def test_integer_cycles_then_seconds_and_truncation(self):
        result = estimate_time_to_ash_dump(snapshot(target=1200), configuration())
        self.assertEqual(result.remaining_cycles, 366)
        self.assertEqual(result.seconds, 3660.0)
        self.assertEqual(result.display, "01:01")
        self.assertEqual(result.to_dict()["log_value"], "01.01")

    def test_startup_forces_level_one_and_ramping_uses_low_bits(self):
        image = configuration().with_edits({"fuel_a.ash_increment.level_8": 12})
        for state, level, display in (
            (0x33, 1, "01:00"), (0x4F, 8, "00:15"), (0x57, 8, "00:15"),
        ):
            with self.subTest(state=state):
                result = estimate_time_to_ash_dump(snapshot(state=state), image)
                self.assertEqual((result.level, result.display), (level, display))

    def test_vendor_clamps_level_target_and_zero_increment(self):
        image = configuration(a=0)
        result = estimate_time_to_ash_dump(snapshot(level=1, target=106), image)
        self.assertEqual(result.increment, 1)
        self.assertEqual(result.display, "00:01")
        result = estimate_time_to_ash_dump(snapshot(level=200, target=150), image)
        self.assertEqual(result.remaining_cycles, 0)
        self.assertEqual(result.display, "00:00")

    def test_single_precision_rounding_precedes_minutes_and_log_conversion(self):
        # 25 ticks * 288 cycles is one minute mathematically. The stored
        # binary32 cycle time is slightly low. The log reload rounds to 60 s.
        result = estimate_time_to_ash_dump(
            snapshot(on=12, off=13, target=964), configuration()
        )
        self.assertLess(result.seconds, 60)
        self.assertEqual(result.display, "00:00")
        self.assertEqual(result.log_value, "00.01")
        # On an hour boundary the saved hours remain zero even if the
        # single-precision reload rounds the total up to 3600 seconds.
        result = estimate_time_to_ash_dump(
            snapshot(on=12, off=13, target=17380), configuration(a=1)
        )
        self.assertEqual(result.display, "00:59")
        self.assertEqual(result.log_value, "00.100")

    def test_imminent_and_inactive_states_do_not_need_configuration(self):
        result = estimate_time_to_ash_dump(snapshot(state=0x60, fuel=None))
        self.assertEqual(result.status, "imminent")
        self.assertEqual(result.display, "Imminent")
        self.assertIsNone(result.seconds)
        for state in (0x00, 0x10, 0x20, 0x70, 0xC3, 0xE0):
            with self.subTest(state=state):
                self.assertEqual(
                    estimate_time_to_ash_dump(snapshot(state=state)).status,
                    "unavailable",
                )

    def test_unusable_inputs(self):
        base = snapshot()
        valid = configuration()
        corrupt = ConfigurationImage.from_bytes(valid.raw[:5] + b"X" + valid.raw[6:])
        for sample, image, reason in (
            (base, None, "missing_configuration"),
            (base, corrupt, "invalid_configuration"),
            (base, configuration(7), "invalid_configuration"),
            (snapshot(profile="fw202-format04"), valid, "unsupported_profile"),
            (replace(base, profile_key=None), valid, "unsupported_profile"),
            (replace(base, fresh=False), valid, "missing_or_stale_state"),
            (replace(base, stale_fields=("T09",)), valid, "missing_or_stale_state"),
            (snapshot(skip=(9,)), valid, "missing_or_stale_state"),
            (snapshot(fuel=None), valid, "missing_or_stale_fuel"),
            (replace(base, stale_fields=("CR02",)), valid, "missing_or_stale_fuel"),
            (replace(base, telemetry_sweeps={}), valid, "incomplete_sweep"),
            (replace(base, stale_fields=("T10",)), valid, "incomplete_sweep"),
            (snapshot(skip=(11,)), valid, "incomplete_sweep"),
            (snapshot(target=65535, on=65535, off=65535), valid, "hours_overflow"),
        ):
            with self.subTest(reason=reason):
                result = estimate_time_to_ash_dump(sample, image)
                self.assertEqual(result.status, "unavailable")
                self.assertEqual(result.reason, reason)
                self.assertIsNone(result.display)

    def test_new_state_cannot_use_previous_sweep_words(self):
        monitor = sweep()
        for i, line in enumerate(("T0001", "T0944")):
            monitor.observe(parse_response_line(line), monotonic_ns=100 + i)
        sample = monitor.typed_snapshot(now_monotonic_ns=102)
        result = estimate_time_to_ash_dump(sample, configuration())
        self.assertEqual(result.reason, "incomplete_sweep")
