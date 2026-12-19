"""Focused OMF-BL v1.1 checks. Real assembled opcodes, virtual UART, no device I/O."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
import subprocess
import sys
from tempfile import TemporaryDirectory

from openmaxfire.j3_service import J3Loader
from openmaxfire.transport import SerialSettings
from tools import omf_protocol as wire, verify_omf_loader as lab
from tools.omf_sweep import Interpreter


class Port:
    settings = SerialSettings("in-memory", 9600, exclusive=True)

    def __init__(self, cpu):
        self.cpu = cpu
        self.buffer = b""

    def set_timeout(self, timeout):
        pass

    def read_available(self):
        return self.buffer

    def read(self, size):
        result, self.buffer = self.buffer[:size], self.buffer[size:]
        return result

    def write(self, request):
        size = wire.PROGRAM_BYTES if request == wire.frame(wire.READBACK) else 4
        status, self.buffer = self.cpu.run(request, size)
        lab.require(status == 1 and len(self.buffer) == size and not self.cpu.lib.get_rx_pending(),
                    "Expected a complete virtual UART reply")


def verify(rebuild):
    report = {"loader": "OMF-BL v1.1", "build": lab.check_build(rebuild),
              "scope": "C99 PIC interpreter and host adapter. No UART timing, hardware or EEPROM testing.",
              "transfers": []}
    first, second = ("5215", "2.02"), ("5215", "2.06")
    with TemporaryDirectory() as tmp:
        lib = Path(tmp) / "pic.so"
        subprocess.run(["cc", "-std=c99", "-O3", "-fPIC", "-dynamiclib" if sys.platform == "darwin" else "-shared",
                        str(lab.ROOT / "tools/omf_fast.c"), "-o", str(lib)], check=True)
        cpu = Interpreter(lib)
        loader = J3Loader(Port(cpu))
        for start, target in ((first, second), (second, first)):
            installed = lab.expected_flash(lab.application(start))
            app = lab.application(target)
            cpu.reset(installed)
            saved = loader.read_program()
            lab.require(saved == pack("<8192H", *installed) and not cpu.lib.get_rows_written(),
                        "Backup mismatch or unintended write")
            result = loader.program("omf11", app, expected_program=saved)
            expected = pack("<8192H", *lab.expected_flash(app))
            lab.require(result["program_sha256"] == sha256(expected).hexdigest()
                        and cpu.snapshot()[:] == lab.expected_flash(app), "Incorrect application readback")
            cpu.launches(target)
            report["transfers"].append({"from": start[1], "to": target[1], "matching_backup_reads": 2,
                "write_count_during_backup": 0, "rows": result["blocks"], "handoff": True,
                "before_sha256": result["preflight_program_sha256"], "after_sha256": result["program_sha256"],
                "program_words_compared": result["program_words_compared"]})

        cpu.reset(lab.expected_flash(lab.application(first)))
        stream = iter(wire.transfer(lab.application(second)))
        for _ in range(4):
            packet = next(stream)
            wire.check_reply(int.from_bytes(packet[2:4], "little"), cpu.exchange(packet))
        reply = cpu.exchange(wire.frame(wire.READBACK))
        lab.require(wire.parse_reply(reply) == (wire.NAK, 8), "Read allowed between writes")
        partial = cpu.snapshot()
        cpu.stays_in_recovery(partial)
        saved = loader.read_program()
        lab.require(saved == pack("<8192H", *partial) and not cpu.lib.get_rows_written(),
                    "Recovery backup changed flash")
        loader.program("omf11", lab.application(second), expected_program=saved)
        cpu.launches(second)
        report["interruption"] = {"after_data_rows": 2, "busy_read_rejected": True,
                                  "recovery_backup_matched": True, "full_resend_and_handoff": True}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    text = json.dumps(verify(args.rebuild), indent=2) + "\n"
    if args.report:
        args.report.write_text(text, encoding="utf-8")
    print(text, end="")
