"""Independent C interpreter, update matrix and interruption tests for OMF1."""
import ctypes as ct
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from tools.omf_protocol import (
    ACK, BEGIN, BEGIN_PAYLOAD, COMMIT, ERROR, HELLO, IDLE, NAK, ROWS,
    check_reply, frame, parse_reply, transfer, verify_replies,
)
from tools.verify_omf_loader import (
    ENTRY, END, ROOT, application, blank_flash, expected_flash, require,
)

Words = ct.c_uint16 * END
HELLO_FRAME = frame(HELLO)
BEGIN_FRAME = frame(BEGIN, BEGIN_PAYLOAD)


class Interpreter:
    """One private C library instance, no access to any external device."""

    def __init__(self, filename):
        self.lib = lib = ct.CDLL(str(filename))
        lib.reset_cpu.argtypes = lib.copy_words.argtypes = [ct.POINTER(ct.c_uint16)]
        lib.reset_cpu.restype = lib.copy_words.restype = None
        lib.run_cpu.argtypes = [ct.c_char_p, ct.c_int, ct.c_void_p, ct.c_int, ct.c_int]

    def reset(self, flash):
        self.lib.reset_cpu(flash if isinstance(flash, Words) else Words(*flash))

    def snapshot(self):
        words = Words()
        self.lib.copy_words(words)
        return words

    def run(self, rx=b"", size=0, steps=12_000_000):
        output = ct.create_string_buffer(size)
        result = self.lib.run_cpu(rx, len(rx), output, size, steps)
        require(result >= 0, f"PIC fault {result} at {self.lib.get_pc():04X}")
        return result, output.raw[:self.lib.get_tx_count()]

    def exchange(self, packet):
        code, reply = self.run(packet, 4)
        require(code == 1 and self.lib.get_rx_pending() == 0, f"no reply at {self.lib.get_pc():04X}")
        return reply

    def stays_in_recovery(self, flash, delayed=False):
        self.reset(flash)
        # Longer than eight modeled Timer1 periods. Add scan time if tags survive.
        result, data = self.run(steps=4_000_000 if delayed else 600_000)
        require(result == 0 and not data and not self.lib.get_rows_written(), "unsafe startup")
        check_reply(HELLO, self.exchange(HELLO_FRAME))

    def launches(self, case):
        startup = 0x1825 if case[1] == "2.71" else 0x1800
        require(self.run(steps=4_000_000) == (startup, b""), f"{case}: startup failed")


def first_row_cuts(cpu, probe, old, target):
    """Enumerate every instruction boundary from row zero RX to its final ACK."""
    cpu.reset(old)
    check_reply(HELLO, cpu.exchange(HELLO_FRAME))
    check_reply(BEGIN, cpu.exchange(BEGIN_FRAME))
    row0 = list(transfer(application(target)))[2]
    states = [bytes(old)]
    reply = b""
    for step in range(10_000):
        _, data = cpu.run(row0 if step == 0 else b"", 4, 1)
        snapshot = bytes(cpu.snapshot())
        if snapshot != states[-1]:
            states.append(snapshot)
        reply += data
        if len(reply) == 4:
            break
    check_reply(0, reply)
    blanked = Words.from_buffer_copy(old)
    blanked[COMMIT:COMMIT+4] = [0] * 4
    replaced = Words.from_buffer_copy(blanked)
    replaced[COMMIT+4:ENTRY] = application(target)[:4]
    require(states == [bytes(old), bytes(blanked), bytes(replaced)],
            "vector changed before durable marker invalidation")
    for state in (blanked, replaced):
        probe.stays_in_recovery(state)
    return step + 1


def faults(cpu, probe, packet_list, installed):
    # Simulate a damaged image, a damaged vector and a torn validity row.
    for address in (4, 0x1000, COMMIT-1, COMMIT, COMMIT+4, COMMIT+6):
        changed = Words.from_buffer_copy(installed)
        changed[address] ^= 1
        probe.stays_in_recovery(changed, delayed=True)
    for count in range(1, 4):
        torn = Words.from_buffer_copy(installed)
        torn[COMMIT+count:COMMIT+4] = [0x3FFF] * (4-count)
        probe.stays_in_recovery(torn)

    # A CRC-valid update with one different row and the original expected
    # digest must fail the independent read of the actual programmed image.
    cpu.reset(installed)
    changed = packet_list[:-1]
    row = bytearray(changed[3][4:12])
    row[0] ^= 1
    changed[3] = frame(4, row)
    code, replies = cpu.run(b"".join(changed), 4 * len(changed))
    require(code == 1 and parse_reply(replies[-4:]) == (ACK, COMMIT), "changed row not stored")
    require(parse_reply(cpu.exchange(packet_list[-1])) == (ERROR, IDLE), "bad image committed")
    require(cpu.lib.get_rows_written() == ROWS + 1, "unexpected marker write")
    probe.stays_in_recovery(cpu.snapshot())
    # Resume by restarting from row zero on that same interrupted snapshot.
    code, data = probe.run(b"".join(packet_list), 4 * len(packet_list))
    require(code == 1 and bytes(probe.snapshot()) == bytes(installed), "retry failed")
    verify_replies(data[i:i+4] for i in range(0, len(data), 4))


