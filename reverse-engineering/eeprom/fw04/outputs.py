"""Follow selected 2.02 settings to command registers and the startup cutoff."""
from itertools import product
from audit import CASES, FIELDS, direct, inverse, pair, start, write
from conditions import store, check_read


def commands():
    count = 0
    for case in CASES:
        if not case.group.endswith(('fan', 'feed')):
            continue
        for (fuel,selector), (level, base), value in product(
                (('a',4),('b',0)), enumerate(case.base), (0,1,50,100,200,255)):
            suffix = f'.level_{level + 1}' if len(case.base) == 8 else ''
            location = FIELDS[f'fuel_{fuel}.{case.group}{suffix}'].address
            c = start(case.entry,selector=selector,level=level)
            # 060C and 075D return to the word after the call.
            check_read(c, case.stop+1, location,value)
            if case.group.endswith('fan'):
                v = min(255, direct(base,value))
                expected = min(255, v * 7 // 10 + 128 * v // 427)
                assert c.ram[0x33] == expected, (case.group,level,value,v,c.ram[0x33],expected)
            else:
                expected = inverse(base,value)
                assert pair(c,0x3d) == pair(c,0x41) == expected
            count += 1
    return count


def cutoff():
    count = 0
    for fuel, both, raw, triggered, after in product(
            (0,4), (0,4), (0,1,50,100,200,255), (False,True), (False,True)):
        c = start(0x1a96,selector=fuel)
        addr = 0x4c if fuel else 0x69
        c.ram[0x4c] = 0x30
        c.ram[0x2d] = both | 0x80
        c.ram[0x58] = 10
        c.ram[0x59] = 20
        c.ram[0x56] = 56 if triggered else 55
        if triggered:
            elapsed = 42 if after else 37
            expected = elapsed + direct(720 if both else 1260,raw)
        else:
            expected = 756 + direct(2880 if both else 3420,raw)
            elapsed = expected if after else expected - 1
        store(c,0x4a,elapsed)
        end = 0x1af9 if elapsed >= expected else 0x1b20
        check_read(c, end, addr, raw)
        assert pair(c,0x5a) == expected
        assert bool(c.ram[0x2d] & 128) == (elapsed < expected)
        assert bool(c.pc_hits[0x2fc]) == (elapsed >= expected)
        count += 1
    return count


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Re-run with assertions enabled.')
    results = []
    for run in (commands,cutoff):
        n = run()
        print(run.__name__,n)
        results.append(dict(experiment=run.__name__, passed=n))
    write('outputs.csv',results)
