"""Recheck behavior at the application counter boundary using only synthetic RAM."""

import json
from pathlib import Path
import sys

from audit import (APPLICATION_SPECS, SOURCES, MAP, PIC16F877A, parse_ihex, checksum, check,
                   events, synthetic_controller_eeprom)

# Counter register, start at counter comparison, end on both paths.
BOUNDARIES = {
    "2.02": (0x70, 0x18B6, 0x18C0),
    "2.06": (0x71, 0x18B7, 0x18C1),
    "2.70": (0x70, 0x18B0, 0x18BA),
    "2.71": (0x70, 0x18D5, 0x18DF),
}


def sample(version, image, data, count):
    counter, start, stop = BOUNDARIES[version]
    end, reg, calculate, compare, *_ = MAP[version]
    cpu = PIC16F877A(image, data_eeprom=data)
    cpu.ram[reg] = 0x0F
    cpu.ram[counter] = count
    cpu.pc = start
    cpu.ram[0x0A] = (start >> 8) & 0x18
    cpu.run(40_000, until=lambda c: c.pc == stop)
    assert cpu.pc == stop and not cpu.stack
    assert cpu.ram[counter] == (0 if count > 240 else count)
    check(cpu.events)
    assert not cpu.flash_writes and not events(cpu.events, "eeprom_write")
    assert bytes(cpu.eeprom.values()) == data
    reads = [a for _, a in events(cpu.events, "eeprom_read")]
    checks = cpu.pc_hits[calculate]
    assert checks == cpu.pc_hits[compare]
    assert reads == (list(range(2, end + 1)) + [0, 1, 2]) * checks
    return checks, cpu.ram[reg] & 15


def controls(spec):
    version, relative, fmt = spec
    image = parse_ihex((SOURCES / relative).read_bytes())
    data = synthetic_controller_eeprom(fmt)
    end = MAP[version][0]
    cases = {"unchanged": data}

    for name, address in (("stored_high", 0), ("stored_low", 1), ("layout", 2),
                          ("identity", 3), ("spare", 0x23), ("table", 0x45),
                          ("last_in_span", end), ("end_of_memory", 255)):
        altered = bytearray(data)
        altered[address] ^= 1
        cases[name] = bytes(altered)
        if name in ("layout", "table", "identity"):
            altered[:2] = checksum(altered, end)
            cases[name + "_with_new_checksum"] = bytes(altered)

    outputs = {}
    for name, raw in cases.items():
        calculated = checksum(raw, end)
        bits = (raw[0] == calculated[0], raw[1] == calculated[1], raw[2] == fmt)
        expected = sum(int(ok) << i for i, ok in enumerate((all(bits), *bits)))
        assert sample(version, image, raw, 240) == (0, 15)
        observed = sample(version, image, raw, 241)
        assert observed == (1 if expected == 15 else 2, expected), (version, name, observed)
        outputs[name] = {"scans": observed[0], "status_low_nibble": f"{observed[1]:X}"}
    return {"version": version, "trials": 2 * len(cases), "at_F0_scans": 0, "at_F1": outputs}


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    report = json.dumps([controls(spec) for spec in APPLICATION_SPECS], indent=2) + "\n"
    if sys.argv[1:] == ["--check"]:
        assert report == Path(__file__).with_name("recheck.json").read_text(encoding="utf-8")
        print("Counter and validation branch tests match recheck.json.")
    else:
        print(report, end="")
