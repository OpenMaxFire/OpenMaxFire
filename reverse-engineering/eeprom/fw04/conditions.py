"""Additional consumer branches and ROM constants, 2.02 only. No physical operations."""
from itertools import product
from audit import direct, execute, inverse, pair, scale, start, write


def store(c, addr, value):
    c.ram[addr:addr + 2] = value.to_bytes(2, 'little')


def check_read(c, end, addr, value):
    c.eeprom[addr] = value
    reads = execute(c, end)
    assert len(reads) == 1 and reads[0].detail == f'EEPROM[0x{addr:02X}]'
    assert reads[0].value == value and c.pc_hits[0x04c8] == 1


def transitions():
    # Read through thermostat, accumulation and ash-dump overrides to selection or dispatch.
    count = 0
    for fuel, current, selected, thermostat, ramping, active, ash in product(
            (0,4), range(8), range(8), (0,8), (0,16), (0,2), (0,59999,60000,60001,65535)):
        c = start(0x1ca9, selector=fuel, level=current | thermostat | ramping)
        store(c, 0x39, ash)
        c.ram[0x5c] = selected
        c.ram[0x4f] = active
        dumping = bool(active) or ash >= 60000
        entering = dumping and current == 3 and not ramping
        end = 0x1d3b if entering else 0x1cd0
        assert not execute(c,end)
        assert pair(c, 0x39) == (ash - 60000 if ash >= 60000 else ash)
        assert bool(c.ram[0x4f] & 2) == dumping
        if not entering:
            expected = 3 if dumping else 0 if thermostat else selected
            assert c.ram[0x76] == expected
        count += 1
    return count


def convection():
    count = 0
    for raw, state, hold, keep in product(range(256), range(0, 128, 16), (0,100), (0,8)):
        c = start(0x0901)
        c.ram[0x4c] = state
        c.ram[0x50] = keep
        c.ram[0x56] = raw
        c.ram[0x6a] = hold
        c.ram[0x29] = 47
        assert not execute(c,0x0945)
        if raw < 20:
            expected = 47 if keep else 0
        elif raw > 130:
            expected = 100
        else:
            x = max(raw,hold) if state in (0x40,0x50) else raw
            minimum = 30 if state in (0x30,0x40,0x50) else 0
            expected = min(100, max(minimum, scale(x,98)))
        assert c.ram[0x29] == expected, (raw,state,hold,keep,expected,c.ram[0x29])
        count += 1
    return count


def ash_timing():
    count = 0
    for phase, timer in product((0,1,2), (0,359,360,361,719,720,721,65535)):
        c = start(0x1719)
        store(c,0x4a,timer)
        c.ram[0x7d] = phase
        advance = phase < 2 and timer >= (phase + 1) * 360
        end = 0x173d if advance else 0x1767
        assert not execute(c,end)
        assert c.ram[0x7d] == phase + int(advance)
        count += 1
    return count


def alternate_callers():
    count = 0
    for selector, value in product((4,0), (0,1,50,100,200,255)):
        delta = 0 if selector else 29
        # Alternative 1,260 count startup branch plus elapsed count.
        for flag, base in ((0,1260),(4,720)):
            c = start(0x1aa2,selector=selector)
            c.ram[0x2d] = flag
            store(c,0x4a,117)
            check_read(c,0x1ad5,0x4c + delta,value)
            assert pair(c,0x5a) == direct(base,value) + 117
            count += 1
        # Late startup timeout, which also depends on RAM 58 and 2D.2.
        for flag, board in product((0,4),(0,9,10,100)):
            base = (2880 if flag else 3420) + 36 * max(0,10 - board)
            c = start(0x14f9,selector=selector)
            c.ram[0x2d] = flag
            c.ram[0x58] = board
            store(c,0xca,756)
            check_read(c,0x1549,0x4c + delta,value)
            assert pair(c,0x78) == direct(base,value) + 756
            count += 1
        # Second feed caller under startup flags, including level-one override.
        for flags in (0x43,0x42,0x41,0):
            c = start(0x154a,selector=selector)
            c.ram[0x4e] = flags
            c.ram[0x7d] = 1
            row = {0x43:(0x1565,0x38,2844),0:(0x15ea,0x49,650)}.get(flags,(0x159e,0x49,1010))
            end, location, base = row
            check_read(c,end,location + delta,value)
            assert pair(c,0x78) == inverse(base,value)
            count += 1
        for index, base in enumerate((100,650,1300,1800)):
            c = start(0x1a54,selector=selector)
            c.ram[0x7d] = index
            check_read(c,0x1a83,0x49 + delta,value)
            assert pair(c,0xd3) == inverse(base,value)
            count += 1
        for index, base in enumerate((100,105,110,115,120,125,125)):
            c = start(0x14b6,selector=selector)
            c.ram[0x7c] = index
            check_read(c,0x14ce,0x48 + delta,value)
            assert c.ram[0xd0] == min(255,direct(base,value))
            count += 1
        for index, base in ((1,652),(2,1216)):
            c = start(0x173d,selector=selector)
            c.ram[0x7d] = index
            check_read(c,0x1765,0x4b + delta,value)
            assert pair(c,0xd3) == inverse(base,value)
            count += 1
        # Carry out of RAM 39.
        c = start(0x0d04, selector=selector)
        store(c,0x39,0x12ff)
        check_read(c,0x0d1d,0x40 + delta,value)
        assert pair(c,0x39) == 0x12ff + value
        count += 1
    return count


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Re-run with assertions enabled.')
    results = []
    for run in (transitions, convection, ash_timing, alternate_callers):
        n = run()
        print(run.__name__, n, flush=True)
        results.append(dict(experiment=run.__name__, passed=n))
    write('conditions.csv', results)
