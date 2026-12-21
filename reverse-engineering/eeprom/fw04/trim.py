"""2.02 supplemental trim trace. Run from the repository root, offline only."""
from itertools import product

from audit import CASES, FIELDS, direct, execute, inverse, pair, scale, start, write
from conditions import check_read


def trimmed_interval(off, trim, on=360):
    period = off + 650
    reciprocal = 65535 // period
    gain = (8960 + scale(3840, trim)) // 100
    divisor = scale(reciprocal << 7, gain) >> 7
    adjusted = (period * reciprocal // divisor) - on
    return adjusted if 0 <= adjusted < 32768 else 0


def run():
    rows = []
    for (fuel, selector), case in product((('a', 4), ('b', 0)), CASES):
        if not case.group.endswith(('fan', 'feed')):
            continue
        for (level, base), value in product(enumerate(case.base), (50, 100, 200)):
            suffix = f'.level_{level + 1}' if len(case.base) == 8 else ''
            name = f'fuel_{fuel}.{case.group}{suffix}'
            addr = FIELDS[name].address
            row = dict(field=name, setting=value)
            for trim in (0, 64, 128, 192, 255):
                c = start(case.entry, selector=selector, level=level)
                c.ram[0x2e] = c.ram[0x2f] = trim
                check_read(c, case.stop + 1, addr, value)
                if case.group.endswith('fan'):
                    x = min(255, direct(base, value))
                    expected = min(255, x * 7 // 10 + x * trim // 427)
                    seen = c.ram[0x33]
                else:
                    x = inverse(base, value)
                    assert pair(c, 0x41) == x
                    # Independently enter the subsequent feed-off event and retain RAM.
                    c.pc = 0x07a6
                    c.ram[0x0a] = 0
                    c.status = 0x18
                    c.events.clear()
                    assert not execute(c, 0x07d6)
                    seen = pair(c, 0x71)
                    assert pair(c, 0x3d) == seen
                    expected = trimmed_interval(x, trim)
                assert seen == expected, (name, value, trim, x, seen, expected)
                row['before_trim'] = x
                row[f'trim_{trim}'] = seen
            rows.append(row)
    return rows


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Re-run with assertions enabled.')
    result = run()
    assert len(result) == 120
    write('trim.csv', result)
    print('600 setting and trim combinations passed.')
