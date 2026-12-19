"""A virtual test instrument for the recovery guard, with no physical input.

A 16F877A implements only the low five bits of PCLATH. The offline test
instrument supplies one extra read-only bit at the final veto instruction.
It never changes program words, the PC, or the return stack. Neither the
ordinary PIC model nor a real device supplies that positive evidence.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from struct import pack

from tools.firmware_pipeline import IHexImage
from tools.omf_patch import LAYOUTS, MODEL_GATE
from tools.pic14_emulator import PIC16F877A, SFR_PCLATH, synthetic_controller_eeprom
from tools.verify_omf_loader import FORMATS, expected_flash


@dataclass(frozen=True)
class Reading:
    """One scheduled sample from the virtual fixture. Ticks are not seconds."""
    tick: int
    fresh_adc: bool
    fresh_tach: bool
    off_idle: bool
    points: int
    board: int
    cold_reference: bool


def qualified(history: tuple[Reading, ...], now: int) -> bool:
    # Illustrative vetoes, not a physical cold threshold or a real dwell time.
    if len(history) < 4:
        return False
    last = history[-4:]
    return all(
        s.tick == now - 3 + i and s.fresh_adc and s.fresh_tach and s.off_idle
        and s.cold_reference and 1 <= s.points <= 6 and 1 <= s.board <= 21
        and (i == 0 or (s.points <= last[i-1].points and s.board <= last[i-1].board))
        for i, s in enumerate(last)
    )


class TestInstrument(PIC16F877A):
    """The cold reference is synthetic and never derived from a serial reply."""
    __test__ = False
    history: tuple[Reading, ...] = ()
    tick = 0
    version: str

    def observe(self, *, fresh_adc: bool, fresh_tach: bool, cold_reference: bool):
        l = LAYOUTS[self.version]
        self.tick += 1
        self.history = (*self.history[-3:], Reading(
            self.tick, fresh_adc, fresh_tach, self.idle(), self.ram[l.tc],
            self.ram[l.board], cold_reference,
        ))

    def idle(self):
        l = LAYOUTS[self.version]
        r = self.ram
        return bool(
            r[0x4C] == 0x20 and not any(r[f] for f in (
                0x29, 0x33, 0x34, 0x37, 0x38, 0x48, l.alarm,
                l.button, l.button + 1, l.tc + 1,
            ))
            and r[0x35] & 0x80 and r[0x43] & 0x20
            and not (r[0x2D] & 0x80 or r[0x30] & 0x40 or r[l.tc-1] & 0x20
                     or r[l.selector] & 0x28 or r[l.button-1] & 8
                     or r[l.alarm+1] & 0x21 or r[l.flags] & 0xC0
                     or self._read_effective(6) & 0x2A or self._read_effective(7) & 3)
        )

    def step(self):
        # Do not let a pending ISR erase evidence of a transient fault or
        # a non-idle state between the final observation and the PIC veto.
        if self.history and self.pc != MODEL_GATE and not self.idle():
            self.history = ()
        return super().step()

    def _read_effective(self, address):
        value = super()._read_effective(address)
        if address != SFR_PCLATH:
            return value
        value &= 0x1F
        if self._instruction_pc != MODEL_GATE or not qualified(self.history, self.tick):
            return value
        l = LAYOUTS[self.version]
        last = self.history[-1]
        if (self.stack or self.rx_queue or self.ram[0xC0] or self.ram[0x0B] & 0x80
                or self.ram[0x18C] & 7 or self.ram[0x18] & 6
                or self.ram[l.board] != last.board or self.ram[l.tc] != last.points
                or not self.idle()):
            return value
        return value | 0x80


def instrument(app, version: str):
    flash = expected_flash(app)
    image = IHexImage(dict(enumerate(pack("<8192H", *flash))), Counter(), ())
    cpu = TestInstrument(image, data_eeprom=synthetic_controller_eeprom(FORMATS[version]),
                         fast_forward_delays=False)
    cpu.version = version
    return cpu
