"""Replay the isolated BixCheck Fuel Monitor form builders (optional Unicorn 2.1.4).

Run in a full OpenMaxFire repository with PYTHONPATH=src:tests:.
No original application is launched. GUI calls return at local stubs.
"""
import csv
from hashlib import sha256
from pathlib import Path
import struct
from zipfile import ZipFile, Path as Member

from unicorn import UC_ARCH_X86, UC_MODE_32, UC_PROT_READ, UC_PROT_WRITE, UC_PROT_EXEC, UC_HOOK_CODE, Uc
from unicorn.x86_const import UC_X86_REG_EIP, UC_X86_REG_ESP, UC_X86_REG_EDI
from tools.analyze_bixcheck import VERSIONS, PEImage, RECORD_SIZE

# Two adjacent calls in Bixby110Dialog immediately following SetupFlueMonitor.
# Record the start of the call sequence, next instruction after the second
# call, base offsets of the numeric and checkbox widgets, and bank width.
DIALOG = {
    "5.0.21": (0x4163C9, 0x416438, 0x474, None, 35),
    "5.5.00": (0x41831D, 0x41838C, 0x4D4, 0x61C, 41),
    "5.5.01": (0x41863D, 0x4186AC, 0x4E4, 0x62C, 41),
}
OBJ, STACK = 0x100000, 0x10F000


def rows(spec, filename):
    path = Path("reverse-engineering/bixcheck") / spec.version / filename
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def probe(spec):
    begin, stop, edits, boxes, width = DIALOG[spec.version]
    with ZipFile(Path("preservation/original/vendor-packages") / spec.archive) as archive:
        pe = PEImage(Member(archive, spec.member))
    if sha256(pe.data).hexdigest() != spec.sha256:
        raise ValueError("Executable differs from the archive inventory")
    setup, = [r for r in rows(spec, "functions.csv") if "::Bixby110DialogSetupFuelMonitor(" in r["name"]]
    entry = int(setup["va"], 16)
    machine = Uc(UC_ARCH_X86, UC_MODE_32)
    for section in (pe.section(".data"), pe.section(".rdata")):
        start = pe.image_base + section.virtual_address
        machine.mem_map(start, (section.virtual_size + 4095) & ~4095, UC_PROT_READ)
        machine.mem_write(start, pe.section_data(section.name, 0, section.virtual_size))
    table = pe.image_base + pe.section(".data").virtual_address + 0x4CE0
    machine.mem_map(pe.image_base, 0x35000, UC_PROT_READ | UC_PROT_EXEC)
    code = pe.image_base + pe.section(".text").virtual_address
    for address, size in ((entry, int(setup["size"])), (begin, stop - begin)):
        machine.mem_write(address, pe.section_data(".text", address-code, size))
    machine.mem_map(OBJ, 0x10000, UC_PROT_READ | UC_PROT_WRITE)
    machine.mem_write(OBJ, struct.pack("<1024I", *range(0, 4096, 4)))
    machine.reg_write(UC_X86_REG_EDI, OBJ)
    machine.reg_write(UC_X86_REG_ESP, STACK)
    starts, handles, labels, buttons = [], [], {}, {}

    def observe(cpu, pc, size, kind):
        sp = cpu.reg_read(UC_X86_REG_ESP)
        handle, label, index = struct.unpack("<III", cpu.mem_read(sp + 4, 12))
        if pc == entry:
            starts.append(index)
            return
        if kind == "statictext":
            return
        if kind in ("edit", "manual3checkbox"):
            offset = edits if kind == "edit" else boxes
            assert offset is not None and (handle - offset) % 4 == 0
            handles.append(((handle-offset)//4, kind))
        if kind in ("pushbutton", "manual3checkbox"):
            row, column = divmod(label-table, RECORD_SIZE)
            if kind == "pushbutton":
                assert column in (1, 0x21) and handle not in buttons
                buttons[handle] = row
            if column == 1:
                assert handle not in labels
                labels[handle] = row

    machine.hook_add(UC_HOOK_CODE, observe, "setup", entry, entry)
    for row in rows(spec, "call-graph.csv"):
        if int(row["caller_va"], 16) != entry:
            continue
        target = int(row["callee_va"], 16)
        callee = row["callee"]
        cleanup = int(callee.split("@")[1]) if "@" in callee else 0
        # GUI and layout operations have no external side effects.
        machine.mem_write(target, struct.pack("<BH", 0xC2, cleanup) if cleanup else b"\xc3")
        if "::Create" not in callee:
            continue
        kind = callee.split("::")[0]
        if kind not in {"pushbutton", "edit", "statictext", "manual3checkbox"}:
            raise ValueError("Unrecognized widget in form setup")
        machine.hook_add(UC_HOOK_CODE, observe, kind, target, target)
    machine.emu_start(begin, stop, count=25000)
    assert machine.reg_read(UC_X86_REG_EIP) == stop and starts == [0, width]
    expected = {int(r["index"]): "manual3checkbox" if r["type"] == "10" else "edit"
                for r in rows(spec, "data-elements.csv") if r["table"] == "adjustments"}
    assert sorted(i for i, k in handles if k == "edit") == sorted(labels.values()) == list(range(2*width))
    assert sorted(i for i, k in handles if k == "manual3checkbox") == [
        i for i, k in expected.items() if k == "manual3checkbox"
    ]
    assert sorted(buttons.values()) == sorted(labels.values())
    omitted = sorted(set(expected) - set(labels.values()))
    assert omitted == ([70] if spec.version == "5.0.21" else [])
    # Match the push events from both original bank initializers to the
    # actual labels recovered above. Timing, register and widget dispatch
    # are inert. No simulated push is delivered to a hardware handler.
    init, = [r for r in rows(spec, "functions.csv") if "::Bixby110Initialize(" in r["name"]]
    addr, length = int(init["va"], 16), int(init["size"])
    machine.mem_write(addr, pe.section_data(".text", addr-code, length))
    pushes, formats = [], []

    def initialize(cpu, pc, size, name):
        sp = cpu.reg_read(UC_X86_REG_ESP)
        widget, unit, address, value = struct.unpack("<IIII", cpu.mem_read(sp + 4, 16))
        if "::SetSimulatedPush" in name:
            pushes.append(buttons[widget])
        elif name.startswith("TimeDelay"):
            pass
        elif "writereg" in name.lower():
            formats.append((unit, address, value))
        else:
            raise ValueError("Unexpected initializer action")

    for row in rows(spec, "call-graph.csv"):
        if int(row["caller_va"], 16) == addr:
            target = int(row["callee_va"], 16)
            machine.mem_write(target, b"\xc3")
            machine.hook_add(UC_HOOK_CODE, initialize, row["callee"], target, target)
    for bank in (0, 1):
        machine.mem_write(STACK, struct.pack("<IIII", stop, OBJ, spec.database_format, bank))
        machine.reg_write(UC_X86_REG_ESP, STACK)
        machine.emu_start(addr, stop, count=25000)
        assert machine.reg_read(UC_X86_REG_EIP) == stop
    assert pushes == list(range(2 * width))
    assert formats == [(ord("A"), 2, spec.database_format)] * 2
    n_boxes = sum(kind == "manual3checkbox" for i, kind in handles)
    print(spec.version, "start indices", starts, "edit widgets", len(handles)-n_boxes, "checkboxes", n_boxes,
          "initialized rows", len(pushes), "omitted table indices", omitted)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run the audit with assertions enabled")
    for item in VERSIONS:
        probe(item)
