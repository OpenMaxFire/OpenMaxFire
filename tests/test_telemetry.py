"""Cross-profile regression cases for stream integrity and display semantics."""

import json
import unittest
from pathlib import Path

from openmaxfire import (
    ControllerSession, MonitorState, decode_stove_snapshot, plan_control, replay_capture,
)
from openmaxfire.profiles import PROFILES
from openmaxfire.protocol import TELEMETRY_WORD_PAIRS, parse_response_line
from tools.firmware_pipeline import parse_ihex
from tools.pic14_emulator import APPLICATION_SPECS, PIC16F877A, execute_telemetry_slot


FW202, FW206, FW270, FW271 = PROFILES
ROOT = Path(__file__).resolve().parents[1]


def feed(monitor, *lines, ns=0):
    for line in lines:
        monitor.observe(parse_response_line(line), monotonic_ns=ns)
    return monitor.typed_snapshot(now_monotonic_ns=ns)


class HeatLevelTests(unittest.TestCase):
    def test_actual_firmware_senders_preserve_independent_current_and_selection(self):
        # Exercise real sender instructions with synthetic RAM. No model of
        # combustion, control success or time to reach the selection is implied.
        for version, relative, fmt in APPLICATION_SPECS:
            image = ROOT / "reverse-engineering" / "firmware" / relative
            cpu = PIC16F877A(parse_ihex(image.read_bytes()))
            profile = next(p for p in PROFILES if p.firmware_version == version)
            slots = (0x0A, 0x0B, 0x0C) if fmt == 4 else (0x09, 0x14)
            for running in range(8):
                for selected in range(8):
                    with self.subTest(version=version, running=running, selected=selected):
                        state = MonitorState(profile=profile)
                        cpu.ram[0x4C] = 0x40 | running
                        cpu.ram[0x5C if fmt == 4 else 0x5D] = selected
                        for index in slots:
                            slot = execute_telemetry_slot(cpu.clone(), version, index)
                            self.assertIsNone(slot.error)
                            self.assertTrue(slot.sender_seen)
                            for line in slot.response.splitlines():
                                state.observe(parse_response_line(line), monotonic_ns=0)
                        view = state.typed_snapshot(now_monotonic_ns=0)
                        self.assertEqual(view.current_heat_level, running + 1)
                        self.assertEqual(view.target_heat_level, selected + 1)
                        plan = plan_control("set_level", profile, view, target_level=selected + 1)
                        self.assertTrue(plan.already_satisfied)
                        self.assertEqual(plan.operations, ())

    def test_phase_bits_do_not_select_a_target_or_prove_a_running_level(self):
        for profile in PROFILES:
            source, selection = ("T0C", "T0B") if profile == FW202 else ("T09", "T14")
            state = MonitorState(profile=profile)
            for raw in (0x10, 0x20, 0x32, 0x53, 0x61, 0x71):
                s = feed(state, f"{source}{raw:02X}")
                self.assertIsNone(s.target_heat_level)
                self.assertIsNone(s.current_heat_level)
                if profile != FW202:
                    self.assertEqual(s.telemetry.bixcheck_current_heat_level, (raw & 7) + 1)
            s = feed(state, selection + "FE")
            self.assertEqual(s.target_heat_level, 7)
            s = feed(state, source + "CB")
            self.assertTrue(s.operating_state.thermostat)
            self.assertEqual((s.current_heat_level, s.target_heat_level), (4, 7))
            self.assertEqual(s.telemetry.flag_mode, None if profile == FW202 else 7)
            j = state.snapshot(now_monotonic_ns=0)["decoded"]
            self.assertEqual((j["current_heat_level"], j["target_heat_level"]), (4, 7))

    def test_thermostat_contact_is_distinct_from_state_flag_and_setpoint(self):
        state = MonitorState(profile=FW202)
        s = feed(state, "T0C4B", "T0B05")
        self.assertEqual(s.thermostat_source, "T0C")
        self.assertFalse(s.thermostat_demand)
        s = feed(state, "CR0603")
        self.assertEqual(s.thermostat_source, "CR06")
        self.assertTrue(s.thermostat_demand)
        self.assertTrue(s.operating_state.thermostat)
        self.assertEqual(s.target_heat_level, 6)
        s = feed(MonitorState(profile=FW206), "T094B", "T1405")
        self.assertIsNone(s.thermostat_demand)
        self.assertIsNone(s.thermostat_source)


