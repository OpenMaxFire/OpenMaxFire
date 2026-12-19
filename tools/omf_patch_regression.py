"""Compare original and patched PIC applications on the same synthetic inputs.

Run one history with python -m tools.omf_patch_regression 5215 2.02.
This exercises the application starting at the relocated reset row. Loader
transfers and the guarded recovery request have separate tests. No serial
ports, physical EEPROM or application files are written.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json

from tools.firmware_pipeline import CR_HANDLER_MATRIX, CW_EXIT_PC, CW_HANDLER_MATRIX, TELEMETRY_PATHS
from tools.omf_patch import INTERLOCKS, LAYOUTS, MARKER, application, patched_application
from tools.omf_patch_fixture import instrument
from tools.pic14_emulator import execute_request, execute_telemetry_slot
from tools.verify_omf_loader import CASES, COMMIT, check_application, require

_LIMIT = 50_000
# One independent fixture per value, including all four panel buttons and
# Checkout fan settings. CW0F is intentionally absent from ordinary controls.
_WRITES = (
    (0,), (0,), (0,), (0,), (0, 0xA5, 0xFF), (0,), (0,), (0,),
    (0, 25, 50, 75, 100), (0, 0x40, 0x80), (0,), (0x20,), (0,), (0,),
    (0x11, 0x12, 0x14, 0x18),
)
_MARKERS = {0xF0: 0x4F, 0xF1: 0xA1}


def _copy(cpu):
    # Independent mutable chips. Flash is a flat int->int mapping, so a
    # one-level copy suffices for the 8192 entries on every UART probe.
    return deepcopy(cpu, {id(cpu.words): cpu.words.copy()})


def _same(a, b, label):
    """Compare more than replies, including timing, pins and execution path."""
    for attr in ("pc", "stack", "w", "steps", "ram", "eeprom", "tx_bytes",
                 "rx_queue", "sleeping", "pc_hits", "recent", "events"):
        require(getattr(a, attr) == getattr(b, attr), f"{label}: differential {attr}")


def _boot(case):
    version = case[1]
    pair = []
    for app in (application(case), patched_application(case)):
        cpu = instrument(app, version)
        cpu.pc = COMMIT + 4
        cpu.ram[0x0A] = 0x18
        # Includes the existing first-dispatch CCP1 fixture on 2.02.
        check_application(cpu, version)
        pair.append(cpu)
    _same(*pair, f"{case} application startup")
    for cpu in pair:
        cpu.recent.clear()
        cpu.pc_hits.clear()
        cpu.events.clear()
        cpu.tx_bytes.clear()
    return pair


def _no_recovery(cpu, label):
    require(not cpu.flash_writes and not any(pc in cpu.pc_hits for pc in
            (0, 0x1E88, INTERLOCKS, LAYOUTS[cpu.version].handler)),
            f"{label}: unexpected recovery or flash write")


def _read(cpu, request):
    result = execute_request(cpu, request, step_limit=_LIMIT)
    line = result.response
    require(not result.error and len(line) == 7 and line[:4].upper() == request
            and line.endswith(b"\n"), f"{request!r}: {result.error or line!r}")
    require(not any(e.kind.startswith("eeprom_write") for e in result.events),
            f"{request!r}: unexpected EEPROM write")
    _no_recovery(cpu, request)
    return int(line[4:6], 16)


def _registers(pair, version):
    count = len(CR_HANDLER_MATRIX[version])
    extra_steps = []
    for unit in ("C", "A"):
        for reg in range(256):
            req = f"{unit}R{reg:02X}".encode()
            a, b = map(_copy, pair)
            original, patched = _read(a, req), _read(b, req)
            require(a.eeprom == b.eeprom == pair[0].eeprom, f"{req!r}: EEPROM changed")
            if unit == "A" or reg < count:
                _same(a, b, req)
                require(MARKER not in b.pc_hits, f"{req!r}: unexpected marker lookup")
                if unit == "A":
                    require(original == a.eeprom[reg], f"{req!r}: wrong EEPROM byte")
                else:
                    require(CR_HANDLER_MATRIX[version][reg] in b.pc_hits,
                            f"{req!r}: read handler not reached")
                continue

            # The marker lookup extends the generic out-of-range read path.
            # Timer and ISR scratch may differ. Compare responses and outputs
            # here rather than asserting clock-for-clock RAM equality.
            require(MARKER in b.pc_hits and original == 0 and patched == _MARKERS.get(reg, 0),
                    f"{req!r}: unexpected marker or out-of-range reply")
            if reg not in _MARKERS:
                require(a.tx_bytes == b.tx_bytes, f"{req!r}: reply changed")
            require(a.ram[5:10] == b.ram[5:10] and a.ram[0x85:0x8A] == b.ram[0x85:0x8A]
                    and a.ram[0x4C] == b.ram[0x4C], f"{req!r}: pin or state change")
            extra_steps.append(b.steps - a.steps)

    # Repeat the discovery exchange on a single running CPU. Verify that
    # continued ordinary traffic works after both marker reads.
    for patched, fixture in enumerate(pair):
        cpu = _copy(fixture)
        for reg in (0xF0, 0xF1, 0x00, 0x0B, 0x0C):
            expected = {0: 0, 0x0B: 2, 0x0C: int(version[-2:], 16),
                        0xF0: 0x4F * patched, 0xF1: 0xA1 * patched}
            require(_read(cpu, f"CR{reg:02X}".encode()) == expected[reg],
                    f"{version}: register sequence failed at {reg:02X}")
    return {
        "cr_identical_replies": 256 - len(_MARKERS),
        "cr_marker_replies": len(_MARKERS),
        "cr_supported_identical_execution": count,
        "out_of_range_cr_step_delta_min": min(extra_steps),
        "out_of_range_cr_step_delta_max": max(extra_steps),
        "eeprom_identical_reads": 256,
        "post_marker_identity_reads": 3,
    }


def _controls(pair, version):
    completed = bounded = 0
    for reg, values in enumerate(_WRITES):
        for value in values:
            req = f"CW{reg:02X}{value:02X}".encode()
            a, b = map(_copy, pair)
            for cpu in (a, b):
                cpu.queue_uart(req)
                cpu.run(_LIMIT, until=lambda c: c.pc == CW_EXIT_PC[version])
                require(CW_HANDLER_MATRIX[version][reg] in cpu.pc_hits,
                        f"{req!r}: handler not reached")
                _no_recovery(cpu, req)
            _same(a, b, req)
            if a.pc != CW_EXIT_PC[version]:
                # The synthetic peripherals cannot finish these two routines.
                require(reg in (5, 10) and a.steps - pair[0].steps == _LIMIT,
                        f"{req!r}: unexpected missing exit")
                bounded += 1
                continue
            require(a.tx_bytes == (b"I\n" if reg == 0x0D else b""), f"{req!r}: reply")
            if reg == 0x0E:
                require(a.ram[LAYOUTS[version].button] == value, f"{req!r}: panel latch")
            completed += 1
    return {"cw_completed_identical": completed, "cw_bounded_identical": bounded,
            "cw_step_limit": _LIMIT, "panel_buttons": len(_WRITES[0x0E])}


def verify_regression(case: tuple[str, str]) -> dict[str, int]:
    """Check one base/target pair. Raise on the first unexpected difference."""
    require(case in CASES, f"Unsupported history {case!r}")
    version = case[1]
    pair = _boot(case)
    counts = _registers(pair, version)
    counts.update(_controls(pair, version))
    slots = TELEMETRY_PATHS[version]["last_index"] + 1
    for index in range(slots):
        a, b = map(_copy, pair)
        for cpu in (a, b):
            result = execute_telemetry_slot(cpu, version, index)
            require(result.sender_seen and not result.error,
                    f"T{index:02X}: telemetry failed {result.error}")
            _no_recovery(cpu, f"T{index:02X}")
        _same(a, b, f"T{index:02X}")
    counts["forced_telemetry_slots_identical"] = slots
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", choices=("5215", "factory"))
    parser.add_argument("version")
    args = parser.parse_args()
    print(json.dumps(verify_regression((args.base, args.version)), indent=2))
