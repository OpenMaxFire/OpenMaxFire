"""Short, instruction-level OMF1 fault tests. No serial hardware or application run."""

from itertools import islice
from pathlib import Path
import unittest

from tools import omf_protocol as wire
from tools.firmware_pipeline import parse_ihex
from tools.omf_images import stock_application
from tools.pic14_emulator import (
    PIC16F877A, SFR_EECON1, SFR_RCSTA, SFR_SPBRG, SFR_TRISC, SFR_TXSTA,
)


LOADER = Path(__file__).resolve().parents[1] / "firmware/openmaxfire/bootloader.hex"
MARKER = 0x1E80
TRAMPOLINE = 0x1E84


class FaultPIC(PIC16F877A):
    """Faults affect only the in-memory program array of this CPU."""

    fault = None

    def _commit_flash_row(self, address, words):
        if address == self.fault:
            # Leave just the final high byte wrong, exercising all four readbacks.
            words = (*words[:3], words[3] ^ 0x0100)
        super()._commit_flash_row(address, words)


class LoaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = parse_ihex(LOADER.read_bytes())
        cls.application = stock_application("2.71")
        cls.hello, cls.begin, cls.reset, cls.row4, cls.row8 = islice(wire.transfer(cls.application), 5)
        cls.commit = wire.frame(wire.COMMIT, wire.metadata(cls.application))

    def new_cpu(self):
        cpu = FaultPIC(self.image, fast_forward_delays=False, data_eeprom=bytes(range(256)))
        self.addCleanup(self.check_protected_regions, cpu)
        return cpu

    def setUp(self):
        self.cpu = self.new_cpu()

    def check_protected_regions(self, cpu):
        # None of these traces may write the real reset vector, loader or EEPROM.
        self.assertEqual(cpu.eeprom, dict(enumerate(range(256))))
        self.assertEqual({a: cpu.words[a] for a in self.image.words}, self.image.words)
        self.assertFalse(cpu.ram[SFR_EECON1] & 0x04)  # WREN

    def exchange(self, request, status, next_address):
        self.cpu.queue_uart(request)
        self.cpu.run(6_000, until=lambda pic: len(pic.tx_bytes) >= wire.REPLY_BYTES)
        self.assertFalse(self.cpu.rx_queue)
        self.assertEqual(wire.parse_reply(self.cpu.tx_bytes), (status, next_address), request.hex())
        self.cpu.tx_bytes.clear()

    def partial(self, payload):
        self.cpu.queue_uart(payload)
        self.cpu.run(4_000, until=lambda pic: not pic.rx_queue)
        self.assertFalse(self.cpu.rx_queue)
        self.assertFalse(self.cpu.tx_bytes)

    def test_idle_frames_cannot_modify_memory_or_arm_a_transfer(self):
        self.cpu.ram[SFR_TRISC] = 0x25
        self.exchange(self.hello, wire.IDENT_11, wire.IDLE)
        self.assertEqual(self.cpu.ram[SFR_TRISC], 0xE5)
        self.assertEqual(self.cpu.ram[SFR_SPBRG], 0x40)
        self.assertEqual(self.cpu.ram[SFR_TXSTA] & 0x24, 0x24)
        self.assertEqual(self.cpu.ram[SFR_RCSTA] & 0x90, 0x90)
        # CRC-valid payload matching only the low half of the BEGIN CRC.
        wrong_begin = wire.frame(wire.BEGIN, bytes.fromhex("c3 b5 00 00 00 00 00 00"))
        self.assertEqual(wrong_begin[-4:-2], self.begin[-4:-2])
        for request in (self.reset, self.commit, wrong_begin, wire.frame(wire.BEGIN), self.row4):
            self.exchange(request, wire.NAK, wire.IDLE)
        self.exchange(wire.frame(wire.HELLO, b"anything"), wire.IDENT_11, wire.IDLE)
        self.exchange(self.begin, wire.ACK, 0)
        self.assertEqual(self.cpu.flash_writes, [])
        self.assertEqual(self.cpu.words, self.image.words)

    def test_bad_crc_address_and_word_width_leave_first_row_pending(self):
        self.exchange(self.begin, wire.ACK, 0)
        for offset in (2, 4, 12, 15):
            damaged = bytearray(self.reset)
            damaged[offset] ^= 1
            self.exchange(damaged, wire.NAK, 0)
        for address in (1, 4, TRAMPOLINE, 0x1E88, 0x2007, 0x2100, 0xFFFD):
            self.exchange(wire.frame(address), wire.NAK, 0)
        for index in (1, 3, 5, 7):
            payload = bytearray(self.reset[4:12])
            payload[index] |= 0x40 if index < 5 else 0x80
            self.exchange(wire.frame(0, payload), wire.NAK, 0)
        self.exchange(self.commit, wire.NAK, 0)
        self.assertEqual(self.cpu.flash_writes, [])
        self.exchange(self.reset, wire.ACK, 4)

    def test_invalidation_relocation_and_replay_preserve_progress(self):
        self.exchange(self.begin, wire.ACK, 0)
        self.exchange(self.reset, wire.ACK, 4)
        self.assertEqual(self.cpu.flash_writes, [MARKER, TRAMPOLINE])
        self.assertEqual([self.cpu.words[MARKER + i] for i in range(4)], [0] * 4)
        self.assertEqual(tuple(self.cpu.words[TRAMPOLINE + i] for i in range(4)), self.application[:4])
        self.exchange(self.row4, wire.ACK, 8)
        self.assertEqual(tuple(self.cpu.words[i] for i in range(4, 8)), self.application[4:8])
        for request in (self.reset, self.row4, wire.frame(4), self.commit):
            self.exchange(request, wire.NAK, 8)
        self.exchange(self.hello, wire.IDENT_11, 8)
        self.assertEqual(self.cpu.flash_writes, [MARKER, TRAMPOLINE, 4])
        self.exchange(self.row8, wire.ACK, 12)
        self.assertEqual(self.cpu.flash_writes, [MARKER, TRAMPOLINE, 4, 8])

    def test_silence_discards_partial_frame_but_not_the_expected_address(self):
        self.exchange(self.begin, wire.ACK, 0)
        self.partial(self.reset[:-1])
        self.cpu.run(80_000)
        self.assertFalse(self.cpu.tx_bytes)
        self.assertFalse(self.cpu.flash_writes)
        self.exchange(b"\x00\xa5\x01" + self.reset, wire.ACK, 4)
        self.assertEqual(self.cpu.flash_writes, [MARKER, TRAMPOLINE])

    def test_receiver_discards_framing_error_and_toggles_receive_on_overrun(self):
        self.exchange(self.begin, wire.ACK, 0)
        self.partial(self.reset[:-1])
        # The emulator does not model the silicon's FIFO status bits. Drive
        # them until software reads the affected byte or disables CREN.
        self.cpu.ram[SFR_RCSTA] |= 0x04
        self.partial(self.reset[-1:])
        self.cpu.ram[SFR_RCSTA] &= ~0x04
        self.exchange(self.hello, wire.IDENT_11, 0)
        self.partial(self.reset[:5])
        self.cpu.ram[SFR_RCSTA] |= 0x02
        self.cpu.run(500, until=lambda pic: not pic.ram[SFR_RCSTA] & 0x10)
        self.assertFalse(self.cpu.ram[SFR_RCSTA] & 0x10)
        self.cpu.ram[SFR_RCSTA] &= ~0x02
        self.cpu.run(50)
        self.assertTrue(self.cpu.ram[SFR_RCSTA] & 0x10)
        self.assertFalse(self.cpu.flash_writes)
        self.exchange(self.reset, wire.ACK, 4)

    def test_failed_readback_disarms_and_rejects_late_frames(self):
        for attempted in ([MARKER], [MARKER, TRAMPOLINE], [MARKER, TRAMPOLINE, 4]):
            address = attempted[-1]
            with self.subTest(address=address):
                self.cpu = self.new_cpu()
                self.cpu.fault = address
                self.exchange(self.begin, wire.ACK, 0)
                if address == 4:
                    self.exchange(self.reset, wire.ACK, 4)
                self.exchange(self.row4 if address == 4 else self.reset, wire.ERROR, wire.IDLE)
                self.assertEqual(self.cpu.flash_writes, attempted)
                self.assertFalse(self.cpu.ram[SFR_EECON1] & 0x04)
                before = self.cpu.words.copy()
                self.cpu.fault = None
                for late in (self.reset, self.row4, self.row8, self.commit):
                    self.exchange(late, wire.NAK, wire.IDLE)
                self.exchange(self.hello, wire.IDENT_11, wire.IDLE)
                self.assertEqual(self.cpu.words, before)
                self.assertEqual(self.cpu.flash_writes, attempted)
