"""2.06 EEPROM boundary and startup controls. Run from public source.
PYTHONPATH=src:tests:. python3 -B /path/to/boundary05.py
Outputs aggregate test counts only. Requires Python assertions.
"""

import copy
import json
from hashlib import sha256
from pathlib import Path

from openmaxfire.protocol import calculate_configuration_checksum
from tools.firmware_pipeline import STATE_DISPATCH_PC, parse_ihex
from tools.pic14_emulator import PIC16F877A, synthetic_controller_eeprom

if not __debug__:
    raise RuntimeError("Enable assertions for this test")
out = Path(__file__).resolve().parent
folder = Path("reverse-engineering/firmware/2.06/extracted")
stock = next(folder.glob("*PICkit*.hex")).read_bytes()
program = parse_ihex(stock)
dl = parse_ihex(next(folder.glob("*Downloader*.hex")).read_bytes())


def explicit(pic):
    return {a - 0x2100: v & 255 for a, v in pic.words.items() if 0x2100 <= a < 0x2200}


vendor = explicit(program)
assert set(vendor) == set(range(256)) and not explicit(dl)
assert max(a for a, v in vendor.items() if v != 0xFF) == 0x99
assert vendor[0x5A] == vendor[0x5B] and vendor[0x8A] == vendor[0x8B]
assert vendor[0x6A] == vendor[0x9A] == 0xFF
report = {
    "source_sha256": sha256(stock).hexdigest(),
    "factory_explicit_bytes": len(vendor),
    "factory_ff_tail_length": 256 - 0x9A,
    "factory_last_non_ff": "A99",
    "downloader_explicit_bytes": 0,
    "equal_startup_and_igniter_per_bank": True,
}
check = lambda d: calculate_configuration_checksum(5, d[2:])


def reads(cpu):
    return [(e.pc - 1, int(e.detail[-3:-1], 16)) for e in cpu.events if e.kind == "eeprom_read"]


def clone(cpu):
    return copy.deepcopy(cpu, {id(cpu.words): cpu.words})


def sweep():
    # Early FF bytes separate FF-value hypotheses from an end offset.
    data = bytearray(synthetic_controller_eeprom(5))
    data[0x35] = data[0x59] = data[0x89] = data[0x98] = 0xFF
    cpu = PIC16F877A(program, data_eeprom=data)
    cpu.pc = 0x06FD
    cpu.status = 0x18
    runs = {}
    for addr in (0x5A, 0x8A, 0x9A, 0x9B):
        # Reuse the preceding unmodified state through the loop test,
        # immediately before it checks whether the next index is in range.
        cpu.run(10000, until=lambda c, addr=addr: c.pc == 0x702 and c.ram[0xD0] == addr)
        assert cpu.pc == 0x702 and cpu.ram[0xD0] == addr
        actual = set()
        for value in range(256):
            trial = clone(cpu)
            trial.eeprom[addr] = value
            trial.events.clear()
            trial.run(5000, until=lambda c: c.pc == 0x721)
            assert trial.pc == 0x721
            assert reads(trial) == [(0x70C, a) for a in range(addr, 0x9B)]
            checksum = int.from_bytes(trial.ram[0xC3:0xC5], "little")
            ref = data.copy()
            ref[addr] = value
            assert checksum == check(ref)
            actual.add(checksum)
            assert not trial.flash_writes and not any("write" in e.kind for e in trial.events)
        assert len(actual) == (256 if addr <= 0x9A else 1)
        runs[f"A{addr:02X}"] = {"trials": 256, "distinct_checksums": len(actual)}
    assert reads(cpu) == [(0x70C, a) for a in range(2, 0x9B)]
    return runs


def boot():
    first = bytearray(synthetic_controller_eeprom(5))
    first[0x5A], first[0x5B], first[0x8A], first[0x8B], first[0x9A], first[0x9B] = (
        43,
        99,
        38,
        60,
        255,
        255,
    )
    first[0:2] = check(first).to_bytes(2, "big")
    variants = [("control", first)]
    for address in (0x5A, 0x8A, 0x9A, 0x9B):
        for value in (0, 1, 8, 255):
            if first[address] == value:
                continue
            d = first.copy()
            d[address] = value
            d[0:2] = check(d).to_bytes(2, "big")
            variants.append((f"A{address:02X}={value}", d))
    # Same change without checksum correction.
    for address in (0x5A, 0x8A, 0x9A, 0x9B):
        d = first.copy()
        d[address] = 0
        variants.append((f"stale-A{address:02X}", d))
    rows = []
    for name, d in variants:
        trial = PIC16F877A(program, data_eeprom=d)
        trial.run(250000)
        seen = reads(trial)
        assert trial.pc_hits[STATE_DISPATCH_PC["2.06"]] > 0
        assert not trial.flash_writes and not any("write" in e.kind for e in trial.events)
        assert all((pc == 0x70C) for pc, a in seen if a in (0x5A, 0x8A, 0x9A))
        assert all(a != 0x9B for pc, a in seen)
        assert [a for pc, a in seen if pc == 0x70C][:153] == list(range(2, 0x9B))
        expected_valid = check(d) == int.from_bytes(d[0:2], "big")
        assert bool(trial.ram[0xA0] & 1) == expected_valid
        rows.append(
            {
                "case": name,
                "accepted": expected_valid,
                "dispatches": trial.pc_hits[STATE_DISPATCH_PC["2.06"]],
                "checksum_passes": seen.count((0x70C, 0x9A)),
                "other_data_reads": sorted({f"A{a:02X}" for pc, a in seen if pc != 0x70C}),
            }
        )
    return rows


if __name__ == "__main__":
    report["sweep"] = sweep()
    print("End-index sweep passed", flush=True)
    report["boot"] = boot()
    print("Startup trials", len(report["boot"]), flush=True)
    (out / "boundary05.json").write_text(json.dumps(report, indent=2) + "\n")
