"""Cross-platform ``maxfirectl`` command-line utility."""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

from ._version import __version__
from .backup import build_eeprom_backup, save_json_document
from .client import (
    MaxFireClient,
    StoveIdentity,
    contains_loader_traffic,
    validate_generic_raw_payload,
)
from .compatibility import CLI_NOTICES, ControllerSupportStatus, require_supported_profile
from .errors import OpenMaxFireError, SafetyInterlockError, UnsupportedControllerError
from .firmware import FirmwareImage
from .flashing import (
    FlashSafetyInterlocks,
    LiveLoaderPolicy,
    approve_live_firmware,
    validate_live_transition,
)
from .loader import build_loader_plan
from .manual_flash import (
    ManualFlashSettings,
    run_manual_reset_flash,
    run_manual_reset_rehearsals,
)
from .monitor import (
    JsonlMonitorRecorder,
    MonitorState,
    format_monitor_summary,
    replay_capture,
)
from .profiles import PROFILES_BY_KEY
from .protocol import (
    ProtocolError,
    RemoteButton,
    decode_register_request,
    encode_read_register,
    encode_remote_button,
    encode_write_register,
)
from .transactions import TransactionPlan, execute_transaction, load_transaction_plan
from .transport import (
    JsonlTrafficRecorder,
    RecordingTransport,
    SerialSettings,
    SerialTransport,
    list_serial_ports,
)


LIVE_COMMANDS = frozenset(
    ("capture", "read", "write", "raw", "transaction", "identify", "backup", "monitor", "button")
)
MONITOR_REGISTERS = tuple(range(0x0F))
_LIVE_E3_CLI_DISABLED_MESSAGE = (
    "Refusing generic physical loader traffic: the bare-FTDI AC/BREAK path is "
    "retired and flash remains planning-only. Use loader-rehearsal only with the "
    "documented target-powered ADuM1201/manual-reset bench cable; bench-flash "
    "runs its own single zero-write rehearsal before programming."
)


def _int_auto(value: str) -> int:
    return int(value, 0)


def _byte_auto(value: str) -> int:
    try:
        parsed = _int_auto(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected a byte value such as 0x0E") from exc
    if not 0 <= parsed <= 0xFF:
        raise argparse.ArgumentTypeError("value must be between 0x00 and 0xFF")
    return parsed


def _positive_float(value: str) -> float:
    try:
        parsed = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected a positive number") from exc
    if not math.isfinite(parsed) or parsed <= 0:
        raise argparse.ArgumentTypeError("value must be greater than zero")
    return parsed


def _nonnegative_float(value: str) -> float:
    try:
        parsed = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected a nonnegative number") from exc
    if not math.isfinite(parsed) or parsed < 0:
        raise argparse.ArgumentTypeError("value must be zero or greater")
    return parsed


def _positive_int(value: str) -> int:
    try:
        parsed = int(value, 0)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected a positive integer") from exc
    if parsed < 1:
        raise argparse.ArgumentTypeError("value must be at least one")
    return parsed


def _add_live_ack(parser: argparse.ArgumentParser, *, writes: bool = False) -> None:
    noun = "commands" if writes else "serial I/O"
    parser.add_argument(
        "--i-understand-unverified-io",
        action="store_true",
        help=f"required until J3 electrical behavior and {noun} are live-validated",
    )


def _add_state_change_ack(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--i-understand-this-can-change-stove-state",
        action="store_true",
        help="required for raw or state-changing live traffic",
    )


def _raw_hex(value: str) -> bytes:
    compact = "".join(value.replace(":", " ").replace(",", " ").split())
    if not compact:
        raise argparse.ArgumentTypeError("raw hexadecimal payload cannot be empty")
    try:
        return bytes.fromhex(compact)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "expected hexadecimal bytes such as 43 52 30 30"
        ) from exc


def _display_bytes(value: bytes) -> str:
    return "".join(
        chr(byte) if 0x20 <= byte <= 0x7E else f"\\x{byte:02X}"
        for byte in value
    )


