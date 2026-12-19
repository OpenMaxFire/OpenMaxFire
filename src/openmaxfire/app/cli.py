"""Console and interactive clients of the same workspace used by the GUI."""

from __future__ import annotations

import argparse
import json
import math
import re
import shlex
import sys
import time
from pathlib import Path

from .._version import __version__
from ..backup import save_json_document
from ..compatibility import CLI_NOTICES
from ..errors import OpenMaxFireError
from .log_presets import log_presets
from .workspace import Workspace
from . import image_cli, service_cli


_PROFILES = ("2.02", "2.06", "2.70", "2.71")
_FUELS = {"corn": 0, "biomass-5": 1, "biomass-2": 2, "wheat": 2, "wood-lean": 3, "wood-rich": 4}
_FORMATS = ("csv", "json", "jsonl")
_PRESETS = ("essentials", "bixcheck", "flue", "fuel", "safety")
_PANEL = ("start", "stop", "heat", "up", "down")
_CHECKOUT_DEMOS = ("practice", "automatic", "simulate")
_FUEL_LEVEL = {"fan": "fan", "feed": "feed", "ash": "ash_increment"}
_PAIRINGS = ("Firmware 2.06 pairs with BixCheck 5.0.21, 2.70 with 5.5.00 and 2.71 with 5.5.01. "
             "2.02 has no paired host.")
_EXAMPLES = """Examples
  openmaxfire image inspect controller.hex
  openmaxfire image preview controller.hex --operation bootloader --loader omf11
  openmaxfire service setup-pickit --directory-path "/opt/microchip/mplabx/v6.20"
  openmaxfire desktop
  openmaxfire gui
  openmaxfire shell
  openmaxfire --simulate service backup
  openmaxfire --simulate service update --route j5 --operation bootloader --loader omf11
  openmaxfire --simulate heat 6
  openmaxfire --simulate fuel B --level 4
  openmaxfire --profile 2.71 diagnostics -o diagnostics.json
  openmaxfire --simulate watch --count 5 --interval 1 -o readings.csv
  openmaxfire --simulate checkout simulate --apply
  openmaxfire --port COM3 --baud 9600 --ack-live status

Each invocation starts fresh. Use shell to keep a session and its results.
Run openmaxfire COMMAND --help for command options."""
_SHELL_HELP = """Simulator examples
  simulator 2.06
  overview
  heat 6
  heat down
  stop
  start
  fuel B --level 4
  flue
  log start --fields observed_utc,current_heat_level,target_heat_level
  watch --count 3
  log stop
  log export -o readings.csv
  checkout read
  checkout report -o checks.json
  backup -o "before changes.json"
  edit fuel_a.fan.level_1=71 --apply
  restore "before changes.json" --apply
  service backup
  service plan --route j5 --operation bootloader --loader omf11

Export a stopped log before starting a new one or switching sessions.
Use help COMMAND for details and exit to close the session."""


class _UsageError(ValueError):
    pass


class _Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def error(self, message):
        raise _UsageError(f"{message}. Try '{self.prog} --help'.")


def _serial_options(parser):
    parser.add_argument("--baud", type=int, choices=(9600, 19200), help="serial speed, default auto")
    parser.add_argument("--ack-live", action="store_true", help="allow opening a real port for reads only")


def _log_options(parser):
    parser.add_argument("--format", choices=_FORMATS, type=str.lower,
                        help="log format, inferred from the watch filename or CSV by default")
    columns = parser.add_mutually_exclusive_group()
    columns.add_argument("--fields", metavar="NAME,NAME", help="ordered log columns, see 'fields'")
    columns.add_argument("--preset", choices=_PRESETS, help="bixcheck and flue need 2.06, 2.70 or 2.71")


def _review_options(parser):
    parser.add_argument("--source-sha256", help="require this baseline hash")


def _is_button(args):
    return args.command in _PANEL and (args.command != "heat" or args.target is not None)


