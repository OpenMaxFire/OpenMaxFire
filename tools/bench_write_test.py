"""Destructive J3 write test for an isolated, load-free PIC16F877A spare.

This checkout-only diagnostic accepts no firmware file, target address or raw
packet. The fixed test programs idle forever. They cannot run the stove.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
from pathlib import Path
import re
import struct
import sys

from openmaxfire.audit import AuditTrail
from openmaxfire.backup import save_json_document
from openmaxfire.errors import OpenMaxFireError, SafetyInterlockError, VerificationError
from openmaxfire.firmware import ProgramBlock
from openmaxfire.manual_flash import exact_operator_confirmation
from openmaxfire.runtime_safety import DeferredTerminationSignals, SleepInhibitor
from openmaxfire.transport import RecordingTransport, SerialSettings, SerialTransport
from tools import omf_protocol as omf


# Stock logical row 0 relocates to 1E84. Set PCLATH, then CLRWDT/GOTO 1E86.
# OMF-BL v1.0 needs all 7,808 application words and a valid commit. Its conventional
# startup jumps to CLRWDT/GOTO 1800. Neither loop writes a port or EEPROM.
STOCK_IDLE_ROW = (0x3018, 0x008A, 0x0064, 0x2E86)
# Write the idle loop first and keep it independent of every later row.
# MOVLW varies the low byte so a readback can expose dropped or swapped data.
STOCK_FULL_IMAGE = STOCK_IDLE_ROW + tuple(
    0x3000 | (address & 0xFF) for address in range(4, omf.APPLICATION_WORDS)
)
OMF_IDLE_IMAGE = (
    (0x3018, 0x008A, 0x2800, 0)
    + (0,) * (0x1800 - 4)
    + (0x0064, 0x2800)
    + (0,) * (omf.APPLICATION_WORDS - 0x1802)
)
LOADERS = ("stock", "omf1")


def packets(loader: str, *, full: bool = False) -> tuple[bytes, ...]:
    """Build only the fixed idle test for the selected resident protocol."""
    if loader == "stock":
        block = ProgramBlock(0, struct.pack(">4H", *STOCK_IDLE_ROW))
        frames = [b"\xea", block.frame]
        if full:
            for address in range(4, len(STOCK_FULL_IMAGE), 16):
                words = STOCK_FULL_IMAGE[address:address + 16]
                payload = struct.pack(f">{len(words)}H", *words)
                frames.append(ProgramBlock(address, payload).frame)
        return (*frames, b"\xed")
    if loader == "omf1":
        if full:
            raise ValueError("--full is for stock only. OMF-BL v1.0 always replaces the entire application.")
        return tuple(omf.transfer(OMF_IDLE_IMAGE))
    raise ValueError("Unsupported resident loader. No generic write is available.")


def _expect_quiet(link: RecordingTransport) -> None:
    if link.read_available():
        raise VerificationError("Unexpected buffered input. Check the target and loader.")


def _identify(link: RecordingTransport, loader: str) -> None:
    stock = loader == "stock"
    probe = b"\xea" if stock else omf.frame(omf.HELLO)
    link.set_timeout(0.025 if stock else 0.08)
    # Only identification may repeat, and only on complete silence.
    for _ in range(400 if stock else 125):
        _expect_quiet(link)
        link.write(probe)
        reply = link.read(1 if stock else omf.REPLY_BYTES)
        if not reply:
            continue
        if stock:
            if reply != b"\xeb":
                raise VerificationError("Expected a fresh stock EB reply.")
        else:
            omf.check_reply(omf.HELLO, reply)
        _expect_quiet(link)
        return
    raise VerificationError("No loader response. No program command was sent.")


def _transfer(link, loader, frames, inhibitor, state):
    for number, packet in enumerate(frames[1:], 1):
        final = number == len(frames) - 1
        if number == 1 or final or number % 25 == 0:
            inhibitor.ensure_active()
        if number == 1:
            link.set_timeout(0.75)
        if loader == "omf1" and final:
            link.set_timeout(4.0)  # full-image CRC on the PIC
        _expect_quiet(link)
        # A lost response can mean a completed write. Never replay it.
        link.write(packet)
        if loader == "stock":
            expected = b"\xe4" if final else b"\xe7\xe4"
            received = link.read(len(expected))
            if received != expected:
                raise VerificationError(
                    f"Stock step {number} expected {expected.hex()}, got {received.hex() or 'silence'}"
                )
        else:
            address = int.from_bytes(packet[2:4], "little")
            omf.check_reply(address, link.read(omf.REPLY_BYTES))
        state["acknowledged_steps"] = number
    _expect_quiet(link)


def run(args: argparse.Namespace) -> dict:
    frames = packets(args.loader, full=args.full)
    if not args.confirm_isolated_load_free_bench:
        raise SafetyInterlockError("Confirm the isolated, load-free spare setup before opening J3.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", args.spare_id):
        raise ValueError("Give the expendable chip a short, distinct label.")
    if not 4.75 <= args.j3_pin3_voltage <= 5.25:
        raise SafetyInterlockError("J3 target-side supply reading is outside 4.75–5.25 V.")
    settings = SerialSettings(args.port, 9600, timeout=0.75, exclusive=True)
    directory = args.session_dir
    directory.mkdir(parents=True, exist_ok=False)
    metadata = {
        "purpose": "destructive-spare-idle-test", "spare_id": args.spare_id,
        "entire_application": args.full or args.loader == "omf1",
        "loader": args.loader, "port": args.port, "j3_pin3_voltage": args.j3_pin3_voltage,
        "wire_plan_sha256": hashlib.sha256(b"".join(frames)).hexdigest(),
        "operator_confirmed_isolated_load_free_bench": True,
    }
    state = dict(metadata, status="before_write", acknowledged_steps=0,
                 write_possible=False, independent_readback_verified=False,
                 ready_for_operation=False)
    result = directory / "result.json"
    save_json_document(state, result)
    effect = ("Overwrite the entire application with an idle test image"
              if metadata["entire_application"] else "Replace only the relocated startup row")
    scope = " FULL" if args.full else ""
    try:
        with closing(AuditTrail(directory / "traffic.jsonl", metadata=metadata,
                                durable=True, buffered=True)) as audit, SleepInhibitor() as power:
            with closing(SerialTransport(settings)) as serial:
                link = RecordingTransport(serial, audit, close_transport=False)
                if not exact_operator_confirmation(
                    f"{args.port} / {args.loader} / spare {args.spare_id}. {effect}. "
                    "The spare will no longer run the stove. No automatic backup or rollback. "
                    "Confirm this is a disposable PIC16F877A, never the original, on a cold "
                    "isolated bench with mains, igniters, every load and PICkit disconnected. Confirm the "
                    "installed loader and stable power. With target reset held, type the "
                    "phrase, then release reset. A matching reply starts writing immediately.",
                    f"OVERWRITE {args.spare_id} {args.loader}{scope}",
                ):
                    raise SafetyInterlockError("Spare write was not confirmed.")
                _identify(link, args.loader)
                audit.sync_durable()
                audit.buffered = False
                power.ensure_active()
                with DeferredTerminationSignals():
                    # Persist the warning before any potentially destructive frame.
                    state.update(status="restore_required", write_possible=True)
                    save_json_document(state, result, overwrite=True)
                    _transfer(link, args.loader, frames, power, state)
        state["status"] = "acknowledged_restore_required"
    except BaseException as exc:
        state.update(status="restore_required" if state["write_possible"] else "no_write",
                     error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        save_json_document(state, result, overwrite=True)
    return state


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--loader", required=True, choices=LOADERS,
                        help="known installed loader (omf1 selects OMF-BL v1.0)")
    parser.add_argument("--full", action="store_true",
                        help="overwrite the entire stock application instead of just the startup row. "
                             "OMF-BL v1.0 always replaces the entire application")
    parser.add_argument("--spare-id", required=True, help="physical label on the disposable PIC")
    parser.add_argument("--session-dir", type=Path, required=True, help="new evidence directory")
    parser.add_argument("--port", required=True, help="isolated J3 USB serial port")
    parser.add_argument("--j3-pin3-voltage", type=float, required=True,
                        help="fresh target-side voltage measurement")
    parser.add_argument("--confirm-isolated-load-free-bench", action="store_true",
                        help="confirm cold isolated P0 bench, no mains, all loads and PICkit removed, "
                             "stable target and host power, no control leads or host VCC to J3")
    args = parser.parse_args(argv)
    try:
        state = run(args)
    except (OSError, ValueError, OpenMaxFireError, KeyboardInterrupt) as exc:
        print(f"Stopped. {exc} Check {args.session_dir} before reuse.", file=sys.stderr)
        return 1
    print(f"{state['acknowledged_steps']} steps acknowledged. Independent readback pending. "
          f"Restore the spare before use. Evidence in {args.session_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
