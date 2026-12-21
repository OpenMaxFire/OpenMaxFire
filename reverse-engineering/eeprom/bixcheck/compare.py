"""Check vendor adjustment definitions and OpenMaxFire's offline editor model.

Run from a complete repository with PYTHONPATH=src:tests:. The default check
compares the generated CSV in memory. Use --write to refresh comparison.csv.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import itertools
import json
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile, Path as Member

from openmaxfire import ConfigurationImage, configuration_schema
from openmaxfire.calibration import CalibrationSelection, calculate_fuel_preset
from openmaxfire.configuration_report import format_configuration_report, parse_configuration_report
from openmaxfire.individualization import preview_format_impact
from openmaxfire.profiles import PROFILES
from openmaxfire.protocol import percentage_to_stove_multiply_parameter
from tools.analyze_bixcheck import PEImage, VERSIONS, RECORD_SIZE, decode_data_element

OUTPUT = Path(__file__).with_name("comparison.csv")
SELECTORS = (range(2), range(3), range(5), range(2), range(2))
# Independent label order from the grouped LoadReport rows and Monitor captions.
SCALARS = (
    "Startup fan", "Startup feed", "Startup time %", "Igniter time %",
    "Ash dump fan", "Ash dump feed", "Ash dump time %", "Ash dump heat level",
    "Ash dump target %", "TC for 25% fan", "TC for 100% fan", "Thermostat heat level",
    "LB threshold %", "LB fan adjustment", "LB feed adjustment",
    "Ratio / Ash trimpot mode", "Disable auto restart",
)


def load_records(spec):
    """Recheck the archived program and every saved UI descriptor before filtering."""
    archive_path = Path("preservation/original/vendor-packages") / spec.archive
    with ZipFile(archive_path) as archive:
        pe = PEImage(Member(archive, spec.member))
    if hashlib.sha256(pe.data).hexdigest() != spec.sha256:
        raise ValueError("Executable differs from the preservation inventory")
    folder = Path("reverse-engineering/bixcheck") / spec.version
    with (folder / "data-elements.csv").open(encoding="utf-8", newline="") as f:
        records = list(csv.DictReader(f))
    result = []
    header = []
    for rec in records:
        offset = int(rec["section_offset"], 16)
        decoded = decode_data_element(pe.section_data(".data", offset, RECORD_SIZE))
        assert all(str(v) == rec[k] for k, v in decoded.items()), (spec.version, rec["table"], offset)
        if rec["unit"] != "A":
            continue
        if rec["table"] == "individualization":
            header.append((decoded["address"], decoded["length_or_mask"]))
            continue
        assert rec["table"] == "adjustments"
        assert offset == 0x4CE0 + RECORD_SIZE * len(result)
        assert int(rec["index"]) == len(result) and decoded["value_or_default"] == 0
        result.append(decoded)
    assert header == [(0, 2), (2, 1), (3, 8), (11, 8), (19, 16), (35, 13)]
    assert len(result) == spec.adjustment_count
    print(spec.version, len(records), "table records checked,", len(result), "fuel rows")
    return result


def synthetic(profile):
    raw = bytearray([255] * 256)
    raw[2] = profile.data_format
    raw[3:35] = b"00000000" + b"01012000" + b"Bixby Model 115\0"
    return ConfigurationImage(raw).with_checksum()


def reference_calculator(profile, source, controls, editor):
    """Verify every default and selector against an independently emulated digest."""
    reference = json.loads(Path("tests/fixtures/vendor-calculator.json").read_text())[editor]
    defaults = {}
    for bank, bank_fields in zip("AB", controls, strict=True):
        by_selector = {}
        names = [f.name for f in bank_fields]
        for args in itertools.product(*SELECTORS):
            select = CalibrationSelection(*args)
            preview = calculate_fuel_preset(source, profile, bank, select)
            assert set(preview.values) == set(names)
            row = [int(preview.values[name]) for name in names]
            assert [int(f.decode(preview.configuration.raw)) for f in bank_fields] == row
            assert preview.configuration.checksum_valid
            if profile.data_format == 5:
                assert preview.configuration.raw[0x9A] == 255
            if select == CalibrationSelection.defaults(bank):
                defaults.update(zip(names, row, strict=True))
            by_selector["".join(map(str, args))] = row
        stored = json.dumps(by_selector, separators=(",", ":"), sort_keys=True).encode("ascii")
        assert hashlib.sha256(stored).hexdigest() == reference["sha256"]
    return defaults


def report_fields(profile, source, layout):
    text = format_configuration_report(source, profile, layout=layout, run_date=datetime(2000, 1, 1))
    report = parse_configuration_report(text, profile=profile)
    assert not report.is_lossless
    return set(report.reported_values)


def check_encoding(f):
    """Count valid raw values that change on a naive display/re-encode cycle."""
    differing = 0
    valid = 0
    buf = bytearray(256)
    for raw in range(256):
        buf[f.address] = raw
        displayed = f.decode(buf)
        f.encode_into(buf, displayed)
        assert buf[f.address] == raw
        if f.mask:
            for boolean in (True, False):
                buf[f.address] = raw
                f.encode_into(buf, boolean)
                assert f.decode(buf) == boolean and not ((raw ^ buf[f.address]) & ~f.mask)
        elif f.kind.value.startswith("lean_") and f.minimum <= displayed <= f.maximum:
            valid += 1
            encoded = percentage_to_stove_multiply_parameter(displayed, f.address)
            differing += encoded != raw
            buf[f.address] = encoded
            assert f.decode(buf) == displayed
    if f.kind.value == "lean_threshold":
        assert (differing, valid) == (28, 129)
    if f.kind.value in ("lean_fan", "lean_feed"):
        assert (differing, valid) == (18, 79)
    return differing if valid else ""


def audit(profile):
    fmt = profile.data_format
    schema = configuration_schema(fmt)
    fields = sorted((f for f in schema.fields if f.name.startswith("fuel_")),
                    key=lambda f: (f.address, f.mask))
    assert len(fields) == {4: 58, 5: 71, 7: 82}[fmt]
    if fmt != 4:
        spec, = [s for s in VERSIONS if s.stove_software.lstrip("0") == profile.firmware_version]
        editor = spec.version
        records = load_records(spec)
        assert len(records) == len(fields) and spec.database_format == fmt
        width = 35 if fmt == 5 else 41
        controls = [fields[:width], fields[width:2*width]]
        source = synthetic(profile)
        preview = preview_format_impact(source, profile)
        assert preview.full_zero_pass == (fmt == 7)
        assert preview.fuel_controls == (width, width)
        uncovered = dict(preview.unrepresented_nonzero_bits)
        assert uncovered.get(0x9A, 0) == (255 if fmt == 5 else 0)
        assert all(uncovered.get(a, 0) == (255 if fmt == 5 else 252) for a in (0x6E, 0x9E))
        defaults = reference_calculator(profile, source, controls, editor)
        grouped = report_fields(profile, source, "loader")
        assert grouped == {f.name for group in controls for f in group[:35]}
        if fmt == 7:
            monitor = report_fields(profile, source, "monitor")
            assert monitor == set(defaults)
    else:
        assert all(spec.database_format != 4 for spec in VERSIONS)
        editor = "unpaired"

    for i, field in enumerate(fields):
        item = dict(version=profile.firmware_version, field=field.name,
                    address=f"A{field.address:02X}", editor=editor,
                    format=f"{fmt:02X}", mask=f"{field.mask:02X}" if field.mask else "",
                    codec=field.kind.value, schema_min=field.minimum, schema_max=field.maximum,
                    schema_edit="yes" if field.writable else "no",
                    recode_changes=check_encoding(field),
                    table_index="", table_label="", table_min="", table_max="",
                    form_control="", initialization="", preset_115="", grouped="", monitor="")
        if fmt != 4:
            record = records[i]
            position = i if i < width else i - width
            label = f"L{position % 8 + 1}" if position < 24 else SCALARS[position-24]
            assert record["label"] == label and record["address"] == field.address
            assert record["length_or_mask"] == (field.mask or 1)
            assert record["type"] == (10 if field.mask else 2 if field.minimum < 0 else 1)
            lo, hi = record["minimum"], record["maximum"]
            if fmt == 5 or field.mask:
                assert (lo, hi) == (0, 0)
            else:
                assert (lo, hi) == (field.minimum, field.maximum)
            in_form = i < 2*width
            assert in_form == field.writable == (field.name in defaults)
            item.update(table_index=i, table_label=label, table_min=lo, table_max=hi,
                        form_control=("checkbox" if field.mask else "numeric") if in_form else "absent",
                        initialization="yes" if in_form else "no",
                        preset_115=defaults.get(field.name, ""),
                        grouped="yes" if field.name in grouped else "no",
                        monitor="yes" if fmt == 7 else "unconfirmed")
        yield item


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    rows = [row for p in PROFILES for row in audit(p)]
    assert len(rows) == len({(r["version"], r["field"]) for r in rows}) == 293
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    if args.write:
        OUTPUT.write_bytes(buf.getvalue().encode())
    assert OUTPUT.read_bytes() == buf.getvalue().encode()
    print("Verified", len(rows), "field instances, 720 calculator cases and 75,008 no-op byte checks")


if __name__ == "__main__":
    main()
