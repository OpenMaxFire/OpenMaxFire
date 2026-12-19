"""Conservative control-flow screen for the seven hash-pinned PIC14 images.

Assumptions: valid return stack, stock interrupt context restoration, no
indirect writes to PCL or PCLATH, computed jumps bounded to their adjacent
GOTO or RETLW table. This screens potential placement for emulator trials.
It does not prove hardware safety, unused data or malformed input handling.
"""
from collections import defaultdict, deque


def reachable(words: tuple[int, ...]) -> frozenset[int]:
    """Explore the logical reset and interrupt entries before any patch."""
    if len(words) != 0x1E80 or words[:2] != (0x3018, 0x008A):
        raise ValueError("Expected a normalized MaxFire application")
    # Page means PCLATH<4:3>. Remember page changes across calls using
    # summaries indexed by (callee entry, incoming page).
    pending = deque([(0, 0, 0), (4, 0, 4)])
    visited = set()
    callers = defaultdict(set)
    returns = defaultdict(set)
    while pending:
        pc, page, entry = pending.popleft()
        state = pc, page, entry
        if state in visited:
            continue
        visited.add(state)
        if pc >= len(words):
            raise ValueError(f"Control flow leaves application at {pc:04X}")
        op = words[pc]
        if op in (0x0008, 0x0009) or 0x3400 <= op <= 0x37FF:
            if page not in returns[entry]:
                returns[entry].add(page)
                for after, parent in callers[entry]:
                    pending.append((after, page, parent))
            continue
        if op == 0x008A:  # MOVWF PCLATH at startup or in the IRQ epilogue.
            if pc == 1:
                page = 3
            elif pc != 0x0036:  # IRQ context exits via RETFIE.
                raise ValueError(f"Unmodelled MOVWF PCLATH at {pc:04X}")
        elif op == 0x018A:
            page = 0
        elif op == 0x118A:
            page &= 2
        elif op == 0x158A:
            page |= 1
        elif op == 0x120A:
            page &= 1
        elif op == 0x160A:
            page |= 2
        elif 0x2000 <= op < 0x3000:
            target = (page << 11) | (op & 0x7FF)
            if op < 0x2800:  # CALL. The target determines its entry page.
                callers[target].add((pc + 1, entry))
                for out in returns[target]:
                    pending.append((pc + 1, out, entry))
                pending.append((target, page, target))
            else:
                pending.append((target, page, entry))
            continue
        elif op in (0x0782, 0x0082):  # ADDWF PCL,F or MOVWF PCL.
            if page != pc >> 11 or (op == 0x0082 and pc != 0x1301):
                raise ValueError(f"Unexpected table dispatch at {pc:04X}")
            # 2.02 1301 uses W+2 in the 1300 page. Valid indices cannot
            # carry through the preceding conditional INCF PCLATH.
            j = pc + 1
            while j < len(words) and (0x2800 <= words[j] < 0x3000 or
                                      0x3400 <= words[j] < 0x3800):
                pending.append((j, page, entry))
                j += 1
            if j == pc + 1 or (pc + 1) >> 8 != (j - 1) >> 8:
                raise ValueError(f"Unexpected table size at {pc:04X}")
            continue
        elif 0x1800 <= op < 0x2000 or op >> 8 in (0x0B, 0x0F):
            pending.append((pc + 2, page, entry))  # Also take fall-through.
        pending.append((pc + 1, page, entry))
    return frozenset(pc for pc, _, _ in visited)