def _parser(shell=False):
    parser = _Parser(
        prog="openmaxfire",
        description="OpenMaxFire  |  MaxFire 110 / 115\n"
                    "Use image for offline HEX files without MPLAB or hardware.\n"
                    "Starts disconnected. Use --simulate for offline practice.\n"
                    "Ordinary serial connections are read-only. Use service for backup and flashing.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(_SHELL_HELP if shell else _EXAMPLES) + "\n\n" + CLI_NOTICES,
    )
    parser.add_argument("--json", action="store_true", help="print machine-readable results")
    parser.add_argument("--version", action="version", version=f"OpenMaxFire {__version__}")
    if not shell:
        source = parser.add_mutually_exclusive_group()
        source.add_argument("--simulate", action="store_true", help="start the 2.06 simulator without probing ports")
        source.add_argument("--profile", choices=_PROFILES, help="explicitly simulate a firmware version")
        source.add_argument("--port", metavar="DEVICE", help="serial device, requires --ack-live")
        source.add_argument("--auto-connect", action="store_true",
                            help="try a single FTDI J3 adapter for read-only monitoring, requires --ack-live")
        _serial_options(parser)
        parser.add_argument("--directory", type=Path, help="workspace folder for generated files")
    commands = parser.add_subparsers(dest="command", title="commands", metavar="COMMAND")
    parser.set_defaults(command="overview", fahrenheit=False, brief=False, raw=False, output=None)

    def add(name, summary, *, aliases=(), output=None, apply=False):
        p = commands.add_parser(name, aliases=aliases, help=summary, description=summary)
        p.set_defaults(command=name)
        p.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                       help="print machine-readable results")
        if output:
            p.add_argument("-o", "--output", type=Path, metavar="FILE",
                           help=f"save {output} to a new file, never overwrite")
        if apply:
            p.add_argument("--apply", action="store_true", help="explicitly authorize this simulator change")
        return p

    p = add("overview", "Show the stove, heat, fuel, thermostat, door and ash status",
            aliases=("dashboard", "monitor"), output="snapshot JSON")
    p.add_argument("--fahrenheit", "-F", action="store_true", help="show board temperature in Fahrenheit")
    for name, description in (
        ("start", "Turn the simulator on"),
        ("stop", "Shut the simulator down"),
        ("heat", "Show heat, select 1 to 8, or step up or down in the simulator"),
        ("up", "Increase simulated heat by one level"),
        ("down", "Decrease simulated heat by one level"),
    ):
        p = add(name, description, aliases={"start": ("on",), "stop": ("off",)}.get(name, ()),
                output="the result or preview as JSON")
        if name == "heat":
            p.add_argument("target", nargs="?", type=str.lower, metavar="LEVEL",
                           choices=(*map(str, range(1, 9)), "up", "down"),
                           help="1 to 8, up or down. Leave blank to read current and selected heat.")
        p.add_argument("--preview", action="store_true", help="show the planned steps without applying them")
    p = add("fuel", "See or adjust one fuel bank. Use demo --fuel to move the simulated switch.",
            output="fuel values or review as JSON", apply=True)
    p.add_argument("bank", type=str.upper, choices=("A", "B"))
    p.add_argument("--level", type=int, choices=range(1, 9), help="one heat level for fan, feed or ash")
    p.add_argument("--fan", type=int, help="exhaust fan calibration for this level")
    p.add_argument("--feed", type=int, help="feed calibration for this level")
    p.add_argument("--ash", type=int, help="ash counter increment per feed for this level")
    p.add_argument("--thermostat", type=int, choices=range(9), help="thermostat heat setting, 2.70 and 2.71")
    _review_options(p)
    p.epilog = "Try fuel B --level 3 --feed 100. Changes are previews unless you specify --apply."
    p = add("demo", "See or change simulated switches and trim knobs")
    p.add_argument("--fuel", choices=("A", "B"), type=str.upper, help="move the simulated fuel switch")
    p.add_argument("--thermostat", choices=("demand", "idle"))
    p.add_argument("--door", choices=("open", "closed"))
    p.add_argument("--drawer", choices=("open", "closed"))
    for knob in ("fan", "feed"):
        p.add_argument(f"--{knob}-trim", type=int, help="simulated raw knob position, 0 to 255, center 128")

    if shell:
        p = add("simulator", "Start a fresh simulator session")
        p.add_argument("profile", choices=_PROFILES, nargs="?", default="2.06")
        p = add("connect", "Open a real device for reads only")
        p.add_argument("port", metavar="DEVICE")
        _serial_options(p)
        add("disconnect", "Close the current session")
        p = add("log", "Record selected fields when polling in this shell", output="the exported log")
        p.add_argument("operation", choices=("start", "status", "pause", "hold", "resume", "stop", "export"),
                       nargs="?", default="status")
        _log_options(p)
    else:
        p = add("desktop", "Open the native desktop window with Tk", aliases=("tk",))
        p.epilog = ("Requires Python with Tk 8.6 or newer. Use --profile before desktop to choose "
                    "a simulator, for example openmaxfire --profile 2.71 desktop.")
        p = add("gui", "Open the local browser interface")
        p.add_argument("--listen-port", type=int, default=0, help="local HTTP port, default automatic")
        p.add_argument("--no-browser", action="store_true", help="print the address without opening it")
        add("shell", "Keep one session for multiple commands and logging")
        for name in ("desktop", "gui", "shell"):
            commands.choices[name].add_argument("--simulate", action="store_true", default=argparse.SUPPRESS,
                                               help="start a simulator session")

    image_cli.configure(add("image", "Inspect, preserve, build and compare PIC images offline"), _PROFILES,
                        shell=shell)
    service_cli.configure(add("service", "Back up, inspect and program controller firmware"), _PROFILES)
    add("ports", "List serial devices without probing")
    add("info", "Show connection, features and simulator profiles")
    p = add("status", "Poll once for state, heat, sensors and alarms", aliases=("telemetry",),
            output="snapshot JSON")
    detail = p.add_mutually_exclusive_group()
    detail.add_argument("--brief", action="store_true", help="show only the headline readings")
    detail.add_argument("--raw", action="store_true", help="include each individual raw address")
    p = add("watch", "Poll until Ctrl+C or the requested count. With --json, emit one object per poll.",
            output="a telemetry log")
    p.add_argument("--count", type=int, help="positive number of samples")
    p.add_argument("--interval", type=float, default=1, help="seconds between polls, default 1")
    _log_options(p)
    add("alarms", "Poll and list observed alarm changes")
    p = add("flue", "Check blocked-flue warnings, shutdown and temperature history", output="flue readings as JSON")
    p.epilog = _PAIRINGS + " Recent sample and lean burn information are available on 2.71."
    p = add("fields", "Show selectable log columns")
    p.add_argument("filter", nargs="?", help="find columns containing this text")
    p.add_argument("--all", action="store_true", help="include individual raw addresses and sample times")
    p.add_argument("--preset", choices=_PRESETS, help="list the columns in a preset")
    add("diagnostics", "Read identity, settings, checksums and sensors", output="diagnostics JSON")
    add("check-patch", "Check for the OpenMaxFire firmware patch using read-only queries CRF0 and CRF1")
    p = add("read", "Read one named register, for example CR02, A40 or DR01")
    p.add_argument("register")
    add("audit", "Summarize session traffic or save a replayable capture", output="traffic JSONL")
    p = add("replay", "Inspect a raw traffic JSONL capture offline", output="replay summary JSON")
    p.add_argument("file", type=Path)
    p = add("review", "Plot a saved BixCheck or OpenMaxFire log in the terminal", output="summary JSON")
    p.add_argument("file", type=Path)
    p.add_argument("--field", help="numeric column, default chosen from the recording")

    p = add("control", "Preview or run simulated front-panel controls", apply=True)
    p.add_argument("button", choices=("on", "off", "up", "down", "level"))
    p.add_argument("level", type=int, choices=range(1, 9), nargs="?", help="target for 'control level'")
    p = add("checkout", "Review, record or simulate the 45 factory checks", output="a report in JSON or print text",
            apply=True)
    p.add_argument("mode", choices=("list", "guide", "prepare", "read", "manual", *_CHECKOUT_DEMOS,
                                    "report", "print", "reset"), default="list", nargs="?",
                   help="guide suggests the next step, prepare runs 1-3, practice demonstrates one of 4-37, "
                        "automatic demonstrates 38-45 and simulate runs all. Demonstrations require --apply.")
    p.epilog = _PAIRINGS + " All synthetic results are labeled. Use shell to keep test results between commands."
    p.add_argument("number", type=int, nargs="?", help="one test, 1 through 45")
    p.add_argument("--operator", help="name or operator ID")
    p.add_argument("--note", help="observation notes")
    observations = p.add_mutually_exclusive_group()
    observations.add_argument("--observed", choices=("yes", "no"), help="operator observation")
    observations.add_argument("--observations", help="JSON observation object or @FILE")

    p = add("settings", "Read settings, checksums, field units and limits", aliases=("readback",),
            output="settings JSON")
    p.add_argument("--bank", type=str.upper, choices=("A", "B"))
    p.add_argument("--filter", help="find setting names containing this text")
    p.epilog = _PAIRINGS + " Lean burn and trim mode options require 2.70 or 2.71."
    add("backup", "Save a full, restorable configuration", output="backup JSON")
    p = add("checksum", "Review a checksum repair. Verify the original settings independently first.",
            output="checksum review JSON", apply=True)
    _review_options(p)
    p = add("edit", "Preview changes such as fuel_a.fan.level_1=71", apply=True)
    p.add_argument("edits", nargs="+", metavar="FIELD=VALUE", help="integer or true/false")
    _review_options(p)
    p = add("restore", "Compare a full backup or restore it in simulation", apply=True)
    p.add_argument("file", type=Path)
    p.add_argument("--recover", action="store_true", help="request interrupted recovery validation")
    _review_options(p)
    p = add("report", "Display a BixCheck report or compare an existing one", output="current report text")
    p.epilog = _PAIRINGS + " Use backup for full images on all firmware versions."
    p.add_argument("file", type=Path, nargs="?", help="BixCheck text report to compare")
    p = add("calibration", "Calculate fuel presets or preview identity fields", aliases=("quickcal",),
            output="calibration JSON", apply=True)
    p.add_argument("--bank", choices=("A", "B", "both"), type=lambda s: s.upper() if len(s) == 1 else s.lower(),
                   help="review selected bank settings, required to apply a preset")
    _review_options(p)
    p.epilog = (_PAIRINGS + " Wheat is available on 2.71. Biomass-2 is available on 2.06 and 2.70. "
                "Identity fields and the beveled wheel are preview only.")
    p.add_argument("--model", choices=("115", "110"), default="115")
    p.add_argument("--altitude", choices=("low", "medium", "high"), default="low")
    p.add_argument("--fan", choices=("high", "regular"), help="default follows model")
    p.add_argument("--wheel", choices=("regular", "beveled"), default="regular", help="beveled is experimental")
    p.add_argument("--fuel-a", choices=_FUELS, default="corn")
    p.add_argument("--fuel-b", choices=_FUELS, default="wood-rich")
    p.add_argument("--date", metavar="MMDDYYYY", help="preview identity and rehearse setup on a disposable "
                   "copy with the simulator and regular wheel")
    p.add_argument("--serial", help="preview serial text, requires --date")
    return parser