def _connect(
    args: argparse.Namespace,
    *,
    traffic_path: Path | None = None,
    overwrite_traffic: bool = False,
) -> MaxFireClient:
    settings = SerialSettings(args.port, args.baud, args.timeout)
    recorder = None
    if traffic_path is not None:
        recorder = JsonlTrafficRecorder(
            traffic_path,
            metadata={
                "command": args.command,
                "port": settings.port,
                "baudrate": settings.baudrate,
                "timeout": settings.timeout,
                "serial_format": "8N1",
                "dtr": False,
                "rts": False,
                "control_line_evidence": (
                    "requested inactive before open; not measured pin states; "
                    "USB/driver open/close transitions remain possible"
                ),
                "flow_control": "none",
                "request_terminator": "none",
            },
            overwrite=overwrite_traffic,
        )
    try:
        transport = SerialTransport(settings)
    except BaseException:
        if recorder is not None:
            recorder.close()
        raise
    if recorder is not None:
        transport = RecordingTransport(transport, recorder)
    return MaxFireClient(transport)


def _print_identity(identity: StoveIdentity, *, as_json: bool) -> None:
    document = identity.to_dict()
    if as_json:
        print(json.dumps(document, indent=2, sort_keys=True))
        return
    print(f"Firmware: {identity.firmware_version}")
    print(f"Data format: {identity.data_format:02X}")
    for register, value in document["registers"].items():
        print(f"{register}={value}")
    print("Static pairing recognized: " + ("yes" if identity.recognized else "no"))
    print(f"OpenMaxFire support: {identity.support.status.value}")


def _require_supported_controller(
    client: MaxFireClient,
    *,
    request_delay: float,
) -> StoveIdentity:
    """Read identity before a typed or state-changing workflow."""

    identity = client.identify(request_delay=request_delay)
    require_supported_profile(identity)
    return identity


def _run_ports(args: argparse.Namespace) -> int:
    ports = list_serial_ports()
    if args.json:
        print(json.dumps([port.to_dict() for port in ports], indent=2, sort_keys=True))
        return 0
    if not ports:
        print("No serial ports found.")
        return 0
    for port in ports:
        details = [port.description or "serial port"]
        if port.usb_id:
            details.append(f"USB {port.usb_id}")
        if port.serial_number:
            details.append(f"serial={port.serial_number}")
        if port.manufacturer:
            details.append(f"manufacturer={port.manufacturer}")
        if port.product and port.product != port.description:
            details.append(f"product={port.product}")
        if port.location:
            details.append(f"location={port.location}")
        print(f"{port.device}: " + " | ".join(details))
    return 0


def _run_replay(args: argparse.Namespace) -> int:
    result = replay_capture(args.input, stale_after=args.stale_after)
    now_ns = result.last_monotonic_ns if result.last_monotonic_ns is not None else 0
    snapshot = result.state.snapshot(now_monotonic_ns=now_ns, source="replay")
    snapshot["replay"] = {
        "input": str(args.input),
        "session_metadata": dict(result.session_metadata),
        "traffic_events": result.traffic_events,
        "rx_chunks": result.rx_chunks,
        "rx_bytes": result.rx_bytes,
        "parsed_frames": result.parsed_frames,
        "has_monotonic_time": result.last_monotonic_ns is not None,
        "malformed_lines": result.malformed_lines,
        "trailing_hex": result.trailing_bytes.hex(" ").upper(),
    }
    if args.output is not None:
        save_json_document(snapshot, args.output, overwrite=args.overwrite)
    if args.json:
        print(json.dumps(snapshot, sort_keys=True))
    else:
        print(format_monitor_summary(snapshot))
        print(
            f"Replay: frames={result.parsed_frames} malformed={result.malformed_lines} "
            f"rx-bytes={result.rx_bytes} trailing={len(result.trailing_bytes)}"
        )
        if args.output is not None:
            print(f"Saved final replay snapshot: {args.output}")
    return 0


def _run_monitor(client: MaxFireClient, args: argparse.Namespace) -> int:
    identity = _require_supported_controller(client, request_delay=args.request_delay)
    state = MonitorState(stale_after=args.stale_after, profile=identity.profile)
    client.on_stream_gap = state.discard_incomplete_pairs
    recorder = None
    if args.output is not None:
        recorder = JsonlMonitorRecorder(
            args.output,
            metadata={
                "command": "monitor",
                "port": args.port,
                "baudrate": args.baud,
                "controller_identity": identity.to_dict(),
                "request_delay": args.request_delay,
                "poll_registers": [f"CR{address:02X}" for address in MONITOR_REGISTERS],
                "read_only": True,
            },
            overwrite=args.overwrite,
        )

    deadline = time.monotonic() + args.duration if args.duration else None
    cycles = 0
    total_timeouts = 0
    try:
        while True:
            cycle_timeouts = 0
            for index, address in enumerate(MONITOR_REGISTERS):
                try:
                    client.query_register(address, on_frame=state.observe)
                except TimeoutError:
                    cycle_timeouts += 1
                    total_timeouts += 1
                if deadline is not None and time.monotonic() >= deadline:
                    break
                if args.request_delay and index + 1 < len(MONITOR_REGISTERS):
                    time.sleep(args.request_delay)

            cycles += 1
            snapshot = state.snapshot(source="live")
            snapshot["poll"] = {
                "cycle": cycles,
                "cycle_timeouts": cycle_timeouts,
                "total_timeouts": total_timeouts,
                "registers": [f"CR{address:02X}" for address in MONITOR_REGISTERS],
                "read_only": True,
            }
            if args.json:
                print(json.dumps(snapshot, sort_keys=True), flush=True)
            else:
                print(format_monitor_summary(snapshot), flush=True)
            if recorder is not None:
                recorder.record(snapshot)

            if args.cycles is not None and cycles >= args.cycles:
                break
            if deadline is not None and time.monotonic() >= deadline:
                break
    finally:
        if recorder is not None:
            recorder.close()
    return 0


