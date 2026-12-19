"""Offline PIC16F877A files. No hardware session or programming authority."""
from __future__ import annotations

import argparse
from pathlib import Path
from textwrap import fill

from .image_builder import _LIMIT, _save
from .service_cli import display_settings_values

_LOADERS = {"stock": "Stock", "omf1": "OMF-BL v1.0", "omf11": "OMF-BL v1.1"}


def configure(parser, versions, *, shell=False):
    steps = parser.add_subparsers(dest="step", required=True, metavar="STEP")
    if not shell:
        steps.add_parser("desktop", help="open the file-only image builder with Tk")
    for name, description in (
        ("inspect", "Identify an Intel HEX file and report any export blockers"),
        ("preserve", "Archive the original bytes privately, including unknown files"),
        ("preview", "Review a proposed full image and get its preview ID"),
        ("export", "Rebuild the reviewed image and save a new complete Intel HEX"),
        ("compare", "Check a separate full readback against the expected image"),
    ):
        p = steps.add_parser(name, help=description, description=description)
        p.add_argument("source", type=Path, help="expected image" if name == "compare" else "source backup")
        p.add_argument("--fixture", action="store_true", help="offline test files only. Never program a fixture.")
        p.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="machine-readable output")
        if name == "compare":
            p.add_argument("readback", type=Path, help="a separate full read from the target")
        if name in ("preview", "export"):
            p.add_argument("--operation", required=True, choices=("firmware", "bootloader", "both", "restore"))
            p.add_argument("--version", choices=versions, help="target application for firmware or both")
            p.add_argument("--loader", choices=tuple(_LOADERS),
                           help="target for bootloader or both. omf1 is v1.0 and omf11 is v1.1")
            p.add_argument("--restore", type=Path, metavar="FILE",
                           help="earlier complete backup from this target for restore")
            p.add_argument("--no-migrate", dest="migrate", action="store_false",
                           help="require settings to remain unchanged for application updates")
        if name == "export":
            p.add_argument("--preview-id", required=True, help="ID from preview with the same inputs and options")
            p.add_argument("-o", "--output", type=Path, metavar="FILE",
                           help="also save a private new copy. Use a .offline suffix for fixtures")


def _load(path):
    if not path.is_file() or path.stat().st_size > _LIMIT:
        raise ValueError(f"Expected a regular Intel HEX file of at most {_LIMIT // 1024} KiB at {path}")
    # Preserve the original line endings for archival and preview hashes.
    return path.read_bytes().decode("ascii")


def run(app, args):
    params = {"source": _load(args.source), "fixture": args.fixture}
    if args.step == "compare":
        if args.source.samefile(args.readback):
            raise ValueError("Choose a separate readback file for comparison.")
        params["readback"] = _load(args.readback)
    if args.step in ("preview", "export"):
        params.update(operation=args.operation, migrate=args.migrate)
        if args.version:
            params["version"] = args.version
        if args.loader:
            params["loader"] = args.loader
        if args.restore:
            params["restore"] = _load(args.restore)
    if args.step == "export":
        if args.output and args.fixture and args.output.suffix.lower() != ".offline":
            raise ValueError("Use a .offline suffix for a simulation fixture.")
        params["preview_id"] = args.preview_id

    data = app.run("image-" + args.step, **params)
    if args.step == "export":
        content = data.pop("hex")
        if args.output:
            # Use the same exclusive write, permissions and byte check as the workspace.
            args.output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            _save(args.output.parent, args.output.name, content.encode("ascii"))
            data["output"] = str(args.output)
    return data


def display(data, text):
    print("Offline files only. No hardware verified.")
    warnings = data.get("warnings", [])
    if data["fixture"] and not warnings:
        print("Offline fixture only. Never program this file.")
    for name in ("source", "target", "readback"):
        if name not in data:
            continue
        info = data[name]
        version = info["version"] or "unknown"
        loader = info.get("variant") or _LOADERS.get(info["loader"], info["loader"])
        print(f"{name.title()}   {info['kind']}  |  {info['program_words']:,} program words  |  "
              f"Firmware {version}  |  {loader}  |  Patch {text(info['patch'])}")
        print(f"  SHA-256   {info['sha256']}")
        if info.get("fixture"):
            print("  Offline fixture   " + text(info.get("provenance", "test only")))
        if "application_sha256" in info:
            print("  Logical application SHA-256   " + info["application_sha256"])
        if info["format"] is not None:
            print(f"  EEPROM format {info['format']:02X}  |  Valid checksum {text(info['checksum_valid'])}")
        if "reset" in info:
            print(f"  Reset {text(info['reset'])}  |  Startup {text(info['startup'])}")
            label = "Stock header" if info["loader"] == "stock" else "Integrity"
            print(f"  {label} {text(info['integrity'])}  |  Valid loader {text(info['loader_valid'])}")
        for reason in info["blockers"]:
            if reason not in warnings:
                print("  Blocked   " + text(reason))
    for region, values in data.get("changes", {}).items():
        changed = f"{values['changed']:,}/{values['total']:,}"
        ranges = values["ranges"]
        detail = text(ranges) if len(ranges) <= 8 else f"{len(ranges)} ranges in report"
        print(f"{region:14} {changed:>12} changed   {detail}")
    if migration := data.get("migration"):
        print(f"Settings   {text(migration['origin'])}")
        display_settings_values(migration)
        for action in ("retained", "reset", "dropped"):
            if migration[action] and not (migration.get("values") or {}).get(action):
                fields = migration[action]
                print(f"  {action.title()} ({len(fields)})")
                print(fill(text(fields), width=96, initial_indent="    ", subsequent_indent="    "))
    for note in warnings:
        print("Warning   " + text(note))
    if "matches" in data:
        print("File contents match." if data["matches"] else "Readback verification failed.")
    if "preview_id" in data:
        print("Preview ID   " + data["preview_id"])
    if "path" in data:
        print("Saved   " + text(data["path"]))
    if "output" in data:
        print("Copy   " + text(data["output"]))
    if "delta_path" in data:
        print("Exact changes   " + text(data["delta_path"]))
    print("Report   " + text(Path(data["directory"]) / "report.json"))
