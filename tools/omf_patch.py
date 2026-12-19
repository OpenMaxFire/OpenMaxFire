"""Assemble and place the emulator-only OpenMaxFire application patch.

Use the hash-pinned reconstructed applications, never arbitrary HEX inputs.
No full image, EEPROM or on-device installation path is produced.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from tools.firmware_pipeline import CW_EXIT_PC, parse_ihex
from tools.omf_reachability import reachable
from tools.verify_omf_loader import CASES, HERE, application

SOURCE = HERE / "patch" / "guard.asm"
MARKER = 0x17F3
INTERLOCKS = 0x1E5F
MODEL_GATE = 0x1E79
WARM = MODEL_GATE + 2


@dataclass(frozen=True)
class Layout:
    read_hook: int
    read_done: int
    handler: int
    limit: int
    raw: int
    tc: int
    board: int
    flags: int

    @property
    def alarm(self):
        return self.tc - 8

    @property
    def button(self):
        return self.tc - 5

    @property
    def selector(self):
        return self.tc + 6


# All data addresses here are absolute RAM addresses, unlike ASM operands.
# flags is the flue / diagnostic status byte, not a temperature.
LAYOUTS = {
    "2.02": Layout(0x116F, 0x1204, 0x17BD, MARKER, 0xCF, 0x56, 0xA1, 0x7E),
    "2.06": Layout(0x114F, 0x11EB, 0x110B, 0x113A, 0xD1, 0x57, 0xA2, 0xA0),
    "2.70": Layout(0x1244, 0x12DC, 0x1205, 0x122F, 0xCF, 0x57, 0xA2, 0x7E),
    "2.71": Layout(0x121E, 0x12B9, 0x11DF, 0x1209, 0xCF, 0x57, 0xA2, 0x7E),
}


def _goto(addr):
    return 0x2800 | (addr & 0x7FF)


@lru_cache(maxsize=4)
def assemble(version: str) -> tuple[tuple[int, int], ...]:
    if version not in LAYOUTS:
        raise ValueError("Unknown patch layout")
    layout = LAYOUTS[version]
    old = version == "2.02"
    index = 0x4C if version in ("2.02", "2.06") else 0x4A
    args = dict(CRHOOK=layout.read_hook, CROFFSET=0x1D if old else 0x1F,
                CRDONE=layout.read_done, CWDONE=CW_EXIT_PC[version], OLD=int(old),
                REGIDX=index, REGVAL=index + 1, HANDLER=layout.handler, LIMIT=layout.limit,
                RAWARG=layout.raw & 127, BOARD=layout.board & 127, RING=0xA2 if old else 0xA3,
                ALARMS=layout.alarm, BUTTON=layout.button, TC=layout.tc, SELECTOR=layout.selector)
    exe = shutil.which("gpasm")
    if not exe:
        raise RuntimeError("Install gputils (gpasm) to assemble the offline patch")
    switches = [f"-D{name}=0x{value:x}" for name, value in args.items()]
    with TemporaryDirectory() as tmp:
        output = Path(tmp) / "overlay.hex"
        proc = subprocess.run([exe, *switches, "-o", str(output), str(SOURCE)],
                              cwd=tmp, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if proc.returncode or "Warning[" in proc.stdout:
            raise RuntimeError(proc.stdout)
        image = parse_ihex(output.read_bytes())
    words = image.words
    allowed = {layout.read_hook, *range(MARKER, 0x1800), *range(INTERLOCKS, 0x1E80),
               *range(layout.handler, layout.handler + 42 + int(old))}
    if old:
        allowed.add(0x1097)
    if set(words) != allowed or len(image.memory) != len(allowed)*2:
        raise ValueError("Unexpected patch coverage")
    if (words[MODEL_GATE] != 0x1F8A or words[MODEL_GATE+1] != _goto(WARM+3)
            or words[layout.read_hook] != _goto(MARKER)):
        raise ValueError("Missing model-only veto or patch marker hook")
    return tuple(sorted(words.items()))


def patched_application(case: tuple[str, str]) -> tuple[int, ...]:
    """Return logical words only, bound to a verified base and upgrade history."""
    if case not in CASES:
        raise ValueError("Unsupported firmware or upgrade history")
    version = case[1]
    layout = LAYOUTS[version]
    original = application(case)
    live = reachable(original)
    overlay = dict(assemble(version))
    if original[layout.read_hook] != _goto(layout.read_done):
        raise ValueError("Not a stock out-of-range read")
    hooks = {layout.read_hook}
    if version == "2.02":
        if original[0x1097] != _goto(CW_EXIT_PC[version]):
            raise ValueError("Unexpected format-04 write dispatcher")
        hooks.add(0x1097)
    else:
        if original[layout.handler:layout.handler+3] != (
                0x1683, 0x0800 | (0x4D if version == "2.06" else 0x4B), 0x3CC4):
            raise ValueError("Not the original reset handler")
        hooks.update(range(layout.handler, layout.limit))
    if (live & set(overlay)) - hooks:
        raise ValueError("Candidate patch region overlaps reachable application code")
    patched = list(original)
    for pc, opcode in overlay.items():
        patched[pc] = opcode
    return tuple(patched)