def _live_options(args):
    if not args.ack_live:
        raise _UsageError("Opening a real port requires --ack-live for read-only access")
    if getattr(args, "apply", False):
        raise _UsageError("--apply is unavailable on real ports")
    if _is_button(args) and not args.preview:
        raise _UsageError("Serial control is read-only. Add --preview to see the plan without sending it.")
    if args.command == "demo":
        raise _UsageError("Demo inputs are available only in the simulator")
    return {"port": args.port, "baudrate": args.baud, "ack_live": True}


def _load(path):
    if not path.is_file():
        raise ValueError(f"Expected a readable file at {path}")
    return path.read_text(encoding="utf-8-sig")


def _edits(items):
    edits = {}
    for item in items:
        name, _, value = item.partition("=")
        if not name or not value:
            raise _UsageError("Use FIELD=VALUE, for example fuel_a.fan.level_1=71")
        if name in edits:
            raise _UsageError(f"Duplicate field {name}")
        if value.lower() in ("true", "false"):
            edits[name] = value.lower() == "true"
        else:
            try:
                edits[name] = int(value)
            except ValueError as exc:
                raise _UsageError(f"{name} needs an integer or true/false") from exc
    return edits


def _checkout(args):
    mode = args.mode
    if mode in _CHECKOUT_DEMOS and not args.apply:
        raise _UsageError("To run simulated Checkout, specify --apply")
    if mode not in _CHECKOUT_DEMOS and args.apply:
        raise _UsageError("Only Checkout demonstrations accept --apply")
    if mode in ("report", "reset", "print", "automatic", "prepare") and args.number is not None:
        raise _UsageError(f"checkout {mode} applies to the entire report")
    if mode in ("list", "guide", "prepare", "automatic", "report", "print", "reset") and any(
        (args.observed, args.observations, args.note)
    ):
        raise _UsageError("Use checkout manual or read for observations")
    params = {"mode": "list" if mode == "guide" else mode}
    for key in ("number", "operator", "note"):
        if (value := getattr(args, key)) is not None:
            params[key] = value
    if args.apply:
        params["apply"] = True
    if args.observed:
        params["observed"] = args.observed == "yes"
    if args.observations is not None:
        text = args.observations
        if text.startswith("@"):
            text = _load(Path(text[1:]))

        def unique(pairs):
            result = dict(pairs)
            if len(result) != len(pairs):
                raise ValueError("Duplicate key in Checkout observations")
            return result

        params["observations"] = json.loads(text, object_pairs_hook=unique)
    return params


def _guide(data, number):
    """Suggest a next step without making assumptions about physical observations."""
    row = next((r for r in data["rows"] if r["number"] == number), None) if number else next(
        (r for r in data["rows"] if r["outcome"] == "not_run"), None
    )
    if row is None:
        return None
    number = row["number"]
    synthetic = data["connection"]["simulated"]
    if number <= 3:
        step = "checkout prepare"
    elif number >= 38:
        step = f"checkout manual {number} --observations @trace.json"
    elif row["kind"] == "passive":
        step = f"checkout read {number}"
    elif number in (18, 19):
        step = f"checkout manual {number} --observations @feedback.json"
    else:
        step = f"checkout manual {number} --observed yes"
    practice = None
    if synthetic and number >= 4:
        practice = f"checkout practice {number} --apply" if number < 38 else "checkout automatic --apply"
    return {"number": number, "next": step, "practice": practice}


def _calibration(app, args):
    if not args.bank and (args.apply or args.source_sha256 is not None):
        raise _UsageError("Specify --bank A, --bank B or --bank both to review a calibration change")
    if args.bank and (args.wheel == "beveled" or args.date or args.serial):
        raise _UsageError("Remove --bank and --apply to preview identity or experimental wheel choices")
    if 2 in (_FUELS[args.fuel_a], _FUELS[args.fuel_b]):
        version = app.run("info")["connection"]["profile"]
        for fuel in (args.fuel_a, args.fuel_b):
            if _FUELS[fuel] == 2 and (version == "2.71") != (fuel == "wheat"):
                raise _UsageError("Wheat is available on 2.71 and biomass-2 on 2.06 or 2.70")
    return {
        **({"bank": args.bank, **_review_params(args)} if args.bank else {}),
        "model": ("115", "110").index(args.model),
        "altitude": ("low", "medium", "high").index(args.altitude),
        "fan_curve": ("high", "regular").index(args.fan) if args.fan else None,
        "feed_wheel": ("regular", "beveled").index(args.wheel),
        "fuel_a": _FUELS[args.fuel_a], "fuel_b": _FUELS[args.fuel_b],
        "production_date": args.date, "serial_number": args.serial,
    }


