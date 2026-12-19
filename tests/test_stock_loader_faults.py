"""Stock J3 failures in PIC instruction memory. No physical transport.

Resets discard CPU and UART state between modeled Flash row commits. This
does not simulate torn rows, analog brownout, wall-clock timing or a stove.
Stop at application entry, before any 2.02 CCP1 workaround could run.
"""
from hashlib import sha256
import os
from pathlib import Path
import unittest

from openmaxfire.firmware import FirmwareVariant
from openmaxfire.firmware_catalog import FIRMWARE_CORPUS
from openmaxfire.j3_service import J3Loader, J3TransferError, _stock_blocks
from openmaxfire.transport import SerialSettings
from tools.firmware_pipeline import parse_ihex
from tools.omf_images import stock_application
from tools.pic14_emulator import PIC16F877A
from tools.verify_bench_write_emulator import exchange


class StockPort:
    """Queue host bytes in the PIC model and collect the actual TXREG writes."""

    settings = SerialSettings("in-memory", 9600, exclusive=True)

    def __init__(self, cpu, *, lose_exit=False):
        self.cpu = cpu
        self.lose_exit = lose_exit
        self.buffer = b""
        self.frames = []

    def set_timeout(self, duration):
        self.timeout = duration

    def read_available(self):
        return self.buffer

    def read(self, size):
        data, self.buffer = self.buffer[:size], self.buffer[size:]
        return data

    def write(self, data):
        self.frames.append(data)
        self.buffer = exchange(self.cpu, data, 2 if data.startswith(b"\xe3") else 1)
        if self.lose_exit and data == b"\xed":
            self.buffer = b""


class StockFaults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        entry, = (e for e in FIRMWARE_CORPUS
                  if e.variant is FirmwareVariant.PICKIT and e.firmware_version == "2.02")
        source = (Path(__file__).resolve().parents[1] / entry.relative_path).read_bytes()
        if sha256(source).hexdigest() != entry.sha256:
            raise ValueError("Stock 2.02 fixture digest changed")
        cls.initial = PIC16F877A(parse_ihex(source), fast_forward_delays=False)
        cls.before = stock_application("2.02")
        cls.target = stock_application("2.71")

    def reset(self, previous):
        fresh = self.initial.clone()
        fresh.words = previous.words.copy()
        fresh.eeprom = previous.eeprom.copy()
        return fresh

    def test_bad_checksum_refused_and_incomplete_frames_do_not_commit(self):
        packet = next(_stock_blocks(self.target)).frame
        corrupt = packet[:-1] + bytes([packet[-1] ^ 1])
        for frame, response in ((corrupt, b"\xe8"), (packet[:4], b""), (packet[:-1], b"")):
            with self.subTest(frame=frame.hex()):
                cpu = self.initial.clone()
                self.assertEqual(exchange(cpu, b"\xea", 1), b"\xeb")
                cpu.queue_uart(frame)
                cpu.run(20_000)
                self.assertEqual(cpu.tx_bytes, b"\xeb" + response)
                self.assertFalse(cpu.rx_queue)
                self.assertFalse(cpu.flash_writes)
                self.assertEqual(cpu.words, self.initial.words)
                self.assertEqual(cpu.eeprom, self.initial.eeprom)
                self.assertEqual(exchange(self.reset(cpu), b"\xea", 1), b"\xeb")

    def interrupted(self):
        cpu = self.initial.clone()
        self.assertEqual(exchange(cpu, b"\xea", 1), b"\xeb")
        blocks = _stock_blocks(self.target)
        for address in (0, 4, 0x14, 0x24):
            block = next(blocks)
            self.assertEqual(block.word_address, address)
            self.assertEqual(exchange(cpu, block.frame, 2), b"\xe7\xe4")
        # Stop inside the next block, after the first changed body row
        # commits and before its block's E4. Preserve actual written words.
        cpu.queue_uart(next(blocks).frame)
        cpu.run(20_000, until=lambda c: c.flash_writes[-1] == 0x3C)
        self.assertEqual(cpu.tx_bytes, b"\xeb" + b"\xe7\xe4" * 4 + b"\xe7")
        self.assertEqual(cpu.flash_writes, [0x1E84, *range(4, 0x40, 4)])
        expected = self.initial.words.copy()
        expected.update(enumerate(self.target[:4], 0x1E84))
        expected.update(enumerate(self.target[4:0x40], 4))
        self.assertEqual(cpu.words, expected)
        self.assertEqual(cpu.eeprom, self.initial.eeprom)
        return self.reset(cpu)

    def test_interrupted_stock_transfer_can_launch_mixed_application(self):
        cpu = self.interrupted()
        cpu.run(400_000, until=lambda c: c.pc in (0x1800, 0x1825))
        self.assertEqual(cpu.pc, 0x1825)  # New vector into the old program.
        self.assertEqual(cpu.words[cpu.pc], self.before[cpu.pc])
        self.assertNotEqual(cpu.words[cpu.pc], self.target[cpu.pc])
        self.assertFalse(cpu.flash_writes)

    @unittest.skipUnless(os.getenv("OPENMAXFIRE_J3_PIC_TESTS") == "1", "optional full PIC transfers")
    def test_full_resend_after_reset_and_lost_exit_acknowledgement(self):
        for lose_exit in (False, True):
            with self.subTest(lose_exit=lose_exit):
                cpu = self.interrupted()
                link = StockPort(cpu, lose_exit=lose_exit)
                host = J3Loader(link)
                if lose_exit:
                    with self.assertRaisesRegex(J3TransferError, "exit acknowledgement missing") as failed:
                        host.program("stock", self.before)
                    self.assertEqual(failed.exception.acknowledged, 489)
                else:
                    report = host.program("stock", self.before)
                    self.assertEqual(report["blocks"], 489)
                    self.assertFalse(report["independent_readback_verified"])
                self.assertEqual(len(link.frames), 491)
                self.assertEqual(link.frames[0], b"\xea")
                self.assertEqual(link.frames[-1], b"\xed")
                self.assertEqual(cpu.tx_bytes, b"\xeb" + b"\xe7\xe4" * 489 + b"\xe4")
                self.assertEqual(cpu.flash_writes, [0x1E84, *range(4, 0x1E80, 4)])
                self.assertEqual(len(cpu.words), 8192)
                self.assertEqual(cpu.words, self.initial.words)
                self.assertEqual(cpu.eeprom, self.initial.eeprom)
                for chip in (cpu, self.reset(cpu)):
                    chip.run(400_000, until=lambda c: c.pc in (0x1800, 0x1825))
                    self.assertEqual(chip.pc, 0x1800)
