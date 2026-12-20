"""Bounded-call graph and register liveness checks for the format 07 releases."""

from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from tools.firmware_pipeline import decode_pic14, parse_ihex
from tools.pic14_emulator import PIC16F877A


def pcs(values):
    return [f"{v:04X}" for v in sorted(set(values))]


class Flow:
    """State holds PC, PCLATH bits 4:3, STATUS bits 6:5, and return PCs.

    Explore both sides of skips. Treat sequential RETLW or GOTO instructions
    at ADDWF PCL,F as the possible entries of the table. This assumes valid
    indices. Model the interrupt handler separately from foreground execution.
    """

    def __init__(self, version):
        (path,) = Path("reverse-engineering/firmware", version, "extracted").glob("*.hex")
        source = path.read_bytes()
        self.digest = sha256(source).hexdigest()
        self.cpu = PIC16F877A(parse_ihex(source), fast_forward_delays=False)
        self.words = self.cpu.words
        self.mn = {p: decode_pic14(w).mnemonic for p, w in self.words.items()}

    def next_states(self, state):
        pc, page, bank, stack = state
        w = self.words[pc]
        op = self.mn[pc]
        f = w & 0x7F
        bit = (w >> 7) & 7
        if op in ("return", "retlw"):
            assert stack, hex(pc)
            yield stack[-1], page, bank, stack[:-1]
            return
        if op == "retfie":
            return
        if op in ("goto", "call"):
            if op == "call":
                assert len(stack) < 16, (pc, stack)
                stack = stack + (pc + 1,)
            yield (w & 0x7FF) | (page << 11), page, bank, stack
            return
        if op == "addwf" and f == 2 and w & 128:
            dst = pc + 1
            assert self.mn[dst] in ("goto", "retlw")
            while self.mn.get(dst) == self.mn[pc + 1]:
                yield dst, page, bank, stack
                dst += 1
            return
        if op in ("bsf", "bcf"):
            set_bit = op == "bsf"
            if f == 3 and bit in (5, 6):
                bank = (bank & ~(1 << (bit - 5))) | (set_bit << (bit - 5))
            if f == 10 and bit in (3, 4):
                page = (page & ~(1 << (bit - 3))) | (set_bit << (bit - 3))
        if op == "clrf" and f == 3:
            bank = 0
        if op == "clrf" and f == 10:
            page = 0
        if op == "andwf" and f == 3:
            assert self.words[pc - 1] == 0x301F
            bank = 0
        if op == "movwf" and f == 10:
            assert pc in (1, 0x36)
            if pc == 1:
                assert self.words[0] == 0x3018
                page = 3
        if op in ("btfsc", "btfss", "incfsz", "decfsz"):
            yield pc + 2, page, bank, stack
        yield pc + 1, page, bank, stack

    def run(self):
        self.seen = set()
        self.at = defaultdict(list)
        pending = [(0, 0, 0, ()), (4, 0, 0, ())]
        while pending:
            state = pending.pop()
            if state in self.seen:
                continue
            self.at[state[0]].append(state)
            self.seen.add(state)
            pending.extend(self.next_states(state))
            if len(self.seen) >= 500000:
                raise ValueError("walk exceeded bound")
        self.missed = sorted(set(self.words) - self.at.keys())

    def access(self, state):
        """Direct RAM / register operand and whether its old value is read."""
        pc, _, bank, _ = state
        op = self.mn[pc]
        word = self.words[pc]
        if not (0x80 <= word < 0x2000) or op in ("clrw", "nop"):
            return None, None
        f = word & 127
        if f < 0x70 and f not in (0, 2, 3, 4, 10, 11):
            f += bank * 128
        return f, op not in ("movwf", "clrf")

    def first_use(self, starts, address, expected):
        """Follow all foreground paths until direct read, overwrite or a loop."""
        seen, reads, kills, indirect = set(), set(), set(), set()
        pending = list(starts)
        assert pending
        while pending:
            state = pending.pop()
            if state in seen:
                continue
            seen.add(state)
            pc = state[0]
            reg, read = self.access(state)
            if reg == address:
                if read:
                    reads.add(state)
                else:
                    kills.add(pc)
                continue
            if address == 0x10C and reg == 0x18C and self.words[pc] == 0x140C:
                # New EEPROM fetch replaces the EEDATA register.
                kills.add(pc)
                continue
            if read and reg == 0:
                indirect.add(pc)
            pending.extend(self.next_states(state))
        assert {s[0] for s in reads} == expected, (address, reads)
        return reads, {
            "direct_reads": pcs(s[0] for s in reads),
            "overwrites": pcs(kills),
            "indirect_read_sites": pcs(indirect),
        }

    def indirect_groups(self, sites):
        # Check FSR assignment patterns. Index bounds are assumptions, not
        # obtained by value analysis. See README for valid ranges and limits.
        assert {p for p, w in self.words.items() if w in (0x1383, 0x1783)} == {0x17}
        groups = defaultdict(set)
        for p in sorted(sites):
            if p in (0x1F, 0x25, 0x5CE, 0x5DE):
                first = 0x5CE if p == 0x5DE else p
                base = 0x8C if first < 0x100 else 0xCE
                assert self.words[first - 2] == 0x3000 + base
                assert self.words[first - 1] == 0x84
                groups[f"fixed_{base:02X}"].add(p)
                continue
            last = p - 1 if self.words[p - 1] == 0x84 else p - 2
            assert self.words[last] == 0x84
            op = self.mn[last - 1]
            if op == "addlw":
                assert self.words[last - 2] == 0x3907
                base = self.words[last - 1] & 255
            else:
                assert op == "addwf" and self.mn[last - 2] == "movlw"
                base = self.words[last - 2] & 255
            assert base in (0x63, 0xA3)
            groups[f"indexed_{base:02X}"].add(p)
        return {key: pcs(values) for key, values in groups.items()}

    def analyse(self, version):
        later = version == "2.71"
        shift = 0x25 if later else 0
        self.run()
        unread = Counter(self.mn[p] for p in self.missed)
        assert set(unread) <= {"bsf", "bcf", "goto", "nop", "sleep", "clrf"}
        assert all((self.words[p] & 127) not in (0x78, 0x5B, 0x0C) for p in self.missed)
        literals = {pc for pc, w in self.words.items() if w in (0x306E, 0x309E)}
        assert literals == {0x666, 0x92C, 0x1B60 + shift, 0x1C37 + shift}
        assert all(self.words[pc] == 0x306E for pc in literals)
        all_calls = {s[3][-1] - 1 for s in self.at[0x3D0]}
        assert all_calls == {pc for pc, w in self.words.items() if w == 0x23D0}
        assert len(all_calls) == (16 if later else 17)
        assert {0x669, 0x930, 0x1B66 + shift, 0x1C3D + shift} <= all_calls
        ash_calls = {s[3][-1] - 1 for s in self.at[0x913]}
        assert len(ash_calls) == 10
        rd = {p for p, w in self.words.items() if w == 0x140C}
        assert len(rd) == 7 and all({s[2] for s in self.at[p]} == {3} for p in rd)
        direct = defaultdict(set)
        for state in self.seen:
            address, read = self.access(state)
            if read:
                direct[address].add(state[0])
        assert direct[0x10C] == {p + 2 for p in rd}
        assert direct[0x24] == {0x2D} and direct[0x21] == {0x37}
        tables = {p for p, w in self.words.items() if w == 0x0782}
        assert len(tables) == 11 and tables <= self.at.keys()
        report = {
            "source_sha256": self.digest,
            "states": len(self.seen),
            "distinct_pc": len(self.at),
            "max_modelled_call_depth": max(len(s[3]) for s in self.seen),
            "outside_graph_by_opcode": dict(sorted(unread.items())),
            "computed_tables": pcs(tables),
            "eeprom_read_instructions": pcs(rd),
            "eedata_direct_reads": pcs(direct[0x10C]),
            "fuel_reader_calls": pcs(all_calls),
            "option_literals": pcs(literals),
            "indirect_read_groups": self.indirect_groups(direct[0]),
            "ash_target_calls": pcs(ash_calls),
            "first_use": {},
        }
        join = 0x18FC + shift
        origins = {
            "trim": self.at[0x66B] + self.at[0x66C],
            "ash_target": self.at[0x933] + self.at[0x934],
            "state_join": self.at[join],
        }
        for key, starts in origins.items():
            row = report["first_use"][key] = {}
            for address in (0x78, 0xDB, 0x10C):
                mul = key == "state_join" and address == 0x78
                hits, info = self.first_use(starts, address, {0x3CB} if mul else set())
                row[f"{address:03X}"] = info
                if mul:
                    assert self.words[0x3CB] == 0x0CF8
                    callers = {s[3][-1] - 1 for s in hits}
                    assert callers == {0x480, 0xD6B if later else 0xD19}
                    report["stale_multiply_callers"] = pcs(callers)
                    # 03CE clears RP0, 03CF returns with page and bank zero.
                    returns = {(s[3][-1], 0, 0, s[3][:-1]) for s in hits}
                    assert returns <= self.seen
                    post = report["first_use"]["multiply_return"] = {}
                    for reg in (0xD6, 0xD7):
                        _, info = self.first_use(returns, reg, set())
                        assert not info["indirect_read_sites"]
                        post[f"{reg:03X}"] = info
        return report
