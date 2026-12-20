"""Replay EEPROM service and startup checks in the PIC emulator. No device I/O.

Run from the source root with PYTHONPATH=src:tests:. and Python 3.11+.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from tools.firmware_pipeline import CW_HANDLER_MATRIX, CW_EXIT_PC, STATE_DISPATCH_PC, parse_ihex
from tools.pic14_emulator import (APPLICATION_SPECS, PIC16F877A, execute_request,
                                  execute_silent_write, synthetic_controller_eeprom)

SOURCES = Path("reverse-engineering/firmware")
# Last byte covered, status register, calculation, comparison, raw byte writer,
# high and low checksum writers. Program addresses are PIC words.
MAP = {
    "2.02": (0x69, 0x7E, 0x08B0, 0x08D3, 0x124D, 0x10BD, 0x10DD),
    "2.06": (0x9A, 0xA0, 0x06FD, 0x0722, 0x122F, 0x104F, 0x106E),
    "2.70": (0xFF, 0x7E, 0x06F6, 0x071E, 0x131C, 0x1159, 0x1178),
    "2.71": (0xFF, 0x7E, 0x06F6, 0x071E, 0x12F9, 0x112F, 0x114E),
}


def checksum(data, end):
    value = 0
    for i in range(2, end + 1):
        value = (value + data[i]) % 65536
        value = (value * 2) % 65536 + (value >= 32768)
    return value.to_bytes(2, "big")


def events(log, kind):
    # The emulator's event has the *next* PC after BSF. Return the actual
    # instruction PC for the linear read/write strobe.
    return [(e.pc - 1, int(e.detail.split("[")[1].split("]")[0], 16)) for e in log if e.kind == kind]


def check(log):
    assert not [e for e in log if "rejected" in e.kind or "flash_write" in e.kind]


def boot(image, version, data):
    cpu = PIC16F877A(image, data_eeprom=data)
    if version == "2.02":
        stop = STATE_DISPATCH_PC[version]
        cpu.run(250_000, until=lambda c: c.pc == stop)
        assert cpu.pc == stop
        cpu.ram[0x4C] = 0x20  # Same first-dispatch fixture as the project emulator.
    else:
        cpu.run(250_000)
    check(cpu.events)
    assert not cpu.flash_writes and not events(cpu.events, "eeprom_write")
    assert bytes(cpu.eeprom.values()) == data
    return cpu


def sites(words):
    # Scan all mapped application words for the contiguous PIC write sequence.
    signature = [0x3055, 0x008D, 0x30AA, 0x008D, 0x148C]
    return {pc for pc in words if pc < 0x1E80 and words[pc] == signature[-1] and
            [words.get(k) for k in range(pc-4, pc+1)] == signature}


def one(spec):
    version, relative, fmt = spec
    image = parse_ihex((SOURCES / relative).read_bytes())
    data = synthetic_controller_eeprom(fmt)
    end, reg, calculate, validate, raw, msb, lsb = MAP[version]
    assert checksum(data, end) == data[:2]
    base = boot(image, version, data)
    assert base.pc_hits[calculate] and base.pc_hits[validate]
    assert base.ram[reg] & 15 == 15
    expected = {raw, msb, lsb}
    if version == "2.02":
        expected.add(0x1274)  # Secondary parser branch. Static only.
    assert sites(base.words) == expected
    base.events.clear()
    base.recent.clear()
    base.pc_hits.clear()

    raw_reads = set()
    changes = Counter()
    expected_reads = list(range(2, end + 1)) + [0, 1, 2]
    for addr in range(256):
        modified = bytearray(data)
        modified[addr] ^= 1

        # One isolated byte edit from the same boot state per location.
        cpu = base.clone()
        request = f"AW{addr:02X}{modified[addr]:02X}".encode("ascii")
        result = execute_request(cpu, request, step_limit=25_000)
        assert not result.error and result.response.upper().strip() == request
        check(result.events)
        assert events(result.events, "eeprom_write") == [(raw, addr)]
        reads = events(result.events, "eeprom_read")
        assert [a for _, a in reads] == ([] if fmt == 4 else [addr])
        raw_reads.update(pc for pc, _ in reads)
        assert all(cpu.words[pc] == 0x140C for pc, _ in reads)
        assert bytes(cpu.eeprom.values()) == modified
        assert not cpu.flash_writes and not cpu.pc_hits[calculate] and not cpu.pc_hits[validate]
        assert cpu.ram[reg] & 15 == 15
        target = checksum(modified, end)
        stale = target != modified[:2]
        assert stale == (addr <= end)
        changes["stale_checksum_after_byte_write"] += stale
        changes["fresh_checksum_after_byte_write"] += not stale

        # Fresh parser state, with the previous trial's persistent bytes only.
        cpu = base.clone()
        cpu.eeprom[addr] = modified[addr]
        result = execute_silent_write(cpu, b"CW0100", step_limit=30_000,
                                      handler_pc=CW_HANDLER_MATRIX[version][1],
                                      exit_pc=CW_EXIT_PC[version])
        assert not result.error and result.handler_seen and result.exit_seen and not result.response
        check(result.events)
        assert events(result.events, "eeprom_write") == [(msb, 0), (lsb, 1)]
        assert [a for _, a in events(result.events, "eeprom_read")] == expected_reads
        assert cpu.pc_hits[calculate] == cpu.pc_hits[validate] == 1
        assert not cpu.flash_writes and bytes(cpu.eeprom.values()) == target + modified[2:]
        assert cpu.ram[reg] & 15 == (6 if addr == 2 else 15)
        changes["recalculated_pair_changed"] += target != data[:2]
        changes["recalculated_pair_same"] += target == data[:2]
    return dict(version=version, format=f"{fmt:02d}", checksum_end=f"A{end:02X}",
                write_sites=[f"{p:04X}" for p in sorted(expected)],
                read_after_write=[f"{p:04X}" for p in sorted(raw_reads)],
                isolated_byte_writes=256, isolated_checksum_commits=256,
                checksummed_addresses=end-1, tail_bytes=255-end, **changes)


def main():
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        result = list(pool.map(one, APPLICATION_SPECS))
    report = json.dumps(result, indent=2) + "\n"
    if args.check:
        assert report == Path(__file__).with_name("results.json").read_text(encoding="utf-8")
        print("All four EEPROM service replays match results.json.")
    else:
        print(report, end="")


if __name__ == "__main__":
    main()
