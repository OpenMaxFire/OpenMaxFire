"""Bounded address and thermostat experiments. Run from the repository root."""
from __future__ import annotations

import copy
import csv
import hashlib
import json
from collections import Counter
from itertools import product
from pathlib import Path

from tools.firmware_pipeline import parse_ihex
from tools.pic14_emulator import PIC16F877A

OUT = Path(__file__).resolve().parent
SRC = Path("reverse-engineering/firmware")
# Literal or masked producer, RP0, first read address, number of successive reads.
# Entries begin at the caller BEFORE the effective offset has been calculated.
ROOTS = (
    (0x05A3, 0, 0x40, 1), (0x1BE0, 0, 0x48, 1), (0x0B98, 0, 0x50, 1),
    (0x14CE, 1, 0x58, 1), (0x1A18, 1, 0x59, 1), (0x158E, 1, 0x59, 1),
    (0x1547, 1, 0x5B, 1), (0x1A50, 1, 0x5B, 1), (0x1CFA, 1, 0x60, 1),
    (0x1CDA, 1, 0x61, 1), (0x1D75, 1, 0x61, 1), (0x1D31, 1, 0x62, 1),
    (0x1D98, 0, 0x62, 1), (0x1DF7, 0, 0x62, 1), (0x15F7, 0, 0x63, 1),
    (0x07BE, 0, 0x64, 1), (0x0C41, 0, 0x68, 2),
)
# Every direct BSF 0C,0 below the loader on the archived PICkit 2.06 image.
DIRECT = {
    0x040C: "shared fuel lookup", 0x070C: "checksum loop", 0x072C: "stored high",
    0x073C: "stored low", 0x074C: "format", 0x07A9: "ash timing and target",
    0x0C54: "convection low", 0x0C62: "convection high", 0x123E: "service write echo",
    0x125D: "service read", 0x160A: "ash level",
}
# All matching encoded CALL operands, including aliases across program pages.
CALLS = {
    0x3FF: [0x458, 0xB3C, 0x1441], 0x451: [0x4BE, 0x154B, 0x1A55],
    0x4A6: [0x5AE, 0x14D2, 0x1CFF], 0x4AE: [0x1A1C, 0x1BED, 0x1CDE, 0x1D79],
    0x417: [0x14B6, 0x1597], 0x798: [0x7C2, 0x1D36, 0x1D9E, 0x1DFD],
    0x5F7: [0x1C39, 0x1C43, 0x1CED],
}


def make(version):
    directory = SRC / version / "extracted"
    source, = directory.glob("*PICkit*.hex" if version == "2.06" else "*.hex")
    blob = source.read_bytes()
    return PIC16F877A(parse_ihex(blob), data_eeprom=bytes(256)), hashlib.sha256(blob).hexdigest()


def start(seed, pc, bank, fuel_b):
    cpu = copy.deepcopy(seed, {id(seed.words): seed.words})
    cpu.pc = pc
    cpu.status = 0x18 | bank << 5
    cpu.ram[0x0A] = pc >> 8 & 0x18
    cpu.ram[0x51] = 0 if fuel_b else 4
    cpu.ram[0xA0] = 1
    return cpu


def reads(cpu):
    return [int(e.detail[-3:-1], 16) for e in cpu.events if e.kind == 'eeprom_read']