def reject_corruption(cpu, packets):
    # Mutate every individual bit of the first row including sync and CRC.
    for bit in range(128):
        cpu.reset(blank_flash())
        check_reply(BEGIN, cpu.exchange(BEGIN_FRAME))
        bad = bytearray(packets[2])
        bad[bit // 8] ^= 1 << (bit % 8)
        code, data = cpu.run(bytes(bad), 4, 80000)
        require((code == 0 and not data) or (code == 1 and parse_reply(data) == (NAK, 0)),
                f"bad frame accepted at bit {bit}")
        require(cpu.lib.get_rows_written() == 0, "damaged packet changed flash")
    # A sender can recompute a valid frame CRC for an illegal address.
    cpu.reset(blank_flash())
    check_reply(BEGIN, cpu.exchange(BEGIN_FRAME))
    invalid = [1, 2, 3, 4, 0x1E7F, *range(COMMIT, END), 0x2000, 0x2007, 0x2100, 0xFFFC]
    for address in invalid:
        require(parse_reply(cpu.exchange(frame(address))) == (NAK, 0), f"accepted {address:04X}")
    require(not cpu.lib.get_rows_written(), "out of order packet wrote a row")
    return len(invalid)


def sweep(cases):
    """Real PIC opcodes, independent interpreter. Requires a local C99 compiler."""
    compiler = shutil.which("cc") or shutil.which("gcc")
    require(compiler, "the independent sweep needs a C99 compiler")
    targets = {case: application(case) for case in cases}
    installed = {case: Words(*expected_flash(app)) for case, app in targets.items()}
    packets = {case: list(transfer(app)) for case, app in targets.items()}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "sweep.so"
        probe_path = path.with_name("cold.so")
        subprocess.run([compiler, "-std=c99", "-O3", "-fPIC", "-Wall", "-Wextra", "-Werror",
                        "-dynamiclib" if sys.platform == "darwin" else "-shared",
                        str(ROOT / "tools/omf_fast.c"), "-o", str(path)], check=True)
        shutil.copyfile(path, probe_path)
        cpu, probe = Interpreter(path), Interpreter(probe_path)
        rejected = reject_corruption(cpu, packets[cases[0]])
        baseline = ("5215", "2.02")
        seed = Words(*expected_flash(application(baseline)))
        cut_count = first_row_cuts(cpu, probe, seed, ("5215", "2.71"))
        matrix = []
        for case, stream in packets.items():
            desired = installed[case]
            # From every starting image, verify all replies and every final word.
            for start, flash in installed.items():
                cpu.reset(flash)
                code, data = cpu.run(b"".join(stream), len(stream) * 4)
                require(code == 1 and not cpu.lib.get_rx_pending(), "incomplete transaction")
                verify_replies(data[i:i+4] for i in range(0, len(data), 4))
                require(bytes(cpu.snapshot()) == bytes(desired), f"flash mismatch {start} -> {case}")
                require(cpu.lib.get_rows_written() == ROWS + 2, "unexpected physical row count")
                cpu.launches(case)
                matrix.append(["/".join(start), "/".join(case)])
            probe.reset(desired)
            probe.launches(case)
            faults(cpu, probe, stream, desired)
            # Retain the live transfer in one interpreter. Reboot a second
            # independent PIC copy after EVERY acknowledged application row.
            cpu.reset(seed)
            for index, packet in enumerate(stream):
                address = int.from_bytes(packet[2:4], "little")
                check_reply(address, cpu.exchange(packet))
                if index < 2 or address == COMMIT:
                    continue
                saved = cpu.snapshot()
                require(saved[COMMIT:COMMIT+4] == [0] * 4, "marker restored before commit")
                probe.stays_in_recovery(saved)
            require(bytes(cpu.snapshot()) == bytes(desired), "interrupted-run image mismatch")
        return {
            "engine": "independent C99 PIC14 interpreter", "transitions": matrix,
            "transitions_verified": len(matrix), "row_reset_probes": ROWS * len(cases),
            "first_row_instruction_boundaries": cut_count, "single_bit_packet_faults": 128,
            "illegal_address_probes": rejected, "corrupt_boot_probes": 9 * len(cases),
            "bad_image_crc_rejected_then_restarted": len(cases),
        }
