"""Replay the fixed bench write tests in the PIC16F877A instruction emulator.

Run `python -m tools.verify_bench_write_emulator` from the checkout with the
package installed or PYTHONPATH=src. No port, programmer or output file is
used. Queued UART data cannot establish physical timings or output safety.
"""

from hashlib import sha256
from pathlib import Path

from openmaxfire.firmware import FirmwareVariant
from openmaxfire.firmware_catalog import FIRMWARE_CORPUS
from tools.bench_write_test import packets
from tools.firmware_pipeline import parse_ihex
from tools.omf_protocol import COMMIT, HELLO, check_reply, transfer
from tools.pic14_emulator import PIC16F877A, SFR_INTCON, SFR_RCSTA, SFR_TXSTA
from tools.verify_omf_loader import blank_flash, check_build, expected_flash, new_cpu, require

ROOT = Path(__file__).resolve().parents[1]
IDLE_STEPS = 4096


def exchange(cpu: PIC16F877A, packet: bytes, size: int, limit: int = 20_000) -> bytes:
    start = len(cpu.tx_bytes)
    cpu.queue_uart(packet)
    cpu.run(limit, until=lambda c: len(c.tx_bytes) >= start + size)
    reply = bytes(cpu.tx_bytes[start:])
    require(len(reply) == size and not cpu.rx_queue,
            f"Incomplete exchange for {packet[:4].hex()} at PC {cpu.pc:04X}")
    return reply


def check_idle(cpu: PIC16F877A, address: int) -> None:
    tx_count = len(cpu.tx_bytes)
    cpu.run(4_000_000, until=lambda c: c.pc == address)
    require(cpu.pc == address and not cpu.stack, f"Unexpected handoff at PC {cpu.pc:04X}")
    require(not cpu.ram[SFR_INTCON] & 0xC0, "Interrupts enabled at handoff")
    require(not cpu.ram[SFR_RCSTA] and not cpu.ram[SFR_TXSTA], "UART enabled at handoff")
    for i in range(IDLE_STEPS):
        require(cpu.pc == address + i % 2, f"Escaped idle loop at PC {cpu.pc:04X}")
        cpu.step()
    require(len(cpu.tx_bytes) == tx_count, "Unexpected traffic after transfer")


def check_memory(cpu: PIC16F877A, expected: dict[int, int], eeprom: dict[int, int],
                 rows: list[int]) -> None:
    require(len(expected) == 8192 and cpu.words == expected, "Program memory mismatch")
    require(len(eeprom) == 256 and cpu.eeprom == eeprom, "EEPROM changed")
    require(cpu.flash_writes == rows, "Unexpected flash write sequence")
    require(not any(e.kind.startswith("eeprom_write") or e.kind == "flash_write_rejected"
                    for e in cpu.events),
            "Unexpected EEPROM write or rejected flash write")


def check_restarts(initial: PIC16F877A, written: PIC16F877A, idle: int, probe: bytes) -> None:
    # One cold boot without input, then an independent reset with an identify
    # request. Preserve the actual programmed words and the fixture configuration.
    def reboot() -> PIC16F877A:
        cpu = initial.clone()
        cpu.words = written.words.copy()
        cpu.eeprom = written.eeprom.copy()
        return cpu

    cold = reboot()
    check_idle(cold, idle)
    check_memory(cold, written.words, initial.eeprom, [])
    retry = reboot()
    if probe == b"\xEA":
        require(exchange(retry, probe, 1) == b"\xEB", "Stock re-entry failed")
    else:
        check_reply(HELLO, exchange(retry, probe, 4, 4_000_000))
    check_memory(retry, written.words, initial.eeprom, [])