def audit_calls(seed):
    code = {pc: op for pc, op in seed.words.items() if pc < 0x1E80}
    assert sorted(pc for pc, op in code.items() if op == 0x140C) == sorted(DIRECT)
    for target, expected in CALLS.items():
        assert sorted(pc for pc, op in code.items() if op == 0x2000 + target) == expected
    # The branch feeding the common ash increment path is a GOTO.
    assert [pc for pc, op in code.items() if op == 0x2B35] == [0xBA3]
    rows = []
    reached = set()
    for pc, bank, base, count in ROOTS:
        for fuel_b in (False, True):
            seen = set()
            indexed = base in (0x40, 0x48, 0x50)
            for level in range(256 if indexed else 1):
                cpu = start(seed, pc, bank, fuel_b)
                cpu.ram[0x4C] = level
                # Choose the direct feed adjustment path.
                cpu.ram[0x6F] = 0
                for _ in range(600):
                    cpu.step()
                    if len(cpu.events) >= count and len(reads(cpu)) == count:
                        break
                first = base + 0x30 * fuel_b + (level % 8 if indexed else 0)
                expected = list(range(first, first + count))
                assert reads(cpu) == expected, (hex(pc), fuel_b, level, reads(cpu), expected, hex(cpu.pc))
                seen.update(expected)
                reached.update(cpu.pc_hits)
            rows.append((f"{pc:04X}", "B" if fuel_b else "A", level + 1,
                         " ".join(f"A{x:02X}" for x in sorted(seen))))
    for t, pcs in CALLS.items():
        if t != 0x5F7:
            assert set(pcs) <= reached, (hex(t), set(pcs) - reached)
    assert not ({0x70C, 0x72C, 0x73C, 0x74C, 0x123E, 0x125D} & reached)
    assert set(DIRECT) & reached == {0x40C, 0x7A9, 0xC54, 0xC62, 0x160A}
    return rows


def legacy(seed):
    outcomes = Counter()
    for fuel_b, current, request, override, value in product((False, True), range(8), (0, 8), (0, 2), range(256)):
        cpu = start(seed, 0x1C2E, 0, fuel_b)
        cpu.eeprom[0x9A] = value
        cpu.eeprom[0x63] = cpu.eeprom[0x93] = 6
        cpu.ram[0x4C] = 0x40 | current | request
        cpu.ram[0x5D] = 7 - current
        cpu.ram[0x50] = override
        cpu.run(200, until=lambda c: c.pc in (0x1C4B, 0x1CA6))
        assert cpu.pc in (0x1C4B, 0x1CA6)
        if override:
            assert reads(cpu) == [0x93 if fuel_b else 0x63] * (1 if current == 5 else 2)
            assert cpu.pc == 0x1CA6 if current == 5 else cpu.ram[0x7C] == 5
            outcomes["ash priority"] += 1
        else:
            assert reads(cpu) == []
            assert cpu.ram[0x7C] == (0 if request else 7 - current)
            outcomes["fixed level 1" if request else "selection retained"] += 1
    return dict(outcomes)


def later(seed, delta):
    outcomes = Counter()
    for fuel_b, current, request, value in product((False, True), range(8), (0, 8), range(256)):
        cpu = start(seed, 0x1C5A + delta, 0, fuel_b)
        offset = 0x9A if fuel_b else 0x6A
        cpu.eeprom[offset] = value
        cpu.ram[0x4C] = 0x40 | current | request
        cpu.ram[0x5D] = 7 - current
        cpu.ram[0x50] = 0
        cpu.run(120, until=lambda c: c.pc in (0x1C8B + delta, 0x1C8F + delta, 0x1C88 + delta))
        if not request:
            assert reads(cpu) == [] and cpu.pc == 0x1C8F + delta and cpu.ram[0x76] == 7 - current
            outcomes["selection retained"] += 1
        else:
            assert reads(cpu) == [offset]
            if value == current == 0:
                assert cpu.pc == 0x1C88 + delta and cpu.ram[0x50] & 32
                outcomes["zero at lowest level sets flag"] += 1
            else:
                assert cpu.pc == 0x1C8B + delta and cpu.ram[0x76] == max(0, value - 1)
                outcomes["operand observed before comparison"] += 1
    return dict(outcomes)


def main():
    if not __debug__:
        raise SystemExit("Enable Python assertions.")
    report = {}
    for version in ("2.06", "2.70", "2.71"):
        seed, digest = make(version)
        if version == "2.06":
            paths = audit_calls(seed)
            counts = legacy(seed)
        else:
            counts = later(seed, 0 if version == "2.70" else 0x25)
        report[version] = {"input_sha256": digest, "target_cases": counts}
    with (OUT / "selectors.csv").open("w", newline="", encoding="utf8") as fp:
        writer = csv.writer(fp, lineterminator="\n")
        writer.writerow(("producer_pc_206", "fuel", "tests", "offsets_read"))
        writer.writerows(paths)
    (OUT / "thermostat.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
