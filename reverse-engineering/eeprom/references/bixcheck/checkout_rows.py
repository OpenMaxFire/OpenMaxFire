"""Trace the BixCheck report rows and calculator outputs related to the 11 exceptions.

Python 3.11+, Unicorn 2.1.4, repository root, PYTHONPATH=src:tests:.
No device or native executable. Simulated data reads return their address.
"""

import csv
import hashlib
import struct
from pathlib import Path
from zipfile import Path as Member
from zipfile import ZipFile

from unicorn import (
    UC_ARCH_X86,
    UC_HOOK_CODE,
    UC_MODE_32,
    UC_PROT_EXEC,
    UC_PROT_READ,
    UC_PROT_WRITE,
    Uc,
)
from unicorn.x86_const import (
    UC_X86_REG_EAX,
    UC_X86_REG_EBP,
    UC_X86_REG_EDI,
    UC_X86_REG_EIP,
    UC_X86_REG_ESI,
    UC_X86_REG_ESP,
)

from tools.analyze_bixcheck import VERSIONS, PEImage


def collect(spec):
    # The positions below are offsets in the two-bank section of the
    # checkout writer. Each test stops before unrelated result fields.
    entry = 0x404440 if spec.version == "5.0.21" else 0x4044C0
    start, end = entry + 0x588, entry + 0xB74
    with ZipFile(Path("preservation/original/vendor-packages") / spec.archive) as z:
        pe = PEImage(Member(z, spec.member))
    assert hashlib.sha256(pe.data).hexdigest() == spec.sha256
    cpu = Uc(UC_ARCH_X86, UC_MODE_32)
    cpu.mem_map(pe.image_base, 0x35000, UC_PROT_READ | UC_PROT_EXEC)
    offset = entry - pe.image_base - pe.section(".text").virtual_address
    cpu.mem_write(entry, pe.section_data(".text", offset, 0x13C0))
    sec = pe.section(".rdata")
    addr = pe.image_base + sec.virtual_address
    cpu.mem_map(addr, (sec.virtual_size + 4095) & ~4095, UC_PROT_READ)
    cpu.mem_write(addr, pe.section_data(".rdata", 0, sec.virtual_size))
    frame = 0x108000
    cpu.mem_map(0x100000, 0x10000, UC_PROT_READ | UC_PROT_WRITE)
    cpu.reg_write(UC_X86_REG_EBP, frame)
    cpu.reg_write(UC_X86_REG_ESP, frame - 0x600)
    cpu.reg_write(UC_X86_REG_EDI, frame - 0x128)
    cpu.reg_write(UC_X86_REG_ESI, frame - 0x338)
    requests = []
    output = []

    def string(address):
        return bytes(cpu.mem_read(address, 256)).split(b"\x00", 1)[0]

    def stub(machine, pc, size, name):
        arg = machine.reg_read(UC_X86_REG_ESP) + 4
        a, b, c = struct.unpack("<III", machine.mem_read(arg, 12))
        if name.startswith("bixby110io::getUnit0Data"):
            requests.append(b)
            result = b
        elif name == "strlen":
            result = len(string(a))
        elif name == "strcat":
            data = string(a) + string(b)
            assert len(data) < 256
            machine.mem_write(a, data + b"\x00")
            result = a
        elif name == "sprintf":
            data = string(b) % c
            assert len(data) < 32
            machine.mem_write(a, data + b"\x00")
            result = len(data)
        elif name == "WriteFile@20":
            assert c < 256
            output.append((bytes(machine.mem_read(b, c)).decode().strip(), requests.copy()))
            requests.clear()
            result = 1
        else:
            raise ValueError(name)
        machine.reg_write(UC_X86_REG_EAX, result)

    graph = Path("reverse-engineering/bixcheck") / spec.version / "call-graph.csv"
    with graph.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if int(r["caller_va"], 16) == entry:
                name, pc = r["callee"], int(r["callee_va"], 16)
                cpu.mem_write(pc, b"\xc2\x14\x00" if name == "WriteFile@20" else b"\xc3")
                cpu.hook_add(UC_HOOK_CODE, stub, name, pc, pc)
    cpu.emu_start(start, end, count=60000)
    assert cpu.reg_read(UC_X86_REG_EIP) == end
    return output