class StreamTests(unittest.TestCase):
    def test_stale_direct_decode_retains_only_raw_values(self):
        s = decode_stove_snapshot(
            FW271, {2: 0x24}, {9: 0x43, 20: 5}, {"M": b"abc"},
            diagnostic_bytes={6: 9}, fresh=False, age_seconds=30, observed_utc=None,
        )
        self.assertIsNone(s.current_heat_level)
        self.assertIsNone(s.target_heat_level)
        self.assertIsNone(s.physical_inputs)
        self.assertIsNone(s.flue_monitor)
        self.assertEqual(s.telemetry_bytes[20], 5)
        self.assertEqual(set(s.stale_fields), {"CR02", "T09", "T14", "DW06", "M"})

    def test_every_word_waits_for_its_matching_low_byte(self):
        attrs = ("ash_level", "ash_target", "feed_on_ticks", "feed_off_ticks",
                 "feed_cycle_table_ticks", "feed_cycle_calibration_ticks")
        self.assertEqual(len(attrs), len(TELEMETRY_WORD_PAIRS))
        for high, field in zip(sorted(TELEMETRY_WORD_PAIRS), attrs):
            with self.subTest(field=field):
                m = MonitorState(profile=FW206)
                h, l = f"T{high:02X}", f"T{high+1:02X}"
                s = feed(m, h + "12", l + "FF")
                self.assertEqual(getattr(s.telemetry, field), 0x12FF)
                s = feed(m, h + "13")
                self.assertIsNone(getattr(s.telemetry, field))
                self.assertEqual(s.telemetry_bytes[high + 1], 255)
                self.assertNotIn(f"{h}/{l}", m.snapshot(now_monotonic_ns=0)["telemetry_words"])
                s = feed(m, "CR0000", "DW0101", "T2001", "Mabc", l + "00")
                self.assertEqual(getattr(s.telemetry, field), 0x1300)
                self.assertTrue(s.same_sweep(high, high + 1))
                self.assertIsNone(getattr(feed(m, l + "88").telemetry, field))

    def test_discontinuities_and_unrelated_periodic_bytes_break_pairs(self):
        for gap in ("wrap", "skip", "time", "interruption"):
            m = MonitorState(profile=FW271)
            feed(m, "T0A12")
            if gap == "interruption":
                m.discard_incomplete_pairs()
            elif gap in ("wrap", "skip"):
                feed(m, "T0000" if gap == "wrap" else "T0C00")
            s = feed(m, "T0B34", ns=1_000_000_000 if gap == "time" else 1)
            self.assertIsNone(s.telemetry.ash_level)
            self.assertFalse(s.same_sweep(10, 11))
            with self.assertRaises(ValueError):
                feed(m, "T0B55", ns=0)

    def test_feed_cycle_requires_all_four_bytes_from_one_sweep(self):
        m = MonitorState(profile=FW270)
        s = feed(m, "T0E0078", "T100078")
        self.assertEqual(s.telemetry.feed_cycle_seconds, 2)
        s = feed(m, "T0E003C")
        self.assertEqual(s.telemetry.feed_on_seconds, 0.5)
        self.assertEqual(s.telemetry.feed_off_seconds, 1)
        self.assertIsNone(s.telemetry.feed_cycle_seconds)

    def test_ages_expire_independently_at_threshold_and_keep_raw_evidence(self):
        m = MonitorState(profile=FW206, stale_after=1.0)
        feed(m, "T0943", "CR0120", "CR0220", "CR0607", "T1308", "DW0001", "Mabc")
        feed(m, "T1405", ns=500_000_000)
        self.assertEqual(m.typed_snapshot(now_monotonic_ns=999_999_999).current_heat_level, 4)
        s = feed(m, "CR0000", ns=1_000_000_000)
        self.assertTrue(s.fresh)
        self.assertEqual(s.target_heat_level, 6)
        self.assertIsNone(s.current_heat_level)
        self.assertIsNone(s.physical_inputs)
        self.assertIsNone(s.thermostat_open)
        self.assertIsNone(s.panel_buttons)
        self.assertIsNone(s.alarms.raw)
        self.assertIsNone(s.flue_monitor)
        self.assertEqual(s.sample_age_seconds["T14"], 0.5)
        self.assertEqual(s.sample_monotonic_ns["T14"], 500_000_000)
        self.assertEqual(set(s.stale_fields), {"CR01", "CR02", "CR06", "T09", "T13", "DW00", "M"})
        self.assertEqual(s.to_dict()["diagnostic_bytes"]["DW00"], "01")
        j = m.snapshot(now_monotonic_ns=1_000_000_000)
        self.assertEqual(j["telemetry_bytes"]["T09"], "43")
        self.assertNotIn("physical_inputs", j["decoded"])
        self.assertNotIn("operating_state", j["decoded"])
        self.assertNotIn("alarm_status", j["decoded"])
        s = feed(m, "T0944", ns=1_500_000_000)
        self.assertIsNone(s.target_heat_level)
        self.assertFalse(plan_control("up", FW206, s).operations)

    def test_session_keeps_unsolicited_data_during_other_reads_and_breaks_on_errors(self):
        with ControllerSession.simulated(FW271.key) as session:
            transport = session.client.transport
            transport.queue_incoming(b"DW0001\nT0A12\n")
            session.read_register(1)
            self.assertEqual(session.monitor.frame_count, 3)
            transport.queue_incoming(b"bad\nT0B34\nDW0704\n")
            session.read_configuration_image()
            s = session.monitor.typed_snapshot()
            self.assertIsNone(s.telemetry.ash_level)
            self.assertEqual(s.flue_monitor.warning_raw, 1)
            self.assertEqual(s.flue_log_fields.low_temp_count_raw, 4)
            transport.queue_incoming(b"DW07AB\n")
            session.refresh_identity()
            self.assertEqual(session.monitor.diagnostic_bytes[7], 0xAB)
            transport.queue_incoming(b"T0A56\n")
            transport.responsive = False
            with self.assertRaises(TimeoutError):
                session.read_register(1)
            transport.responsive = True
            transport.queue_incoming(b"T0B78\n")
            session.read_register(2)
            self.assertIsNone(session.monitor.typed_snapshot().telemetry.ash_level)

    def test_identity_only_layout_and_identity_change(self):
        m = MonitorState()
        s = feed(m, "CR0807", "T0943", "T1406", "DW0001", "T1E09")
        self.assertIsNone(m.snapshot(now_monotonic_ns=0)["profile"])
        self.assertIsNone(s.profile_key)
        self.assertIsNone(s.firmware_version)
        self.assertEqual((s.data_format, s.target_heat_level), (7, 7))
        self.assertIsNone(s.telemetry.lean_burn_drop_limit)
        self.assertIsNone(s.flue_monitor)
        s = feed(m, "CR0000", "CR0B02", "CR0C71", "CR0D00", "CR0E00")
        self.assertEqual(s.profile_key, FW271.key)
        self.assertEqual(s.telemetry.lean_burn_drop_limit, 9)
        s = feed(m, "CR0804")
        self.assertIsNone(s.target_heat_level)
        self.assertFalse(s.telemetry_bytes)
        self.assertFalse(s.diagnostic_bytes)
        blocked = feed(MonitorState(profile=FW271), "CR0C70", "T0943")
        self.assertIsNone(blocked.operating_state)
        self.assertIsNone(blocked.profile_key)


