"""Trace format 07 fuel reads in unmodified PIC images and synthetic RAM/EEPROM.

Run from a full source checkout with PYTHONPATH=src:. and Python 3.11+.
Outputs are deterministic summaries, with no controller instance data.
"""
import argparse
import csv
import hashlib
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path

from openmaxfire.configuration import configuration_schema
from tools.firmware_pipeline import parse_ihex
from tools.pic14_emulator import PIC16F877A


def word(cpu, offset):
    return int.from_bytes(cpu.ram[offset:offset + 2], "little")



def factor(value, raw):
    """03E7 fixed-point factor. The rounding accumulator wraps at one byte."""
    total = residue = 0
    for bit in (128, 64, 32, 16, 8, 4, 2, 1):
        if raw & bit:
            total += value
        if value & 1:
            residue = (residue + 2 * bit) & 255
        value >>= 1
        if residue > 128:
            value += 1
            residue -= 128
    return total & 65535


def percent(value, raw):
    """0422 scaling, including both normalization shifts and fixed 164."""
    shifts = 0
    while value > 2047:
        value >>= 1
        shifts += 1
    value = factor(value, raw)
    while value > 1597:
        value >>= 1
        shifts += 1
    return (factor(value, 164) << shifts) & 65535


def audit(version):
    image_path, = Path("reverse-engineering/firmware", version, "extracted").glob("*.hex")
    source = image_path.read_bytes()
    original = PIC16F877A(parse_ihex(source), data_eeprom=bytes(range(256)),
                          fast_forward_delays=False)
    fields = [f for f in configuration_schema(7).fields if f.name.startswith("fuel_")]
    assert len(fields) == 82
    by_name = {field.name: field for field in fields}
    later = version == "2.71"
    observed = {}
    trials = Counter()
    calls = Counter()
    trials_by_site = {}

    def loc(x, y):
        return y if later else x

    def one(start, stop, address, raw, registers=None, bank=0, expected=None):
        # Share program memory only. All mutable peripheral state is independent.
        c = deepcopy(original, {id(original.words): original.words})
        c.pc = start
        c.ram[0x0A] = (start >> 8) & 0x18
        c.ram[0x51] = 4 if address < 0x70 else 0
        c.ram[0x7E] = 1
        c.status = 0x18 | (bank << 5)
        for idx, value in (registers or {}).items():
            c.ram[idx] = value
        c.eeprom[address] = raw
        stops = stop if isinstance(stop, tuple) else (stop,)
        c.run(6000, until=lambda cpu: cpu.pc in stops)
        assert c.pc in stops, (version, hex(start), hex(c.pc), hex(address), raw)
        assert not c.flash_writes and c.eeprom == {**original.eeprom, address: raw}
        reads = [e for e in c.events if e.kind == "eeprom_read"]
        locations = expected if expected is not None else [address]
        assert [e.detail for e in reads] == [f"EEPROM[0x{a:02X}]" for a in locations], (
            version, hex(start), hex(c.pc), locations, reads)
        assert all(e.pc == 0x03DE for e in reads)  # event PC points past BSF
        assert [e.value for e in reads] == [c.eeprom[a] for a in locations]
        assert c.pc_hits[0x03DD] == len(locations)
        assert not any(e.kind == "eeprom_write" for e in c.events)
        trials["runs"] += 1
        trials["reads"] += len(reads)
        for site in call_sites:
            if c.pc_hits[site]:
                calls[f"{site:04X}"] += 1
        return c

    call_sites = {p for p, w in original.words.items() if w == 0x23D0}
    assert len(call_sites) == loc(17, 16)
    for fuel, offset in (("a", 0), ("b", 0x30)):
        def test(key, start, stop, role, condition, result, registers=None,
                 bank=0, values=range(256), sequence=None, site=None,
                 label="primary", varied=None):
            name = f"fuel_{fuel}.{key}"
            field = by_name[name]
            byte = field.address
            actual = {}
            for raw in values:
                c = one(start, stop, byte if varied is None else varied, raw,
                        registers, bank, sequence)
                assert c.pc_hits[site], (site, start)
                actual[raw] = result(c)
            if varied is None:
                # Compare complete sweeps to separate arithmetic predictions.
                level = int(key[-1]) - 1 if ".level_" in key else 0
                if key.startswith("fan.") or key in ("startup_fan", "ash_dump_fan", "igniter_time_percent"):
                    baseline = {"startup_fan": 2400, "ash_dump_fan": 1440,
                                "igniter_time_percent": 3870 if label == "primary" else 1260}
                    before = baseline.get(key, (60 + 15 * level) * 24)
                    for raw, out in actual.items():
                        assert out == percent(before, raw), (name, raw, out, percent(before, raw))
                if key.startswith("feed.") or key in ("startup_feed", "ash_dump_feed"):
                    basis = (7200, 5760, 4800, 4114, 3600, 3200, 2880, 2618)
                    before = {"startup_feed": 1440, "ash_dump_feed": 3600}.get(key, basis[level])
                    for raw, out in actual.items():
                        assert out == min(65535, before * 100 // max(1, raw)), (name, raw, out)
                if key in ("lean_burn_fan_percent", "lean_burn_feed_percent"):
                    assert all(factor(128, r) == out == r for r, out in actual.items())
                if key == "lean_burn_threshold_percent":
                    shift = loc(3, 2)
                    assert all(factor(24 << shift, r) >> shift == out for r, out in actual.items())
            outcomes = set(actual.values())
            trials_by_site[f"{name}/{label}"] = {
                "start": f"{start:04X}", "call": f"{site:04X}",
                "tested": len(actual), "distinct": len(outcomes),
                "examples": {str(r): actual[r] for r in sorted(actual) if r in
                             {0, 1, 2, 3, 4, 8, 50, 100, 128, 255}},
            }
            if label == "primary":
                observed[name] = dict(version=version, field=name, address=f"A{byte:02X}",
                    read_pc="03DD", role=role, condition=condition,
                    evidence=f"Entry {start:04X}, call {site:04X}. " +
                        f"{len(outcomes)} distinct local results in {len(actual)} trials.",
                    observed="yes", mask=f"{field.mask or 255:02X}",
                    entry_pc=f"{start:04X}", call_pc=f"{site:04X}",
                    changed="yes" if len(outcomes) > 1 else "no")
            return actual

        for i in range(8):
            level = {0x4C: 0x40 | i}
            test(f"fan.level_{i+1}", 0x0586, 0x0598,
                 "Fan table factor applied to the ROM fan baseline",
                 "Level from RAM 4C low three bits", lambda c: word(c, 0x78),
                 level, site=0x0429)
            test(f"feed.level_{i+1}", loc(0x1BE3, 0x1C08), loc(0x1576, 0x154F),
                 "Inverse feed timing adjustment, zero uses divisor one",
                 "Level from RAM 4C low three bits, lean path clear",
                 lambda c: word(c, 0x78), level, site=loc(0x14FA, 0x14D3))
            ash = test(f"ash_increment.level_{i+1}", loc(0x0C0F, 0x0C61),
                 loc(0x0C1B, 0x0C6D), "Increment added to the 16-bit ash accumulator",
                 "Level from RAM 4C low three bits", lambda c: word(c, 0x39),
                 {**level, 0x39: 240}, site=loc(0x0BB9, 0x0C0B))
            assert all(total == 240 + raw for raw, total in ash.items())

        test("startup_fan", loc(0x1584, 0x155D), loc(0x1592, 0x156B),
             "Startup fan factor applied to ROM baseline", "Startup table index 0",
             lambda c: word(c, 0x78), site=0x0429)
        test("startup_feed", loc(0x1A13, 0x1A38), loc(0x1576, 0x154F),
             "Inverse startup feed timing", "Startup table index 0",
             lambda c: word(c, 0x78), site=loc(0x14FA, 0x14D3))
        test("startup_feed", loc(0x162F, 0x160C), loc(0x164E, 0x162B), "", "",
             lambda c: word(c, 0x78), site=loc(0x14FA, 0x14D3), label="secondary")
        test("ash_dump_fan", loc(0x1D27, 0x1D4C), loc(0x1D38, 0x1D5D),
             "Ash dump fan factor applied to ROM baseline", "Selected ash level index 0",
             lambda c: word(c, 0x78), site=0x0429)
        test("ash_dump_feed", loc(0x1CF8, 0x1D1D), loc(0x1576, 0x154F),
             "Inverse ash dump feed timing", "Ash dump table index 0",
             lambda c: word(c, 0x78), site=loc(0x14FA, 0x14D3))
        test("ash_dump_feed", loc(0x1D8E, 0x1DB1), loc(0x1576, 0x154F), "", "",
             lambda c: word(c, 0x78), site=loc(0x14FA, 0x14D3), label="secondary")
        for key, start, end, label in [
                ("ash_dump_time_percent", loc(0x1D69, 0x1D8E), loc(0x1D6E, 0x1D93), "primary"),
                ("ash_dump_time_percent", loc(0x1DB8, 0x1DDB), loc(0x1DBE, 0x1DE1), "second"),
                ("ash_dump_time_percent", loc(0x1E11, 0x1E32), loc(0x1E17, 0x1E38), "third"),
                ("ash_dump_target_percent", 0x0913, 0x0918, "primary")]:
            clipped = test(key, start, end, "Ash time or target percentage clamped to 100",
                           "Configuration valid", lambda c: c.ram[0x78],
                           bank=int(start == 0x1D69 or start == 0x1D8E),
                           values=range(256), site=0x08D1, label=label)
            assert all(value == min(raw, 100) for raw, value in clipped.items())
        heats = test("ash_dump_heat_level", loc(0x16A7, 0x1684), loc(0x16CD, 0x16AA),
                     "Zero selects current level. Values 1 to 8 select index 0 to 7. Larger values use index 3",
                     "Configuration valid", lambda c: c.ram[0x78], {0x4C: 6},
                     values=range(256), site=loc(0x16AE, 0x168B))
        assert all(idx == (6 if raw == 0 else raw - 1 if raw <= 8 else 3)
                   for raw, idx in heats.items())
        for high in (False, True):
            label = "100" if high else "25"
            curve = test(f"convection_tc_{label}_percent", loc(0x0CB0, 0x0D02),
                         loc(0x0CDD, 0x0D2F), "Convection curve bound",
                         "Configuration valid. First point capped at 130, second at least first plus 40",
                         lambda c: (c.ram[0xCA], c.ram[0xCB]),
                         sequence=[0x68 + offset, 0x69 + offset], values=range(256),
                         site=loc(0x0CB9, 0x0D0B) + 10 * high)
            for raw, pair in curve.items():
                lo = min(130, 0x68 + offset if high else raw)
                assert pair == (lo, max(lo + 40, raw if high else 0x69 + offset))
        thermo = test("thermostat_heat_level", loc(0x1C74, 0x1C99), loc(0x1C8F, 0x1CB4),
                      "Thermostat level becomes a zero-based candidate before comparison",
                      "RAM 4C bit 3 set, target RAM 75 nonzero", lambda c: c.ram[0x76],
                      {0x4C: 8, 0x75: 6}, values=range(256), site=loc(0x1C7C, 0x1CA1))
        assert all(out == max(raw - 1, 0) for raw, out in thermo.items())
        test("thermostat_heat_level", loc(0x1982, 0x19A7), (loc(0x1993, 0x19B8), loc(0x19AB, 0x19D0)),
             "", "", lambda c: c.pc, {0x50: 32}, site=loc(0x198C, 0x19B1), label="zero_test")
        if not later:
            test("thermostat_heat_level", 0x0EA8, 0x0EB5, "", "", lambda c: c.ram[0xC8],
                 {0xA0: 0x16}, bank=1, site=0x0EB0, label="report")
        test("lean_burn_threshold_percent", loc(0x0EBB, 0x0ED7), loc(0x0EE6, 0x0EFF),
             "Fixed-point threshold written to RAM A1 and C8",
             "Post-lookup input RAM 78 set to 24, scale shift 3 on 2.70 and 2 on 2.71",
             lambda c: c.ram[0xA1], {0x78: 24}, site=loc(0x0EC6, 0x0EE1))
        test("lean_burn_fan_percent", 0x0504, 0x051D,
             "Fixed-point factor applied to fan term in RAM D2:D3",
             "RAM 50 bit 4 set", lambda c: word(c, 0xD2), {0x50: 16, 0xD2: 128}, site=0x050A)
        test("lean_burn_feed_percent", loc(0x14CD, 0x14A6), loc(0x14F3, 0x14CC),
             "Scales the timing term in RAM D0:D1 before inverse feed adjustment",
             "RAM 6E greater than 2 and RAM 4C masked with 70 equals 40",
             lambda c: word(c, 0xD0), {0x6E: 3, 0x4C: 0x40, 0xD0: 128},
             site=loc(0x14DC, 0x14B5))

        for label, start, site, yes, no in [
                ("primary", 0x0666, 0x0669, 0x066C, 0x067F),
                ("ash", 0x092C, 0x0930, 0x0934, 0x09CA)]:
            choices = test("ratio_ash_trimpot_mode", start, (yes, no),
                           "Selects trim source and conditional ash adjustment",
                           "Bit 0 of the selected options byte", lambda c: c.pc,
                           bank=1, values=range(256), site=site, label=label)
            assert all(result == (yes if raw & 1 else no) for raw, result in choices.items())

        for label, initial, site, destination in [
                ("primary", 0x1B5C, 0x1B66, 0x1B77),
                ("second", 0x1C2F, 0x1C3D, 0x1C4A)]:
            shift = loc(0, 0x25)
            choices = test("disable_auto_restart", initial + shift,
                           (destination + shift, 0x19B8 + shift),
                           "Options byte read but bit 1 has no effect at either tested branch",
                           "RAM 60 above 4, RAM 4D at most 1. Logical NOT precedes mask 02",
                           lambda c: c.pc, {0x60: 5, 0x4D: 1},
                           values=range(256), site=site + shift, label=label)
            assert set(choices.values()) == {destination + shift}

        # The two scaling callers each select the igniter byte. Check the
        # adjacent startup field as an independent negative control.
        for label, start, end in [
                ("primary", loc(0x15C8, 0x15A1), loc(0x1609, 0x15E2)),
                ("second", loc(0x1A4F, 0x1A74), loc(0x1A6A, 0x1A8F))]:
            timing = test("igniter_time_percent", start, end,
                          "Scales a timing count in both selected paths",
                          "RAM 2D bit 2 clear, RAM 59 and time inputs initially zero",
                          lambda c: word(c, 0x78), site=0x0429, label=label)
            assert len(set(timing.values())) >= 3
            inactive = test("igniter_time_percent", start, end, "", "",
                            lambda c: word(c, 0x78), site=0x0429,
                            values=range(256), label=f"vary_startup_{label}",
                            varied=0x5A + offset, sequence=[0x5B + offset])
            assert len(set(inactive.values())) == 1

        key = f"fuel_{fuel}.startup_time_percent"
        assert by_name[key].address == 0x5A + offset
        observed[key] = dict(version=version, field=key, address=f"A{0x5A+offset:02X}",
                             read_pc="", role="BixCheck startup time label, application use unresolved",
                             condition="Neither tested timing path selected this byte",
                             evidence="Both selected the adjacent igniter field. All 256 raw values tried in each path.",
                             observed="no", mask="FF", entry_pc="", call_pc="", changed="no")

    # Exercise the upstream calculation that actually produces the threshold
    # input. The two builds normalize differently before multiplying in 03E7.
    thresholds = []
    for offset in (0, 0x30):
        for ash in (0, 2250):
            for i in range(8):
                bank = 4 if offset == 0 else 0
                registers = {0x4C: 0x40 | i, 0x6B: 40 + 5*i, 0x39: ash & 255,
                             0x3A: ash >> 8, 0xA0: loc(0x17, 0x1E)}
                # Supply the same target and option values to both banks.
                original.eeprom[0x64+offset] = 100
                original.eeprom[0x6E+offset] = 0
                begin = loc(0x0EB5, 0x0ED1)
                reached = one(begin, loc(0x0EBB, 0x0ED7), 0x6B + offset, 32,
                              registers, 1, expected=[0x64 + offset, 0x6E + offset])
                final = one(begin, loc(0x0EE6, 0x0EFF), 0x6B + offset, 32,
                            registers, 1, expected=[0x64 + offset, 0x6E + offset, 0x6B + offset])
                measured = reached.ram[0x78]
                assert measured == 18 + 2 * i + (10 if not ash else 0)
                shift = loc(3, 2)
                shifted = (measured << shift) & 255
                assert final.ram[0xA1] == factor(shifted, 32) >> shift
                thresholds.append(dict(fuel="A" if bank else "B", ash=ash, level=i+1,
                                       input=measured, shifted=shifted, threshold=final.ram[0xA1]))
    assert set(by_name) == set(observed)
    assert {f"{s:04X}" for s in call_sites} == set(calls)
    assert {f.split(".", 1)[1] for f in observed if observed[f]["changed"] == "no"} == {
        "startup_time_percent", "disable_auto_restart"}
    return list(observed.values()), dict(image_sha256=hashlib.sha256(source).hexdigest(),
                                         totals=trials, direct_calls=calls, trials=trials_by_site,
                                         threshold_examples=thresholds)


def main():
    if not __debug__:
        raise SystemExit("Assertions are required. Run without -O.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    results = {}
    rows = []
    for version in ("2.70", "2.71"):
        fields, results[version] = audit(version)
        rows.extend(fields)
        print(version, dict(results[version]["totals"]), flush=True)
    args.output.mkdir(exist_ok=True, parents=True)
    with (args.output / "fields.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda r: (r["version"], r["address"], r["field"])))
    (args.output / "trials.json").write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
