"""Exercise the PIC cooldown, thermocouple and tachometer code in patched images.

Entry PCs and peripheral stimuli are synthetic. This executes the stock decision
and measurement instructions, not the entire scheduler or a physical cooldown.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product

from tools.omf_patch import LAYOUTS, patched_application
from tools.omf_patch_fixture import TestInstrument, instrument, qualified


@dataclass(frozen=True)
class _Paths:
    check: int
    accept: int
    deny: int
    ticks: int
    points: int
    tach: int
    adc: int
    adc_end: int


_PATHS = {
    "2.02": _Paths(0x199D, 0x19AF, 0x1DA0, 0x0E10, 0x22, 0x01AB, 0x0392, 0x03A8),
    "2.06": _Paths(0x194B, 0x195E, 0x1E25, 0x1518, 0x13, 0x0178, 0x031F, 0x033A),
    "2.70": _Paths(0x194B, 0x1964, 0x1E3D, 0x1518, 0x13, 0x015C, 0x02F6, 0x0310),
    "2.71": _Paths(0x1970, 0x1989, 0x1E5D, 0x1518, 0x13, 0x015C, 0x02F6, 0x0310),
}


def _check(cpu, result, label):
    if not result:
        raise AssertionError(f"{cpu.version} at {cpu.pc:04X}: {label}")


def _adc(cpu: TestInstrument, points: int) -> bool:
    """Run the AN1 selection, RB1 exclusion, conversion and store."""
    path = _PATHS[cpu.version]
    store = 0x03A4 if cpu.version == "2.02" else path.adc_end - 1
    before = cpu.pc_hits[store]
    cpu.ram[0x2C] = 1
    cpu.set_adc_input(1, points << 2)
    cpu.pc = path.adc
    cpu.run(500, until=lambda chip: chip.pc == path.adc_end)
    _check(cpu, cpu.pc == path.adc_end, "ADC timeout")
    return cpu.pc_hits[store] == before + 1


def _tach(cpu: TestInstrument, edges: int, overflow: bool = False) -> bool:
    """Replay one RB0 tick. Supply external edges at the TMR0 read only.

    The general emulator increments TMR0 on every instruction even in external
    counter mode. Drive the modeled peripheral, never the firmware result.
    """
    start = _PATHS[cpu.version].tach
    cpu.pc = start
    end = start + 11
    cpu.run(12, until=lambda chip: chip.pc in (start + 5, end))
    if cpu.pc == end:
        return False
    _check(cpu, cpu.pc == start + 5, "missing TMR0 read")
    cpu.ram[1] = edges
    cpu.ram[0x0B] = (cpu.ram[0x0B] & ~4) | (4 if overflow else 0)
    before = cpu.pc_hits[start + 8]
    cpu.run(10, until=lambda chip: chip.pc == end)
    _check(cpu, cpu.pc == end and cpu.pc_hits[start + 8] == before + 1,
           "missing tachometer latch")
    return True


def observe_cold(cpu: TestInstrument) -> None:
    """Collect four virtual cold observations on a clone of a seeded idle PIC.

    The caller supplies the board reading and idle state. Only the measurement
    results and fixture history return to the caller, preserving parser timing.
    A virtual cold reference is independent of the PIC's two sample paths.
    """
    probe = cpu.clone()
    probe.status = 0x18
    probe.ram[0x0A] = 0
    probe.ram[0x0B] &= 0x7F
    probe.ram[0x35] = 0  # Counter starts cleared at the end of cooldown.
    tc = LAYOUTS[probe.version].tc
    for interval in (32, 30, 30, 30):
        for tick in range(1, interval + 1):
            tach = _tach(probe, 0)
            _check(probe, tach == (tick == interval), "unexpected tach cadence")
        fresh = _adc(probe, 5)
        probe.observe(fresh_adc=fresh, fresh_tach=tach, cold_reference=True)
        _check(probe, probe.ram[tc] == 5 and probe.ram[0x34] == 0, "cold fixture inputs")
    _check(probe, qualified(probe.history, probe.tick), "cold fixture rejected")
    for addr in (tc, 0x34, 0x35):
        cpu.ram[addr] = probe.ram[addr]
    cpu.history, cpu.tick = probe.history, probe.tick


def verify_sensors(case: tuple[str, str]) -> dict[str, int]:
    """Check stock comparison boundaries and measurement paths in one overlay."""
    version = case[1]
    layout = LAYOUTS[version]
    path = _PATHS[version]
    cpu = instrument(patched_application(case), version)
    counts = {"cooldown_branches": 0, "adc_paths": 0, "tach_ticks": 0,
              "tach_latches": 0, "cold_observations": 0}
    for count, points, pump in product(
            (0, path.ticks - 1, path.ticks, 65535),
            (0, 1, path.points, path.points + 1, 255), (False, True)):
        cpu.pc = path.check
        cpu.ram[0x0A] = 0x18
        cpu.ram[0x4A] = count & 0xFF
        cpu.ram[0x4B] = count >> 8
        cpu.ram[layout.tc] = points
        cpu.ram[layout.tc - 1] = 0x20 if pump else 0
        cpu.run(64, until=lambda chip: chip.pc in (path.accept, path.deny))
        elapsed = count >= path.ticks
        low = points <= path.points
        # These are stock branches, not a recovery safety criterion.
        ready = (elapsed or low) if version == "2.02" else (elapsed and low)
        expected = path.accept if ready and not pump else path.deny
        _check(cpu, cpu.pc == expected, f"cooldown {count=} {points=} {pump=}")
        counts["cooldown_branches"] += 1

    cpu.ram[0x0A] = 0
    for blocked, points in product((True, False), (0, 5, path.points, path.points + 1, 255)):
        cpu.ram[6] = 2 if blocked else 0
        cpu.ram[layout.tc] = 8
        fresh = _adc(cpu, points)
        _check(cpu, fresh != blocked and cpu.ram[layout.tc] == (8 if blocked else points),
               f"ADC {blocked=} {points=}")
        counts["adc_paths"] += 1

    for interval, edges, overflow in ((32, 0, False), (30, 17, False), (30, 0, True)):
        for tick in range(1, interval + 1):
            old = cpu.ram[0x34]
            latched = _tach(cpu, edges, overflow)
            _check(cpu, latched == (tick == interval), "tachometer cadence")
            expected = (255 if overflow else edges) if latched else old
            _check(cpu, cpu.ram[0x34] == expected, "tachometer value")
            _check(cpu, bool(cpu.ram[0x35] & 0x80) == (counts["tach_ticks"] >= 31),
                   "post-shutdown refresh marker")
            counts["tach_ticks"] += 1
            counts["tach_latches"] += int(latched)

    idle = instrument(patched_application(case), version)
    idle.ram[0x4C] = idle.ram[0x43] = 0x20
    idle.ram[layout.board] = 21
    observe_cold(idle)
    counts["cold_observations"] = len(idle.history)
    return counts