class MeasurementTests(unittest.TestCase):
    def test_format04_firmware_locations_and_raw_feed_pairs(self):
        version, relative, fmt = APPLICATION_SPECS[0]
        self.assertEqual(fmt, 4)
        image = ROOT / "reverse-engineering" / "firmware" / relative
        cpu = PIC16F877A(parse_ihex(image.read_bytes()))
        for address, value in {
            0xA1: 0xFC, 0x56: 90, 0x34: 88, 0x29: 25, 0x48: 8, 0x2D: 7,
            0x3A: 0x12, 0x39: 0x34, 0x45: 0x02, 0x44: 0xD0, 0x3E: 0x11, 0x3D: 0xBA,
        }.items():
            cpu.ram[address] = value
        m = MonitorState(profile=FW202)
        for index in (1, 2, 6, 7, 8, 9, 13, 14, 16, 17, 18, 19):
            slot = execute_telemetry_slot(cpu.clone(), version, index)
            self.assertIsNone(slot.error)
            for line in slot.response.splitlines():
                m.observe(parse_response_line(line), monotonic_ns=0)
        s = m.typed_snapshot(now_monotonic_ns=0)
        t = s.telemetry
        self.assertEqual((t.board_temperature_source, t.board_temperature_c), ("T01", -4))
        self.assertIsNone(t.bixcheck_temperature_c)
        self.assertEqual(t.thermocouple_points, 90)
        self.assertEqual((t.exhaust_fan_source, t.exhaust_fan_count), ("T06", 88))
        self.assertIsNone(t.exhaust_fan_rpm)
        self.assertEqual(t.convection_percent, 25)
        self.assertEqual(t.display_led_source, "T08")
        self.assertEqual(t.format04_igniter_status_raw, 7)
        self.assertEqual(t.ash_level, 0x1234)
        self.assertEqual(t.format04_feed_on_raw, 0x02D0)
        self.assertEqual(t.format04_feed_off_raw, 0x11BA)
        self.assertIsNone(t.feed_cycle_seconds)
        self.assertIsNone(s.alarms.raw)
        words = m.snapshot(now_monotonic_ns=0)["telemetry_words"]
        self.assertEqual(words["T10/T11"]["label"], "feed on raw")
        self.assertIsNone(feed(m, "T1007").telemetry.format04_feed_on_raw)

    def test_documented_register_fallbacks_have_independent_provenance(self):
        for profile in PROFILES:
            m = MonitorState(profile=profile, stale_after=1)
            temp, fan = ("T01", "T06") if profile == FW202 else ("T00", "T04")
            feed(m, temp + "15", fan + "08")
            t = feed(m, "CR0416", "CR0509", ns=1).telemetry
            self.assertEqual((t.board_temperature_source, t.exhaust_fan_source), (temp, fan))
            t = m.typed_snapshot(now_monotonic_ns=1_000_000_000).telemetry
            self.assertEqual((t.board_temperature_source, t.exhaust_fan_source), ("CR04", "CR05"))
            self.assertEqual((t.board_temperature_c, t.exhaust_fan_count), (22, 9))
            self.assertIsNone(t.bixcheck_temperature_c)
            t = m.typed_snapshot(now_monotonic_ns=1_000_000_001).telemetry
            self.assertIsNone(t.board_temperature_c)
            self.assertIsNone(t.exhaust_fan_count)

    def test_fractional_trims_and_timer_units(self):
        for profile in PROFILES[1:]:
            m = MonitorState(profile=profile)
            for raw in range(256):
                t = feed(m, f"T02{raw:02X}", f"T03{raw:02X}").telemetry
                expected = float(f"{(raw - 127.5) * 60 / 255:.1f}")
                self.assertEqual(t.fan_trim_percent, expected)
                self.assertEqual(t.feed_trim_percent, expected)
            t = feed(m, "T16B4", "T17E1", "T0580").telemetry
            self.assertEqual(t.fire_door_timer_seconds, 60)
            self.assertEqual(t.ash_drawer_timer_seconds, 1200)
            self.assertEqual(t.bixcheck_exhaust_phase, 4.6)
        t = feed(MonitorState(profile=FW202), "T0380", "T047F", "T16B4").telemetry
        self.assertIsNone(t.fan_trim_percent)
        self.assertIsNone(t.fire_door_timer_seconds)

    def test_legacy_temperature_and_normalized_temperature(self):
        for profile in PROFILES[1:]:
            m = MonitorState(profile=profile)
            t = feed(m, "T00FF").telemetry
            self.assertEqual((t.board_temperature_c, t.board_temperature_f), (-1, 31))
            self.assertEqual(t.bixcheck_temperature_c, 255 if profile == FW206 else -1)
            self.assertEqual(t.bixcheck_temperature_f, 491 if profile == FW206 else 31)
            t = feed(m, "T0036").telemetry
            self.assertEqual(t.board_temperature_f, 129)
            self.assertEqual(t.bixcheck_temperature_f, 129 if profile == FW206 else -127)

    def test_version_specific_fields_and_display_event_order(self):
        for profile in PROFILES:
            m = MonitorState(profile=profile)
            s = feed(m, "T1E0A", "T0702", "T2000", "DW0703", "DW1F44", "DW1855", "DW0666",
                     "DR0611", "TFDAA", "TFEAA", "TFFAA")
            self.assertEqual(s.telemetry_bytes[0x1E], 10)
            self.assertEqual(s.telemetry.lean_burn_drop_limit, 10 if profile == FW271 else None)
            self.assertEqual(s.diagnostic_bytes[6], 0x66)
            if profile == FW271:
                self.assertEqual(s.flue_log_fields.recent_sample_address, 0x18)
                self.assertEqual(s.flue_log_fields.recent_sample_raw, 0x55)
                self.assertEqual(s.flue_log_fields.low_temp_count_raw, 3)
                self.assertEqual(s.flue_log_fields.sample_maximum_raw, 0x66)
            else:
                self.assertIsNone(s.flue_log_fields)
            if profile == FW202:
                self.assertIsNone(s.flue_monitor)
                self.assertIsNone(s.telemetry.display_led_raw)
                continue
            self.assertEqual(s.telemetry.display_led_raw, 0)
            self.assertEqual(s.telemetry.display_led_source, "T20")
            s = feed(m, "T0704")
            self.assertEqual(s.telemetry.display_led_raw, 4)
            self.assertEqual(s.telemetry.display_led_source, "T07")
            self.assertEqual(s.telemetry.display_event_raw, 0)
            self.assertIsNone(feed(m, "CR0000", ns=11_000_000_000).flue_log_fields)

    def test_alarm_observations_preserve_dark_phases_and_gaps_without_diagnosing(self):
        early = MonitorState(profile=FW202)
        feed(early, "T0880")
        feed(early, "T0800", ns=7_000_000_000)
        self.assertEqual(len(early.alarm_history), 1)
        self.assertEqual(early.alarm_history[0].indicator_mask, 128)
        feed(early, "T0800", ns=9_000_000_000)
        self.assertEqual(early.alarm_history[-1].indicator_mask, 0)
        m = MonitorState(profile=FW206)
        s = feed(m, "T0807", "T131C", "T131C")
        self.assertTrue(s.alarms.firebox_door_warning)
        self.assertIsNone(s.alarms.ash_drawer_warning)
        self.assertIsNone(s.alarms.fault_code)
        self.assertEqual(len(m.alarm_history), 1)
        feed(m, "CR0000", ns=10_000_000_000)
        self.assertEqual(len(m.alarm_history), 1)
        feed(m, "T131C", ns=11_000_000_000)
        self.assertTrue(m.alarm_history[-1].after_gap)
        for i in range(300):
            feed(m, f"T13{i%2:02X}", ns=12_000_000_000)
        self.assertEqual(len(m.alarm_history), 256)

    def test_archived_cooldown_keeps_all_dw_addresses_and_final_selection(self):
        path = (ROOT / "research/live/2026-08-30-fw206-compatibility/live-qualification"
                / "checksum-valid-cooldown-traffic.jsonl")
        result = replay_capture(path)
        self.assertEqual((result.parsed_frames, result.malformed_lines), (10595, 0))
        s = result.typed_snapshot()
        self.assertEqual(len(s.diagnostic_bytes), 19)
        self.assertEqual(s.operating_state.phase, "off")
        self.assertIsNone(s.current_heat_level)
        self.assertEqual(s.target_heat_level, 1)
        self.assertEqual(s.telemetry.flag_status_raw, 0x80)
        self.assertEqual(json.loads(json.dumps(s.to_dict()))["profile_key"], FW206.key)
