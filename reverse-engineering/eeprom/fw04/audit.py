"""Reproduce the 2.02/04 field audit from repository root. Offline PIC fragments only."""
from copy import deepcopy
import csv
from dataclasses import dataclass
from pathlib import Path

from openmaxfire.configuration import configuration_schema
from tools.firmware_pipeline import parse_ihex
from tools.pic14_emulator import PIC16F877A

OUT = Path(__file__).resolve().parent
IMAGE = Path("reverse-engineering/firmware/2.02/extracted/Bixby_0202_260827_PICkit.hex")
BASE = PIC16F877A(parse_ihex(IMAGE.read_bytes()), data_eeprom=bytes(range(256)))
FIELDS = configuration_schema(4).by_name


def start(pc, bank=0, selector=0, level=0, valid=True):
    # Share only immutable instruction words. No flash or EEPROM writes permitted.
    c = deepcopy(BASE, {id(BASE.words): BASE.words})
    c.pc = pc
    c.status = 0x18 | bank << 5
    c.ram[0x0A] = (pc >> 8) & 0x18
    c.ram[0x7E] = int(valid)
    c.ram[0x50] = selector
    c.ram[0x4C] = 0x40 | level
    c.ram[0x44:0x46] = (360).to_bytes(2, 'little')
    c.ram[0x2E] = 128
    c.ram[0xA1] = 20
    return c


def execute(c, stop):
    c.run(5000, until=lambda p: p.pc == stop)
    assert c.pc == stop, (hex(c.pc), hex(stop))
    assert not c.flash_writes
    assert all(e.kind != 'eeprom_write' for e in c.events)
    return [e for e in c.events if e.kind == 'eeprom_read']


def pair(c, addr):
    return int.from_bytes(c.ram[addr:addr + 2], 'little')


# Independent integer transcription, including the PIC's 8-bit remainder.
def scale(x, factor):
    total = residual = 0
    for i in range(7, -1, -1):
        if factor & (1 << i):
            total = (total + x) & 0xffff
        residual = (residual + ((x & 1) << (i + 1))) & 0xff
        x >>= 1
        if residual > 128:
            residual -= 128
            x += 1
    return total


def direct(base, value):
    shifts = 0
    while base > 2047:
        base >>= 1
        shifts += 1
    x = scale(base, value)
    while x > 0x63d:
        x >>= 1
        shifts += 1
    return (scale(x, 164) << shifts) & 0xffff


def inverse(base, value, on=360):
    factor = 65535 // max(value, 1)
    x = (base + on) & 0xffff
    correction = 0
    while factor > 255:
        x = min(65535, x * 2 + correction)
        correction = x >> 8 if factor & 1 else 0
        factor >>= 1
    x = min(65535, x + correction)
    scaled = scale(x, factor)
    if x >= 32768 and factor > 128 and scaled < x:
        scaled = 65535
    return max(0, (scale(scaled, 100) >> 2) - on)


@dataclass(frozen=True)
class PathCase:
    group: str
    entry: int
    stop: int
    role: str
    base: tuple
    gate: str


CASES = (
    PathCase('fan', 0x06dd, 0x06f7, 'Exhaust fan before trim', (63, 74, 84, 95, 106, 116, 127, 132), 'Operating level'),
    PathCase('feed', 0x1c35, 0x1c6e, 'Feed-off interval before latch', (2844, 2314, 1953, 1643, 1398, 1216, 882, 652), 'Operating level'),
    PathCase('ash_increment', 0x0d04, 0x0d1d, 'Ash accumulator increment', (29,)*8, 'Feed restart'),
    PathCase('startup_fan', 0x14b6, 0x14ce, 'Startup fan before trim', (100,), 'Startup index 0'),
    PathCase('startup_feed', 0x1a54, 0x1a83, 'Startup feed-off interval before latch', (100,), 'Startup index 0'),
    PathCase('ash_dump_fan', 0x1702, 0x1717, 'Ash-dump fan before trim', (95,), 'Ash dump'),
    PathCase('ash_dump_feed', 0x1d51, 0x1d80, 'Ash-dump feed-off interval before latch', (1216,), 'Ash-dump index 0'),
    PathCase('startup_time_percent', 0x1aa4, 0x1ab3, 'Startup interval before offset', (720,), 'Startup with RAM 2D bit 2 set')
)


def probe(case, selector, level, location, value, valid=True):
    c = start(case.entry, selector=selector, level=level, valid=valid)
    c.eeprom[location] = value
    reads = execute(c, case.stop)
    if valid:
        assert len(reads) == 1 and reads[0].detail == f'EEPROM[0x{location:02X}]'
        assert reads[0].value == value and c.pc_hits[0x04c8] == 1
    else:
        assert reads == []
    base = case.base[level]
    if case.group.endswith('fan'):
        seen = c.ram[0xd0]
        expected = min(direct(base, value), 255) if valid else base
    elif case.group.endswith('feed'):
        seen = pair(c, 0xd3)
        expected = inverse(base, value) if valid else base
    elif case.group == 'ash_increment':
        seen = pair(c, 0x39)
        expected = value if valid else base
    else:
        seen = pair(c, 0x78)
        expected = direct(base, value) if valid else base
    assert seen == expected, (case.group, selector, level, value, seen, expected, valid)
    return seen


def traces(values):
    for case in CASES:
        for fuel, selector in (('a',4), ('b',0)):
            for level, base in enumerate(case.base):
                suffix = f'.level_{level + 1}' if len(case.base) == 8 else ''
                name = f'fuel_{fuel}.{case.group}{suffix}'
                location = FIELDS[name].address
                outputs = {v:probe(case, selector, level, location, v) for v in values}
                assert len(set(outputs.values())) > 1
                fallback = probe(case, selector, level, location, 173, False)
                yield dict(version='2.02', field=name, address=f'A{location:02X}', read_pc='04C8', role=case.role,
                           condition=f'Valid settings, Fuel {fuel.upper()}, {case.gate.lower()}{suffix.replace(".level_", " ")}',
                           evidence=f'{case.entry:04X} to {case.stop:04X} (exclusive), {len(outputs)} values, one read each',
                           observed='yes', base=base, invalid_fallback=fallback, distinct_outputs=len(set(outputs.values())),
                           **{f'at_{v}':outputs[v] for v in (0, 1, 50, 100, 200, 255)})


def write(name, rows):
    with (OUT/name).open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Re-run with assertions enabled.')
    results = list(traces(range(256)))
    assert len(results) == 58
    assert {r['address'] for r in results} == {f'A{i:02X}' for i in range(0x30,0x6a)}
    write('fields.csv', results)
    print('58 named settings, 14,848 value sweeps and 58 invalid-configuration controls passed.')