def _run_flash_plan(args: argparse.Namespace, image: FirmwareImage) -> int:
    if args.current_profile is None:
        print("flash --plan-only requires --current-profile", file=sys.stderr)
        return 2
    approved = approve_live_firmware(image)
    profile = PROFILES_BY_KEY[args.current_profile]
    plan = build_loader_plan(image, profile, authenticated_simulator_plan=True)
    migration = approved.target_profile.data_format != profile.data_format
    calibration = approved.firmware_version != profile.firmware_version
    downgrade = tuple(map(int, approved.firmware_version.split("."))) < tuple(
        map(int, profile.firmware_version.split("."))
    )
    validate_live_transition(profile.firmware_version, approved.firmware_version)
    document = {
        "schema": "openmaxfire.live-flash-plan.v2",
        "approved_firmware": approved.to_dict(),
        "current_profile": profile.to_dict(),
        "data_format_migration_required": migration,
        "calibration_required": calibration,
        "downgrade": downgrade,
        "execution_mode": "offline_authenticated_plan",
        "physical_e3_enabled": False,
        "safety_boundary": (
            "this generic command is planning only and authorizes no physical "
            "traffic; only the separate P0 manual-reset commands can enter their "
            "fixture-specific qualification path"
        ),
        "loader_plan": plan.to_dict(),
    }
    print(json.dumps(document, indent=None if args.json else 2, sort_keys=True))
    return 0


def _run_flash(args: argparse.Namespace) -> int:
    """Authenticate an offline plan; reject physical execution before file I/O."""

    if not args.plan_only:
        print(_LIVE_E3_CLI_DISABLED_MESSAGE, file=sys.stderr)
        return 4
    if args.traffic_log is not None:
        print("--traffic-log is not used with --plan-only", file=sys.stderr)
        return 2
    image = FirmwareImage.load(args.image)
    return _run_flash_plan(args, image)


def _manual_flash_interlocks(args: argparse.Namespace) -> FlashSafetyInterlocks:
    return FlashSafetyInterlocks(
        cold_expendable_bench_target=args.confirm_cold_expendable_bench_target,
        igniters_physically_unplugged=args.confirm_igniters_unplugged,
        actuator_loads_physically_unplugged=args.confirm_actuator_loads_unplugged,
        verified_isolated_j3_wiring=args.confirm_isolated_j3_wiring,
        j3_pin3_voltage=args.j3_pin3_voltage,
        ftdi_vcc_host_side_only=args.confirm_ftdi_vcc_host_side_only,
        ftdi_control_wires_disconnected=(
            args.confirm_ftdi_control_wires_disconnected
        ),
        host_target_grounds_isolated=args.confirm_host_target_grounds_isolated,
        manual_reset_method_ready=args.confirm_manual_reset_ready,
        pickit_disconnected=args.confirm_pickit_disconnected,
        pickit_recovery_tested_on_spare=(
            args.confirm_pickit_recovery_tested_on_spare
        ),
        computer_power_stable=args.confirm_computer_power_stable,
        target_power_stable_during_write=(
            args.confirm_target_power_stable_during_write
        ),
        calibration_plan_ready=args.confirm_calibration_plan,
    )


