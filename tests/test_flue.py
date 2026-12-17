import hashlib
import tempfile
import unittest
from dataclasses import asdict, replace
from pathlib import Path
from zipfile import ZipFile

from openmaxfire.flue import (
    FlueLogFields,
    FlueMonitor,
    decode_flue_log_fields,
    decode_flue_monitor,
)
from openmaxfire.monitor import MonitorState
from openmaxfire.profiles import PROFILES_BY_KEY
from openmaxfire.protocol import parse_response_line
from tools.analyze_bixcheck import PEImage, RECORD_SIZE, VERSIONS, decode_data_element
from tools.firmware_pipeline import parse_ihex
from tools.pic14_emulator import (
    APPLICATION_SPECS,
    PIC16F877A,
    SFR_PCLATH,
    execute_telemetry_slot,
)


ROOT = Path(__file__).resolve().parents[1]
FW206 = PROFILES_BY_KEY["fw206-format05"]
FW271 = PROFILES_BY_KEY["fw271-format07"]


class FlueMonitorTests(unittest.TestCase):
    def test_labels_and_addresses_match_each_original_executable(self):
        # Read static records only. Never load or launch a vendor executable.
        packages = ROOT / "preservation" / "original" / "vendor-packages"
        with tempfile.TemporaryDirectory() as directory:
            image_path = Path(directory) / "vendor.bin"
            for spec in VERSIONS:
                with self.subTest(version=spec.version):
                    with ZipFile(packages / spec.archive) as archive:
                        image_path.write_bytes(archive.read(spec.member))
                    image = PEImage(image_path)
                    self.assertEqual(hashlib.sha256(image.data).hexdigest(), spec.sha256)
                    expected = {}
                    samples = {}
                    for i in range(16):
                        record = decode_data_element(
                            image.section_data(
                                ".data", 0x35C0 + RECORD_SIZE * i, RECORD_SIZE
                            )
                        )
                        self.assertEqual(record["unit"], "D")
                        address = record["address"]
                        field = record["label"].lower().replace(" ", "_") + "_raw"
                        samples[address] = expected[field] = i + 100
                    profile = PROFILES_BY_KEY[
                        f"fw{spec.stove_software.replace('.', '').lstrip('0')}"
                        f"-format{spec.database_format:02X}"
                    ]
                    self.assertEqual(asdict(decode_flue_monitor(profile, samples)), expected)
                    if spec.version == "5.5.01":
                        for i, name in enumerate(
                            ("Low temp count", "Sample maximum", "Recent sample")
                        ):
                            row = decode_data_element(
                                image.section_data(
                                    ".data", 0x7BC8 + RECORD_SIZE * i, RECORD_SIZE
                                )
                            )
                            self.assertEqual(row["label"], name)
                            self.assertEqual((row["unit"], row["address"]), ("T", 0xFD + i))

    def test_zero_missing_and_history_are_distinct(self):
        self.assertIsNone(decode_flue_monitor(FW206, {}))
        self.assertIsNone(decode_flue_monitor(FW206, {0x10: 80, 0x1C: 25, 0x28: 18}))
        self.assertEqual(
            decode_flue_monitor(FW206, {0x00: 0, 0x08: 22, 0x0F: 255, 0x28: 18}),
            FlueMonitor(warning_raw=0, adjustment_start_raw=22, lowtemp_timer_raw=255),
        )

    def test_unknown_and_format04_are_not_later_flue_data(self):
        for profile in (
            None,
            PROFILES_BY_KEY["fw202-format04"],
            replace(FW206, firmware_minor=0x73),
        ):
            self.assertIsNone(decode_flue_monitor(profile, {0: 1, 6: 5}))

    def test_5501_log_uses_only_fresh_samples_and_supplied_arrival_order(self):
        samples = {0x18: 0, 0x1F: 75, 0x17: 11, 0x20: 42, 0x06: 0}
        self.assertEqual(
            decode_flue_log_fields(FW271, samples, 0x18),
            FlueLogFields(sample_maximum_raw=0, recent_sample_raw=0, recent_sample_address=0x18),
        )
        for address in (None, 0x17, 0x1A, 0x20):
            self.assertEqual(
                decode_flue_log_fields(FW271, samples, address),
                FlueLogFields(sample_maximum_raw=0),
            )
        self.assertIsNone(decode_flue_log_fields(FW271, {0xFD: 1, 0xFE: 2, 0xFF: 3}, None))
        for profile in (None, FW206, PROFILES_BY_KEY["fw270-format07"]):
            self.assertIsNone(decode_flue_log_fields(profile, samples, 0x1F))

    def test_271_produces_the_three_log_inputs_outside_periodic_slots(self):
        firmware = ROOT / "reverse-engineering" / "firmware"
        path = next(path for version, path, _ in APPLICATION_SPECS if version == "2.71")
        cpu = PIC16F877A(parse_ihex((firmware / path).read_bytes()))
        # Enter the flue calculation after its maximum scan. Stop immediately
        # after the DW07 sender returns, before the warning comparison.
        cpu.pc = 0x0AEE
        cpu.ram[SFR_PCLATH] = 0x08
        cpu.ram[0x5A] = 82
        cpu.ram[0x62] = 4
        cpu.ram[0x63:0x6B] = bytes([95, 99, 94, 80, 104, 108, 90, 106])
        cpu.ram[0x6B] = 111
        cpu.ram[0xA1] = 8
        cpu.run(20_000, until=lambda c: c.pc == 0x0BA5)
        self.assertEqual(cpu.pc, 0x0BA5)
        samples = {}
        recent = None
        for line in cpu.tx_bytes.splitlines():
            frame = parse_response_line(bytes(line))
            self.assertTrue(line.startswith(b"DW"))
            samples[frame.address] = frame.value
            if 0x18 <= frame.address <= 0x1F:
                recent = frame.address
        self.assertEqual(
            decode_flue_log_fields(FW271, samples, recent),
            FlueLogFields(
                low_temp_count_raw=5,
                sample_maximum_raw=111,
                recent_sample_raw=82,
                recent_sample_address=0x1C,
            ),
        )

    def test_monitor_preserves_wire_order_and_expires_each_dw_independently(self):
        state = MonitorState(profile=FW271, stale_after=1)
        for line in (b"DW1801", b"DW1F02", b"DW1803", b"DR1804", b"DW0700"):
            state.observe(parse_response_line(line), monotonic_ns=0)
        state.observe(parse_response_line(b"DW0605"), monotonic_ns=500_000_000)
        view = state.typed_snapshot(now_monotonic_ns=500_000_000)
        self.assertEqual(
            view.flue_log_fields,
            FlueLogFields(0, 5, 3, 0x18),
        )
        self.assertEqual(view.flue_monitor, FlueMonitor(history_maximum_raw=5, sample_timer_raw=0))
        view = state.typed_snapshot(now_monotonic_ns=1_000_000_000)
        self.assertEqual(view.flue_log_fields, FlueLogFields(sample_maximum_raw=5))
        self.assertEqual(view.flue_monitor, FlueMonitor(history_maximum_raw=5))
        self.assertEqual(view.diagnostic_bytes[0x18], 3)
        self.assertIn("DW18", view.stale_fields)

    def test_format_alone_keeps_auxiliary_bytes_raw(self):
        state = MonitorState()
        for line in (b"CR0807", b"DW0701", b"DW19FF"):
            state.observe(parse_response_line(line), monotonic_ns=0)
        view = state.typed_snapshot(now_monotonic_ns=0)
        self.assertEqual(view.diagnostic_bytes, {7: 1, 0x19: 255})
        self.assertIsNone(view.flue_monitor)
        self.assertIsNone(view.flue_log_fields)

    def test_periodic_producers_distinguish_zero_and_absent_samples(self):
        # Start the real producer at each selected slot with synthetic RAM.
        # This checks byte selection, independent of the scheduler or live safety.
        firmware = ROOT / "reverse-engineering" / "firmware"
        for version, relative_path, data_format in APPLICATION_SPECS:
            if data_format == 4:
                continue
            with self.subTest(version=version):
                cpu = PIC16F877A(parse_ihex((firmware / relative_path).read_bytes()))
                cpu.ram[0xA0 if version == "2.06" else 0x7E] = 0xC0
                cpu.ram[0x30] = 0x40
                cpu.ram[0x50] = 0x01
                cpu.ram[0x60:0x63] = bytes([9, 17, 5])
                cpu.ram[0x6B:0x6F] = bytes([103, 66, 53, 44])
                samples = {}
                for index in (*range(9), 0x0C, 0x0F):
                    slot = execute_telemetry_slot(cpu.clone(), version, index)
                    self.assertIsNone(slot.error)
                    for line in slot.response.splitlines():
                        if line.startswith(b"DW"):
                            frame = parse_response_line(line)
                            samples[frame.address] = frame.value
                profile = PROFILES_BY_KEY[
                    f"fw{version.replace('.', '')}-format{data_format:02X}"
                ]
                self.assertEqual(
                    decode_flue_monitor(profile, samples),
                    FlueMonitor(
                        warning_raw=1,
                        detected_raw=1,
                        shutdown_raw=1,
                        warning_count_raw=53 if version == "2.06" else 0,
                        overtemp_pullback_raw=1,
                        history_index_raw=5,
                        history_maximum_raw=103,
                        sample_timer_raw=None if version == "2.71" else 17,
                        adjustment_start_raw=66,
                        reset_countdown_raw=44 if version == "2.06" else 53,
                        lowtemp_timer_raw=9,
                    ),
                )