def _log_format(path, fmt):
    suffix = path.suffix.lstrip(".").lower() if path else ""
    if suffix in _FORMATS:
        if fmt and fmt != suffix:
            raise _UsageError(f"Log format is {fmt.upper()}. Use a .{fmt} filename.")
        return suffix
    return fmt or "csv"


def _preset_fields(app, name):
    connection = app.run("info")["connection"]
    choices = log_presets(connection["profile"] if connection["connected"] else None)
    if name not in choices:
        raise _UsageError(f"The {name} preset needs 2.06, 2.70 or 2.71. Try {', '.join(choices)}.")
    return choices[name]


def _log_options_for(app, args):
    params = {"format": _log_format(args.output, args.format)}
    if args.fields is not None:
        params["fields"] = [name.strip() for name in args.fields.split(",")]
    if args.preset:
        params["fields"] = _preset_fields(app, args.preset)
    return params


def _review_params(args):
    params = {"apply": args.apply}
    if args.source_sha256 is not None:
        params["source_sha256"] = args.source_sha256
    return params


def _fuel(app, args):
    edits = {}
    bank = "fuel_" + args.bank.lower()
    for option, name in _FUEL_LEVEL.items():
        value = getattr(args, option)
        if value is not None:
            if args.level is None:
                raise _UsageError(f"Choose a heat level with --level 1 to 8 when setting --{option}")
            edits[f"{bank}.{name}.level_{args.level}"] = value
    if args.thermostat is not None:
        edits[f"{bank}.thermostat_heat_level"] = args.thermostat
    if edits:
        return app.run("edit", edits=edits, **_review_params(args))
    if args.apply or args.source_sha256 is not None:
        raise _UsageError("Choose a fuel setting to change first")
    result = app.run("settings")
    result["fields"] = [
        row for row in result["fields"]
        if row["bank"] == args.bank and (not args.level or row["name"].endswith(f".level_{args.level}"))
    ]
    return result


def _demo(app, args):
    params = {k: getattr(args, k) for k in ("fuel", "fan_trim", "feed_trim") if getattr(args, k) is not None}
    for option, key, active in (("thermostat", "thermostat_demand", "demand"),
                                ("door", "door_open", "open"), ("drawer", "drawer_open", "open")):
        if (value := getattr(args, option)) is not None:
            params[key] = value == active
    return app.run("demo", **params)


def _run(app, args):
    cmd = args.command
    if cmd == "image":
        return image_cli.run(app, args)
    if cmd == "service":
        return service_cli.run(app, args)
    if _is_button(args):
        button = args.target if cmd == "heat" else {"start": "on", "stop": "off"}.get(cmd, cmd)
        params = {"command": button, "apply": not args.preview}
        if button.isdigit():
            params.update(command="heat", level=int(button))
        if not args.preview and not app.run("info")["connection"]["simulated"]:
            raise _UsageError("Select a simulator or add --preview to inspect the control plan")
        return app.run("control", **params)
    if cmd == "demo":
        return _demo(app, args)
    if cmd == "fuel":
        return _fuel(app, args)
    if cmd == "checksum":
        return app.run("settings", checksum_review=True, **_review_params(args))
    if cmd == "connect":
        return app.run("connect", **_live_options(args))
    if cmd == "simulator":
        return app.run("connect", profile=args.profile)
    if cmd in ("overview", "heat", "flue", "alarms"):
        return app.run("status")
    if cmd == "read":
        match = re.fullmatch(r"([ACD])R?([A-F0-9]{2})", args.register.upper())
        if not match:
            raise _UsageError("Use a read address such as CR02, A40 or DR01")
        return app.run("read", unit=match[1], address=int(match[2], 16))
    if cmd == "replay":
        # The active session (often a fresh simulator) is unrelated to the capture.
        result = app.run("replay", text=_load(args.file))
        result.pop("connection", None)
        result.pop("session_features", None)
        return {"source": "replay", **result}
    if cmd == "review":
        params = {"operation": "review", "text": _load(args.file)}
        if args.field is not None:
            params["field"] = args.field
        result = app.run("log", **params)
        result.pop("connection", None)
        result.pop("session_features", None)
        return result
    if cmd == "fields":
        result = app.run("log", operation="fields")
        if args.preset:
            result["available_fields"] = _preset_fields(app, args.preset)
        result["available_fields"] = [
            name for name in result["available_fields"]
            if (args.filter.lower() in name.lower() if args.filter else
                args.all or args.preset or not re.search(r"\.(?:CR|T|DW)[0-9A-F]{2}$", name))
        ]
        return result
    if cmd == "log":
        if args.output and args.operation != "export":
            raise _UsageError("Use log export -o FILE to save a recording")
        if args.operation == "start":
            return app.run("log", operation="start", **_log_options_for(app, args))
        if args.fields is not None or args.format or args.preset:
            raise _UsageError("Set --fields, --preset and --format with log start")
        if args.output:
            _log_format(args.output, app.run("log", operation="status")["format"])
        return app.run("log", operation="pause" if args.operation == "hold" else args.operation)
    if cmd == "control":
        if (args.button == "level") != (args.level is not None):
            raise _UsageError("Specify a target only with 'control level', for example control level 6")
        params = {"command": args.button, "apply": args.apply}
        if args.level:
            params.update(command="heat", level=args.level)
        return app.run(cmd, **params)
    if cmd == "checkout":
        data = app.run(cmd, **_checkout(args))
        if args.mode == "guide":
            data["guide"] = _guide(data, args.number)
        return data
    if cmd == "settings":
        result = app.run(cmd)
        result["fields"] = [
            row for row in result["fields"]
            if (not args.bank or args.bank == row["bank"])
            and (not args.filter or args.filter.lower() in row["name"].lower())
        ]
        return result
    if cmd in ("edit", "restore"):
        params = _review_params(args)
        if cmd == "edit":
            params["edits"] = _edits(args.edits)
        else:
            params.update(document=_load(args.file), recover=args.recover)
        return app.run(cmd, **params)
    if cmd == "report" and args.file:
        return app.run(cmd, text=_load(args.file))
    if cmd == "calibration":
        return app.run(cmd, **_calibration(app, args))
    return app.run(cmd)


