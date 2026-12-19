"""Plain terminal interface to the same backup, preview and confirmation steps."""
import argparse
from pathlib import Path
import webbrowser

from ..programmer import save_ipecmd

_LOADERS = {"stock": "Stock", "omf1": "OMF-BL v1.0", "omf11": "OMF-BL v1.1"}
_OPERATIONS = {
    "firmware": "Firmware only",
    "bootloader": "Bootloader only",
    "image": "Firmware and bootloader",
    "restore": "Restore controller backup",
}


def configure(parser, versions):
    commands = parser.add_subparsers(dest="step", metavar="STEP")
    parser.set_defaults(step="info")

    def add(name, help_text):
        step = commands.add_parser(name, help=help_text, description=help_text)
        step.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="machine-readable output")
        return step

    def bench(p):
        p.add_argument("--bench", action="store_true",
                       help="confirm a cold isolated low-voltage fixture, no mains or loads, same target "
                            "throughout. Both leads may stay if the fixture permits. Run J3 traffic and "
                            "PICkit operations in sequence. The PICkit can hold reset. Disconnect all "
                            "power and USB before rewiring.")

    def socket_power(p):
        p.add_argument("--socket-5v", action="store_true",
                       help="supply 5.0 V from PICkit 3 (30 mA max). Confirms a removed PIC in a socket "
                            "with no other power. Unplug PICkit USB before changing connections.")

    add("info", "Show service status and available actions")
    add("detect", "Check the application marker, loader or pending J3 readback")
    add("unknown", "Practice with an unsupported 2.73 simulator")
    p = add("setup-pickit", "Check or configure MPLAB X IPE 6.20 for PICkit use without connecting")
    setup = p.add_mutually_exclusive_group()
    setup.add_argument("--directory-path", type=Path, metavar="FOLDER",
                       help="save the MPLAB X v6.20 folder, mplab_ipe folder or exact launcher for this user")
    setup.add_argument("--download", action="store_true",
                       help="if missing, open Microchip’s installer download in your browser")
    p = add("pickit", "Read a PICkit 3 target using MPLAB X IPE 6.20 (optional OPENMAXFIRE_IPECMD path)")
    bench(p)
    socket_power(p)
    p = add("loader", "Detect a J3 loader in its startup window on a dedicated port")
    p.add_argument("device", help="serial port")
    bench(p)
    p = add("backup", "Save and verify a backup in the workspace backups folder")
    source = p.add_mutually_exclusive_group()
    source.add_argument("--settings", action="store_true", help="settings only for a running application")
    source.add_argument("--program", action="store_true",
                        help="read firmware and bootloader twice over J3 with OMF-BL v1.1 (about 40 seconds)")
    source.add_argument("--pickit", action="store_true", help="read the entire controller with a PICkit 3")
    socket_power(p)
    p.add_argument("--j3-port", help="detect OMF-BL v1.1 on this port before --program")
    p.epilog = ("J3 program memory excludes settings. First save --settings with the application running, "
                "then use --program on the same port in this shell. Keep the same controller connected.")
    bench(p)
    p = add("enter", "Enter the simulated bootloader window")
    p.add_argument("--power-cycle", action="store_true", help="simulate power-on instead of using patch v1")
    for cmd, purpose in (("plan", "Review an update after backup in the shell"),
                         ("update", "Back up, preview and interactively confirm one update")):
        p = add(cmd, purpose)
        p.add_argument("target", choices=(*versions, "custom"), nargs="?",
                       help="application version for firmware and image operations")
        p.add_argument("--route", choices=("j3", "j5"), required=True)
        p.add_argument("--operation", choices=tuple(_OPERATIONS),
                       help="J3 supports firmware only. J5 defaults to image. Specify bootloader to keep "
                            "the current firmware or restore to recover a saved controller.hex.")
        p.add_argument("--loader", choices=tuple(_LOADERS),
                       help="stock, omf1 (v1.0) or omf11 (v1.1). For firmware use the installed loader.")
        p.add_argument("--patch", action="store_true", help="include patch v1 in an OMF-BL simulation")
        p.add_argument("--image", type=Path, help="Intel HEX for this operation, required for restore or custom")
        p.add_argument("--settings-backup", type=Path, help="same controller's saved target settings JSON")
        p.add_argument("--update-format", action=argparse.BooleanOptionalAction, default=None,
                       help="migrate the settings layout if needed (default on). Turn off only for compatible layouts")
        p.add_argument("--j3-port", help="serial port for physical J3 updates")
        if cmd == "update":
            source = p.add_mutually_exclusive_group()
            source.add_argument("--pickit", action="store_true", help="start with a fresh full PICkit 3 backup")
            socket_power(p)
            source.add_argument("--program", action="store_true",
                                help="start with two matching J3 program reads on OMF-BL v1.1")
            bench(p)
    p = add("flash", "Apply the current preview in the same shell using its exact phrase")
    p.add_argument("--confirm", required=True, help="quoted phrase printed by service plan")
    bench(p)


