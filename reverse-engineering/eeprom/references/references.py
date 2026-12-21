"""Offline, page- and bank-aware inventory of MaxFire EEPROM consumers."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from tools.firmware_pipeline import decode_pic14, parse_ihex

BASE = Path(__file__).resolve().parent
FIRMWARE = Path("reverse-engineering/firmware")
VERSIONS = ("2.02", "2.06", "2.70", "2.71")
W = -1
EEADR = 0x10D
EECON1 = 0x18C


def image(version):
    (path,) = (FIRMWARE / version / "extracted").glob("*PICkit*" if version < "2.7" else "*.hex")
    src = path.read_bytes()
    raw = parse_ihex(src).words
    words = {p: x for p, x in raw.items() if 4 <= p < 0x1E80}
    reset = 0x1E84 if version < "2.7" else 0
    assert [raw[reset + j] for j in range(4)] == [
        0x3018,
        0x008A,
        0x2825 if version == "2.71" else 0x2800,
        0,
    ]
    return words, hashlib.sha256(src).hexdigest(), 0x1800 | (raw[reset + 2] & 0x7FF)


def writes(x):
    return 0x80 <= x < 0x100 or 0x180 <= x < 0x1000 and bool(x & 128) or 0x1000 <= x < 0x1800


def effective(x, bank):
    f = x & 0x7F
    return f if f >= 0x70 or f in (0, 2, 3, 4, 10, 11) else (bank << 7) | f


class Node(NamedTuple):
    pc: int
    page: int
    bank: int
    stack: tuple


@lru_cache(None)
def op(x):
    return decode_pic14(x).mnemonic


def destinations(words, node):
    p, page, bank, stack = node
    x = words[p]
    name = op(x)
    assert name != ".word", node
    f = x & 0x7F
    bit = (x >> 7) & 7
    if name in ("return", "retlw"):
        assert stack, node
        yield Node(stack[-1], page, bank, stack[:-1])
        return
    if name == "retfie":
        assert not stack and p == 0x3B
        return
    if name in ("call", "goto"):
        if name == "call":
            stack = stack + (p + 1,)
            # Bound graph expansion, keeping logical returns even on impossible
            # combinations of branch outcomes. This is not a stack depth test.
            assert len(stack) <= 10, node
        yield Node(page << 11 | (x & 0x7FF), page, bank, stack)
        return
    if writes(x) and f in (3, 10):
        if name in ("bcf", "bsf"):
            if f == 3:
                assert bit != 7 or name == "bcf"
                if bit in (5, 6):
                    bank = (bank & ~(1 << (bit - 5))) | ((name == "bsf") << (bit - 5))
            elif bit in (3, 4):
                page = (page & ~(1 << (bit - 3))) | ((name == "bsf") << (bit - 3))
        elif name == "clrf":
            if f == 3:
                bank = 0
            else:
                page = 0
        elif f == 3 and name == "andwf":
            assert words[p - 1] == 0x301F
            bank = 0
        else:
            # The ISR restores PCLATH and STATUS before RETFIE. Neither is
            # consumed by control flow or an EEPROM access before return.
            assert (p, x) in ((0x36, 0x8A), (0x38, 0x83), (0x1300, 0xA8A)), node
    if writes(x) and f == 2:
        assert name == "addwf" or (p == 0x1301 and name == "movwf")
        kind = "retlw" if p < 0x100 else "goto"
        assert page == p >> 11
        j = p + 1
        while op(words[j]) == kind:
            yield Node(j, page, bank, stack)
            j += 1
        assert j > p + 1
        return
    if name in ("btfss", "btfsc", "incfsz", "decfsz"):
        yield Node(p + 2, page, bank, stack)
    yield Node(p + 1, page, bank, stack)


def graph(words, start):
    prev = defaultdict(set)
    todo = [Node(start, 3, 0, ()), Node(4, 0, 0, ())]
    seen = set()
    while todo:
        node = todo.pop()
        if node in seen:
            continue
        seen.add(node)
        prev[node]
        assert node.pc in words, (node, prev[node])
        for dest in destinations(words, node):
            prev[dest].add(node)
            todo.append(dest)
    return prev


ANY = frozenset(range(256))


def destination(x, bank):
    if writes(x):
        return effective(x, bank)
    if 0x100 <= x < 0x180 or 0x200 <= x < 0x1000 or x >= 0x3000:
        return W
    return None


class Slice:
    """Possible byte values before an instruction. Use top for unknowns and cycles."""

    def __init__(self, words, prev):
        self.words = words
        self.prev = prev
        self.used = set()
        self.indirect = set()
        self.cache = {}

    def before(self, node, reg, budget=24):
        if not budget or reg in (0, 2, 3):
            return ANY
        key = node, reg, budget
        if key in self.cache:
            return self.cache[key]
        pending = [node]
        visited = set()
        values = set()
        while pending:
            step = pending.pop()
            if step in visited:
                continue
            visited.add(step)
            if not self.prev[step] or len(visited) > 1800:
                return ANY
            for src in self.prev[step]:
                p, _page, bank, _stack = src
                x = self.words[p]
                name = op(x)
                dest = destination(x, bank)
                if dest != reg:
                    if dest == 0:
                        self.indirect.add(p)
                    pending.append(src)
                    continue
                self.used.add(p)
                f = effective(x, bank)
                k = x & 255
                if name in ("movlw", "retlw"):
                    vals = {k}
                elif name in ("clrf", "clrw"):
                    vals = {0}
                elif name in ("movwf", "movf"):
                    vals = self.before(src, W if name == "movwf" else f, budget - 1)
                elif name in ("incf", "decf", "incfsz", "decfsz"):
                    change = 1 if name.startswith("inc") else -1
                    vals = {(a + change) & 255 for a in self.before(src, f, budget - 1)}
                elif name in ("andlw", "addlw", "sublw", "andwf", "addwf", "subwf"):
                    left = {k} if name.endswith("lw") else self.before(src, f, budget - 1)
                    right = ANY if name == "andlw" else self.before(src, W, budget - 1)
                    if name.startswith("and"):
                        vals = {a & b for a in left for b in right}
                    elif name.startswith("add"):
                        vals = {(a + b) & 255 for a in left for b in right}
                    else:
                        vals = {(a - b) & 255 for a in left for b in right}
                else:
                    vals = ANY
                values.update(vals)
                if len(values) == 256:
                    return ANY
        answer = frozenset(values) if values else ANY
        self.cache[key] = answer
        return answer


# The checksum loop and service routines use counters or the requested address.
# Their byte domains are checked by storage/audit.py and core/cells.py.
# Each tuple gives checksum read PC, last covered index, two service PCs.
SPECIAL = {
    "2.02": (0x07E1, 0x69, 0x129A, 0x12AF),
    "2.06": (0x070C, 0x9A, 0x125D, 0x123E),
    "2.70": (0x0706, 0xFF, 0x134A, 0x132B),
    "2.71": (0x0706, 0xFF, 0x1327, 0x1308),
}


def pcs(values):
    return " ".join(f"{i:04X}" for i in sorted(values))


def check_registers(words, prev, start):
    """Cross-check all raw file operands with the bank-resolved instruction walk."""
    offsets = defaultdict(set)
    for n in prev:
        x = words[n.pc]
        if 0x80 <= x < 0x2000 and x & 127 in (12, 13):
            offsets[effective(x, n.bank)].add(n.pc)
    strobes = {i for i, x in words.items() if x == 0x140C}
    assert strobes and strobes <= offsets[EECON1]
    assert {b for p, _, b, _ in prev if p in strobes} == {3}
    # All direct writes to register 0C, even before bank resolution.
    assert {i for i, x in words.items() if writes(x) and x & 127 == 12} <= set().union(
        *offsets.values()
    )
    assert {words[i] for i in offsets[EECON1] if writes(words[i])} == {
        0x138C,
        0x140C,
        0x150C,
        0x148C,
        0x110C,
    }  # EEPGD clear, RD, WREN, WR, WREN clear
    assert {i for i in offsets[0x10C] if words[i] != 0x008C} == {i + 2 for i in strobes}
    for p in strobes:
        assert words[p - 1] == 0x138C and words[p + 2] == 0x080C
        assert p - 1 in offsets[EECON1] and p - 3 in offsets[EEADR]
        assert words[p - 3] in (0x008D, 0x018D)
    # IRP would need to be set for INDF to access bank 2/3. Only initialization
    # and the interrupt save/restore touch the high bit of STATUS directly.
    status = {
        i: x for i, x in words.items() if writes(x) and x & 127 == 3 and (x < 0x1000 or x >> 7 & 7 == 7)
    }
    assert status == {6: 0x183, 0x17: 0x1383, 0x38: 0x83, start + 2: 0x583}
    assert [words[p] for p in (5, 7, 0x37, start + 1)] == [0xE03, 0xA1, 0xE21, 0x301F]
    return strobes


def analyze(version):
    words, digest, start = image(version)
    prev = graph(words, start)
    strobes = check_registers(words, prev, start)
    if version == "2.06":
        # The programmer image includes padding in unmapped Downloader gaps.
        (dl,) = (FIRMWARE / version / "extracted").glob("*Downloader*.hex")
        shared = {p: x for p, x in parse_ihex(dl.read_bytes()).words.items() if p in words}
        assert len(shared) == 7595 and all(words[i] == x for i, x in shared.items())
        assert {n.pc for n in prev} <= shared.keys()
        branches = defaultdict(set)
        for n in prev:
            if op(words[n.pc]) in ("call", "goto"):
                branches[n.pc].update(out.pc for out in destinations(words, n))
        with (BASE / "format05/aliases05.csv").open(encoding="utf-8", newline="") as file:
            manual = {int(r["source"], 16): int(r["expected_target"], 16) for r in csv.DictReader(file)}
        assert len(manual) == 100
        assert manual.keys() - branches.keys() == {
            0x1790,
            0x1793,
            0x1797,
            0x1799,
            0x17A0,
            0x17A3,
            0x17A7,
        }
        assert all(branches[p] == {manual[p]} for p in manual.keys() & branches.keys())

    checksum, limit, service, echo = SPECIAL[version]
    controls = set()
    rows = defaultdict(set)
    for node in prev:
        pc = node.pc
        if pc not in strobes:
            continue
        call = node.stack[-1] - 1 if node.stack else None
        producers = ()
        if pc == service:
            kind, values = "addressed service read", ANY
        elif pc == echo:
            kind = "second service read" if version == "2.02" else "service write readback"
            values = ANY
        elif pc == checksum and (version != "2.02" or call == 0x08BE):
            kind, values = "checksum scan", range(2, limit + 1)
        else:
            trace = Slice(words, prev)
            values = trace.before(node, EEADR)
            assert values and values != ANY and not trace.indirect, (version, node, trace.indirect)
            if values <= {0, 1, 2}:
                kind = "header comparison"
            else:
                kind = "operating lookup"
                assert min(values) >= 0x30
                controls.update(values)
            producers = tuple(sorted(p for p in trace.used if words[p] >= 0x3000))
        # Group only callers using precisely the same selection logic.
        key = (pc, kind, tuple(sorted(values)), producers)
        if call is None:
            rows[key].add(None)
        else:
            rows[key].add(call)
    with (BASE.parent / "settings.csv").open(encoding="utf-8", newline="") as stream:
        observed = {
            (int(r["read_pc"], 16), int(r["address"][1:], 16))
            for r in csv.DictReader(stream)
            if r["version"] == version and r["read_pc"]
        }
    computed = {(p, a) for p, kind, values, _ in rows if kind == "operating lookup" for a in values}
    assert computed == observed, (version, computed ^ observed)
    assert {key[0] for key in rows} == strobes
    assert {a for p, k, values, _ in rows if k == "header comparison" for a in values} == {0, 1, 2}
    inventory = []
    for (pc, kind, values, producers), callers in sorted(rows.items()):
        inventory.append(
            {
                "version": version,
                "read_pc": f"{pc:04X}",
                "role": kind,
                "nearest_call_pc": pcs(callers - {None}) or "inline",
                "literal_pcs": pcs(producers),
                "addresses": " ".join(f"A{a:02X}" for a in values),
            }
        )
    dispatch = {p for p, x in words.items() if writes(x) and x & 127 == 2}
    assert dispatch <= {n.pc for n in prev}
    summary = {
        "version": version,
        "sha256": digest,
        "application_entry": f"{start:04X}",
        "words_examined": len(words),
        "reached_pcs": len({n.pc for n in prev}),
        "stack_context_nodes": len(prev),
        "computed_dispatch_pcs": pcs(dispatch),
        "eeprom_read_pcs": pcs(strobes),
        "control_bytes": len(controls),
        "control_read_pcs": pcs({p for p, _ in computed}),
        "indirect_write_pcs": pcs(p for p, x in words.items() if writes(x) and not x & 127),
    }
    return inventory, summary


def main():
    if not __debug__:
        raise SystemExit("Run without -O to enable checks.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    reports = []
    table = []
    for version in VERSIONS:
        rows, report = analyze(version)
        table.extend(rows)
        reports.append(report)
        print(version, report["control_bytes"], "control bytes", report["eeprom_read_pcs"])
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=table[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(table)
    for name, data in (
        ("reads.csv", stream.getvalue()),
        ("coverage.json", json.dumps(reports, indent=2) + "\n"),
    ):
        path = BASE / name
        if args.check:
            assert path.read_text(encoding="utf-8") == data, path
        else:
            path.write_text(data, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