def _save(path, content):
    if isinstance(content, str):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8", newline="") as stream:
            stream.write(content)
    else:
        save_json_document(content, path)
    print(f"Saved {_text(path)}", file=sys.stderr)


def _json(data):
    print(json.dumps(data, allow_nan=False), flush=True)


def _text(value):
    if value is None:
        return "-"
    if type(value) is bool:
        return "yes" if value else "no"
    if isinstance(value, (list, tuple)):
        return ", ".join(map(_text, value)) or "-"
    if isinstance(value, float):
        return f"{value:.3f}".rstrip("0").rstrip(".")
    # Captures and imported reports can include arbitrary text.
    return "".join(c if c.isprintable() else " " for c in str(value))


def _table(headers, rows):
    lines = [headers, *(tuple(map(_text, row)) for row in rows)]
    if len(lines) == 1:
        print("No entries.")
        return
    widths = [max(map(len, col)) for col in zip(*lines)]
    for line in lines:
        print("  ".join(value.ljust(width) for value, width in zip(line, widths)).rstrip())


def _connection(result):
    c = result["connection"]
    if not c["connected"]:
        return c.get("auto_message") or "Disconnected"
    label = "Simulator" if c["simulated"] else f"Read only  |  {_text(c['port'])} at {c['baudrate']} baud"
    return f"{label}  |  Firmware {c['profile']}  |  Format {c['format']}  |  {c['link_status']}"


def _headline(snapshot):
    state = (snapshot["operating_state"] or {}).get("phase", "unknown")
    current = _text(snapshot["current_heat_level"])
    target = _text(snapshot["target_heat_level"])
    alarm = snapshot["alarms"].get("fault_label")
    return (f"{state.replace('_', ' ').capitalize()}  |  Heat {current}  |  Selected {target}"
            + (f"  |  {alarm}" if alarm else "") + ("" if snapshot["fresh"] else "  |  Stale"))


def _sensors(snapshot):
    telemetry = snapshot["telemetry"]
    return "  |  ".join(
        f"{label} {_text(telemetry[key])} {unit}"
        for key, label, unit in (
            ("board_temperature_c", "Board", "C"),
            ("exhaust_fan_rpm", "Exhaust", "rpm"),
            ("convection_percent", "Convection", "%"),
        ) if telemetry[key] is not None
    )


def _watch(app, args):
    if args.count is not None and args.count < 1:
        raise _UsageError("--count must be positive")
    if not math.isfinite(args.interval) or args.interval < 0 or (not args.interval and not args.count):
        raise _UsageError("Use a positive --interval or specify --count for a zero interval")
    if (args.fields is not None or args.format or args.preset) and not args.output:
        raise _UsageError("Use --output FILE with --format, --preset or --fields")
    if args.output:
        app.run("log", operation="start", **_log_options_for(app, args))
    count = 0
    try:
        while args.count is None or count < args.count:
            data = app.run("status")
            if args.json:
                _json(data)
            else:
                if not count:
                    print(_connection(data))
                snapshot = data["snapshot"]
                print(f"{_text(snapshot['observed_utc'])}  {_headline(snapshot)}  {_sensors(snapshot)}", flush=True)
            count += 1
            if args.count is None or count < args.count:
                time.sleep(args.interval)
    except KeyboardInterrupt:
        if not count:
            raise
        if not args.json:
            print("Monitoring stopped.")
    finally:
        if args.output:
            stopped = app.run("log", operation="stop")
            if stopped["rows"]:
                _save(args.output, app.run("log", operation="export")["text"])


def _show_snapshot(data, args):
    view = data["snapshot"]
    if args.command == "replay":
        print(f"Replay  |  {_text(view['profile_key'])}  |  {data['parsed_frames']} frames  |  "
              f"{data['malformed_lines']} malformed  |  {len(data['trailing_bytes_hex']) // 2} trailing bytes")
    print(_headline(view))
    _alarm(data)
    if args.brief:
        if summary := _sensors(view):
            print(summary)
        return
    if args.command == "diagnostics":
        config = data["configuration"]
        fields = config["fields"] or {}
        print(f"Stored checksum {config['stored_checksum']}  |  "
              f"Serial {_text(fields.get('serial_number'))}  |  Model {_text(fields.get('model_name'))}")
        _table(("Check", "Result", "Evidence"), [(r["title"], r["outcome"], r["message"]) for r in data["checks"]])
        ash = data["ash_estimate"]
        print(f"Ash dump estimate   {ash['display'] or ash['reason'] or ash['status']}")
    if args.command != "alarms":
        _table(("Reading", "Value", "Unit", "Source", "Raw", "Age (s)"), [
            (r["label"], r["value"], r["unit"], r["source"], r["raw"],
             "stale" if r["stale"] else r["age_seconds"]) for r in data["readings"]
            if args.raw or r["label"] != r["source"]
        ])
    if args.command in ("alarms", "diagnostics", "replay"):
        print("Alarm history")
        _table(("Time (UTC)", "Alarm", "Source", "Byte", "Indicator mask", "After gap"), [
            (e["observed_utc"], e.get("title"), e["source"], f"{e['raw']:02X}", e["indicator_mask"], e["after_gap"])
            for e in data["alarm_history"]
        ])


def _alarm(data):
    if summary := data.get("alarm_summary"):
        print(_text(summary["title"]))
        if summary["active"] is not False and summary["hint"]:
            print(_text(summary["hint"]))


def _switch(value, on, off):
    return "Unknown" if value is None else on if value else off


def _show_overview(data, args):
    s = data["snapshot"]
    t = s["telemetry"]
    switches = s["physical_inputs"] or {}
    print(_headline(s))
    _alarm(data)
    if args.command == "heat":
        return
    print("Fuel switch  " + _switch(switches.get("fuel_a_corn"), "A", "B")
          + "  |  Thermostat  " + _switch(s["thermostat_demand"], "Calling for heat", "Idle"))
    print("Firebox door  " + _switch(switches.get("firebox_door_open"), "Open", "Closed")
          + "  |  Ash drawer  " + _switch(switches.get("ash_drawer_open"), "Open", "Closed"))
    unit = "F" if args.fahrenheit else "C"
    board = t["board_temperature_" + unit.lower()]
    fan = t["exhaust_fan_rpm"]
    speed = f"{fan} rpm" if fan is not None else f"{_text(t['exhaust_fan_count'])} counts"
    print(f"Board  {_text(board)} {unit}  |  Exhaust  {speed}  |  Convection  {_text(t['convection_percent'])} %")
    ash = data["ash_estimate"]
    estimate = (f"  |  Next ash dump  ~{ash['display']} (hh:mm)" if ash.get("display") else "")
    print(f"Ash counter  {_text(t['ash_level'])} / {_text(t['ash_target'])}{estimate}")
    if data["connection"]["simulated"]:
        print("Controls   start   stop   heat 1-8   heat up   heat down")
        calibration = "   calibration" if s["firmware_version"] != "2.02" else ""
        print("Settings   fuel A   fuel B   demo" + calibration)
    else:
        print("Read only. Use --preview to inspect a change without sending it.")


