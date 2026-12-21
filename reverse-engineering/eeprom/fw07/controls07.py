"""Cross-check conditional branches, timing controls and lean threshold propagation."""
from copy import deepcopy
from pathlib import Path

from tools.firmware_pipeline import parse_ihex
from tools.pic14_emulator import PIC16F877A
from trace07 import percent, word


def check(version):
    image, = Path("reverse-engineering/firmware", version, "extracted").glob("*.hex")
    original = PIC16F877A(parse_ihex(image.read_bytes()), data_eeprom=bytes(range(256)),
                          fast_forward_delays=False)
    later = version == "2.71"
    count = 0

    def loc(x, y):
        return y if later else x

    def run(start, end, registers, data, reads, bank=0):
        nonlocal count
        c = deepcopy(original, {id(original.words): original.words})
        c.pc = start
        c.status = 0x18 | (bank << 5)
        c.ram[0x0A] = (start >> 8) & 0x18
        c.ram[0x51] = 4 if offset == 0 else 0
        c.ram[0x7E] = 1
        c.eeprom.update({a + offset: value for a, value in data.items()})
        for i, value in registers.items():
            c.ram[i] = value
        c.run(4000, until=lambda cpu: cpu.pc == end)
        assert c.pc == end, (version, hex(start), hex(c.pc))
        assert [e.detail for e in c.events if e.kind == "eeprom_read"] == [
            f"EEPROM[0x{a + offset:02X}]" for a in reads]
        assert not c.flash_writes and not any("write" in e.kind for e in c.events)
        count += 1
        return c

    for offset in (0, 0x30):
        # Calibration disabled, or application gate absent.
        c = run(0x0586, 0x0598, {0x7E: 0, 0x4C: 0x42}, {}, [])
        assert word(c, 0x78) == 90 * 24
        c = run(loc(0x1BE3, 0x1C08), loc(0x1576, 0x154F), {0x7E: 0}, {}, [])
        assert word(c, 0x78) == 7200
        c = run(loc(0x0C0F, 0x0C61), loc(0x0C1B, 0x0C6D), {0x7E: 0}, {}, [])
        assert word(c, 0x39) == 16
        c = run(loc(0x0CB0, 0x0D02), loc(0x0CDD, 0x0D2F), {0x7E: 0}, {}, [])
        assert c.ram[0xCA:0xCC] == bytes((90, 170))
        c = run(loc(0x16A7, 0x1684), loc(0x16CD, 0x16AA), {0x7E: 0}, {}, [])
        assert c.ram[0x78] == 3
        c = run(0x0913, 0x0918, {0x7E: 0}, {}, [])
        assert c.ram[0x78] == 100
        run(loc(0x1C74, 0x1C99), loc(0x1C8F, 0x1CB4), {0x4C: 0}, {}, [])
        run(0x0504, 0x051D, {0x50: 0}, {}, [])
        run(loc(0x14CD, 0x14A6), loc(0x14F3, 0x14CC), {0x4C: 0x40, 0x6E: 2}, {}, [])
        run(loc(0x14CD, 0x14A6), loc(0x14F3, 0x14CC), {0x4C: 0x20, 0x6E: 3}, {}, [])
        # Check both timing callers under distinct startup states, including
        # opposite values at the neighboring BixCheck startup and igniter fields.
        for timer in (0, 9, 10, 255):
            for mode in (0, 4):
                for startup in (0, 75, 255):
                    for ignition in (0, 75, 100, 255):
                        regs = {0x59: timer, 0x2D: mode}
                        data = {0x5A: startup, 0x5B: ignition}
                        extra = 0 if mode else 540
                        c = run(loc(0x15C8, 0x15A1), loc(0x1609, 0x15E2),
                                regs, data, [0x5B])
                        base = 2880 + 45 * max(10 - timer, 0) + extra
                        assert word(c, 0x78) == percent(base, ignition)
                        c = run(loc(0x1A4F, 0x1A74), loc(0x1A6A, 0x1A8F),
                                regs, data, [0x5B])
                        assert word(c, 0x78) == percent(720 + extra, ignition)
        # Feed a computed threshold into its separate sample-comparison
        # fragment. This explicitly bridges two local fragments, not elapsed time.
        c = run(loc(0x0EB5, 0x0ED1), loc(0x0EE6, 0x0EFF),
                {0x4C: 0x42, 0x6B: 50, 0xA0: loc(0x17, 0x1E)},
                {0x64: 100, 0x6E: 0, 0x6B: 32}, [0x64, 0x6E, 0x6B], bank=1)
        threshold = c.ram[0xA1]
        assert threshold == loc(0, 8)
        for sample in (0, 41, 42, 45, 49, 50, 255):
            # Stop immediately before increment, or at the alternate branch.
            increment = loc(0x0B4E, 0x0B7D)
            before = sample < 50 - threshold
            c = run(loc(0x0B39, 0x0B68), increment if before else loc(0x0B50, 0x0B8D),
                    {0xA1: threshold, 0x6B: 50, 0x63: sample, 0x74: 0}, {}, [], bank=1)
    return count


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O")
    for version in ("2.70", "2.71"):
        print(version, check(version), "branch and timing controls passed")
