"""Check archived bootloader results and replay the later 2.x reset handlers.

Invoke from the checkout root with src and the checkout root on PYTHONPATH.
No physical traffic, no writes to the checkout, and no generated chip images.
"""
from __future__ import annotations

import csv
import hashlib
import json
from itertools import product
from pathlib import Path

from tools import verify_omf_loader as lab

HERE = Path(__file__).resolve().parent
BUILDS = ("v1", "study")


def check_manifest(directory: Path) -> None:
    for line in (directory / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        digest, name = line.split("  ", 1)
        path = (directory / name).resolve()
        lab.require(path.is_relative_to(directory), "invalid checksum path")
        lab.require(hashlib.sha256(path.read_bytes()).hexdigest() == digest, f"changed {name}")


def check_matrix() -> None:
    directory = HERE / "stress"
    rows = json.loads((directory / "matrix/matrix-results.json").read_bytes())
    with (directory / "Update-matrix.csv").open(encoding="ascii", newline="") as source:
        csv_rows = list(csv.reader(source))[1:]
    labels = ["/".join(case) for case in lab.CASES]
    pending = set(product(BUILDS, labels, labels))
    for row, fields in zip(rows, csv_rows, strict=True):
        build, start, target = row["build"], row["source"], row["target"]
        pending.remove((build, start, target))
        lab.require(row["clean_transfer_and_restart"] and row["reset_after_begin_launches_source"],
                    "unsuccessful base update")
        lab.require(row["independently_reset_rows"] == row["recovery_hello_after_timeout"]
                    == lab.ROWS == 1952, "missing recovery observations")
        positions = row["full_resend_at_rows"]
        lab.require(len(positions) == len(set(positions))
                    == row["full_resends_compared_and_rebooted"] == 12
                    and min(positions) == 1 and max(positions) == lab.ROWS,
                    "missing full recovery observations")
        expected = [build, *start.split("/"), *target.split("/"), "Pass",
                    "1952", "1952", "12", " ".join(map(str, positions))]
        lab.require(fields == expected, "CSV and JSON disagree")
    lab.require(not pending, "missing build or source/target pair")
    print(f"Archived matrix: {len(rows)} pairs, {len(rows)*lab.ROWS:,} reset replies, "
          f"{len(rows)*12:,} verified resends")


def check_handler(version: str, entry: int, parameter: int, loop: int) -> None:
    # Start directly at the application handler with its argument in bank 1.
    # The application and test EEPROM suffice. No UART command is constructed.
    app = lab.application(("5215", version))
    cpu = lab.new_cpu([*app, *([0x3FFF] * (lab.END - len(app)))],
                      lab.synthetic_controller_eeprom(lab.FORMATS[version]))
    cpu.pc = entry
    cpu.ram[0x0A] = 0x10  # PCLATH selects the page of the stock handler
    cpu.ram[0x0B] = 0xC0  # initially enable peripheral and global interrupt bits
    cpu.ram[parameter] = 0xC4
    cpu.fast_forward_delays = True
    cpu.run(200_000, until=lambda c: c.pc == loop)
    lab.require(cpu.pc == loop, f"{version}: terminal branch not reached")
    cpu.run(1024)
    lab.require(cpu.pc == loop and cpu.pc_hits[loop] == 1024, "terminal branch changed")
    lab.require(not cpu.pc_hits[0] and not cpu.pc_hits[loop + 1], "unexpected reset path")
    lab.require(not cpu.ram[0x0B] & 0xC0, "interrupts still enabled")
    print(f"{version}: handler at {entry:04X} loops at {loop:04X} with interrupts disabled")


if __name__ == "__main__":
    for name in ("audit", "stress"):
        check_manifest(HERE / name)
    check_matrix()
    check_handler("2.06", 0x110B, 0xCD, 0x1137)
    check_handler("2.70", 0x1205, 0xCB, 0x122C)
    check_handler("2.71", 0x11DF, 0xCB, 0x1206)
