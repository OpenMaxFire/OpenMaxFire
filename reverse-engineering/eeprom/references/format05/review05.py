"""Pin the 2.06 manual cross-page and indirect-addressing review to the archive.
Run from a source checkout with PYTHONPATH=src:tests:. and assertions enabled.
"""

import csv
from pathlib import Path

from tools.firmware_pipeline import parse_ihex

if not __debug__:
    raise RuntimeError("Enable assertions")
root = Path("reverse-engineering/firmware/2.06/extracted")
blob = next(root.glob("*PICkit*.hex")).read_bytes()
words = parse_ihex(blob).words
app = {p: w for p, w in words.items() if p < 0x1E80}
assert len(app) == 0x1E80


# No direct IRP set. Distinguish writes of whole STATUS from single-bit flag changes.
def store(w):
    return 0x80 <= w <= 0xFF or (0x180 <= w <= 0xFFF and w & 128) or 0x1000 <= w < 0x1800


def writers(reg):
    return {p: w for p, w in app.items() if (w & 127) == reg and store(w)}


status = {p: w for p, w in writers(3).items() if w < 0x1000 or (w >> 7) & 7 == 7}
assert status == {6: 0x183, 0x17: 0x1383, 0x38: 0x83, 0x1802: 0x583}
assert [words[p] for p in (0x1801, 0x5, 0x7, 0x37)] == [0x301F, 0xE03, 0xA1, 0xE21]
assert set(writers(0)) == {0xD7, 0x28A, 0x5F5, 0x9CE, 0xA31, 0xA67, 0x16E9, 0x172A, 0x1754, 0x1BB0}
assert set(writers(2)) == {
    0x48,
    0x54,
    0x63,
    0x6F,
    0x7B,
    0x81,
    0x89,
    0x9D,
    0xA7,
    0xB1,
    0xBD,
    0x1296,
    0x12AA,
}
assert set(writers(2).values()) == {0x0782}
assert [app[p] for p in (0x102A, 0x114D)] == [0x3EF0, 0x3EF1]
assert {p for p, w in app.items() if w == 0x140C} == {
    0x40C,
    0x70C,
    0x72C,
    0x73C,
    0x74C,
    0x7A9,
    0xC54,
    0xC62,
    0x123E,
    0x125D,
    0x160A,
}
assert {p - 2 for p, w in app.items() if w == 0x080C} == {p for p, w in app.items() if w == 0x140C}
assert {p for p, w in app.items() if w == 0x008C} == {0x1040, 0x105F, 0x1220}
for p in (0x1040, 0x105F, 0x1220):
    assert app[p - 1] == 0x1703 and app[p - 2] == 0x1283

# Manual review of literal short-target aliases. This is a check of the listed
# page assumptions, not a whole-program PCLATH abstract interpreter.
# Entry windows stop at the first read, or at the call to the next helper.
regions = [
    (0x03FF, 0x0415),
    (0x798, 0x7BD),
    (0xC41, 0xC67),
    (0x15F7, 0x1610),
    (0x451, 0x458),
    (0x4A6, 0x4BE),
    (0x1417, 0x1441),
    (0x14AE, 0x14B6),
    (0xB35, 0xB3C),
]
cross = {
    0xB3C: 0x3FF,
    0x1441: 0x3FF,
    0x12C6: 0xC02,
    0x1882: 0xC02,
    0x15F6: 0x1C00,
    0x10C7: 0xF9F,
    0x1560: 0xF9F,
    0x1D36: 0x798,
    0x1D9E: 0x798,
    0x1DFD: 0x798,
    0x154B: 0x451,
    0x1A55: 0x451,
    0x1885: 0xC41,
    0x1C39: 0x15F7,
    0x1C43: 0x15F7,
    0x1CED: 0x15F7,
    0x14D2: 0x4A6,
    0x1CFF: 0x4A6,
    0x1A1C: 0x14AE,
    0x1BED: 0x14AE,
    0x1CDE: 0x14AE,
    0x1D79: 0x14AE,
}
rows = []
for start, end in regions:
    for p, w in sorted(app.items()):
        if not (0x2000 <= w < 0x3000 and not start <= p <= end):
            continue
        operand = w & 0x7FF
        if not (start & 0x7FF) <= operand <= (end & 0x7FF):
            continue
        resolved = cross.get(p, (p & 0x1800) | operand)
        assert resolved & 0x7FF == operand
        if start <= resolved <= end:
            assert resolved == start, (hex(start), hex(p), hex(resolved))
        rows.append(
            {
                "window": f"{start:04X}-{end:04X}",
                "source": f"{p:04X}",
                "kind": "CALL" if w < 0x2800 else "GOTO",
                "encoded": f"{operand:03X}",
                "expected_target": f"{resolved:04X}",
                "classification": ("entry" if resolved == start else "other page"),
            }
        )
entries = {
    int(r["source"], 16): int(r["expected_target"], 16) for r in rows if r["classification"] == "entry"
}
with Path("reverse-engineering/eeprom/fw05/selectors.csv").open() as f:
    tested = {int(r["at"], 16): int(r["target"], 16) for r in csv.DictReader(f)}
assert entries == {**tested, 0xBA3: 0xB35}, {
    (hex(k), hex(v)) for k, v in entries.items() if k not in tested
}
with Path(__file__).with_name("aliases05.csv").open("w", newline="") as f:
    wr = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
    wr.writeheader()
    wr.writerows(rows)
print(len(rows), len({r["source"] for r in rows}), len(entries))
