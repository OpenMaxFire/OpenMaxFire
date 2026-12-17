"""Check the independent 5.x calculator fixture with python -m tools.verify_calculator.

Optional research tool requiring Unicorn 2.1.4. Only TuneAdjustments and local
return stubs are executable in the emulator. No vendor application is launched.
"""

import argparse
import csv
import hashlib
from itertools import product
import json
from pathlib import Path
import struct
import zipfile

from unicorn import (
    UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_32, UC_PROT_EXEC, UC_PROT_READ, UC_PROT_WRITE, Uc,
)
from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EIP, UC_X86_REG_ESP

from tools.analyze_bixcheck import PEImage, VERSIONS


ROOT = Path(__file__).resolve().parents[1]
# Entry VA, byte length, model radio array, numeric edits, checkbox array, bank stride.
LAYOUT = {
    "5.0.21": (0x412F20, 1984, 0x684, 0x474, None, 35),
    "5.5.00": (0x4149C0, 2304, 0x85C, 0x4D4, 0x61C, 41),
    "5.5.01": (0x414C50, 2432, 0x86C, 0x4E4, 0x62C, 41),
}
OBJECT, STACK, STOP = 0x100000, 0x10F000, 0x400000


class Calculator:
    def __init__(self, spec):
        self.entry, size, self.radio, self.edits, self.boxes, self.width = LAYOUT[spec.version]
        package = ROOT / "preservation" / "original" / "vendor-packages" / spec.archive
        with zipfile.ZipFile(package) as archive:
            pe = PEImage(zipfile.Path(archive, spec.member))
        if hashlib.sha256(pe.data).hexdigest() != spec.sha256:
            raise ValueError(f"unexpected {spec.version} executable")

        cpu = self.cpu = Uc(UC_ARCH_X86, UC_MODE_32)
        # The arithmetic routine reads coefficients, control metadata and jump tables.
        for name in (".data", ".rdata"):
            section = pe.section(name)
            va = pe.image_base + section.virtual_address
            cpu.mem_map(va, (section.virtual_size + 4095) & ~4095, UC_PROT_READ)
            cpu.mem_write(va, pe.section_data(name, 0, section.virtual_size))
        cpu.mem_map(STOP, 0x35000, UC_PROT_READ | UC_PROT_EXEC)
        offset = self.entry - pe.image_base - pe.section(".text").virtual_address
        cpu.mem_write(self.entry, pe.section_data(".text", offset, size))
        graph = ROOT / "reverse-engineering" / "bixcheck" / spec.version / "call-graph.csv"
        with graph.open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                if int(row["caller_va"], 16) != self.entry:
                    continue
                target = int(row["callee_va"], 16)
                cpu.mem_write(target, b"\xc3")  # cdecl RET in place of any external call
                cpu.hook_add(UC_HOOK_CODE, self._stub, row["callee"], target, target)
        cpu.mem_map(OBJECT, 0x10000, UC_PROT_READ | UC_PROT_WRITE)
        # Distinct synthetic widget handles equal their offset in the dialog object.
        cpu.mem_write(OBJECT, struct.pack("<1024I", *range(0, 4096, 4)))
        self.initial = cpu.context_save()

    def _stub(self, cpu, address, size, name):
        sp = cpu.reg_read(UC_X86_REG_ESP)
        widget, arg, number = struct.unpack("<IIi", cpu.mem_read(sp + 4, 12))
        if name == "manualradiobutton::IsChecked()":
            cpu.reg_write(UC_X86_REG_EAX, int(widget in self.checked))
        elif name == "manualradiobutton::SetChecked()":
            self.checked.add(widget)
        elif name == "sprintf":
            if cpu.mem_read(arg, 3) != b"%d\x00":
                raise ValueError("unexpected display conversion")
            self.text[widget] = number
        elif name == "edit::Settext(char const*)":
            self.outputs[(widget - self.edits) // 4] = self.text.pop(arg)
        elif name == "manual3checkbox::SetUnchecked()":
            self.outputs[(widget - self.boxes) // 4] = 0
        elif name != "edit::SetBkColor(unsigned long)":
            raise ValueError(f"unexpected external call {name}")

    def calculate(self, bank, model, altitude, fuel, fan_curve, feed_wheel):
        indices = (model, 2 + altitude, 5 + bank * 5 + fuel, 15 + fan_curve, 17 + feed_wheel)
        self.checked = {self.radio + 4 * i for i in indices}
        self.outputs, self.text = {}, {}
        self.cpu.context_restore(self.initial)
        self.cpu.mem_write(STACK - 256, bytes(256) + struct.pack("<III", STOP, OBJECT, bank))
        self.cpu.reg_write(UC_X86_REG_ESP, STACK)
        self.cpu.emu_start(self.entry, STOP, count=25_000)
        expected = range(bank * self.width, (bank + 1) * self.width)
        if self.cpu.reg_read(UC_X86_REG_EIP) != STOP or sorted(self.outputs) != list(expected):
            raise ValueError(f"incomplete calculator output: {self.outputs}")
        return [self.outputs[index] for index in expected]


def reference():
    result = {}
    for spec in VERSIONS:
        calculator = Calculator(spec)
        rows = {}
        for args in product(range(2), range(3), range(5), range(2), range(2)):
            key = "".join(map(str, args))
            rows[key] = calculator.calculate(0, *args)
            if calculator.calculate(1, *args) != rows[key]:
                raise ValueError(f"{spec.version} differs by bank for {key}")
        payload = json.dumps(rows, separators=(",", ":"), sort_keys=True).encode("ascii")
        result[spec.version] = {
            "sha256": hashlib.sha256(payload).hexdigest(),
            "samples": {key: rows[key] for key in ("00000", "12211", "01401")},
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print the regenerated reference")
    if parser.parse_args().json:
        print(json.dumps(reference(), sort_keys=True))
        raise SystemExit(0)
    expected = ROOT / "tests" / "fixtures" / "vendor-calculator.json"
    if reference() != json.loads(expected.read_text(encoding="utf-8")):
        raise SystemExit("Calculator emulation differs from the saved reference")
    print("Verified 720 BixCheck 5.x calculator cases against the saved reference")