def _show_demo(demo):
    _table(("Simulated input", "Position"), [
        ("Fuel switch", demo["fuel"]),
        ("Thermostat", _switch(demo["thermostat_demand"], "Demand", "Idle")),
        ("Firebox door", _switch(demo["door_open"], "Open", "Closed")),
        ("Ash drawer", _switch(demo["drawer_open"], "Open", "Closed")),
        ("Fan trim (raw)", demo["fan_trim"]), ("Feed trim (raw)", demo["feed_trim"]),
    ])


def _show_flue(data):
    flue = data["flue"]
    if not flue["supported"]:
        print("No verified flue monitor on this firmware.")
        return
    for alert in flue["alerts"]:
        print(_text(alert))
    snapshot = data["snapshot"]
    telemetry = snapshot["telemetry"]
    print(f"Thermocouple  {_text(telemetry['thermocouple_points'])} points  |  "
          f"Exhaust  {_text(telemetry['exhaust_fan_rpm'])} rpm  |  "
          f"Drop limit  {_text(telemetry['blocked_flue_drop_limit'])}")
    if recent := snapshot.get("flue_log_fields"):
        address = recent["recent_sample_address"]
        source = f" (DW{address:02X})" if address is not None else ""
        print(f"Lean burn drop limit  {_text(telemetry['lean_burn_drop_limit'])}  |  "
              f"Recent sample  {_text(recent['recent_sample_raw'])} raw{source}")
    _table(("Flue monitor", "Reading", "Source", "Note"), [
        (r["label"], r["value"], r["address"], "stale" if r["stale"] else r["note"])
        for r in flue["fields"]
    ])
    print("Warning history   " + _text(flue["warning_history"]))
    print("Normal history    " + _text(flue["normal_history"]))
    print("A dash means no reading was available.")


def _show_review(data):
    summary = data["summary"]
    print(f"{data['rows']} rows  |  {_text(data['field'])}  |  {summary['count']} values")
    if summary["count"]:
        low, high = summary["minimum"], summary["maximum"]
        print(f"Min {_text(low)}  |  Average {_text(summary['average'])}  |  Max {_text(high)}")
        scale = ".:-=+*#%@"
        values = [r["value"] for r in data["points"]]
        width = min(72, len(values))
        samples = [values[round((len(values) - 1) * i / max(1, width - 1))] for i in range(width)]
        print("".join(" " if v is None else scale[round((len(scale) - 1) * (v - low) / (high - low or 1))]
                      for v in samples))
        print("First to last in file order. Spaces mark missing values.")
    print("Available columns   " + _text(data["measures"]))


def _show_fuel(data, args):
    fields = {f["name"].split(".", 1)[1]: f for f in data["fields"]}
    print(f"Fuel {args.bank} calibration  |  Stored checksum {data['checksum']['stored']}")
    for issue in data["validation"]["issues"]:
        print("Invalid settings   " + _text(issue["message"]))

    def value(key):
        if key not in fields:
            return "-"
        field = fields[key]
        return f"{_text(field['value'])} {field['unit']}".rstrip()

    levels = [args.level] if args.level else range(1, 9)
    _table(("Heat level", "Fan", "Feed", "Ash"), [
        (n, *(value(f"{k}.level_{n}") for k in _FUEL_LEVEL.values())) for n in levels
    ])
    if not args.level:
        _table(("Other settings", "Value"), [
            (key.replace("_", " ").capitalize(), value(key)) for key in fields if ".level_" not in key
        ])
    if data["connection"]["simulated"]:
        print("Use demo --fuel A or B to move the simulated switch.")


def _show_calibration(data):
    a, b = data["fuel_a"], data["fuel_b"]
    mode = "Offline preview only" if not data.get("bank") else f"Fuel bank selection   {data['bank']}"
    print(f"BixCheck {a['bixcheck_version']}   {mode}")
    print("  |  ".join(a["labels"][name] for name in ("model", "altitude", "fan_curve", "feed_wheel")))
    for warning in a["warnings"]:
        print(warning)
    _table(("Setting", "A / " + a["labels"]["fuel"], "B / " + b["labels"]["fuel"]), [
        (key.removeprefix("fuel_a."), value, b["values"][key.replace("fuel_a.", "fuel_b.")])
        for key, value in a["values"].items()
    ])
    quickcal = data["quickcal"]
    if identity := quickcal["individualization"]:
        print(f"Identity preview   {identity['model_name']}  |  "
              f"{identity['serial_number']}  |  {identity['production_date']}")
        for warning in identity["warnings"]:
            print(warning)
    if rehearsal := data.get("rehearsal"):
        print("Setup rehearsal on a disposable copy. The active simulator is unchanged.")
        valid = "valid" if rehearsal["validation"]["valid"] else "invalid"
        print(f"{rehearsal['changed_bytes']} changed bytes  |  Checksum {rehearsal['checksum']}  |  {valid}")
        for issue in rehearsal["validation"]["issues"]:
            print(_text(issue["message"]))
    elif quickcal["format_impact"]["full_zero_pass"]:
        print("The vendor Format action clears all EEPROM bytes. This preview cannot run it.")
    if data.get("bank"):
        _show_change(data)


def _show_change(data):
    if changes := data.get("field_changes"):
        _table(("Setting", "Before", "After", "Unit"), [
            (c["name"], c["before"], c["after"], c["unit"]) for c in changes
        ])
    print("Source SHA-256  " + data["source_sha256"])
    for issue in data["preflight"]["issues"]:
        print("Blocked   " + _text(issue["message"]))
    if plan := data["plan"]:
        if plan["changes"]:
            _table(("Address", "Before", "After", "Field"), [
                (r["address"], r["before"], r["after"], r["fields"]) for r in plan["changes"]
            ])
        else:
            print("No changed bytes.")
        if run := data["execution"]:
            print(f"Simulation   {run['outcome']}   {_text(run['message'])}")
            if run["backup_path"]:
                print("Pre-change backup   " + _text(run["backup_path"]))
        else:
            print("Preview only. No changes applied.")


