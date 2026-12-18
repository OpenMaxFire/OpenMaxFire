import hashlib
import unittest
from dataclasses import replace

from tools.extract_stock_bootloader import NAME, OUTPUT, extract
from tools.firmware_pipeline import parse_ihex
from tools.pic14_emulator import PIC16F877A


class StockBootloaderTests(unittest.TestCase):
    def test_archived_bytes_match_both_originals(self):
        files = extract()
        for name, expected in files.items():
            self.assertEqual((OUTPUT / name).read_bytes(), expected, name)
        raw = files[NAME + ".bin"]
        self.assertEqual(
            hashlib.sha256(raw).hexdigest(),
            "2e40b690676080b3d041bacdb3eb91d97abe3a1b6c4712ca3a7217340f6f4679",
        )
        image = parse_ihex(files[NAME + ".hex"])
        self.assertEqual(set(image.words), set(range(0x1E80, 0x2000)))
        self.assertEqual(image.memory, dict(enumerate(raw, 0x3D00)))

    def test_identify_and_exit_using_only_archived_loader_and_reset_vector(self):
        image = parse_ihex((OUTPUT / (NAME + ".hex")).read_bytes())
        reset = (OUTPUT / "reset-vector_0000-0003.bin").read_bytes()
        self.assertEqual(len(reset), 8)
        cpu = PIC16F877A(replace(image, memory=dict(enumerate(reset)) | image.memory))
        cpu.queue_uart(b"\xEA")
        cpu.run(1000, until=lambda c: bool(c.tx_bytes))
        self.assertEqual(cpu.tx_bytes, b"\xEB")
        cpu.queue_uart(b"\xED")
        # Stop at handoff. The application itself is absent from this archive.
        cpu.run(250_000, until=lambda c: c.pc == 0x1800)
        self.assertEqual(cpu.tx_bytes, b"\xEB\xE4")
        self.assertEqual(cpu.pc, 0x1800)
        self.assertFalse(any(event.kind == "eeprom_write" for event in cpu.events))
