"""Read-only configuration parity probes for the 0.11.0 candidate.

Run from the OpenMaxFire root with PYTHONPATH=src:. and standard Python.
No physical transports are used. Assertions describe the audited baseline.
"""
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import zipfile

from openmaxfire.configuration import (
    ConfigurationImage,
    configuration_schema,
    plan_configuration_restore,
    plan_configuration_update,
)
from openmaxfire.profiles import PROFILES_BY_KEY
from openmaxfire.services import execute_configuration_plan
from openmaxfire.session import ControllerSession
from tools.analyze_bixcheck import VERSIONS, decode_data_element
from tools.firmware_pipeline import parse_ihex

archives = Path("preservation/original/vendor-packages")
evidence = Path("reverse-engineering/bixcheck")
profiles = {"5.0.21": "fw206-format05", "5.5.00": "fw270-format07", "5.5.01": "fw271-format07"}


def read_table(folder, name):
    with (folder / name).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def check_archive(spec):
    folder = evidence / spec.version
    with zipfile.ZipFile(archives / spec.archive) as package:
        binary = package.read(spec.member)
    assert sha256(binary).hexdigest() == spec.sha256
    pe = json.loads((folder / "summary.json").read_text(encoding="utf-8"))["pe"]
    start = next(s["raw_pointer"] for s in pe["sections"] if s["name"] == ".data")
    coefficients = read_table(folder, "combustion-adjustments.csv")
    assert len(coefficients) == 352
    for row in coefficients:
        assert binary[start + int(row["section_offset"], 16)] == int(row["value"])
    rows = read_table(folder, "data-elements.csv")
    for row in rows:
        pos = start + int(row["section_offset"], 16)
        record = decode_data_element(binary[pos:pos + 88])
        assert all(str(value) == row[key] for key, value in record.items())
    return rows, {(r["table"], int(r["index"])): int(r["value"]) for r in coefficients}


def check_adjustments(rows, fmt):
    schema = configuration_schema(fmt)
    seen = set()
    counts = Counter()
    for row in rows:
        if row["table"] != "adjustments":
            continue
        addr = int(row["address"])
        mask = int(row["length_or_mask"]) if row["type"] == "10" else 0
        fields = [f for f in schema.fields_at(addr) if f.writable and f.mask == mask]
        assert len(fields) == 1 and fields[0].name not in seen
        field = fields[0]
        seen.add(field.name)
        if fmt == 7 and not mask:
            assert (field.minimum, field.maximum) == (int(row["minimum"]), int(row["maximum"]))
        raw = bytearray(256)
        raw[2] = fmt
        raw[addr] = 0xBC
        image = ConfigurationImage.from_bytes(raw).with_checksum()
        inputs = [True, False] if mask else range(field.minimum, field.maximum + 1)
        for value in inputs:
            changed = image.with_edits({field.name: value})
            assert field.decode(changed.raw) == value and changed.checksum_valid
            assert all(c.address in (0, 1, addr) for c in image.diff(changed))
            counts["display_round_trips"] += 1
        if mask:
            for initial in range(256):
                for value in [True, False]:
                    raw[addr] = initial
                    field.encode_into(raw, value)
                    assert not (raw[addr] ^ initial) & ~mask
                    assert field.decode(raw) == value
                    counts["shared_bit_checks"] += 1
    assert seen == {f.name for f in schema.fields if f.writable}
    counts["adjustments"] = len(seen)
    return counts


def simulate(profile):
    with ControllerSession.simulated(profile, allow_writes=True) as session:
        original = session.read_configuration_image()
        edits = {"fuel_a.fan.level_1": original.raw[0x40] ^ 1}
        update = plan_configuration_update(original, edits, session.profile)
        changed = execute_configuration_plan(session, update, authorize=True)
        assert changed.verified
        restore = plan_configuration_restore(changed.observed, original, session.profile)
        result = execute_configuration_plan(session, restore, authorize=True)
        assert result.verified and result.observed == original


tables = {}
for spec in VERSIONS:
    rows, tables[spec.version] = check_archive(spec)
    counts = check_adjustments(rows, spec.database_format)
    simulate(profiles[spec.version])
    print(spec.version, dict(counts), "simulated edit and restore verified")
assert tables["5.0.21"] == tables["5.5.00"]
assert {k for k, v in tables["5.5.00"].items() if tables["5.5.01"][k] != v} == {
    ("fuel_type", i) for i in range(48, 72)
}

factory_file = next(Path("reverse-engineering/firmware/2.06/extracted").glob("*PICkit.hex"))
factory = parse_ihex(factory_file.read_bytes())
template = ConfigurationImage.from_bytes(bytes(factory.words[0x2100 + i] & 255 for i in range(256)))
assert template.checksum_valid and template.raw[0x9A] == 255
backups = {}
for path in Path("research/live").rglob("*eeprom*.json"):
    doc = json.loads(path.read_text(encoding="utf-8"))
    image = ConfigurationImage.from_backup_document(doc)
    backups[str(path)] = image
print("Capture file counts by format and checksum", Counter((i.data_format, i.checksum_valid) for i in backups.values()))
current = backups["research/live/2026-09-09-isolated-cable/eeprom-01.json"]
assert current == backups["research/live/2026-09-09-isolated-cable/eeprom-02.json"]
assert current.checksum_valid and current.raw[0x9A] == 255
field = "fuel_b.thermostat_heat_level"
try:
    current.with_edits({field: current.decoded()[field]})
except ValueError as error:
    print("Format 05 A9A", current.raw[0x9A], "named edit refused", error)
else:
    raise AssertionError("A9A validation behavior changed")
alternate = current.with_edits({field: 1})
restore = plan_configuration_restore(alternate, current, PROFILES_BY_KEY["fw206-format05"])
assert restore.has_writes
assert current.with_edits({"fuel_a.ash_dump_target_percent": 101}).validate().valid
partial = {"raw_hex": current.raw.hex(), "eeprom": {"A9A": "00"}}
assert ConfigurationImage.from_backup_document(partial) == current
for addr in (0x6B, 0x6C, 0x6D):
    field = configuration_schema(7).fields_at(addr)[0]
    noncanonical = []
    for value in range(256):
        buf = bytearray(256)
        buf[addr] = value
        displayed = field.decode(buf)
        if field.minimum <= displayed <= field.maximum:
            field.encode_into(buf, displayed)
            if buf[addr] != value:
                noncanonical.append((value, displayed, buf[addr]))
    print(f"A{addr:02X}", len(noncanonical), "lossy raw round trips. First example", noncanonical[0])