def check_checkout(spec):
    rows = collect(spec)
    assert len(rows) == 12
    expected = (
        ("Fan Levels", 0x40, 8),
        ("Feed Levels", 0x48, 8),
        ("Ash Levels", 0x50, 8),
        ("Startup Adjustments", 0x58, 4),
        ("Ash Dump Adjustments", 0x60, 5),
        ("Fan Speed Adjustments", 0x68, 2),
    )
    for i, (line, requested) in enumerate(rows):
        group, first, width = expected[i % 6]
        bank = "AB"[i // 6]
        caption, text = line.split(":")
        assert " ".join(caption.split()) == f"{group} {bank}"
        # The original writer requests Fuel A for both fan speed rows.
        if bank == "B" and group != "Fan Speed Adjustments":
            first += 0x30
        assert list(range(first, first + width)) == requested
        assert [int(x) for x in text.split(",")] == requested
    print(spec.version, "Checkout startup A58-A5B / A88-A8B, fan speed A68-A69 / A68-A69")


def check_grouped(spec):
    """Run LoadReport on a valid grouped file in memory. Capture form destinations."""
    from datetime import datetime

    from openmaxfire.configuration import ConfigurationImage
    from openmaxfire.configuration_report import format_configuration_report
    from openmaxfire.profiles import PROFILES

    (profile,) = [p for p in PROFILES if p.firmware_version == spec.stove_software.lstrip("0")]
    raw = bytearray(range(256))
    raw[2] = spec.database_format
    raw[3:35] = b"00000000" + b"01012001" + b"Bixby Model 115\0"
    text = format_configuration_report(
        ConfigurationImage(raw).with_checksum(), profile, layout="loader", run_date=datetime(2000, 1, 1)
    ).encode("ascii")
    offsets = {"5.0.21": 0x474, "5.5.00": 0x4D4, "5.5.01": 0x4E4}
    width = 35 if spec.version == "5.0.21" else 41
    with ZipFile(Path("preservation/original/vendor-packages") / spec.archive) as z:
        pe = PEImage(Member(z, spec.member))
    assert hashlib.sha256(pe.data).hexdigest() == spec.sha256
    cpu = Uc(UC_ARCH_X86, UC_MODE_32)
    cpu.mem_map(pe.image_base, 0x35000, UC_PROT_READ | UC_PROT_EXEC)
    base = Path("reverse-engineering/bixcheck") / spec.version
    entries = {}
    with (base / "functions.csv").open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            name = row["name"].split("(")[0]
            if name in ("bixby110control::LoadReport", "strsearch", "strsearchtail"):
                addr = int(row["va"], 16)
                entries[name] = addr
                offset = addr - pe.image_base - pe.section(".text").virtual_address
                cpu.mem_write(addr, pe.section_data(".text", offset, int(row["size"])))
    sec = pe.section(".rdata")
    addr = pe.image_base + sec.virtual_address
    cpu.mem_map(addr, (sec.virtual_size + 4095) & ~4095, UC_PROT_READ)
    cpu.mem_write(addr, pe.section_data(".rdata", 0, sec.virtual_size))
    obj, stack, stop = 0x100000, 0x10F000, pe.image_base
    cpu.mem_map(obj, 0x10000, UC_PROT_READ | UC_PROT_WRITE)
    cpu.mem_write(obj, struct.pack("<1024I", *range(0, 4096, 4)))
    cpu.mem_write(stack, struct.pack("<III", stop, obj, obj + 0x3000))
    cpu.reg_write(UC_X86_REG_ESP, stack)
    observed = {}

    def string(address):
        return bytes(cpu.mem_read(address, 2048)).split(b"\x00", 1)[0]

    def stub(machine, pc, size, name):
        sp = machine.reg_read(UC_X86_REG_ESP)
        a, b, c, d = struct.unpack("<IIII", machine.mem_read(sp + 4, 16))
        if name == "__chkstk":
            new_sp = sp - machine.reg_read(UC_X86_REG_EAX)
            machine.mem_write(new_sp, bytes(machine.mem_read(sp, 4)))
            machine.reg_write(UC_X86_REG_ESP, new_sp)
            return
        if name in ("CloseHandle@4", "OpenFile@12", "edit::SetBkColor(unsigned long)"):
            result = 1
        elif name == "GetFileSize@8":
            result = len(text)
        elif name == "ReadFile@20":
            assert c == len(text)
            machine.mem_write(b, text)
            machine.mem_write(d, struct.pack("<I", c))
            result = 1
        elif name == "strlen":
            result = len(string(a))
        elif name == "strcat":
            machine.mem_write(a, string(a) + string(b) + b"\x00")
            result = a
        elif name == "strncpy":
            assert c <= 16
            machine.mem_write(a, string(b)[:c].ljust(c, b"\x00"))
            result = a
        elif name.startswith("edit::Settext"):
            assert a not in observed
            observed[a] = string(b)
            result = 1
        else:
            raise ValueError(name)
        machine.reg_write(UC_X86_REG_EAX, result)

    with (base / "call-graph.csv").open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            addr = int(r["callee_va"], 16)
            if int(r["caller_va"], 16) not in entries.values() or addr in entries.values():
                continue
            name = r["callee"]
            n = int(name.split("@")[1]) if "@" in name else 0
            cpu.mem_write(addr, struct.pack("<BH", 0xC2, n) if n else b"\xc3")
            cpu.hook_add(UC_HOOK_CODE, stub, name, addr, addr)
    cpu.emu_start(entries["bixby110control::LoadReport"], stop, count=2000000)
    assert cpu.reg_read(UC_X86_REG_EIP) == stop
    assert len(observed) == 73
    values = {}
    with (base / "data-elements.csv").open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row["table"] != "adjustments":
                continue
            index = int(row["index"])
            widget = offsets[spec.version] + index * 4
            if index % width < 35 and index < 2 * width:
                address = int(row["address"])
                assert int(observed[widget]) == address
                values[address] = int(observed[widget])
            else:
                assert widget not in observed
    assert len(values) == 70
    print(spec.version, "LoadReport verified 70 numeric destinations and 3 text controls")


def check_controls(spec):
    from itertools import product

    from tools.verify_calculator import Calculator

    # Use the archived x86 routine directly. The last four selector positions
    # are altitude, fuel, fan curve and feed wheel.
    cal = Calculator(spec)
    seen = set()
    for bank, model, altitude, fuel, curve, wheel in product(
        range(2), range(2), range(3), range(5), range(2), range(2)
    ):
        values = cal.calculate(bank, model, altitude, fuel, curve, wheel)
        times = tuple(values[26:28])
        assert times == (75 if fuel == 4 else 100, 75 if fuel in (3, 4) else 100)
        seen.add(times)
        if spec.database_format == 5:
            assert len(values) == 35
        else:
            assert len(values) == 41 and values[35] == 1 and values[39:41] == [0, 0]
    assert seen == {(75, 75), (100, 75), (100, 100)}
    print(spec.version, "240 calculator cases, 3 distinct startup and igniter timing pairs")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    for spec in VERSIONS:
        check_checkout(spec)
        check_grouped(spec)
        check_controls(spec)