def _setting_row(field):
    value = field["value"]
    if field["kind"] == "bit":
        limits = "true/false"
        value = str(value).lower()
    else:
        limits = f"{field['minimum']}..{field['maximum']}"
    return field["name"], value, field["unit"], field["address"], limits if field["editable"] else "read only"


def _show(data, args):
    cmd = args.command
    if cmd == "image":
        return image_cli.display(data, _text)
    if cmd == "service":
        return service_cli.display(data)
    if cmd == "checkout" and args.mode == "print":
        if not args.output:
            print(data["print_text"].replace("\r\n", "\n"), end="")
        return
    if cmd not in ("replay", "review", "ports", "fields", "log", "backup", "report"):
        print(_connection(data))
    if cmd in ("overview", "heat") and not _is_button(args):
        _show_overview(data, args)
    elif cmd == "demo":
        _show_demo(data["demo"])
    elif cmd == "flue":
        _show_flue(data)
    elif cmd == "review":
        _show_review(data)
    elif cmd == "fuel" and "fields" in data:
        _show_fuel(data, args)
    elif cmd in ("status", "alarms", "replay", "diagnostics"):
        _show_snapshot(data, args)
    elif cmd == "check-patch":
        print(data["message"])
    elif cmd == "info":
        if features := data["session_features"]:
            _table(("Feature", "Availability"), [(k.replace("_", " "), v) for k, v in features.items()])
        _table(("Firmware", "Format", "Baud"), [
            (p["firmware_version"], p["data_format"], p["baudrates"]) for p in data["profiles"]
        ])
    elif cmd == "ports":
        _table(("Device", "Description", "USB ID"), [
            (p["device"], p["description"], p["usb_id"]) for p in data["ports"]
        ])
    elif cmd == "read":
        print(f"{data['register']}   0x{data['hex']}   ({data['value']})")
    elif cmd == "fields":
        print("Default columns marked with *")
        for name in data["available_fields"]:
            print(("* " if name in data["default_fields"] else "  ") + name)
        if not args.all and not args.filter and not args.preset:
            print("Use fields --all to include individual raw addresses and sample times.")
    elif cmd == "log":
        if args.operation == "export" and not args.output:
            print(data["text"].replace("\r\n", "\n"), end="")
        else:
            print(f"{data['state'].capitalize()}  |  {data['rows']} rows  |  {data['format'].upper()}")
            print(", ".join(data["fields"]))
    elif cmd == "audit":
        span = data["audit"]["span"]
        print(f"{span['event_count']} events  |  {span['tx_bytes']} bytes sent  |  {span['rx_bytes']} received")
        if dropped := data["audit"].get("metadata", {}).get("discarded_events"):
            print(f"Partial history. {dropped} earlier events are no longer retained.")
        print("SHA-256  " + span["sha256"])
    elif cmd == "control" or _is_button(args):
        if plan := data.get("plan"):
            count = len(plan["operations"])
            print(f"Preview only   {plan['action']}   {count} planned {'press' if count == 1 else 'presses'}")
            if plan["already_satisfied"]:
                print("Already satisfied.")
            elif count:
                print(plan["verification"])
            for reason in plan["blockers"]:
                print(reason if count else f"Blocked   {reason}")
        else:
            run = data["result"]
            print(f"Simulation   {run['outcome']}   {_text(run['message'])}")
            if run["after"]:
                print(_headline(run["after"]))
    elif cmd == "checkout":
        if args.mode == "guide":
            if not data["guide"]:
                print(data["summary"])
                print("All steps recorded. Review the results with checkout report.")
                return
            number = data["guide"]["number"]
            row = next(r for r in data["rows"] if r["number"] == number)
            print(f"{number} of 45   {_text(row['title'])}")
            print(_text(row["instruction"]))
            print("Record   " + data["guide"]["next"])
            if data["guide"]["next"].endswith("--observed yes"):
                print("If the check failed, use --observed no instead.")
            if data["guide"]["practice"]:
                print("Demonstrate   " + data["guide"]["practice"])
            return
        rows = [r for r in data["rows"] if args.number is None or r["number"] == args.number]
        _table(("#", "Test", "Kind", "Result"), [
            (r["number"], r["title"], r["kind"], r["outcome"]) for r in rows
        ])
        if len(rows) == 1:
            row = rows[0]
            print(row["instruction"])
            if row["message"] and row["message"] != row["instruction"]:
                print(_text(row["message"]))
            if row["outcome"] == "fail":
                print(row["failure_hint"])
        print(data["summary"])
    elif cmd == "settings":
        checksum = data["checksum"]
        print(f"Stored {checksum['stored']}  |  Calculated {_text(checksum['calculated'])}")
        print("SHA-256  " + data["sha256"])
        for issue in data["validation"]["issues"]:
            print("Invalid settings   " + _text(issue["message"]))
        _table(("Field", "Value", "Unit", "Address", "Limits"), map(_setting_row, data["fields"]))
        if args.filter:
            for text in dict.fromkeys(r["description"] for r in data["fields"] if r["description"]):
                print(_text(text))
        for constraint in dict.fromkeys(r["constraint"] for r in data["fields"] if r["constraint"]):
            print(constraint)
    elif cmd == "backup":
        if args.output:
            print(_connection(data))
            print("SHA-256  " + data["document"]["raw_sha256"])
        else:
            _json(data["document"])
    elif cmd in ("edit", "restore", "fuel", "checksum"):
        _show_change(data)
    elif cmd == "report":
        if data["compared"] and not data["differences"]:
            print("All reported settings match. The report covers only part of the configuration.")
        elif data["compared"]:
            print("Differences in reported settings")
            _table(("Field", "Report", "Current"), [(k, *v) for k, v in data["differences"].items()])
        elif not args.output:
            print(data["text"].replace("\r\n", "\n"), end="")
        else:
            print(_connection(data))
    elif cmd == "calibration":
        _show_calibration(data)


