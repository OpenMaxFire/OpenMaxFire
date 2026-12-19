"""Exercise both resident OMF-BL builds using only the C99 PIC interpreter."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from openmaxfire.j3_service import J3Loader, J3TransferError
from openmaxfire import omf_protocol as protocol
from tools import verify_omf_loader as lab
from tools.omf_sweep import Interpreter, sweep
from tools.verify_omf_readback import Port


class LostCommit(Port):
    """Drop the reply *after* the interpreter has processed COMMIT."""
    commits = 0

    def write(self, request):
        lab.require(not self.commits, "Host retried after loss of final acknowledgment")
        super().write(request)
        if int.from_bytes(request[2:4], "little") == protocol.COMMIT:
            self.commits += 1
            protocol.check_reply(protocol.COMMIT, self.buffer)
            self.buffer = b""


def exercise(cpu, name):
    before = lab.expected_flash(lab.application(("5215", "2.02")))
    target = ("5215", "2.71")
    application = lab.application(target)
    expected = lab.expected_flash(application)
    packets = list(protocol.transfer(application))
    cpu.reset(before)
    identity = cpu.exchange(packets[0])
    ident = protocol.IDENT_11 if name == "omf11" else protocol.IDENT
    lab.require(protocol.parse_reply(identity) == (ident, protocol.IDLE), "Loader revision mismatch")
    # Cut each possible partial prefix of a data frame after row 0.
    for size in range(1, protocol.FRAME_BYTES):
        cpu.reset(before)
        for packet in packets[:3]:
            protocol.check_reply(int.from_bytes(packet[2:4], "little"), cpu.exchange(packet))
        interrupted = cpu.snapshot()
        status, reply = cpu.run(packets[3][:size], 4, 100_000)
        lab.require(not reply and status == 0 and bytes(cpu.snapshot()) == bytes(interrupted),
                    f"Partial frame changed flash or produced a reply ({size})")
        cpu.stays_in_recovery(interrupted)
        result = J3Loader(Port(cpu)).program(name, application)
        lab.require(result["blocks"] == protocol.ROWS and cpu.snapshot()[:] == expected,
                    "Full transfer after interrupted update failed")
        cpu.launches(target)
    cpu.reset(before)
    dropped = LostCommit(cpu)
    try:
        J3Loader(dropped).program(name, application)
    except J3TransferError as exc:
        lab.require(dropped.commits == 1 and exc.acknowledged == protocol.ROWS, "Unexpected failure point")
        detail = str(exc)
    else:
        raise RuntimeError("Host accepted missing final ACK")
    lab.require(cpu.snapshot()[:] == expected, "Expected completed programming with lost final ACK")
    return dict(loader=name, ident=identity.hex(), truncated_prefixes=15, full_recoveries=15,
                lost_commit_reply=detail, commit_packets=dropped.commits,
                inspected_memory_after_lost_ack=sha256(bytes(cpu.snapshot())).hexdigest())


def verify(rebuild=False, full=False):
    with TemporaryDirectory() as temp:
        lib = Path(temp) / "cpu.so"
        subprocess.run(["cc", "-std=c99", "-O3", "-fPIC",
                        "-dynamiclib" if sys.platform == "darwin" else "-shared",
                        str(lab.ROOT / "tools/omf_fast.c"), "-o", str(lib)], check=True)
        cpu = Interpreter(lib)
        results = {}
        for name, directory in (("omf1", lab.HERE / "v1.0"), ("omf11", lab.HERE)):
            with patch.multiple(lab, HEX=directory / "bootloader.hex", ASM=directory / "bootloader.asm"):
                report = {"build": lab.check_build(rebuild), **exercise(cpu, name)}
                if full:
                    report["sweep"] = sweep(lab.CASES)
                results[name] = report
        return dict(scope="Offline PIC14 and host only. No electrical or physical measurements.", results=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--full", action="store_true", help="also run both seven-layout interruption sweeps")
    args = parser.parse_args()
    print(json.dumps(verify(args.rebuild, args.full), indent=2))
