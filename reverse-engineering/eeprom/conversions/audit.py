"""Rebuild an offline, per-field Model 115 settings conversion reference.

Run from the repository root with PYTHONPATH=src:tests:. and Python 3.11+.
Uses synthetic memory only. No device, firmware image or controller backup.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from functools import lru_cache
from itertools import product
import json
from pathlib import Path

from openmaxfire.configuration import ConfigurationImage, configuration_schema
from tools.verify_settings_fields import check, encode, layout, seal


VERSIONS = {"2.02": 4, "2.06": 5, "2.70": 7, "2.71": 7}
HOSTS = {"2.06": "5.0.21", "2.70": "5.5.00", "2.71": "5.5.01"}
END = {4: 0x69, 5: 0x9A, 7: 0xFF}
THERMOSTAT = "fuel_b.thermostat_heat_level"
SAMPLES = json.loads(Path("tests/fixtures/vendor-calculator.json").read_text(encoding="utf-8"))


def locations(fmt):
    """Independent editor layout plus the read-only 05 thermostat row."""
    slots = {name: (address, mask or 255) for name, address, _, mask in layout(fmt)}
    if fmt == 5:
        slots[THERMOSTAT] = (0x9A, 255)
    observed = {f.name: (f.address, f.mask or 255) for f in configuration_schema(fmt).fields
                if f.name.startswith(("fuel_a.", "fuel_b."))}
    check(observed == slots, ("map", fmt))
    used = bytearray(256)
    for address, mask in slots.values():
        check(not used[address] & mask, "overlap within a bank")
        used[address] |= mask
    return slots


MAPS = {fmt: locations(fmt) for fmt in END}


@lru_cache(maxsize=None)
def additions(target):
    """Target defaults for slots missing from 04, plus the unresolved 05 marker.

    The rich wood reference sample has a different altitude and wheel setting.
    Only extensions beyond the shared 58 fields use these calculator positions.
    """
    if target == "2.02":
        return {}
    fmt = VERSIONS[target]
    result = {}
    for bank, key in (("a", "00000"), ("b", "01401")):
        fields = sorted((pos, name) for name, pos in MAPS[fmt].items()
                        if name.startswith("fuel_" + bank + ".") and not (fmt == 5 and name == THERMOSTAT))
        sample = SAMPLES[HOSTS[target]]["samples"][key]
        for ((_, mask), name), value in zip(fields, sample, strict=True):
            if name not in MAPS[4]:
                result[name] = encode(name, value, mask if mask != 255 else 0, 0)
    if fmt == 5:
        result[THERMOSTAT] = 0xFF
    return result


def label(location):
    if location is None:
        return ""
    address, mask = location
    return f"A{address:02X}" + ("" if mask == 255 else f".{mask.bit_length() - 1}")


@lru_cache(maxsize=None)
def actions(start, target):
    """Classify field meaning separately from the fate of bytes at old addresses."""
    old, new = MAPS[VERSIONS[start]], MAPS[VERSIONS[target]]
    keep = old.keys() & new.keys()
    if {VERSIONS[start], VERSIONS[target]} == {5, 7}:
        keep.remove(THERMOSTAT)
    return {"copied": keep, "defaulted": new.keys() - keep, "dropped": old.keys() - keep}


def describe(start, target):
    old, new = MAPS[VERSIONS[start]], MAPS[VERSIONS[target]]
    for action, names in actions(start, target).items():
        for name in sorted(names):
            a = old.get(name) if action != "defaulted" else None
            b = new.get(name) if action != "dropped" else None
            if action == "copied":
                why = "same location" if a == b else "move from immutable source"
                provenance = "source field"
            elif action == "dropped":
                why = "05 / 07 meaning unresolved" if name in new else "no target field"
                provenance = "unmapped"
            else:
                why = "05 / 07 meaning unresolved" if name in old else "no source field"
                if target == "2.06":
                    provenance = "2.06 archived marker" if name == THERMOSTAT else "2.06 archive"
                else:
                    provenance = "BixCheck " + HOSTS[target] + " calculator"
            fate = ""
            if a is not None:
                at_address = [n for n, (addr, mask) in new.items() if addr == a[0] and a[1] & mask]
                if not at_address:
                    fate = "retained bytes outside target fields"
                elif name in at_address and action == "copied":
                    fate = "same slot preserved"
                elif name in at_address:
                    fate = "replaced by destination default"
                else:
                    fate = "address assigned to " + ", ".join(at_address)
            yield (start, target, name, action, label(a), label(b), why, provenance, fate)


# Each destination bit is either a constant (-1 for zero and -2 for one)
# or the original bit's nonnegative ordinal. Exclude checksum and format tag.
@lru_cache(maxsize=None)
def symbolic(start, target):
    old, new = MAPS[VERSIONS[start]], MAPS[VERSIONS[target]]
    out = list(range(256 * 8))
    for name, (dst, mask) in new.items():
        retained = name in actions(start, target)["copied"]
        for bit in range(8):
            if mask >> bit & 1:
                out[dst * 8 + bit] = (old[name][0] * 8 + bit if retained
                                      else -1 - ((additions(target)[name] >> bit) & 1))
    return tuple(out)


def route(start, via, target):
    """Compare original-to-final bit origins, including unnamed slots."""
    step1 = symbolic(start, via)
    step2 = symbolic(via, target)
    indirect = [step1[i] if i >= 0 else i for i in step2]
    direct = symbolic(start, target)
    diff = {i for i in range(24, 2048) if direct[i] != indirect[i]}
    named = set()
    fields = []
    for name, (address, mask) in MAPS[VERSIONS[target]].items():
        bits = {address * 8 + b for b in range(8) if mask >> b & 1}
        if diff & bits:
            fields.append(name)
        named |= bits
    residue = sorted({i // 8 for i in diff - named})
    return (start, via, target, len(fields), len(residue), len(diff),
            " ".join(sorted(fields)), " ".join(f"A{i:02X}" for i in residue))


def reference(source, start, target):
    """Apply the byte rules directly and verify symbolic predictions separately."""
    fmt = VERSIONS[target]
    old, new = MAPS[VERSIONS[start]], MAPS[fmt]
    raw = bytearray(source)
    raw[2] = fmt
    for name, (addr, mask) in new.items():
        value = (source[old[name][0]] if name in actions(start, target)["copied"]
                 else additions(target)[name])
        raw[addr] = (raw[addr] & ~mask) | (value & mask)
    return seal(raw)


def fixture(version, seed):
    """Seed -1 and -2 select lower and upper editor endpoints."""
    fmt = VERSIONS[version]

    def pattern(i):
        return (53 * i + seed) % 256

    raw = bytearray(pattern(i) for i in range(256))
    raw[2] = fmt
    raw[3:35] = b"OFFLINE!00000000Bixby Model 115\0"
    for name, addr, domain, mask in layout(fmt):
        value = domain[0 if seed == -1 else -1 if seed == -2 else pattern(addr) % len(domain)]
        if seed >= 0 and name.endswith("convection_tc_100_percent"):
            value = 170 + pattern(addr) % 86
        raw[addr] = encode(name, value, mask, raw[addr])
    return seal(raw)


def check_case(source, start, target, expected, compare):
    check(source[3:0x30] == expected[3:0x30], "identity/spare")
    check(ConfigurationImage(source).checksum_valid, "source checksum")
    check(ConfigurationImage(expected).checksum_valid, "target checksum")
    if VERSIONS[start] == VERSIONS[target]:
        check(source == expected, "same layout changed")
    predicted = symbolic(start, target)
    for dest in range(24, 2048):
        src = predicted[dest]
        bit = (-1 - src) if src < 0 else ((source[src // 8] >> (src % 8)) & 1)
        check(((expected[dest // 8] >> (dest % 8)) & 1) == bit, "symbolic mapping")
    if compare:
        migration, _ = compare(source, target, simulated=False, verified=True)
        check(expected == migration.data, (start, target, "application bytes"))
        for action, fields in actions(start, target).items():
            check(fields == set(migration.report[action + "_fields"]), "application field report")


def independent_probes(start, target, compare, totals):
    """Vary one control at a time. Check exact differences outside checksum bytes."""
    fmt = VERSIONS[start]
    original = fixture(start, -1)
    baseline = reference(original, start, target)
    variants = {name: encode(name, domain[-1], mask, original[addr])
                for name, addr, domain, mask in layout(fmt)}
    if fmt == 5:
        variants[THERMOSTAT] = 1
    for name, value in variants.items():
        addr, mask = MAPS[fmt][name]
        source = bytearray(original)
        source[addr] = value
        if name.endswith("convection_tc_25_percent"):
            # Hold the paired high point fixed and valid in both inputs.
            source[addr + 1] = 255
            other = bytearray(source)
            other[addr] = original[addr]
            control = reference(seal(other), start, target)
        else:
            control = baseline
        source = seal(source)
        expected = reference(source, start, target)
        check(bytes(2) not in (source[:2], expected[:2], control[:2]), "probe checksum")
        check_case(source, start, target, expected, compare)
        delta = value ^ original[addr]
        check(delta != 0 and not delta & ~mask, "probe must alter exactly the selected control")
        affected = {i: a ^ b for i, (a, b) in enumerate(zip(control, expected)) if i >= 3 and a != b}
        active = actions(start, target)["copied"]
        expected_delta = {}
        if name in active:
            expected_delta[MAPS[VERSIONS[target]][name][0]] = delta
        if not any(address == addr and m & mask for address, m in MAPS[VERSIONS[target]].values()):
            expected_delta[addr] = delta
        check(affected == expected_delta, (start, target, name, "propagation"))
        totals["single_field_probes"] += 1


def thermostat_probes(compare, totals):
    """Sweep A9A alone in 05. A retained byte need not be an active field."""
    before = bytearray(fixture("2.06", 1))
    for target, fmt in VERSIONS.items():
        outputs = set()
        for value in range(256):
            before[0x9A] = value
            source = seal(before)
            expected = reference(source, "2.06", target)
            check_case(source, "2.06", target, expected, compare)
            outputs.add(expected)
            if fmt in (4, 5):
                check(expected[0x9A] == value, "A9A preserved or left in tail")
            totals["thermostat_probes"] += 1
        check(len(outputs) == (1 if fmt == 7 else 256), "A9A source influence")


def checksum_probes(start, totals):
    sample = fixture(start, -1)
    for i in (0, 1, *range(3, 256)):
        damaged = bytearray(sample)
        damaged[i] ^= 1
        check(ConfigurationImage(damaged).checksum_valid == (i > END[VERSIONS[start]]), "checksum span")
        totals["checksum_probes"] += 1
    check(not ConfigurationImage(bytes(2) + sample[2:]).checksum_valid, "zero checksum")
    totals["zero_rejected"] += 1


def compare_routes(start, via, target, compare):
    """Cross-check the symbolic equality cases against direct and staged images."""
    plan = route(start, via, target)
    differing = 0
    for seed in (-2, -1, 1, 53):
        source = fixture(start, seed)
        direct = reference(source, start, target)
        between = reference(source, start, via)
        indirect = reference(between, via, target)
        check_case(between, via, target, indirect, compare)
        differing += direct != indirect
    check((differing == 0) == (plan[5] == 0), (start, via, target, "path check"))
    return (*plan, differing)


def verify(compare):
    totals = Counter()
    starts = set()
    thermostat_probes(compare, totals)
    for start in VERSIONS:
        checksum_probes(start, totals)
    for start, target in product(VERSIONS, repeat=2):
        for seed in range(-2, 256):
            source = fixture(start, seed)
            expected = reference(source, start, target)
            if bytes(2) in (source[:2], expected[:2]):
                totals["zero_checksums"] += 1
                if compare:
                    try:
                        compare(source, target, simulated=False, verified=True)
                    except ValueError as exc:
                        check("checksum" in str(exc), str(exc))
                    else:
                        raise AssertionError("zero checksum accepted")
                continue
            check_case(source, start, target, expected, compare)
            totals["complete_images"] += 1
            starts.add((start, target))
        independent_probes(start, target, compare, totals)
    check(len(starts) == 16, "missing pair")
    return dict(totals)


def emit(path, columns, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare-app", action="store_true", help="Also exercise private Service planner")
    parser.add_argument("--output", type=Path, help="Optional destination for field and route tables")
    args = parser.parse_args()
    compare = None
    if args.compare_app:
        try:
            from openmaxfire.app.service import plan_settings
        except ImportError:
            parser.error("--compare-app requires the private development planner")
        compare = plan_settings
    pairs = list(product(VERSIONS, repeat=2))
    fields = [row for pair in pairs for row in describe(*pair)]
    routes = [compare_routes(*p, compare) for p in product(VERSIONS, repeat=3)]
    results = verify(compare)
    results.update(ordered_pairs=len(pairs), field_actions=len(fields), two_step_routes=len(routes),
                   application_compared=bool(compare))
    print(json.dumps(results, sort_keys=True))
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        emit(args.output / "fields.csv", ["source", "target", "field", "action", "from", "to",
                                        "reason", "origin", "source_slot_after"], fields)
        emit(args.output / "routes.csv", ["source", "via", "target", "different_named_fields",
                                        "different_spare_addresses", "different_bits", "fields",
                                        "spare_addresses", "differing_fixtures_of_four"], routes)


if __name__ == "__main__":
    main()
