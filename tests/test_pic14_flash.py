"""Instruction-level Flash tests using disposable PIC memory only."""

from collections import Counter
import json
from pathlib import Path
import unittest

from tools.firmware_pipeline import IHexImage, parse_ihex
from tools.pic14_emulator import (
    PIC16F877A, SFR_EEADR, SFR_EEADRH, SFR_EECON1, SFR_EECON2, SFR_EEDATA,
    SFR_EEDATH, SFR_PCLATH, SFR_PIR2, SFR_TXREG, SFR_TXSTA,
)


_UNLOCK = (0x3055, 0x008D, 0x30AA, 0x008D)  # MOVLW/MOVWF EECON2 pairs
_ROW = (0x3FFF, 0x0000, 0x0F55, 0x2A81)
_ROOT = Path(__file__).resolve().parents[1]


def _cpu(*, wrt=3):
    config = 0x39FF | (wrt << 9)
    memory = dict(enumerate(config.to_bytes(2, "little"), start=0x2007 * 2))
    return PIC16F877A(IHexImage(memory, Counter(), ()))


def _access(cpu, address, data=None, *, flash=True, enable=True, keys=_UNLOCK):
    """Exercise the CPU's bank selection and real instruction timing."""
    cpu.status = 0x40  # bank 2
    cpu.write_file(SFR_EEADRH, address >> 8)
    cpu.write_file(SFR_EEADR, address & 255)
    control = 0x80 if flash else 0
    if data is None:
        action = (0x140C,)  # BSF EECON1,RD
    else:
        cpu.write_file(SFR_EEDATH, data >> 8)
        cpu.write_file(SFR_EEDATA, data & 255)
        if enable:
            control |= 0x04
        action = (*keys, 0x148C)  # BSF EECON1,WR
    # Two distinct MOVLW instructions expose a missing Flash fetch stall.
    code = (0x1683, 0x3000 | control, 0x008C, *action, 0x3011, 0x3022, 0x3033)
    cpu.pc = 0x1400
    cpu.words.update(enumerate(code, start=cpu.pc))
    cpu.run(len(code) - 1)


class ProgramMemoryTests(unittest.TestCase):
    def test_read_masks_address_and_consumes_exactly_two_nop_slots(self):
        cpu = _cpu()
        cpu.words[0x1FFE] = 0x2BAD
        cpu.eeprom[0xFE] = 0x12
        _access(cpu, 0xFFFE)
        self.assertEqual(cpu.ram[SFR_EEADRH], 0x1F)
        self.assertEqual((cpu.ram[SFR_EEDATH], cpu.ram[SFR_EEDATA]), (0x2B, 0xAD))
        self.assertEqual(cpu.ram[SFR_EECON1], 0x80)
        self.assertEqual(cpu.w, 0x80)
        self.assertEqual([t.mnemonic for t in list(cpu.recent)[-2:]], ["nop", "nop"])
        cpu.step()
        self.assertEqual(cpu.w, 0x33)
        _access(cpu, 0x1234)  # Sparse reads see erased Flash.
        self.assertEqual((cpu.ram[SFR_EEDATH], cpu.ram[SFR_EEDATA]), (0x3F, 0xFF))
        self.assertFalse(cpu.flash_writes)

    def test_only_fourth_latch_changes_program_and_sets_eeif(self):
        cpu = _cpu()
        original = (0, 0x3FFF, 0x2222, 0x1555)
        cpu.words.update(enumerate(original, start=0x1080))
        eeprom = cpu.eeprom.copy()
        for i, word in enumerate(_ROW):
            _access(cpu, 0x1080 + i, word | 0xC000)
            self.assertEqual(cpu.ram[SFR_EEDATH], word >> 8)
            self.assertEqual(cpu.ram[SFR_EECON1], 0x84)
            self.assertEqual(cpu.read_file(SFR_EECON2), 0)
            self.assertEqual(cpu.w, 0xAA)
            self.assertEqual(bool(cpu.ram[SFR_PIR2] & 0x10), i == 3)
            self.assertEqual(cpu.flash_writes, [0x1080] if i == 3 else [])
            self.assertEqual(tuple(cpu.words[a] for a in range(0x1080, 0x1084)),
                             _ROW if i == 3 else original)
            cpu.write_file(SFR_EECON1, 0x80)  # Stock code clears WREN each time.
        self.assertEqual(cpu.eeprom, eeprom)
        self.assertNotIn(0x107F, cpu.words)
        self.assertNotIn(0x1084, cpu.words)

    def test_bad_unlock_and_disabled_writes_leave_both_memories_alone(self):
        for options in (
            {"enable": False}, {"keys": ()}, {"keys": (0x30AA, 0x008D)},
            {"keys": (0x3055, 0x008D, 0x30AB, 0x008D)},
            {"keys": (*_UNLOCK[:2], 0, *_UNLOCK[2:])}, {"keys": (*_UNLOCK, 0)},
        ):
            with self.subTest(options=options):
                cpu = _cpu()
                for offset in range(4):
                    _access(cpu, 0x100 + offset, 0x0123, **(options if offset == 2 else {}))
                self.assertFalse(cpu.flash_writes)
                self.assertNotIn(0x103, cpu.words)
                self.assertTrue(any(e.kind == "flash_write_rejected" for e in cpu.events))
                _access(cpu, 0x03, 0x0099, flash=False, **options)
                self.assertEqual(cpu.eeprom[3], 0xFF)

    def test_missing_or_mixed_latches_cannot_borrow_previous_row(self):
        cpu = _cpu()
        for address in (0x1800, 0x1801, 0x1802, 0x1803, 0x1807, 0x1808, 0x1809, 0x180E, 0x180F):
            _access(cpu, address, 0x0123)
        self.assertEqual(cpu.flash_writes, [0x1800])
        self.assertTrue(all(a not in cpu.words for a in range(0x1804, 0x1810)))

    def test_wrt_protects_only_the_configured_prefix(self):
        for wrt, end in enumerate((0x1000, 0x800, 0x100, 0)):
            with self.subTest(wrt=wrt):
                cpu = _cpu(wrt=wrt)
                if end:
                    for offset in range(4):
                        _access(cpu, end - 4 + offset, 0x2222)
                    self.assertNotIn(end - 1, cpu.words)
                for offset in range(4):
                    _access(cpu, end + offset, 0x1234)
                self.assertEqual(cpu.flash_writes, [end])

    def test_data_eeprom_is_byte_wide_without_flash_stalls(self):
        cpu = _cpu()
        cpu.words[0x1F01] = 0x2AAA
        _access(cpu, 0x1F01, 0x0123, flash=False)
        self.assertEqual(cpu.eeprom[1], 0x23)
        self.assertEqual(cpu.w, 0x22)
        cpu.ram[SFR_EEDATA] = 0
        _access(cpu, 0x1F01, flash=False)
        self.assertEqual(cpu.ram[SFR_EEDATA], 0x23)
        self.assertEqual(cpu.w, 0x22)
        self.assertEqual(cpu.words[0x1F01], 0x2AAA)
        self.assertFalse(cpu.flash_writes)

    def test_transmitter_empty_flag_tracks_instant_transfer(self):
        cpu = _cpu()
        cpu.write_file(SFR_TXREG, 0x5A)
        cpu.status = 0x20
        cpu.write_file(SFR_TXSTA, 0x20)
        self.assertEqual(cpu.read_file(SFR_TXSTA), 0x22)
        self.assertEqual(cpu.tx_bytes, b"Z")


class StockRoutineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = _ROOT / "reverse-engineering/firmware/2.02/extracted/Bixby_0202_260827_PICkit.hex"
        cls.image = parse_ihex(path.read_bytes())

    def _execute(self, address, words, model=PIC16F877A):
        """Enter the original 0x1EFE routine with an in-memory argument block."""
        cpu = model(self.image)
        cpu.pc = 0x1EFE
        cpu.ram[SFR_PCLATH] = 0x18
        cpu.stack = [0x300]  # Stop immediately on return.
        cpu.ram[0x76], cpu.ram[0x75] = divmod(address, 256)
        cpu.ram[0x7D] = address & 3
        data = b"".join(word.to_bytes(2, "big") for word in words)
        cpu.ram[0x71] = len(data)
        index = 0x20 + 2 * cpu.ram[0x7D]
        cpu.ram[index:index + len(data)] = data
        before = cpu.eeprom.copy()
        cpu.run(5000, until=lambda c: c.pc == 0x300)
        self.assertEqual(cpu.pc, 0x300)
        self.assertEqual(cpu.eeprom, before)
        return cpu

    def test_real_read_modify_write_preserves_neighbors_across_rows(self):
        cpu = self._execute(0x47B, _ROW)
        self.assertEqual(cpu.w, 1)
        self.assertEqual(cpu.flash_writes, [0x478, 0x47C])
        expected = {a: w for a, w in self.image.words.items() if a < 0x2000}
        expected.update(enumerate(_ROW, start=0x47B))
        self.assertEqual(cpu.words, expected)

    def test_stock_flash_verify_reloads_retry_counter_between_words(self):
        class DamagedRow(PIC16F877A):
            def _commit_flash_row(self, address, words):
                super()._commit_flash_row(address, words)
                if len(self.flash_writes) <= 2:
                    self.words[address] ^= 1

        cpu = self._execute(0x478, _ROW, DamagedRow)
        self.assertEqual(cpu.w, 1)
        # 1FE8 rewinds the row and 1FB3 decrements the retry counter, but
        # 1FBD branches back through 1F55, reloading it on each word advance.
        self.assertEqual(cpu.flash_writes, [0x478] * 3)
        self.assertEqual(cpu.pc_hits[0x1FB3], 2)
        self.assertEqual(cpu.pc_hits[0x1FB5], 0)
        self.assertEqual(cpu.words[0x478], _ROW[0])

    def test_archived_first_frame_reproduces_entire_pre_recovery_read(self):
        archive = _ROOT / "flash-sessions"
        traffic = archive / "fw202-to-fw206-003/loader-traffic.jsonl"
        with traffic.open(encoding="utf-8") as stream:
            block = next(
                bytes.fromhex(row["data_hex"]) for row in map(json.loads, stream)
                if row.get("direction") == "tx" and row["data_hex"].startswith("E3 ")
            )
        readback = parse_ihex((archive / "pickit-recovery-006/pre-recovery-read.hex").read_bytes())
        expected = PIC16F877A(readback)
        cpu = PIC16F877A(self.image)
        cpu.queue_uart(b"\xEA" + block)
        cpu.run(10_000)
        self.assertEqual(cpu.tx_bytes, b"\xEB\xE7")
        self.assertGreater(len(cpu.flash_writes), 2)
        self.assertEqual(set(cpu.flash_writes), {0x1E84})
        self.assertEqual(cpu.words[0x1E85], 0x0A00)  # 0x8A00 truncated to 14 bits
        self.assertEqual(len(cpu.words), 8192)
        self.assertEqual(cpu.words, expected.words)
        self.assertEqual(cpu.eeprom, expected.eeprom)


if __name__ == "__main__":
    unittest.main()