def verify_stock(version: str, *, full: bool = False) -> None:
    entry, = (item for item in FIRMWARE_CORPUS
              if item.firmware_version == version and item.variant == FirmwareVariant.PICKIT)
    raw = (ROOT / entry.relative_path).read_bytes()
    require(sha256(raw).hexdigest() == entry.sha256, f"Stock {version} fixture hash mismatch")
    initial = PIC16F877A(parse_ihex(raw), fast_forward_delays=False)
    cpu = initial.clone()
    probe, write, *body, finish = packets("stock", full=True) if full else packets("stock")
    require((probe, finish) == (b"\xEA", b"\xED"), "Unexpected stock probe or finish")
    require(write == bytes.fromhex("E3 0000 08 EA 3018 008A 0064 2E86"),
            "Unexpected stock startup row")
    require(exchange(cpu, probe, 1) == b"\xEB", "Stock identify failed")
    require(not cpu.flash_writes, "Stock loader wrote on identify")
    require(exchange(cpu, write, 2) == b"\xE7\xE4", "Stock block failed")
    rows = [0x1E84]
    require(cpu.flash_writes == rows, "Stock startup row did not relocate")
    expected = initial.words.copy()
    expected.update(enumerate((0x3018, 0x008A, 0x0064, 0x2E86), 0x1E84))
    # Verify the pattern independently of the host encoder. Logical addresses
    # 4..1E7F are contiguous, so the final block contains only twelve words.
    starts = range(4, 0x1E80, 16) if full else ()
    for start, packet in zip(starts, body, strict=True):
        end = min(start + 16, 0x1E80)
        words = {addr: 0x3000 | (addr & 0xFF) for addr in range(start, end)}
        data = b"".join(word.to_bytes(2, "big") for word in words.values())
        header = b"\xE3" + start.to_bytes(2, "big") + bytes((len(data), sum(data) & 0xFF))
        require(packet == header + data, f"Unexpected stock pattern block at {start:04X}")
        require(exchange(cpu, packet, 2) == b"\xE7\xE4", f"Stock block failed at {start:04X}")
        rows.extend(range(start, end, 4))
        require(cpu.flash_writes == rows, f"Unexpected stock rows at {start:04X}")
        expected.update(words)
    require(exchange(cpu, finish, 1) == b"\xE4", "Stock finish failed")
    check_idle(cpu, 0x1E86)
    check_memory(cpu, expected, initial.eeprom, rows)
    check_restarts(initial, cpu, 0x1E86, probe)
    scope = f"{len(rows)} full-test rows" if full else "1 relocated row"
    print(f"PASS stock {version}: {scope}, idle handoff, cold boot and re-entry")


def verify_omf1() -> None:
    check_build()
    initial = new_cpu(blank_flash(), bytes(range(256)))
    cpu = initial.clone()
    application = [0] * COMMIT
    application[:4] = (0x3018, 0x008A, 0x2800, 0)
    application[0x1800:0x1802] = (0x0064, 0x2800)
    requests = packets("omf1")
    for index, (packet, expected) in enumerate(zip(requests, transfer(application), strict=True)):
        require(packet == expected, f"Unexpected OMF-BL v1.0 packet {index}")
        address = int.from_bytes(packet[2:4], "little")
        check_reply(address, exchange(cpu, packet, 4, 4_000_000 if address == COMMIT else 10_000))
        require(len(cpu.flash_writes) == (0 if index < 2 else index),
                f"Unexpected write count at OMF-BL v1.0 reply {index}")
    check_idle(cpu, 0x1800)
    rows = [COMMIT, COMMIT + 4, *range(4, COMMIT, 4), COMMIT]
    check_memory(cpu, dict(enumerate(expected_flash(application))), initial.eeprom, rows)
    check_restarts(initial, cpu, 0x1800, requests[0])
    print(f"PASS OMF-BL v1.0: {len(rows)} row commits, idle handoff, cold boot and re-entry")


if __name__ == "__main__":
    for version in ("2.02", "2.06"):
        verify_stock(version)
        verify_stock(version, full=True)
    verify_omf1()
    print("Offline only. All 8,192 program words matched and 256 EEPROM bytes were unchanged.")
