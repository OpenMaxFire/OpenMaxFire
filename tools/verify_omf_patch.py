"""Offline application-patch experiments. No hardware, real port or firmware export."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import copy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path

from openmaxfire.client import MaxFireClient, validate_generic_raw_payload
from openmaxfire.errors import SafetyInterlockError
from openmaxfire.firmware_patch import detect_firmware_patch
from tools.firmware_pipeline import CW_EXIT_PC, CW_HANDLER_MATRIX
from tools.omf_patch import LAYOUTS, MODEL_GATE, SOURCE, WARM, assemble, patched_application
from tools.omf_patch_fixture import instrument
from tools.omf_protocol import COMMIT, HELLO, check_reply, frame, pack_application, transfer
from tools.pic14_emulator import execute_request, synthetic_controller_eeprom
from tools.verify_omf_loader import (
    CASES, ENTRY, FORMATS, application, check_application, check_build, check_handoff,
    expected_flash, require,
)

# This is input to the emulated UART only. No transport can send it here.
_REQUEST = b"CW0F96"


class _ReadPort:
    """Run actual ASCII reads through the PIC and the normal client parser."""
    def __init__(self, pic):
        self.pic = pic
        self.pending = b""

    def write(self, data):
        require(data in (b"CRF0", b"CRF1") and not self.pending, "unexpected request")
        result = execute_request(self.pic, data, step_limit=10_000)
        require(not result.error, result.error)
        self.pending = result.response

    def read(self, n):
        data, self.pending = self.pending[:n], self.pending[n:]
        return data


def identify(cpu, expected):
    result = detect_firmware_patch(MaxFireClient(_ReadPort(cpu)))
    require(result["status"] == expected, str(result))
    return result["marker"]


def _fork(cpu):
    # Do not deepcopy the instruction decoder trace for every single-bit veto.
    # Each trial gets private program memory and peripheral state.
    c = copy(cpu)
    for name, value in vars(cpu).items():
        if hasattr(value, "copy"):
            setattr(c, name, value.copy())
    c.recent.clear()
    c.pc_hits.clear()
    c.events.clear()
    return c


def _start(cpu, data, ring=0):
    v = cpu.version
    c = _fork(cpu)
    c.ram[0xC1] = ring
    c.queue_uart(data)
    stops = {LAYOUTS[v].handler, CW_EXIT_PC[v], *CW_HANDLER_MATRIX[v]}
    c.run(6_500, until=lambda p: p.pc in stops)
    return c


def _cold(cpu):
    # Synthetic inputs at the parser boundary, after the stock main loop ran.
    # The separate sensor test exercises the firmware sampling paths.
    l = LAYOUTS[cpu.version]
    for a, value in ((0x4C, 0x20), (0x35, 0x82), (0x29, 0), (0x33, 0), (0x34, 0),
                     (l.board, 21), (l.tc, 5), (l.tc-1, 0), (l.flags, 0x0F)):
        cpu.ram[a] = value
    require(cpu.idle(), f"{cpu.version} unexpected synthetic setup")


def _run_guard(c, allow, name, *, native_veto=False):
    stop = CW_EXIT_PC[c.version]
    ie, fsr = c.ram[11] & 0xC0, c.ram[4]
    eeprom, written = c.eeprom.copy(), len(c.flash_writes)
    before = len(c.tx_bytes)
    c.run(5000, until=lambda p: p.pc in (0, stop))
    require(c.pc == (0 if allow else stop), f"{c.version} {name}: exit {c.pc:04X}")
    require(len(c.tx_bytes) == before and c.eeprom == eeprom and len(c.flash_writes) == written,
            f"{name}: unexpected I/O")
    require(not c.stack and c.ram[4] == fsr, f"{name}: stack or FSR changed")
    if allow:
        require(c.pc_hits[WARM] == 1 and not c.ram[11] & 0x80, "bad warm entry")
    else:
        require(not c.pc_hits[WARM] and c.ram[11] & 0xC0 == ie
                and c.status & 0x60 == 0x20 and c.ram[10] & 0x18 == 0x10,
                f"{name}: invalid return to dispatcher")
        if native_veto:
            require(not c.pc_hits[MODEL_GATE], f"{name}: PIC failed to veto")


def verify_denials(ready):
    """Change one input after the last good observation, preserving all others."""
    l = LAYOUTS[ready.version]
    vetoes = (
        (0x29, 1), (0x33, 1), (0x34, 1), (0x35, 0), (0x43, 0), (l.alarm, 1),
        (l.button, 0x12), (l.button + 1, 1), (l.tc+1, 1), (l.tc-1, 0x20),
        (l.selector, 0x20), (0x30, 0x40), (0xC0, 1),
        (6, 2), (6, 8), (6, 32), (7, 1), (7, 2),
        (11, ready.ram[11] & 0x7F),
    )
    count = 0
    for addr, value in vetoes:
        c = _fork(ready)
        c.ram[addr] = value
        _run_guard(c, False, f"{addr:02X}={value:02X}", native_veto=True)
        count += 1
    for addr, low, high in ((0x4C, 32, 32), (l.tc, 1, 6), (l.board, 1, 21)):
        for value in range(256):
            if low <= value <= high:
                continue
            c = _fork(ready)
            c.ram[addr] = value
            _run_guard(c, False, f"{addr:02X}={value:02X}", native_veto=True)
            count += 1
    # Additional disqualifiers supplied only by the model instrument.
    other = ((0x37, 1), (0x38, 1), (0x48, 1), (0x2D, 0x80), (l.selector, 8),
             (l.button-1, 8), (l.alarm+1, 1), (l.alarm+1, 32), (l.flags, 0x40),
             (0x18C, 2), (0x18, 0x92), (l.tc, 6), (l.board, 20))
    for addr, value in other:
        c = _fork(ready)
        c.ram[addr] = value
        _run_guard(c, False, f"additional veto {addr:02X}")
    for key, value in (("fresh_adc", False), ("fresh_tach", False), ("off_idle", False),
                       ("cold_reference", False), ("tick", -1), ("points", 1), ("board", 1)):
        c = _fork(ready)
        c.history = (*c.history[:2], replace(c.history[2], **{key: value}), c.history[3])
        _run_guard(c, False, key)
    for n in range(4):
        c = _fork(ready)
        c.history = c.history[:n]
        _run_guard(c, False, f"incomplete history {n}")
    c = _fork(ready)
    c.tick += 1
    _run_guard(c, False, "stale history")
    # TMR2 can clear the high bit of 4C before sampling. Exercise both
    # sides of the interrupt mask, including the original 2.70 race at +5.
    for delay in range(65):
        c = _fork(ready)
        c.ram[0x4C] = 0xA0
        c.ram[0x11] = (c.ram[0x92] - delay) & 255
        if not delay:
            c.ram[0x0C] |= 2
        _run_guard(c, False, f"Timer2 at +{delay}")
    return {"native_denials": count, "instrument_denials": len(other) + 12,
            "interrupt_boundary_denials": 65}


def verify_parser(cpu):
    v = cpu.version
    hook = LAYOUTS[v].handler
    positions = 30 if v == "2.02" else 29
    blocked = 0
    for index in range(positions):
        for data in (_REQUEST, b"CW0FC4", b"CW?F96", b"CW0?96", b"CW0F!6",
                     b"CW0F9!", b"CW0F96x", b"CW0F95", b"CW0F", b"CW0F9"):
            c = _start(cpu, data, index)
            if c.pc == hook:
                _cold(c)
                for _ in range(4):
                    c.observe(fresh_adc=True, fresh_tach=True, cold_reference=True)
                _run_guard(c, data == _REQUEST, repr(data), native_veto=True)
            else:
                # The unmodified parser can route malformed addresses to other
                # ordinary commands. This test concerns recovery entry only.
                require(data != _REQUEST and not c.pc_hits[WARM] and not c.pc_hits[hook],
                        f"{v} unexpected dispatch {data!r} at index {index}")
            blocked += data != _REQUEST
    return {"ring_positions": positions, "invalid_or_truncated": blocked}


def verify_warm_reversion(cpu, original, fixture, startup):
    """Continue after warm HELLO on the same PIC, without a reset or new CPU."""
    c = cpu.clone()
    require(not c.rx_queue and not c.flash_writes, "unexpected activity before warm transfer")
    packets = transfer(original)
    require(next(packets) == frame(HELLO), "warm protocol mismatch")
    for index, packet in enumerate(packets, start=1):
        address = int.from_bytes(packet[2:4], "little")
        end = len(c.tx_bytes) + 4
        c.queue_uart(packet)
        c.run(4_000_000 if address == COMMIT else 10_000, until=lambda p: len(p.tx_bytes) >= end)
        require(len(c.tx_bytes) == end and not c.rx_queue, f"warm reply at {address:04X}")
        check_reply(address, c.tx_bytes[-4:])
        require(len(c.flash_writes) == (0 if index == 1 else index), "warm row count")
    plan = [COMMIT, COMMIT + 4, *range(4, COMMIT, 4), COMMIT]
    require(c.flash_writes == plan, "unexpected warm write sequence")
    check_handoff(c, c.version, fixture)
    require(check_application(c, c.version) == startup, "stock identity after warm transfer")
    marker = identify(c, "absent")
    require(marker == [0, 0], "patch marker persisted after restoring stock")
    require(c.eeprom == dict(enumerate(fixture)), "warm transfer changed settings")
    require(c.words == dict(enumerate(expected_flash(original))), "warm transfer image mismatch")
    return {"stock_marker": marker, "row_writes": len(plan), "words_compared": len(c.words)}


def verify_case(case):
    from tools.omf_patch_sensors import observe_cold, verify_sensors
    from tools.omf_patch_regression import verify_regression
    base, v = case
    fixture = synthetic_controller_eeprom(FORMATS[v])
    original = application(case)
    app = patched_application(case)
    cpu = instrument(app, v)
    check_handoff(cpu, v, fixture)
    startup = check_application(cpu, v)
    marker = identify(cpu, "detected")
    require(marker == [0x4F, 0xA1], "bad marker")
    c = _start(cpu, _REQUEST)
    require(c.pc == LAYOUTS[v].handler, "serial request not dispatched")
    _cold(c)
    # A cold-looking RAM snapshot alone must refuse and normal reads resume.
    no_history = _fork(c)
    _run_guard(no_history, False, "no cold evidence")
    require(no_history.pc_hits[MODEL_GATE] == 1, "unexpected earlier refusal")
    identify(no_history, "detected")
    observe_cold(c)
    denials = verify_denials(c)
    _run_guard(c, True, "qualified synthetic recovery")
    c.events.clear()
    c.fast_forward_delays = False
    # The running application may already have Timer1 configured. Wait for
    # OMF1 to re-enable the receiver after the entire program CRC scan.
    c.run(3_500_000, until=lambda p: p.pc > ENTRY and p.ram[0x18] == 0x90 and p.ram[16] == 0x31)
    require(c.ram[0x79] & 1 and c.pc_hits[ENTRY], "loader did not validate the application")
    n = len(c.tx_bytes)
    c.queue_uart(frame(HELLO))
    c.run(10_000, until=lambda p: len(p.tx_bytes) >= n + 4)
    reply = bytes(c.tx_bytes[n:])
    check_reply(HELLO, reply)
    reversion = verify_warm_reversion(c, original, fixture, startup)
    check_handoff(c, v, fixture)
    require(not c.flash_writes and c.words == dict(enumerate(expected_flash(app))),
            "warm path changed flash")
    require(startup == check_application(c, v), "identity changed on return")
    identify(c, "detected")
    require(c.eeprom == dict(enumerate(fixture)), "settings changed")
    return dict(lineage=base, firmware=v, marker=marker, identity=startup, warm_reversion=reversion,
                seeded_first_dispatch=v == "2.02", warm_hello=reply.hex(),
                application_sha256=sha256(pack_application(app)).hexdigest(),
                patched_positions=len(assemble(v)),
                changed_words=sum(a != b for a, b in zip(original, app, strict=True)),
                **denials, parser=verify_parser(cpu), sensors=verify_sensors(case),
                regression=verify_regression(case))


def main():
    from tools.omf_patch_transfers import verify_transfers
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=1, choices=range(1, 9))
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        validate_generic_raw_payload(_REQUEST)
    except SafetyInterlockError:
        pass
    else:
        raise RuntimeError("generic app must reject recovery commands")
    loader = check_build(rebuild=True)
    with ProcessPoolExecutor(args.jobs) as pool:
        cases = list(pool.map(verify_case, CASES))
    report = {"scope": "Emulator only. No physical cold authorization. No device programming.",
              "patch_version": 1, "guard_asm_sha256": sha256(SOURCE.read_bytes()).hexdigest(),
              "loader": loader, "cases": cases, "transfer_tests": verify_transfers()}
    data = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.report:
        args.report.write_text(data, encoding="utf-8")
    print(data, end="")


if __name__ == "__main__":
    main()