def display_settings_values(change):
    """Show available field values from either the file or service preview."""
    groups = change.get("values") or {}
    for group in ("retained", "reset", "dropped"):
        fields = groups.get(group)
        if not fields:
            continue
        print(f"{group.title()} ({len(fields)})   Before → After")
        for item in fields:
            before, after = ("—" if item[key] is None else item[key] for key in ("before", "after"))
            print(f"  {item['field']:<40} {before} → {after}")


def display(data):
    if setup := data.get("pickit"):
        print(setup["message"])
        if not setup["found"]:
            print(setup["instructions"])
            if setup["download_url"]:
                print("Download  " + setup["download_url"])
            print("Microchip archive  " + setup["archive_url"])
            if setup.get("browser_opened") is False:
                print("Could not open a browser. Use the link above.")
        return
    version = data["version"] or "unknown"
    patch = {None: "unknown", 0: "absent", 1: "v1"}.get(data["patch"], "unknown")
    loader = _LOADERS.get(data["loader"], data["loader"])
    print(f"{data['mode']}  |  {data['phase']}  |  Firmware {version}  |  Loader {loader}  |  Patch {patch}")
    print(data["message"])
    if data.get("layout_warning") and data["layout_warning"] not in data["message"]:
        print(data["layout_warning"])
    if data.get("mode") in ("pickit", "loader") and not data.get("power_5v"):
        print("Use one interface at a time. Both cables may stay on a qualified fixture. "
              "The PICkit can hold reset. End programmer activity before J3 traffic.")
    if data.get("power_5v"):
        print("PICkit 3 socket power  5.0 V  |  Unplug PICkit USB before changing connections.")
    if data["backup_path"]:
        print("Backup folder  " + data["backup_path"])
        if data.get("backup_kind") == "program" and not data.get("result"):
            settings = "separate settings backup available" if data.get("settings_available") else "settings excluded"
            print(f"J3 program backup  |  {settings}  |  Configuration and user IDs excluded")
    if plan := data["plan"]:
        change = plan["migration"]
        operation = plan["operation"]
        print(f"{plan['route'].upper()}  |  {_OPERATIONS[operation]}  |  "
              f"{plan['version'] or 'unknown'}  |  {_LOADERS.get(plan['loader'], plan['loader'])}  |  "
              f"Patch {'v1' if plan['patch'] else 'off'}")
        before, after = (f"{n:02X}" if n is not None else "unknown"
                         for n in (change["source_format"], change["target_format"]))
        print(f"Format {before} → {after}  |  "
              f"{change['copied']} copied, {change['defaulted']} defaulted, {change['dropped']} dropped")
        display_settings_values(change)
        if operation in ("image", "firmware") and plan["version"] != "custom":
            print("Update settings format  " + ("on" if plan["update_format"] else "off"))
        for warning in change["warnings"]:
            print("• " + warning)
        if plan["allowed"]:
            print("SHA-256  " + plan["sha256"])
            print("Confirmation  " + plan["confirm"])
    elif result := data.get("result"):
        if result.get("program_readback_verified"):
            if "8,192 program words" not in data["message"]:
                print("J3 readback matched all 8,192 program words.")
            if result.get("program_sha256"):
                print("Program SHA-256  " + result["program_sha256"])
        if state := result.get("settings_verification"):
            print(f"Settings verification   {state}")
        if result.get("settings_bytes_verified") is not None:
            print(f"Settings bytes verified   {result['settings_bytes_verified']}/256")


def _file(path, encoding):
    with path.open("rb") as source:
        raw = source.read(524289)
    if len(raw) > 524288:
        raise ValueError("Choose a file of at most 512 KiB.")
    return raw.decode(encoding)