def _manual_flash_settings(args: argparse.Namespace) -> ManualFlashSettings:
    if not args.port or args.baud is None:
        raise ValueError("--port and --baud are required")
    if args.traffic_log is not None:
        raise ValueError(
            "manual-reset workflows create their own session traffic logs; "
            "do not pass --traffic-log"
        )
    policy = LiveLoaderPolicy(
        identify_attempts=args.loader_identify_attempts,
        identify_retry_delay=args.loader_identify_retry_delay,
        retry_delay=args.retry_delay,
        probe_timeout=args.loader_probe_timeout,
        post_identify_settle_delay=args.loader_settle_delay,
        response_timeout=args.loader_response_timeout,
    )
    return ManualFlashSettings(
        port=args.port,
        current_baudrate=args.baud,
        cable_id=args.cable_id,
        session_dir=args.session_dir,
        interlocks=_manual_flash_interlocks(args),
        timeout=args.timeout,
        request_delay=args.request_delay,
        handoff_delay=args.handoff_delay,
        application_ready_timeout=args.application_ready_timeout,
        loader_policy=policy,
    )


def _run_manual_loader_command(args: argparse.Namespace) -> int:
    settings = _manual_flash_settings(args)
    if args.command == "loader-rehearsal":
        outcome = run_manual_reset_rehearsals(
            args.image,
            settings,
            cycles=args.cycles,
        )
        print(outcome.message)
        print(f"Session: {outcome.session_dir}")
        print(f"Qualification: {outcome.session_dir / 'qualification.json'}")
        return outcome.exit_code
    if args.command == "bench-flash":
        outcome = run_manual_reset_flash(
            args.image,
            args.qualification,
            settings,
        )
        print(outcome.message)
        print(f"Session: {outcome.session_dir}")
        return outcome.exit_code
    raise AssertionError(args.command)


