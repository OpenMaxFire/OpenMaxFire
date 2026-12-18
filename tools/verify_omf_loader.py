"""Rebuild and exercise the OpenMaxFire PIC16F877A loader, entirely offline.

From the checkout use "python -m tools.verify_omf_loader" with src on PYTHONPATH.
Nothing in this tool opens a port, creates a complete HEX, or invokes a programmer.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import shutil
from struct import pack, unpack
import subprocess
from tempfile import TemporaryDirectory

from tools.firmware_pipeline import IHexImage, STATE_DISPATCH_PC, parse_ihex
from tools.omf_protocol import COMMIT, ROWS, check_reply, metadata, pack_application, transfer
from tools.pic14_emulator import (
    PIC16F877A, SFR_RCSTA, SFR_TXSTA, execute_request, synthetic_controller_eeprom,
)

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "firmware" / "openmaxfire"
HEX = HERE / "bootloader.hex"
ASM = HERE / "bootloader.asm"
FORMATS = {"2.02": 4, "2.06": 5, "2.70": 7, "2.71": 7}
CASES = [(base, version) for base in ("5215", "factory") for version in FORMATS
         if (base, version) != ("factory", "2.02")]
ENTRY = COMMIT + 8
END = 0x2000
RESET = (0x0000, 0x158A, 0x160A, 0x2E88)
HANDOFF = (0x1800, 0x1825)


def require(value, message: str) -> None:
    if not value:
        raise RuntimeError(message)


def check_build(rebuild: bool = False) -> dict:
    image = parse_ihex(HEX.read_bytes())
    words = image.words
    require(tuple(words[i] for i in range(4)) == RESET, "physical vector changed")
    require(set(words) == set(range(4)) | set(range(ENTRY, max(words)+1))
            and ENTRY <= max(words) < END, "unexpected address, gap or overflow")
    require(all(0 <= word < 0x4000 for word in words.values()), "invalid instruction")
    require(len(image.memory) == 2 * len(words), "unexpected partial words")
    result = {
        "asm_sha256": sha256(ASM.read_bytes()).hexdigest(),
        "hex_sha256": sha256(HEX.read_bytes()).hexdigest(),
        "resident_code_words": len(words)-4, "transaction_words": 8,
        "reserved_words": END-COMMIT, "reset_words_outside_region": 4,
    }
    if rebuild:
        executable = shutil.which("gpasm")
        require(executable, "rebuild requires gpasm on PATH")
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "test.hex"
            p = subprocess.run([executable, "-o", str(output), str(ASM)], cwd=tmp,
                               text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            require(p.returncode == 0 and "Warning[" not in p.stdout, p.stdout)
            require(parse_ihex(output.read_bytes()).memory == image.memory, "assembly/HEX mismatch")
        result["rebuilt"] = True
    return result


def application(case):
    from tools.omf_images import factory_application, stock_application
    base, version = case
    return (stock_application if base == "5215" else factory_application)(version)


def blank_flash() -> list[int]:
    words = parse_ihex(HEX.read_bytes()).words
    return [words.get(i, 0x3FFF) for i in range(END)]


def expected_flash(app) -> list[int]:
    flash = blank_flash()
    flash[4:COMMIT] = app[4:]
    flash[COMMIT:ENTRY] = (*unpack("<4H", metadata(app)), *app[:4])
    return flash


def new_cpu(flash, eeprom):
    image = IHexImage(dict(enumerate(pack("<8192H", *flash))), Counter(), ())
    return PIC16F877A(image, data_eeprom=eeprom, fast_forward_delays=False)


def check_handoff(cpu, version, original):
    cpu.run(4_000_000, until=lambda c: c.pc in HANDOFF)
    expected = 0x1825 if version == "2.71" else 0x1800
    require(cpu.pc == expected and not cpu.stack, f"bad startup at {cpu.pc:04X}")
    require(not cpu.ram[SFR_RCSTA] and not cpu.ram[SFR_TXSTA] and not cpu.ram[0x10],
            "UART/Timer1 left enabled")
    require(not cpu.ram[0x0B] & 0xC0, "interrupts left enabled")
    require(bytes(cpu.eeprom[i] for i in range(256)) == original, "EEPROM changed")
    require(not any(e.kind.startswith("eeprom_") for e in cpu.events), "loader accessed EEPROM")
    require(not any(e.kind == "flash_write_rejected" for e in cpu.events), "flash model rejected a write")


def check_application(cpu, version):
    # Reuse the existing 2.02 CCP1 boundary fixture only AFTER genuine handoff.
    cpu.fast_forward_delays = True
    if version == "2.02":
        cpu.run(250_000, until=lambda c: c.pc == STATE_DISPATCH_PC[version])
        require(cpu.pc == STATE_DISPATCH_PC[version], "2.02 missing first state dispatch")
        cpu.ram[0x4C] = 0x20
    else:
        cpu.run(250_000)
    responses = []
    for reg, value in ((0, 0), (8, FORMATS[version]), (11, 2), (12, int(version[-2:], 16))):
        result = execute_request(cpu, f"CR{reg:02X}".encode(), step_limit=50_000)
        response = result.response.decode("ascii").strip()
        require(not result.error and response.upper() == f"CR{reg:02X}{value:02X}",
                f"{version} CR{reg:02X}: {result.error} {response!r}")
        responses.append(response)
    return responses


def python_case(case):
    base, version = case
    app = application(case)
    fixture = synthetic_controller_eeprom(FORMATS[version])
    cpu = new_cpu(blank_flash(), fixture)
    cpu.run(1000, until=lambda c: c.ram[0x10] == 0x31)
    require(cpu.ram[SFR_RCSTA] == 0x90 and cpu.ram[0x99] == 64, "UART setup")
    for index, message in enumerate(transfer(app)):
        address = int.from_bytes(message[2:4], "little")
        cpu.queue_uart(message)
        count = (index + 1) * 4
        cpu.run(4_000_000 if address == COMMIT else 10_000, until=lambda c: len(c.tx_bytes) >= count)
        require(len(cpu.tx_bytes) == count and not cpu.rx_queue, f"missing response at {address:04X}")
        check_reply(address, cpu.tx_bytes[-4:])
        require(len(cpu.flash_writes) == (0 if index < 2 else index),
                f"wrong row count before reply {index}")
    require(cpu.flash_writes == [COMMIT, COMMIT+4, *range(4, COMMIT, 4), COMMIT], "write outside plan")
    written = [cpu.words[i] for i in range(END)]
    require(written == expected_flash(app), f"{case} physical image mismatch")
    check_handoff(cpu, version, fixture)
    steps = cpu.steps
    startup = f"{cpu.pc:04X}"
    reply_count = len(cpu.tx_bytes) // 4
    immediate = check_application(cpu, version)
    reboot = new_cpu(written, fixture)
    check_handoff(reboot, version, fixture)
    require(not reboot.flash_writes and not reboot.tx_bytes, "unexpected reset traffic")
    steps += reboot.steps
    return {
        "lineage": base, "version": version, "logical_sha256": sha256(pack_application(app)).hexdigest(),
        "program_words_compared": len(written), "application_rows": ROWS, "physical_row_commits": len(cpu.flash_writes),
        "frames_checked": reply_count, "post_commit_reads": immediate, "loader_instructions_including_cold_reset": steps,
        "handoff_and_cold_reset": startup, "post_reset_reads": check_application(reboot, version),
        "seeded_after_handoff": version == "2.02",
    }


def demo():
    """Short serial and interrupted-update demonstration with no vendor files."""
    from tools.omf_protocol import BEGIN, BEGIN_PAYLOAD, HELLO, NAK, frame, parse_reply

    def exchange(pic, message):
        start = len(pic.tx_bytes)
        pic.queue_uart(message)
        pic.run(8000, until=lambda c: len(c.tx_bytes) == start + 4)
        return bytes(pic.tx_bytes[start:])

    fixture = bytes(range(256))
    cpu = new_cpu(blank_flash(), fixture)
    check_reply(HELLO, exchange(cpu, frame(HELLO)))
    check_reply(BEGIN, exchange(cpu, frame(BEGIN, BEGIN_PAYLOAD)))
    packet = frame(0, pack("<4H", 0x3018, 0x008A, 0x2800, 0))
    bad = packet[:-1] + bytes([packet[-1] ^ 1])
    require(parse_reply(exchange(cpu, bad)) == (NAK, 0) and not cpu.flash_writes,
            "corrupt packet accepted")
    check_reply(0, exchange(cpu, packet))
    require(cpu.flash_writes == [COMMIT, COMMIT + 4], "unexpected writes")
    reboot = new_cpu([cpu.words[i] for i in range(END)], fixture)
    reboot.run(600_000, until=lambda c: c.pc in HANDOFF)
    require(reboot.pc >= ENTRY and not reboot.flash_writes, "unexpected launch")
    check_reply(HELLO, exchange(reboot, frame(HELLO)))
    return ["Identified OMF1", "Rejected a damaged packet before writing",
            "Verified the relocated reset row", "Reentered recovery after simulated power loss"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true", help="verify checked-in HEX with gpasm")
    parser.add_argument("--demo", action="store_true", help="short standalone interruption demonstration")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--version", choices=FORMATS)
    parser.add_argument("--engine", choices=("python", "fast", "both"), default="python")
    args = parser.parse_args()
    report = {"scope": "Offline PIC instruction simulation only", "build": check_build(args.rebuild)}
    cases = [case for case in CASES if not args.version or case[1] == args.version]
    if args.demo:
        report["demo"] = demo()
    elif args.engine in ("python", "both"):
        with ProcessPoolExecutor(args.jobs) as pool:
            report["python"] = list(pool.map(python_case, cases))
    if not args.demo and args.engine in ("fast", "both"):
        from tools.omf_sweep import sweep
        report["independent"] = sweep(cases)
    data = json.dumps(report, indent=2) + "\n"
    if args.report:
        args.report.write_text(data, encoding="utf-8")
    print(data, end="")


if __name__ == "__main__":
    main()