def _plan_params(args):
    """Reject contradictory requests before opening a programmer or serial port."""
    operation = args.operation or ("firmware" if args.route == "j3" else "image")
    if args.route == "j3" and operation != "firmware":
        raise ValueError("J3 can only change firmware. Use J5 for this operation.")
    if args.route != "j3" and args.j3_port:
        raise ValueError("--j3-port applies only to J3 firmware updates.")
    if getattr(args, "program", False) and (args.route != "j3" or args.loader != "omf11"):
        raise ValueError("--program requires J3 firmware with --loader omf11.")
    params = {"route": args.route, "operation": operation}
    if operation != "restore" and not args.loader:
        raise ValueError("Specify --loader stock, omf1 or omf11.")
    if operation in ("bootloader", "restore"):
        if args.target or args.patch or args.settings_backup or args.update_format is not None:
            raise ValueError(f"{operation} takes no version, patch or settings options.")
        if operation == "restore" and (args.loader or not args.image):
            raise ValueError("Restore requires --image controller.hex and takes its loader from the backup.")
    else:
        if not args.target:
            raise ValueError("Choose a target firmware version.")
        if args.target == "custom" and not args.image:
            raise ValueError("Supply a custom Intel HEX file with --image.")
        params.update(version=args.target, patch=args.patch)
    if args.loader:
        params["loader"] = args.loader
    if args.update_format is not None:
        params["update_format"] = args.update_format
    if args.j3_port:
        params["port"] = args.j3_port
    if args.image:
        params["supplied"] = _file(args.image, "ascii")
    if args.settings_backup:
        params["settings_backup"] = _file(args.settings_backup, "utf-8")
    return params


def _open(app, mode, *, ack, port=None, socket_5v=False):
    if mode != "unknown" and app.service.simulated:
        raise ValueError("Simulator active. Omit physical adapters for practice or disconnect before using hardware.")
    params = {"port": port} if mode == "loader" else {}
    if socket_5v:
        params.update(power_5v=True, socket_only=True)
    return app.run("service-open", mode=mode, ack=ack, **params)


def _backup(app, args):
    if args.pickit:
        _open(app, "pickit", ack=args.bench, socket_5v=args.socket_5v)
    if args.program:
        if args.j3_port and (app.service.mode != "loader" or app.service.port != args.j3_port):
            _open(app, "loader", port=args.j3_port, ack=args.bench)
        return app.run("service-backup", kind="program")
    return app.run("service-backup", **({"kind": "settings"} if getattr(args, "settings", False) else {}))


def run(app, args):
    step = args.step
    socket_5v = getattr(args, "socket_5v", False)
    if socket_5v and step != "pickit" and (not args.pickit or getattr(args, "route", "j5") != "j5"):
        raise ValueError("--socket-5v requires --pickit and cannot be used for J3.")
    if step == "setup-pickit":
        if args.directory_path is not None:
            app.ipecmd = save_ipecmd(args.directory_path)
        data = app.run("service-dependencies")
        setup = data["pickit"]
        if args.download and not setup["found"]:
            try:
                setup["browser_opened"] = webbrowser.open_new_tab(setup["download_url"] or setup["archive_url"])
            except (OSError, webbrowser.Error):
                setup["browser_opened"] = False
        return data
    if step in ("pickit", "loader", "unknown"):
        return _open(app, step, ack=step == "unknown" or args.bench, port=getattr(args, "device", None),
                     socket_5v=socket_5v)
    if step in ("info", "detect"):
        return app.run("service-" + step)
    if step == "enter":
        return app.run("service-enter", power_cycle=args.power_cycle)
    if step == "backup":
        if args.j3_port and not args.program:
            raise ValueError("Use --j3-port with --program for an OMF-BL v1.1 readback.")
        return _backup(app, args)
    if step == "flash":
        state = app.run("service-info")
        if not state["plan"]:
            raise ValueError("Run service backup and service plan in this shell before flashing.")
        return app.run("service-flash", token=state["plan"]["token"], confirm=args.confirm,
                       ack=state["simulated"] or args.bench)
    params = _plan_params(args)
    if step == "update":
        if args.json:
            raise ValueError("Interactive update needs text mode. Use service plan in the shell for JSON.")
        if not args.bench and not app.run("service-info")["simulated"]:
            raise PermissionError("Confirm an isolated controller with --bench.")
        _backup(app, args)
    data = app.run("service-plan", **params)
    plan = data["plan"]
    if step == "plan" or not plan["allowed"]:
        return data
    display(data)
    try:
        confirm = input("Type the exact confirmation above to write, or press Enter to cancel. ")
    except EOFError:
        confirm = ""
    if not confirm:
        raise ValueError("Update cancelled. Backup retained.")
    result = app.run("service-flash", ack=data["simulated"] or args.bench, token=plan["token"], confirm=confirm)
    if result["verification_pending"]:
        display(result)
        try:
            response = input("Stop J3 traffic. When ready for the PICkit readback, type VERIFY. ")
        except EOFError:
            response = ""
        if response == "VERIFY":
            return app.run("service-detect")
    return result