def _add_manual_loader_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("image", type=Path, help="exact preserved Downloader HEX image")
    parser.add_argument(
        "--session-dir",
        required=True,
        type=Path,
        help="new directory for immutable preflight, traffic, and result evidence",
    )
    parser.add_argument(
        "--cable-id",
        required=True,
        help="stable label for this exact as-built ADuM1201 cable",
    )
    parser.add_argument("--loader-identify-attempts", type=_positive_int, default=1500)
    parser.add_argument(
        "--loader-identify-retry-delay",
        type=_nonnegative_float,
        default=0.0,
    )
    parser.add_argument("--loader-probe-timeout", type=_positive_float, default=0.020)
    parser.add_argument("--loader-response-timeout", type=_positive_float, default=0.50)
    parser.add_argument("--loader-settle-delay", type=_nonnegative_float, default=0.0)
    parser.add_argument("--retry-delay", type=_nonnegative_float, default=0.020)
    parser.add_argument("--handoff-delay", type=_nonnegative_float, default=0.75)
    parser.add_argument(
        "--application-ready-timeout",
        type=_positive_float,
        default=30.0,
    )
    parser.add_argument("--confirm-cold-expendable-bench-target", action="store_true")
    parser.add_argument("--confirm-igniters-unplugged", action="store_true")
    parser.add_argument("--confirm-actuator-loads-unplugged", action="store_true")
    parser.add_argument("--confirm-isolated-j3-wiring", action="store_true")
    parser.add_argument(
        "--j3-pin3-voltage",
        required=True,
        type=float,
        help="fresh measured J3-3 to J3-4 voltage; must be 4.75-5.25 V",
    )
    parser.add_argument("--confirm-ftdi-vcc-host-side-only", action="store_true")
    parser.add_argument(
        "--confirm-ftdi-control-wires-disconnected",
        action="store_true",
        help="confirm green RTS# and brown CTS# are disconnected and insulated",
    )
    parser.add_argument("--confirm-host-target-grounds-isolated", action="store_true")
    parser.add_argument("--confirm-manual-reset-ready", action="store_true")
    parser.add_argument("--confirm-pickit-disconnected", action="store_true")
    parser.add_argument(
        "--confirm-pickit-recovery-tested-on-spare",
        action="store_true",
    )
    parser.add_argument("--confirm-computer-power-stable", action="store_true")
    parser.add_argument(
        "--confirm-target-power-stable-during-write",
        action="store_true",
    )
    parser.add_argument("--confirm-calibration-plan", action="store_true")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="maxfirectl",
        description="Cross-platform OpenMaxFire service/protocol utility",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=CLI_NOTICES,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--port",
        help="serial port, e.g. COM3, /dev/ttyUSB0, or /dev/cu.usbserial-*",
    )
    parser.add_argument(
        "--baud",
        type=int,
        choices=(9600, 19200),
        help=(
            "required for live I/O: 9600 for live 2.02 and preserved 2.06; "
            "19200 intended for 2.70/2.71"
        ),
    )
    parser.add_argument(
        "--timeout",
        type=_positive_float,
        default=0.35,
        help="serial read/write timeout in seconds",
    )
    parser.add_argument(
        "--request-delay",
        type=_nonnegative_float,
        default=0.10,
        help="delay between multi-register read requests in seconds (default: 0.10)",
    )
    parser.add_argument(
        "--traffic-log",
        type=Path,
        help="record exact TX/RX chunks and timing as JSON Lines",
    )
    parser.add_argument(
        "--overwrite-traffic-log",
        action="store_true",
        help="replace an existing --traffic-log instead of refusing",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    ports = sub.add_parser("ports", help="list serial ports without opening them")
    ports.add_argument("--json", action="store_true", help="emit machine-readable JSON")

    encode = sub.add_parser(
        "encode", help="show a reconstructed J3 command without transmitting it"
    )
    encode_sub = encode.add_subparsers(dest="encode_command", required=True)
    encode_read = encode_sub.add_parser("read")
    encode_read.add_argument("address", type=_byte_auto)
    encode_read.add_argument("--unit", choices=("A", "C", "D"), default="C")
    encode_write = encode_sub.add_parser("write")
    encode_write.add_argument("address", type=_byte_auto)
    encode_write.add_argument("value", type=_byte_auto)
    encode_write.add_argument("--unit", choices=("A", "C", "D"), default="C")
    encode_button = encode_sub.add_parser("button")
    encode_button.add_argument(
        "button", choices=[button.name.lower() for button in RemoteButton]
    )

    capture = sub.add_parser(
        "capture",
        help="receive only for a bounded time and write a timestamped JSONL transcript",
    )
    capture.add_argument("--duration", type=_positive_float, default=10.0)
    capture.add_argument("--output", required=True, type=Path)
    capture.add_argument("--overwrite", action="store_true")
    _add_live_ack(capture)

    read = sub.add_parser("read", help="read and display one controller or EEPROM byte")
    read.add_argument("address", type=_byte_auto)
    read.add_argument("--unit", choices=("A", "C", "D"), default="C")
    _add_live_ack(read)

    write = sub.add_parser(
        "write", help="write one A/C/D byte, optionally followed by a fresh readback"
    )
    write.add_argument("address", type=_byte_auto)
    write.add_argument("value", type=_byte_auto)
    write.add_argument("--unit", choices=("A", "C", "D"), default="C")
    write.add_argument(
        "--verify",
        action="store_true",
        help="read the same address after writing and require an equal byte",
    )
    write.add_argument(
        "--settle-delay",
        type=_nonnegative_float,
        default=0.10,
        help="delay before --verify readback in seconds (default: 0.10)",
    )
    _add_live_ack(write, writes=True)
    _add_state_change_ack(write)

    raw = sub.add_parser(
        "raw",
        help="transmit one exact A/C/D request and capture an uninterpreted response",
    )
    raw_payload = raw.add_mutually_exclusive_group(required=True)
    raw_payload.add_argument(
        "--ascii", help="one complete A/C/D request; no terminator is added"
    )
    raw_payload.add_argument(
        "--hex", dest="raw_hex", type=_raw_hex, help="one complete A/C/D request as hex"
    )
    raw.add_argument(
        "--read-for",
        type=_nonnegative_float,
        default=1.0,
        help="raw receive window after transmission; zero sends only (default: 1.0)",
    )
    raw.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    _add_live_ack(raw, writes=True)
    _add_state_change_ack(raw)

    transaction = sub.add_parser(
        "transaction", help="validate or execute a fail-fast JSON A/C/D transaction"
    )
    transaction.add_argument("input", type=Path)
    transaction.add_argument(
        "--dry-run",
        action="store_true",
        help="validate and print the canonical plan without opening a serial port",
    )
    transaction.add_argument("--json", action="store_true", help="emit compact JSON")
    _add_live_ack(transaction, writes=True)
    _add_state_change_ack(transaction)

    identify = sub.add_parser(
        "identify", help="read CR00, CR08, and CR0B-CR0E without issuing writes"
    )
    identify.add_argument("--json", action="store_true")
    _add_live_ack(identify)

    backup = sub.add_parser(
        "backup", help="identify and save a complete read-only AR00-ARFF JSON backup"
    )
    backup.add_argument("--output", required=True, type=Path)
    backup.add_argument("--overwrite", action="store_true")
    _add_live_ack(backup)

    monitor = sub.add_parser(
        "monitor",
        help="poll CR00-CR0E, retain interleaved telemetry, and emit snapshots",
    )
    monitor.add_argument(
        "--duration",
        type=_nonnegative_float,
        default=0.0,
        help="stop after this many seconds; zero means run until interrupted",
    )
    monitor.add_argument("--cycles", type=_positive_int)
    monitor.add_argument("--stale-after", type=_positive_float, default=10.0)
    monitor.add_argument("--output", type=Path, help="write snapshots as JSON Lines")
    monitor.add_argument("--overwrite", action="store_true")
    monitor.add_argument("--json", action="store_true", help="emit snapshots as JSON Lines")
    _add_live_ack(monitor)

    replay = sub.add_parser(
        "replay", help="reconstruct monitor state from a serial-capture JSONL file"
    )
    replay.add_argument("input", type=Path)
    replay.add_argument("--stale-after", type=_positive_float, default=10.0)
    replay.add_argument("--output", type=Path, help="save the final snapshot as JSON")
    replay.add_argument("--overwrite", action="store_true")
    replay.add_argument("--json", action="store_true", help="emit the final snapshot as JSON")

    button = sub.add_parser(
        "button", help="transmit a reconstructed remote front-panel command"
    )
    button.add_argument("button", choices=[item.name.lower() for item in RemoteButton])
    _add_live_ack(button, writes=True)
    _add_state_change_ack(button)

    flash = sub.add_parser(
        "flash",
        help="authenticate a J3 firmware plan offline",
        description=(
            "Authenticate a J3 firmware plan offline. This generic command has no "
            "physical mode. The separate loader-rehearsal and bench-flash commands "
            "are restricted to the documented target-powered ADuM1201/manual-reset "
            "P0 cable on safely powered spare hardware."
        ),
    )
    flash.add_argument(
        "image", type=Path, help="exact preserved factory Downloader HEX image"
    )
    flash.add_argument(
        "--plan-only",
        action="store_true",
        help="authenticate and print the plan without opening a serial port",
    )
    flash.add_argument(
        "--current-profile",
        choices=tuple(PROFILES_BY_KEY),
        help="current controller profile; required for --plan-only",
    )
    flash.add_argument("--json", action="store_true", help="emit compact JSON")

    rehearsal = sub.add_parser(
        "loader-rehearsal",
        help="run manual-reset EA/EB then ED/E4 cycles with E3 structurally disabled",
        description=(
            "Experimental cold-bench test for the target-powered ADuM1201 cable. "
            "The serial handle remains open and the operator resets the target "
            "manually. This command can transmit only EA and ED loader requests."
        ),
    )
    _add_manual_loader_arguments(rehearsal)
    rehearsal.add_argument(
        "--cycles",
        type=_positive_int,
        default=1,
        help="number of diagnostic cycles (default: 1, maximum: 500)",
    )

    bench_flash = sub.add_parser(
        "bench-flash",
        help="rehearse once, then program an expendable bench controller",
        description=(
            "Experimental, attended J3 programming path for the exact target-powered "
            "ADuM1201/manual-reset cable. Runs one fresh zero-write rehearsal, "
            "verifies the controller's return, preserves a recovery bundle and "
            "arms a recovery marker before E3. No prior rehearsal is required."
        ),
    )
    _add_manual_loader_arguments(bench_flash)
    bench_flash.add_argument(
        "--qualification",
        type=Path,
        help="optionally check prior qualification.json and its logs in addition to the fresh rehearsal",
    )

    return parser


def _validate_live_args(
    args: argparse.Namespace,
    *,
    transaction_plan: TransactionPlan | None = None,
) -> int | None:
    if args.command not in LIVE_COMMANDS:
        return None
    if args.command == "transaction" and args.dry_run:
        return None
    if not args.port or args.baud is None:
        print("--port and --baud are required for live I/O", file=sys.stderr)
        return 2
    if not args.i_understand_unverified_io:
        print(
            "Refusing live I/O: J3 ground/TX/RX and 9,600-baud reads are live-validated "
            "on serial 5215. J3-3 measured 4.95 V on the P0 target, but its current "
            "margin, power ramps, broader loaded operation, and most writes remain "
            "unresolved. Pass --i-understand-unverified-io only after reading "
            "SAFETY.md.",
            file=sys.stderr,
        )
        return 3
    needs_state_ack = args.command in ("write", "raw", "button") or (
        args.command == "transaction"
        and transaction_plan is not None
        and transaction_plan.has_writes
    )
    if needs_state_ack and not args.i_understand_this_can_change_stove_state:
        print(
            "Refusing state-changing traffic: pass "
            "--i-understand-this-can-change-stove-state after reviewing the exact bytes.",
            file=sys.stderr,
        )
        return 3
    if args.command == "capture" and args.traffic_log is not None:
        print("capture uses --output; do not also pass --traffic-log", file=sys.stderr)
        return 2
    if (
        args.command == "monitor"
        and args.output is not None
        and args.traffic_log is not None
        and args.output.resolve() == args.traffic_log.resolve()
    ):
        print("monitor --output and --traffic-log must be different files", file=sys.stderr)
        return 2
    return None


def _prepare_transaction(args: argparse.Namespace) -> tuple[TransactionPlan | None, int | None]:
    if args.command != "transaction":
        return None, None
    try:
        plan = load_transaction_plan(args.input)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"OpenMaxFire error: {exc}", file=sys.stderr)
        return None, 4
    if not args.dry_run:
        return plan, None
    if args.traffic_log is not None:
        print("--traffic-log cannot be used with transaction --dry-run", file=sys.stderr)
        return None, 2
    print(json.dumps(plan.to_dict(), indent=None if args.json else 2, sort_keys=True))
    return None, 0


