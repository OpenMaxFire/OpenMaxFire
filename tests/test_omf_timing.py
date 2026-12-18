"""Instruction-cycle UART pacing probes. Electrical and flash delays are estimates."""
from itertools import islice
from random import Random
import unittest

from tools.firmware_pipeline import parse_ihex
from tools.omf_images import stock_application
from tools.omf_protocol import check_reply, transfer
from tools.pic14_emulator import PIC16F877A, SFR_PIR1, SFR_TXREG, SFR_TXSTA
from tools.verify_omf_loader import COMMIT, HEX


class PacedCPU(PIC16F877A):
    """Two receive slots, a shift register and a TX holding register at 10 MHz."""

    def __init__(self):
        super().__init__(parse_ihex(HEX.read_bytes()), fast_forward_delays=False)
        self.cycles = self.tx_done = 0
        self.tx_char = 10 * 4 * (64 + 1)  # BRGH, ten bits per 8N1 character
        # Exercise startup without assuming that bank 0 or shared GPRs read zero.
        self.ram[0x20:0x80] = Random(877).randbytes(0x60)

    def _read_effective(self, address):
        value = super()._read_effective(address)
        if address == SFR_PIR1 and self.tx_done > self.cycles + self.tx_char:
            return value & ~0x10
        if address == SFR_TXSTA and self.tx_done > self.cycles:
            return value & ~2
        return value

    def _write_effective(self, address, value):
        if address == SFR_TXREG:
            if self.tx_done > self.cycles + self.tx_char:
                raise AssertionError("transmit holding register overwritten")
            self.tx_done = max(self.tx_done, self.cycles) + self.tx_char
        super()._write_effective(address, value)

    def _commit_flash_row(self, address, words):
        self.cycles += 12_500  # artificial 5 ms programming stall
        super()._commit_flash_row(address, words)

    def advance(self, deadline):
        while self.cycles < deadline:
            before = self.pc
            self.step()
            self.cycles += 1 if self.pc == before + 1 else 2

    def send(self, packet, *, extra_gap=0):
        arrival = self.cycles
        for index, octet in enumerate(packet):
            # Host 9600 baud on nominal 2.5 MHz instruction clock.
            arrival += 2604 + (extra_gap if index == 6 else 0)
            self.advance(arrival)
            if len(self.rx_queue) == 2:
                raise AssertionError("receive FIFO would overrun")
            self.queue_uart(bytes((octet,)))


class PacedTests(unittest.TestCase):
    def test_paced_io_and_receiver_recovery(self):
        cpu = PacedCPU()
        cpu.advance(1000)
        frames = list(islice(transfer(stock_application("2.71")), 4))
        # Unexpected serial chatter, a broken packet, then a clean start.
        cpu.send(b"\x00\xea\xa5\x13" + frames[1][:5])
        cpu.advance(cpu.cycles + 100_000)
        self.assertFalse(cpu.tx_bytes)
        self.assertFalse(cpu.flash_writes)
        for payload in frames:
            cpu.send(payload, extra_gap=25_000)  # an additional 10 ms between two bytes
            stop = cpu.cycles + 60_000
            while len(cpu.tx_bytes) < 4 and cpu.cycles < stop:
                cpu.advance(cpu.cycles + 100)
            check_reply(int.from_bytes(payload[2:4], "little"), cpu.tx_bytes)
            cpu.advance(cpu.tx_done + 1)
            cpu.tx_bytes.clear()
        self.assertEqual(cpu.flash_writes, [COMMIT, COMMIT + 4, 4])
        self.assertFalse(cpu.rx_queue)


if __name__ == "__main__":
    unittest.main()
