"""Run from the OpenMaxFire root. Offline cycle estimates for the OMF1 valid boot."""

from collections import Counter
from pathlib import Path
from struct import pack
import sys

sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / "src")]
from tools.firmware_pipeline import IHexImage
from tools.pic14_emulator import PIC16F877A, SFR_RCSTA
from tools.verify_omf_loader import (
    FORMATS, HANDOFF, application, expected_flash, synthetic_controller_eeprom,
)

CLOCK = 10_000_000 // 4


class SimpleTiming(PIC16F877A):
    """Only Timer1 at T1CON=31h. No electrical, oscillator or power-up delay."""

    cycles = 0

    def _tick_peripherals(self):
        # PIC14: taken skips and branches consume a second instruction cycle.
        op = self.words[self._instruction_pc]
        elapsed = 2 if self.pc != self._instruction_pc + 1 or op & 0x3800 == 0x2000 else 1
        self.cycles += elapsed
        if self.ram[0x10] & 1:
            assert self.ram[0x10] == 0x31
            # Approximate prescaler phase to within one tick.
            if self.cycles // 8 != (self.cycles - elapsed) // 8:
                timer = (self.ram[14] + self.ram[15] * 256 + 1) & 65535
                self.ram[15], self.ram[14] = divmod(timer, 256)
                if not timer:
                    self.ram[0x0C] |= 1


def main():
    case = ("5215", "2.06")
    flash = expected_flash(application(case))
    image = IHexImage(dict(enumerate(pack("<8192H", *flash))), Counter(), ())
    cpu = SimpleTiming(image, data_eeprom=synthetic_controller_eeprom(FORMATS[case[1]]),
                       fast_forward_delays=False)
    cpu.run(4_000_000, until=lambda c: c.ram[SFR_RCSTA] & 0x80)
    assert cpu.ram[SFR_RCSTA] == 0x90
    ready = cpu.cycles
    print(f"UART enable at {ready / CLOCK:.7f} s, {cpu.steps} instructions", flush=True)
    cpu.run(5_000_000, until=lambda c: c.pc in HANDOFF)
    assert cpu.pc == 0x1800
    print(f"Handoff at {cpu.cycles / CLOCK:.7f} s, {cpu.steps} instructions")
    print(f"UART enable to handoff {(cpu.cycles - ready) / CLOCK:.7f} s")


if __name__ == "__main__":
    main()