def _prepare_raw_payload(args: argparse.Namespace) -> tuple[bytes | None, int | None]:
    if args.command != "raw":
        return None, None
    if args.ascii is not None:
        try:
            payload = args.ascii.encode("ascii")
        except UnicodeEncodeError:
            print("OpenMaxFire error: --ascii must contain only ASCII", file=sys.stderr)
            return None, 4
        if not payload:
            print("OpenMaxFire error: raw ASCII payload cannot be empty", file=sys.stderr)
            return None, 4
    else:
        payload = args.raw_hex
    try:
        validate_generic_raw_payload(payload)
    except (SafetyInterlockError, ValueError) as exc:
        print(f"OpenMaxFire error: {exc}", file=sys.stderr)
        return None, 4
    return payload, None


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "ports":
        return _run_ports(args)
    if args.command == "encode":
        if args.encode_command == "read":
            payload = encode_read_register(args.address, unit=args.unit)
        elif args.encode_command == "write":
            payload = encode_write_register(args.address, args.value, unit=args.unit)
        else:
            payload = encode_remote_button(RemoteButton[args.button.upper()])
        print(payload.decode("ascii"))
        return 0
    if args.command == "replay":
        try:
            return _run_replay(args)
        except FileExistsError as exc:
            print(f"Refusing to replace existing file: {exc.filename}", file=sys.stderr)
            return 4
        except (OSError, ProtocolError, ValueError) as exc:
            print(f"OpenMaxFire error: {exc}", file=sys.stderr)
            return 4
    if args.command == "flash":
        try:
            return _run_flash(args)
        except UnsupportedControllerError as exc:
            print(f"OpenMaxFire compatibility error: {exc}", file=sys.stderr)
            return 6
        except (OpenMaxFireError, OSError, ProtocolError, ValueError) as exc:
            print(f"OpenMaxFire error: {exc}", file=sys.stderr)
            return 4
    if args.command in ("loader-rehearsal", "bench-flash"):
        try:
            return _run_manual_loader_command(args)
        except FileExistsError as exc:
            print(f"Refusing to replace existing path: {exc.filename}", file=sys.stderr)
            return 4
        except UnsupportedControllerError as exc:
            print(f"OpenMaxFire compatibility error: {exc}", file=sys.stderr)
            return 6
        except (OpenMaxFireError, OSError, ProtocolError, ValueError) as exc:
            print(f"OpenMaxFire error: {exc}", file=sys.stderr)
            return 4
        except KeyboardInterrupt:
            print("Interrupted.", file=sys.stderr)
            return 130

    transaction_plan, early_result = _prepare_transaction(args)
    if early_result is not None:
        return early_result
    raw_payload, early_result = _prepare_raw_payload(args)
    if early_result is not None:
        return early_result

    if args.command == "write":
        write_payload = encode_write_register(args.address, args.value, unit=args.unit)
        if contains_loader_traffic(write_payload):
            print(
                "OpenMaxFire error: the CW0F reset/loader register family is forbidden "
                "through generic register writes, including CW0FC4",
                file=sys.stderr,
            )
            return 4

    error_code = _validate_live_args(args, transaction_plan=transaction_plan)
    if error_code is not None:
        return error_code

    traffic_path = args.output if args.command == "capture" else args.traffic_log
    overwrite_traffic = (
        args.overwrite if args.command == "capture" else args.overwrite_traffic_log
    )
    client: MaxFireClient | None = None
    try:
        client = _connect(
            args,
            traffic_path=traffic_path,
            overwrite_traffic=overwrite_traffic,
        )
        if args.command == "capture":
            captured = client.capture_receive_only(args.duration)
            print(f"Captured {len(captured)} bytes in {args.duration:g} seconds: {args.output}")
        elif args.command == "read":
            response = client.query_register(args.address, unit=args.unit)
            print(
                f"{args.unit}R{args.address:02X}=0x{response.value:02X} "
                f"raw={response.raw.decode('ascii')}"
            )
        elif args.command == "write":
            _require_supported_controller(client, request_delay=args.request_delay)
            if args.verify:
                receipt = client.write_register_verified(
                    args.address,
                    args.value,
                    unit=args.unit,
                    settle_delay=args.settle_delay,
                )
                readback = receipt.response.decode("ascii") if receipt.response else "none"
                print(
                    f"{receipt.request.decode('ascii')} readback={readback} "
                    f"verified={'yes' if receipt.verified else 'no'}"
                )
                if not receipt.verified:
                    return 5
            else:
                receipt = client.write_register(args.address, args.value, unit=args.unit)
                print(
                    f"{receipt.request.decode('ascii')} transmitted; "
                    "controller acceptance not verified"
                )
        elif args.command == "raw":
            assert raw_payload is not None
            if decode_register_request(raw_payload).opcode == "W":
                _require_supported_controller(client, request_delay=args.request_delay)
            receipt = client.exchange_raw(raw_payload, receive_duration=args.read_for)
            response = receipt.response or b""
            document = {
                "tx_ascii": _display_bytes(receipt.request),
                "tx_hex": receipt.request.hex(" ").upper(),
                "rx_ascii": _display_bytes(response),
                "rx_hex": response.hex(" ").upper(),
                "rx_byte_count": len(response),
                "verified": False,
            }
            if args.json:
                print(json.dumps(document, sort_keys=True))
            else:
                print(f"TX {document['tx_hex']}  {document['tx_ascii']}")
                print(f"RX {document['rx_hex'] or '(none)'}  {document['rx_ascii'] or '(none)'}")
                print("No acknowledgement or success semantics inferred.")
        elif args.command == "transaction":
            assert transaction_plan is not None
            if transaction_plan.has_writes:
                _require_supported_controller(client, request_delay=args.request_delay)
            document = execute_transaction(
                client, transaction_plan, allow_writes=transaction_plan.has_writes
            )
            print(json.dumps(document, indent=None if args.json else 2, sort_keys=True))
            if not document["success"]:
                return 5
        elif args.command == "identify":
            identity = client.identify(request_delay=args.request_delay)
            _print_identity(identity, as_json=args.json)
            if identity.support.status is not ControllerSupportStatus.SUPPORTED:
                print(
                    f"OpenMaxFire compatibility error: {identity.support.message}",
                    file=sys.stderr,
                )
                return 6
        elif args.command == "backup":
            identity = _require_supported_controller(
                client, request_delay=args.request_delay
            )
            if args.request_delay:
                time.sleep(args.request_delay)
            eeprom = client.read_eeprom(request_delay=args.request_delay)
            document = build_eeprom_backup(
                identity, eeprom, port=args.port, baudrate=args.baud
            )
            save_json_document(document, args.output, overwrite=args.overwrite)
            print(f"Saved complete read-only A00-AFF backup: {args.output}")
            print(
                "Stored/calculated checksum: "
                f"{document['checksum']['stored']}/{document['checksum']['calculated']} "
                f"match={document['checksum']['matches']}"
            )
        elif args.command == "monitor":
            return _run_monitor(client, args)
        elif args.command == "button":
            _require_supported_controller(client, request_delay=args.request_delay)
            receipt = client.remote_button(RemoteButton[args.button.upper()])
            print(receipt.request.decode("ascii"))
        else:
            raise AssertionError(args.command)
        return 0
    except FileExistsError as exc:
        print(f"Refusing to replace existing file: {exc.filename}", file=sys.stderr)
        return 4
    except UnsupportedControllerError as exc:
        print(f"OpenMaxFire compatibility error: {exc}", file=sys.stderr)
        return 6
    except (OpenMaxFireError, OSError, ProtocolError, TimeoutError, ValueError) as exc:
        print(f"OpenMaxFire error: {exc}", file=sys.stderr)
        return 4
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130
    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    raise SystemExit(main())
