"""Contrast acknowledgment versus storage in isolated emulator controls."""
from __future__ import annotations

import json
from pathlib import Path
import sys

from audit import (APPLICATION_SPECS, SOURCES, MAP, PIC16F877A, parse_ihex, check, events,
                   synthetic_controller_eeprom, boot, execute_request)

class HeldCell(dict):
    """Synthetic write has no persistent effect. Peripherals still signal completion."""
    def __init__(self, values, address):
        super().__init__(values)
        self.address = address
        self.attempts = 0

    def __setitem__(self, addr, value):
        assert addr == self.address
        self.attempts += 1


def application(spec):
    version, relative, fmt = spec
    image = parse_ihex((SOURCES / relative).read_bytes())
    data = synthetic_controller_eeprom(fmt)
    base = boot(image, version, data)
    base.events.clear()
    base.recent.clear()
    base.pc_hits.clear()
    selected = (0, 1, 2, 3, 0x23, 0x45, 0x57, 0x9A, 0xFF)
    for addr in selected:
        cpu = base.clone()
        cpu.eeprom = HeldCell(cpu.eeprom, addr)
        request = f"AW{addr:02X}{data[addr] ^ 1:02X}".encode()
        result = execute_request(cpu, request, step_limit=25_000)
        assert not result.error
        check(result.events)
        assert events(result.events, "eeprom_write") == [(MAP[version][4], addr)]
        assert cpu.eeprom.attempts == 1 and bytes(cpu.eeprom.values()) == data
        expect = request if fmt == 4 else f"AW{addr:02X}{data[addr]:02X}".encode()
        assert result.response.upper().strip() == expect
        assert not cpu.flash_writes
    return {"version": version, "held_cell_trials": len(selected),
            "returned_value": "request" if fmt == 4 else "stored"}


def resident():
    # The two PICkit images have the same resident routine. Use only its data
    # branch. Start immediately after packet validation, with one synthetic cell.
    paths = [SOURCES / spec for spec in
             ("2.02/extracted/Bixby_0202_260827_PICkit.hex",
              "2.06/extracted/Bixby_02060021_PICkit.hex")]
    images = [parse_ihex(p.read_bytes()) for p in paths]
    regions = [tuple(w[i] for i in range(0x1F50, 0x1FBE)) for w in (im.words for im in images)]
    assert regions[0] == regions[1]
    data = synthetic_controller_eeprom(7)
    base = PIC16F877A(images[0], data_eeprom=data)
    for held in (False, True):
        for addr in range(256):
            cpu = base.clone()
            cpu.pc = 0x1F50
            cpu.stack.append(0x1E80)  # Stop before executing our sentinel.
            cpu.ram[0x0A] = 0x18
            cpu.ram[0x71] = 2
            cpu.ram[0x75] = addr
            cpu.ram[0x76] = 0x21
            cpu.ram[0x20:0x22] = bytes([0, data[addr] ^ 1])
            if held:
                cpu.eeprom = HeldCell(cpu.eeprom, addr)
            cpu.run(500, until=lambda c: c.pc == 0x1E80)
            assert cpu.pc == 0x1E80 and not cpu.stack and cpu.w == int(not held)
            check(cpu.events)
            assert not cpu.flash_writes
            n = 2 if held else 1
            assert events(cpu.events, "eeprom_write") == [(0x1F93, addr)] * n
            assert events(cpu.events, "eeprom_read") == [(0x1FA4, addr)] * n
            expected = bytearray(data)
            if held:
                assert cpu.eeprom.attempts == 2
            else:
                expected[addr] ^= 1
            assert bytes(cpu.eeprom.values()) == expected
    return dict(ordinary_trials=256, held_cell_trials=256, ordinary_attempts=1,
                held_attempts=2, program_writes=0)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    data = {"stock_resident": resident(), "application": [application(s) for s in APPLICATION_SPECS]}
    report = json.dumps(data, indent=2) + "\n"
    if sys.argv[1:] == ["--check"]:
        assert report == Path(__file__).with_name("reply.json").read_text(encoding="utf-8")
        print("Held-cell tests match reply.json.")
    else:
        print(report, end="")
