"""Offline OMF1 v1 transfers of patched applications. No device or image output.

Run with python -m tools.omf_patch_transfers and src on PYTHONPATH. Requires
gpasm and a C99 compiler. Stops at the application entry point. This checks
flash contents and the loader, not the application or any physical inputs.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from tools.omf_patch import INTERLOCKS, LAYOUTS, MARKER, MODEL_GATE, patched_application
from tools.omf_protocol import (
    COMMIT, ERROR, IDLE, REPLY_BYTES, ROWS, ROW_WORDS, check_reply, frame,
    parse_reply, transfer,
)
from tools.omf_sweep import Interpreter, Words
from tools.verify_omf_loader import CASES, END, ENTRY, ROOT, application, expected_flash, require


def _send(cpu, packets):
    """Check every reply, including at incomplete transfer boundaries."""
    code, data = cpu.run(b"".join(packets), len(packets) * REPLY_BYTES)
    require(code == 1 and not cpu.lib.get_rx_pending(), "incomplete OMF1 transaction")
    for i, packet in enumerate(packets):
        offset = i * REPLY_BYTES
        check_reply(int.from_bytes(packet[2:4], "little"), data[offset:offset + REPLY_BYTES])


def _complete(cpu, initial, packets, desired, case):
    cpu.reset(initial)
    _send(cpu, packets)
    require(cpu.lib.get_rows_written() == ROWS + 2, f"{case}: unexpected write count")
    require(bytes(cpu.snapshot()) == bytes(desired), f"{case}: programmed words differ")
    cpu.launches(case)
    cpu.reset(cpu.snapshot())
    cpu.launches(case)


def _interruptions(cpu, case, original, packets, desired):
    layout = LAYOUTS[case[1]]
    # Cut after the vector, halfway through, within the patch, and after
    # the very last data row while the validity marker is still absent.
    cuts = {1, ROWS // 2, ROWS}
    for pc in (layout.read_hook, layout.handler, MARKER, INTERLOCKS, MODEL_GATE):
        cuts.add(pc // ROW_WORDS + 1)
    for rows in sorted(cuts):
        cpu.reset(original)
        _send(cpu, packets[:2 + rows])
        interrupted = cpu.snapshot()
        expected = Words.from_buffer_copy(original)
        expected[COMMIT:COMMIT + 4] = [0] * 4
        expected[COMMIT + 4:ENTRY] = desired[COMMIT + 4:ENTRY]
        end = rows * ROW_WORDS
        expected[4:end] = desired[4:end]
        require(bytes(interrupted) == bytes(expected), f"{case}: torn image at row {rows}")
        cpu.stays_in_recovery(interrupted)
        _complete(cpu, interrupted, packets, desired, case)
    return len(cuts)


def _corruption(cpu, case, original, packets, desired):
    # Post-commit bit flip in the gate. The original metadata must no
    # longer authorize startup, even when the update window has elapsed.
    damaged = Words.from_buffer_copy(desired)
    damaged[MODEL_GATE] ^= 1
    cpu.stays_in_recovery(damaged, delayed=True)
    require(bytes(cpu.snapshot()) == bytes(damaged), "unexpected change during recovery")

    # Different data with a valid packet CRC but the original image CRC.
    row, within = divmod(MODEL_GATE, ROW_WORDS)
    body = list(packets[:-1])
    payload = bytearray(body[2 + row][4:12])
    payload[2 * within] ^= 1
    body[2 + row] = frame(row * ROW_WORDS, payload)
    cpu.reset(original)
    _send(cpu, body)
    require(parse_reply(cpu.exchange(packets[-1])) == (ERROR, IDLE),
            f"{case}: accepted a changed guard with a stale image CRC")
    damaged[COMMIT:COMMIT + 4] = [0] * 4
    after = cpu.snapshot()
    require(bytes(after) == bytes(damaged), f"{case}: corruption changed unexpected words")
    cpu.stays_in_recovery(after)
    _complete(cpu, after, packets, desired, case)


def verify_transfers() -> dict:
    """Run all seven histories against OMF1 v1, exclusively in memory."""
    compiler = shutil.which("cc") or shutil.which("gcc")
    require(compiler, "transfer tests need a C99 compiler")
    patched = {case: patched_application(case) for case in CASES}
    installed = {case: Words(*expected_flash(app)) for case, app in patched.items()}
    cuts = transitions = 0
    with TemporaryDirectory() as tmp:
        lib = Path(tmp) / "loader.so"
        subprocess.run([compiler, "-std=c99", "-O3", "-fPIC",
                        "-dynamiclib" if sys.platform == "darwin" else "-shared",
                        str(ROOT / "tools/omf_fast.c"), "-o", str(lib)], check=True)
        cpu = Interpreter(lib)
        for case, app in patched.items():
            stock = application(case)
            original = Words(*expected_flash(stock))
            desired = installed[case]
            packets = tuple(transfer(app))
            _complete(cpu, original, packets, desired, case)
            _complete(cpu, desired, tuple(transfer(stock)), original, case)
            for source in installed.values():
                _complete(cpu, source, packets, desired, case)
                transitions += 1
            cuts += _interruptions(cpu, case, original, packets, desired)
            _corruption(cpu, case, original, packets, desired)
    return {
        "engine": "C99 PIC14 interpreter, OMF1 v1",
        "physical_words_compared_per_image": END,
        "stock_to_patched": len(CASES),
        "patched_to_patched": transitions,
        "patched_to_stock": len(CASES),
        "interrupted_then_recovered_by_full_resend": cuts,
        "post_commit_corruptions_blocked": len(CASES),
        "bad_image_crc_rejected_then_recovered": len(CASES),
    }


if __name__ == "__main__":
    print(json.dumps(verify_transfers(), indent=2))
