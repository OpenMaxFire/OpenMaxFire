"""Join field, storage and editor evidence. Recalculate without accessing hardware."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from openmaxfire.configuration import configuration_schema

BASE = Path(__file__).resolve().parent
PROFILES = {"2.02": 4, "2.06": 5, "2.70": 7, "2.71": 7}
# Explicit invariants to catch a missing bank, a flag counted as a byte, or a stale run.
COUNTS = {"2.02": (58, 58, 58), "2.06": (71, 68, 68), "2.70": (82, 80, 78), "2.71": (82, 80, 78)}


def read(path):
    with (BASE / path).open(encoding="utf-8", newline="") as fp:
        return list(csv.DictReader(fp))


def load(path):
    return json.loads((BASE / path).read_text(encoding="utf-8"))


def serialize(rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def compile_results():
    labels = read("bixcheck/comparison.csv")
    host = {(r["version"], r["field"]): r for r in labels}
    assert len(host) == len(labels) == 293
    cells = {r["version"]: r for r in load("core/cells.json")}
    store = {r["version"]: r for r in load("storage/results.json")}
    references = defaultdict(set)
    for r in read("references/reads.csv"):
        for a in r["addresses"].split():
            references[r["version"], a, r["role"]].add(r["read_pc"])
    results, exceptions, fields, by_address = [], [], [], {}
    for version, fmt in PROFILES.items():
        schema = configuration_schema(fmt)
        cell, audit = cells[version], store[version]
        assert audit["format"] == cell["format"] == f"{fmt:02X}"
        assert audit["isolated_byte_writes"] == cell["independent_pic_reads"] == 256
        assert audit["isolated_checksum_commits"] == 256
        assert cell["input_bits"] == 8 * (schema.checksum_end - 1)
        assert cell["outside_bits"] == 8 * (255 - schema.checksum_end)
        traces = [r for r in read(f"fw{fmt:02X}/fields.csv") if r["version"] == version]
        traced = {r["field"]: r for r in traces}
        assert len(traces) == len(traced) and set(traced) == {
            f.name for f in schema.fields if f.name.startswith("fuel_")
        }
        tally = Counter()
        for offset in range(256):
            addr = f"A{offset:02X}"
            here = schema.fields_at(offset)
            fuel = [f for f in here if f.name.startswith("fuel_")]
            covered = (
                "stored high"
                if offset == 0
                else "stored low"
                if offset == 1
                else "input"
                if offset <= schema.checksum_end
                else "outside"
            )
            if offset < 2:
                category, name = "checksum", "checksum." + ("high" if offset == 0 else "low")
            elif offset <= 0x2F:
                (f,) = here
                category = "format" if offset == 2 else "identity" if offset < 0x23 else "reserved"
                name = f.name if f.length == 1 else f"{f.name}[{offset - f.address}]"
            elif fuel:
                category, name = "fuel", " | ".join(f.name for f in fuel)
            else:
                category = "unassigned" if covered == "input" else "tail"
                name = ""
            assert references[version, addr, "addressed service read"] == {cell["read_pc"]}
            control, check, compare = (
                " ".join(sorted(references[version, addr, role]))
                for role in ("operating lookup", "checksum scan", "header comparison")
            )
            assert bool(check) == (covered == "input")
            assert bool(compare) == (offset < 3)
            assert not control or fuel
            use = (
                "header comparison"
                if compare
                else "operating lookup"
                if control
                else "checksum and service only"
                if check
                else "service only"
            )
            evidence = []
            masks = 0
            for f in fuel:
                mask = f.mask or 255
                assert mask & masks == 0
                masks |= mask
                rec, ed = traced[f.name], host[version, f.name]
                assert rec["address"] == ed["address"] == addr
                assert (ed["mask"] or "FF") == f"{mask:02X}"
                assert rec["observed"] in {"yes", "no"}
                seen = rec["observed"] == "yes"
                assert seen == bool(rec["read_pc"]) and rec["read_pc"] == control
                if fmt == 7:
                    assert rec["changed"] in {"yes", "no"}
                    changed = rec["changed"] == "yes"
                else:
                    changed = int(rec["distinct_outputs"]) > 1
                assert not changed or seen
                status = (
                    "local effect"
                    if changed
                    else "read without local change"
                    if seen
                    else "no read seen"
                )
                field_use = (
                    "operating input"
                    if changed
                    else "restart decision unaffected"
                    if seen
                    else "checksum and service only"
                )
                if not changed:
                    assert check and (
                        f.name.endswith("disable_auto_restart")
                        if seen
                        else f.name.endswith(("startup_time_percent", "thermostat_heat_level"))
                    )
                evidence.append(status)
                tally.update({"total": 1, "read": seen, "effect": changed})
                row = {
                    "version": version,
                    "format": f"{fmt:02X}",
                    "address": addr,
                    "mask": f"{mask:02X}",
                    "field": f.name,
                    "result": status,
                    "firmware_use": field_use,
                    "read_pc": rec["read_pc"],
                    "checksum_pc": check,
                    "role": rec["role"],
                    "condition": rec["condition"],
                    "evidence": rec["evidence"],
                    "editor": ed["editor"],
                    "form_control": ed["form_control"],
                    "codec": ed["codec"],
                }
                fields.append(row)
                if not changed:
                    exceptions.append(row)
            assert not fuel or masks in (3, 255)
            item = {
                "version": version,
                "format": f"{fmt:02X}",
                "address": addr,
                "category": category,
                "name": name,
                "checksum": covered,
                "fuel_mask": f"{masks:02X}" if fuel else "",
                "spare_mask": "FC"
                if masks == 3
                else "FF"
                if category in ("unassigned", "reserved", "tail")
                else "",
                "traced_result": " | ".join(evidence),
                "firmware_use": use,
                "control_pc": control,
                "checksum_pc": check,
                "header_pc": compare,
                "service_read_pc": cell["read_pc"],
                "service_write_pc": audit["write_sites"][2],
            }
            results.append(item)
            by_address[version, addr] = item
        assert (tally["total"], tally["read"], tally["effect"]) == COUNTS[version]
    assert len(results) == len(by_address) == 1024
    assert len(fields) == 293 and len(exceptions) == 11
    assert sum(r["checksum"] == "input" for r in results) == 765
    assert sum(r["category"] == "fuel" for r in results) == 289
    assert Counter(r["firmware_use"] for r in fields) == {
        "operating input": 282,
        "checksum and service only": 7,
        "restart decision unaffected": 4,
    }
    assert Counter(r["firmware_use"] for r in results) == {
        "header comparison": 12,
        "operating lookup": 282,
        "checksum and service only": 479,
        "service only": 251,
    }
    selected = {addr for row in read("core/selectors.csv") for addr in row["offsets_read"].split()}
    assert selected == {r["address"] for r in fields if r["version"] == "2.06" and r["read_pc"]}
    return results, fields, exceptions


def main():
    if not __debug__:
        raise SystemExit("Enable Python assertions.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--html", type=Path, help="Export an optional offline explorer outside the checkout"
    )
    args = parser.parse_args()
    addresses, fields, exceptions = compile_results()
    for label, rows in (("addresses", addresses), ("settings", fields), ("exceptions", exceptions)):
        file = BASE / (label + ".csv")
        content = serialize(rows)
        if args.check:
            assert file.read_text(encoding="utf-8") == content, file
        else:
            file.write_text(content, encoding="utf-8", newline="\n")
        print(label, len(rows))
    if args.html:
        template = (BASE / "explorer.html.in").read_text(encoding="utf-8")
        dataset = json.dumps([addresses, fields], ensure_ascii=False, separators=(",", ":"))
        args.html.write_text(
            template.replace("__PAYLOAD__", dataset.replace("</", r"<\/")), encoding="utf-8"
        )
    # Use LF-normalized UTF-8 text so the record also checks on CRLF checkouts.
    manifest = BASE / "SHA256SUMS.txt"
    entries = []
    for p in sorted(BASE.rglob("*"), key=lambda p: p.relative_to(BASE).as_posix()):
        if p.is_file() and p.suffix in {".csv", ".json", ".py", ".md", ".in"}:
            data = p.read_text(encoding="utf8").encode("utf8")
            entries.append(f"{hashlib.sha256(data).hexdigest()}  {p.relative_to(BASE).as_posix()}\n")
    if args.check:
        assert manifest.read_text(encoding="utf8") == "".join(entries), "Audit manifest differs"
    else:
        manifest.write_text("".join(entries), encoding="utf8", newline="\n")


if __name__ == "__main__":
    main()