def _execute(app, args):
    if args.output and (args.output.exists() or args.output.is_symlink()):
        raise FileExistsError(f"File already exists at {args.output}")
    if args.output:
        # Detect unusable parent paths before starting an unbounded watch.
        for parent in args.output.parents:
            if parent.is_dir():
                break
            if parent.exists() or parent.is_symlink():
                raise NotADirectoryError(f"Expected a directory at {parent}")
    if args.command == "watch":
        _watch(app, args)
        return 0
    data = _run(app, args)
    if args.output and args.command != "image":
        key = {"backup": "document", "checkout": "report", "report": "text", "log": "text", "audit": "jsonl"}
        if args.command == "checkout" and args.mode == "print":
            key["checkout"] = "print_text"
        content = data[key[args.command]] if args.command in key else data
        if content is None:
            raise ValueError("No report available to save")
        _save(args.output, content)
    if args.json:
        _json(data["document"] if args.command == "backup" else data)
    else:
        _show(data, args)
    if args.command == "image" and args.step == "compare":
        return 0 if data["matches"] else 1
    if args.command in ("settings", "fuel") and "fields" in data:
        return 0 if data["validation"]["valid"] else 1
    if args.command == "service" and args.step == "setup-pickit":
        return 0 if data["pickit"]["found"] else 1
    if args.command == "service" and data["plan"] and not data["plan"]["allowed"]:
        return 1
    if args.command == "check-patch":
        return 0 if data["status"] in ("detected", "absent") else 1
    if args.command in ("edit", "restore", "fuel", "checksum") or (
        args.command == "calibration" and args.bank
    ):
        if not data["preflight"]["valid"] or not data["plan"]:
            return 1
        execution = data["execution"]
        if args.apply and (not execution or execution["outcome"] not in ("verified", "no_changes")):
            return 1
    if args.command == "control" or _is_button(args):
        if "result" in data:
            # A shutdown accepted in Cooldown still lacks confirmation of Off.
            return 0 if data["result"]["outcome"] in ("verified", "already_satisfied") else 1
        if not data["plan"]["already_satisfied"] and not data["plan"]["operations"]:
            return 1
    return 0


def _error(exc, json_output):
    message = _text(exc) or type(exc).__name__
    print(json.dumps({"error": message}) if json_output else f"OpenMaxFire error - {message}", file=sys.stderr)
    return 2 if isinstance(exc, _UsageError) else 1


_ERRORS = (OpenMaxFireError, OSError, ValueError, TypeError, RuntimeError, OverflowError)


def _shell(app, json_output):
    parser = _parser(shell=True)
    interactive = sys.stdin.isatty() and not json_output
    if interactive:
        info = app.run("info")
        print(_connection(info))
        examples = "overview, heat 6, heat down, stop or start" if info["connection"]["simulated"] else (
            "overview, heat, flue or diagnostics"
        )
        print(f"Try {examples}. Type help for commands and exit to quit.")
    status = 0
    while True:
        words = []
        try:
            line = input("openmaxfire> " if interactive else "")
        except EOFError:
            break
        except KeyboardInterrupt:
            return 130
        try:
            # Keep Windows paths intact. Quote names with spaces on all systems.
            lexer = shlex.shlex(line, posix=True)
            lexer.whitespace_split = True
            lexer.escape = ""
            words = list(lexer)
            if not words:
                continue
            if words in (["exit"], ["quit"]):
                break
            if words[0] == "help":
                words = [*words[1:], "--help"]
            args = parser.parse_args(words)
            args.json |= json_output
            if args.command in ("overview", "status", "watch", "diagnostics", "check-patch", "settings", "backup"):
                app.run("info")
            result = _execute(app, args)
        except SystemExit as exc:
            result = int(exc.code or 0)
        except KeyboardInterrupt:
            result = 130
        except _ERRORS as exc:
            result = _error(exc, json_output or "--json" in words)
        if interactive or result:
            status = result
    return status


def _launch_desktop(app, *, images=False):
    try:
        if images:
            from .desktop import launch_image_builder as launch
        else:
            from .desktop import launch
        launch(app)
    except ImportError as exc:
        if (exc.name or "").split(".")[0] not in ("tkinter", "_tkinter"):
            raise
        raise RuntimeError(
            "The desktop needs Python with Tk 8.6 or newer. Check with python -m tkinter "
            "or run the gui command to use the browser."
        ) from exc
    return 0


def main(argv=None) -> int:
    """Run an application command, returning a conventional process exit status."""
    words = list(sys.argv[1:] if argv is None else argv)
    try:
        args = _parser().parse_args(words)
        if not words:
            print("Disconnected. Try 'openmaxfire image --help', 'openmaxfire desktop', "
                  "'openmaxfire gui', 'openmaxfire shell' or 'openmaxfire --simulate'.")
            return 0
        if args.command == "image":
            if any((args.port is not None, args.baud is not None, args.ack_live, args.simulate,
                    args.profile, args.auto_connect)):
                raise _UsageError("Image commands use files only. Remove connection and simulator flags. "
                                  "Add --fixture after the image step for offline test files.")
            with Workspace(directory=args.directory, auto_connect=False) as app:
                if args.step == "desktop":
                    return _launch_desktop(app, images=True)
                return _execute(app, args)
        if args.command == "gui" and not 0 <= args.listen_port <= 65535:
            raise _UsageError("--listen-port must be between 0 and 65535")
        if args.simulate and (args.port is not None or args.profile or args.auto_connect):
            raise _UsageError("Choose one of --simulate, --profile, --port or --auto-connect")
        setup = args.command == "service" and args.step == "setup-pickit"
        if args.baud is not None and args.port is None:
            raise _UsageError("--baud requires --port DEVICE")
        if args.port is not None or args.auto_connect:
            options = _live_options(args)
            if args.command in ("ports", "replay", "review", "fields") or setup:
                raise _UsageError(f"{args.command} does not use a serial connection")
            if args.command == "service" and (args.auto_connect or args.step == "pickit"
                                              or getattr(args, "pickit", False)):
                raise _UsageError("Run serial traffic and programmer operations in sequence. Remove --auto-connect or --port for this command.")
        elif args.ack_live:
            raise _UsageError("--ack-live requires --port DEVICE or --auto-connect")
        else:
            options = {"profile": args.profile or "2.06"}
        # PICkit operations and explicit setup resolve IPECMD on demand.
        with Workspace(directory=args.directory, auto_connect=args.auto_connect) as app:
            if not setup and (args.port is not None or args.profile or args.simulate):
                app.run("connect", **options)
            elif args.auto_connect and args.command not in ("gui", "desktop", "shell", "info"):
                app.run("info")
            if args.command == "desktop":
                return _launch_desktop(app)
            if args.command == "gui":
                from .web import launch
                return launch(app, port=args.listen_port, open_browser=not args.no_browser)
            if args.command == "shell":
                return _shell(app, args.json)
            return _execute(app, args)
    except SystemExit as exc:
        return int(exc.code or 0)
    except KeyboardInterrupt:
        return 130
    except _ERRORS as exc:
        return _error(exc, "--json" in words)
