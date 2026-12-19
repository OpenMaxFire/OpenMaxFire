"""Native firmware service pages. The workspace owns every device operation."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import webbrowser

from ...compatibility import PROJECT_CONTACT_EMAIL
from ...programmer import pickit_dependency
from .settings_report import settings_sections
from .widgets import enabled, popup, show_text


_LOADERS = {"stock": "Bixby stock", "omf11": "OMF-BL v1.1", "omf1": "OMF-BL v1.0", "unknown": "Unknown"}
_OPERATIONS = {"firmware": "Firmware only", "bootloader": "Bootloader only",
               "image": "Firmware + bootloader", "restore": "Restore backup"}
_SOURCES = {"sim": "Simulator", "serial": "Serial monitor", "pickit": "PICkit 3",
            "loader": "J3 adapter", "disconnected": "Disconnected"}
_ROUTES = ("J5  ·  PICkit 3", "J3  ·  Serial")
_BENCH = ("Use an isolated low-voltage fixture with no mains or loads. Disconnect all power and USB "
          "before changing wiring. Keep PICkit target power off. Both cables may stay attached only "
          "if the fixture is qualified for both. Use one interface at a time.")
_J5 = _BENCH + " Stop J3 traffic before using J5. The PICkit can hold the PIC in reset."
_J3 = _BENCH + " Before J3 traffic, stop PICkit operations and confirm reset is released."
_SOCKET = ("PICkit 3 supplies 5.0 V during reads and writes. Confirm the PIC16F877A is removed "
           "and alone in an isolated programming socket with no other power. Never connect J3, J5, "
           "an assembled board, mains or another supply in this mode.\n\n"
           "Power may stay on after a read. Unplug PICkit USB before rewiring. Disconnect all other USB and power.")


def _layout(value):
    return f"{value:02X}" if isinstance(value, int) else "Unknown"


def _changes(plan):
    if plan and plan.get("operation") == "bootloader":
        return "Keep the installed firmware and all settings."
    if plan and plan.get("operation") == "restore":
        return "Restore firmware, bootloader and settings from the selected backup."
    if plan and plan["version"] == "custom":
        return "Custom firmware keeps all settings. You must verify that it accepts this format."
    if plan and plan.get("update_format") is False:
        return "Keep all 256 settings bytes unchanged."
    if not plan or not plan.get("migration"):
        return "Review a firmware update on the Flash tab to compare settings."
    m = plan["migration"]
    before, after = _layout(m["source_format"]), _layout(m["target_format"])
    return (f"Format {before} → {after}      Copied {m.get('copied', 0)}      "
            f"Defaulted {m.get('defaulted', 0)}      Dropped {m.get('dropped', 0)}")


def _target(plan, power_5v=False):
    loader = _LOADERS[plan["loader"]]
    patch = "Patch v1" if plan["patch"] else "No patch"
    target = "Custom application" if plan["version"] == "custom" else f"MaxFire {plan['version']}"
    operation = _OPERATIONS.get(plan.get("operation"), "Update")
    route = "PICkit socket · 5.0 V" if power_5v else plan["route"].upper()
    return f"{route}    {operation}    {target}    {loader}    {patch}"


def _review(plan, power_5v=False):
    m = plan["migration"]
    lines = [_target(plan, power_5v), "Supplied HEX" if plan["source"] == "file" else "Built-in catalog"]
    if plan.get("port"):
        lines.append(f"Serial port    {plan['port']}")
    if plan.get("blocker"):
        lines += ["", "Update unavailable", plan["blocker"]]
    lines += ["", _changes(plan)]
    if plan["route"] == "j3" and m.get("changed_bytes") and plan["allowed"]:
        lines.append("After the firmware transfer, J3 updates the settings in a separate step.")
    if m.get("origin") == "saved-backup":
        lines.append("The selected backup replaces all settings.")
    elif m.get("origin") == "unchanged":
        lines.append("All settings remain unchanged.")
    elif m.get("origin") == "field-mapping":
        lines.append("This conversion is a preview. Check calibration on the physical controller.")
    if m.get("warnings"):
        lines += ["", "Review before updating", *["• " + w for w in m["warnings"]]]
    if m.get("repurposed_addresses"):
        lines += ["", "Repurposed bytes", *m["repurposed_addresses"]]
    for title, rows in settings_sections(m):
        lines += ["", title, *rows]
    lines += ["", "SHA-256 checksums"]
    for name, value in (("Original settings", m.get("source_sha256")), ("New settings", m.get("result_sha256")),
                        ("Planned target", plan.get("sha256"))):
        if value:
            lines += [name, value]
    return "\n".join(lines)


def _row(parent, pady=4):
    frame = ttk.Frame(parent)
    frame.pack(fill="x", pady=pady)
    return frame


def _label(parent, text="", style="Muted.TLabel", pady=4):
    label = ttk.Label(parent, text=text, style=style, wraplength=750, justify="left")
    label.pack(fill="x", pady=pady)
    return label


def _button(row, text, command, style="TButton"):
    button = ttk.Button(row, text=text, command=command, style=style)
    button.pack(side="left", padx=(0, 8))
    return button


class ServicePage(ttk.Frame):
    """Review the attached target, preserve it, then authorize one specific plan."""

    def __init__(self, parent, app):
        super().__init__(parent, padding=(14, 8))
        self.app = app
        self.data = {}
        self.busy = False
        self._installed = False
        self.plan = self.supplied = self.settings_backup = None
        self.hex_name = self.settings_name = ""
        self.port = tk.StringVar(self)
        self.patch = tk.BooleanVar(self)
        self.update_format = tk.BooleanVar(self, True)
        self.ack = tk.BooleanVar(self)
        self.version = tk.StringVar(self)
        self.route = tk.StringVar(self, _ROUTES[0])
        self.operation = tk.StringVar(self, _OPERATIONS["image"])
        self._last_operation = "image"
        self._editing = False
        self.loader = tk.StringVar(self, _LOADERS["stock"])

        row = _row(self, 0)
        self.connect = ttk.Button(row, text="Service connection…", command=self._source)
        self.connect.pack(side="right")
        self.builder = ttk.Button(row, text="Image builder…", command=self.app.open_image_builder)
        self.builder.pack(side="right", padx=(0, 8))
        self.heading = ttk.Label(row, text="Firmware service", style="Heading.TLabel")
        self.heading.pack(side="left")
        self.details = _label(self)
        self.contact = ttk.Label(self, style="Warn.TLabel", wraplength=760,
                                 text=f"Unsupported firmware. Please email the model and version to {PROJECT_CONTACT_EMAIL}.")
        self.result = _label(self, "Reading service status…", "Bold.TLabel")
        self.book = ttk.Notebook(self)
        self.book.pack(fill="both", expand=True, pady=(4, 0))
        self.tabs = {}
        for key, name, build in (("backup", "Backup", self._backup_tab),
                                 ("loader", "Bootloader", self._boot_tab),
                                 ("settings", "Settings migration", self._settings_tab),
                                 ("flash", "Flash", self._flash_tab)):
            tab = ttk.Frame(self.book, padding=(12, 9))
            self.book.add(tab, text=name)
            self.tabs[key] = tab
            build(tab)
        for var in (self.route, self.operation, self.version, self.loader, self.patch, self.port, self.update_format):
            var.trace_add("write", self._edited)
        self._enable()

    def _backup_tab(self, tab):
        _label(tab, "Preserve this controller", "Heading.TLabel")
        self.explain = _label(tab)
        row = _row(tab, 8)
        self.backup = _button(row, "Create full backup", self._backup, "Accent.TButton")
        self.program_backup = _button(row, "Back up program over J3", lambda: self._backup("program"))
        self.saved = _button(row, "Settings only…", lambda: self.app.show("backups"))
        self.backup_status = _label(tab, style="Bold.TLabel")
        self.path = _label(tab)
        row = _row(tab)
        self.copy = _button(row, "Copy backup path", self._copy)
        self.to_flash = _button(row, "Choose update →", lambda: self.book.select(self.tabs["flash"]))
        _label(tab, "The backup folder also holds the write journal. Keep it private. "
               "Find the activity log in the workspace under logs/activity.jsonl.")

    def _boot_tab(self, tab):
        _label(tab, "Bootloader mode", "Heading.TLabel")
        self.boot_note = _label(tab)
        row = _row(tab, 10)
        self.detect = _button(row, "Detect", self._detect)
        self.enter = _button(row, "Enter bootloader mode", lambda: self._run("service-enter"), "Accent.TButton")
        self.cycle = _button(row, "Simulate power cycle", lambda: self._run("service-enter", power_cycle=True))
        _label(tab, "OMF-BL v1.1 adds J3 program backups. To change the bootloader, use PICkit 3 and Bootloader only "
               "on the Flash tab. Entry without a power cycle requires the simulator and its application patch.",
               "Muted.TLabel")

    def _settings_tab(self, tab):
        _label(tab, "Settings for the selected firmware", "Heading.TLabel")
        self.change = _label(tab, style="Bold.TLabel")
        self.summary = _label(tab)
        row = _row(tab)
        self.details_btn = _button(row, "View migration report", self._report)
        self.go_plan = _button(row, "Choose firmware →", lambda: self.book.select(self.tabs["flash"]))
        _label(tab, "Update settings format converts compatible settings when required. "
               "Turn it off to keep all 256 bytes when the formats match. "
               "J3 applies verified changes in a separate step after transferring the firmware.", pady=8)

    def _flash_tab(self, tab):
        row = _row(tab)
        self.inputs = []
        self.versions = [p["firmware_version"] for p in self.app.profiles]
        def choice(parent, name, var, choices, width):
            ttk.Label(parent, text=name).pack(side="left", padx=(0, 5))
            box = ttk.Combobox(parent, state="readonly", values=choices, textvariable=var, width=width)
            box.pack(side="left", padx=(0, 12))
            return box

        self.inputs.append(choice(row, "Connection", self.route, _ROUTES, 15))
        self.operation_box = choice(row, "Update", self.operation, tuple(_OPERATIONS.values()), 23)
        self.targets = _row(tab)
        self.inputs.append(choice(self.targets, "Firmware", self.version, self.versions, 9))
        self.inputs.append(choice(self.targets, "Bootloader", self.loader,
                                  [_LOADERS[k] for k in ("stock", "omf11", "omf1")], 16))
        self.apply_patch = ttk.Checkbutton(self.targets, text="Patch v1 (simulator only)", variable=self.patch)
        self.apply_patch.pack(side="left", padx=6)
        self.serial = ttk.Frame(tab)
        self.port_box = self._port_picker(self.serial)
        self.files = _row(tab)
        self.file = _button(self.files, "Load HEX…", lambda: self._choose("hex"))
        self.calibration = _button(self.files, "Load settings…", lambda: self._choose("json"))
        self.clear = _button(self.files, "Clear files", self._clear)
        self.format_toggle = ttk.Checkbutton(self.files, text="Update settings format", variable=self.update_format)
        self.format_toggle.pack(side="left", padx=6)
        self.origin = _label(tab, pady=2)
        self.review_note = _label(tab, style="Bold.TLabel")
        self.warning = _label(tab, style="Warn.TLabel")
        row = _row(tab)
        self.preview = _button(row, "Review update", self._preview, "Accent.TButton")
        self.report = _button(row, "Full report", self._report)
        self.write = _button(row, "Flash…", self._confirm, "Stop.TButton")

    def _port_picker(self, parent, selected=None):
        if selected is None:
            selected = self.port
        ttk.Label(parent, text="J3 serial port").pack(side="left", padx=(0, 6))
        ports = ttk.Combobox(parent, state="readonly", textvariable=selected, width=25)
        ports.pack(side="left", padx=(0, 8))

        def scanned(data):
            if ports.winfo_exists():
                choices = [p["device"] for p in data["ports"]]
                ports.configure(values=choices)
                if selected.get() not in choices:
                    selected.set("")
                if not choices:
                    messagebox.showinfo("J3", "No serial ports found.", parent=parent)
        _button(parent, "Scan ports", lambda: self.app.call("ports", scanned))
        return ports

    def _source(self):
        win = popup(self, "Service connection")
        body = ttk.Frame(win, padding=16)
        body.pack(fill="both", expand=True)
        _label(body, "Choose a service session", "Heading.TLabel")
        mode = tk.StringVar(win)
        choices = (("pickit", "Read the whole chip with PICkit 3"),
                   ("loader", "Identify a bootloader already running on J3"),
                   ("unknown", "Try unsupported firmware 2.73 in the simulator"))
        for value, title in choices:
            ttk.Radiobutton(body, text=title, value=value, variable=mode).pack(anchor="w", pady=3)
        desc = ttk.Label(body, text="Select a session to see connection options.",
                         wraplength=470, style="Muted.TLabel")
        desc.pack(fill="x", pady=8)
        ports = ttk.Frame(body)
        current = self.data.get("port") if self.data.get("mode") in ("serial", "loader") else None
        selected = tk.StringVar(win, current or "")
        self._port_picker(ports, selected)
        tools = ttk.Frame(body)
        tool_status = _label(tools)
        tool_status.configure(wraplength=470)
        setup = ttk.Frame(tools)
        steps = _label(setup)
        steps.configure(wraplength=470)
        links = _row(setup)
        buttons = _row(tools)
        launcher = self.app.workspace.ipecmd
        approved = tk.BooleanVar(win)
        consent = ttk.Checkbutton(body, variable=approved)
        power = tk.BooleanVar(win)

        def power_changed():
            approved.set(False)
            desc.configure(text=_SOCKET if power.get() else _J5 + " The 5.0 V option is for a removed chip only. "
                           "Use a trusted Microchip launcher.")
            consent.configure(text="Removed PIC16F877A in an isolated socket, no other power." if power.get()
                              else "Fixture checked, J3 idle, target powered separately.")

        power_box = ttk.Checkbutton(body, text="Power target from PICkit 3 at 5.0 V",
                                    variable=power, command=power_changed)
        warning = "Starting a service session closes the previous connection and clears any pending update."
        notice = _label(body, warning, "Warn.TLabel")
        notice.configure(wraplength=470)
        row = _row(body, 8)

        def open_vendor(url):
            try:
                if webbrowser.open_new_tab(url):
                    return
            except (OSError, webbrowser.Error):
                pass
            show_text(win, "Microchip download", "Could not open a browser. Copy this link:\n\n" + url,
                      "Microchip-download.txt")

        download = _button(links, "Download", lambda: open_vendor(info["download_url"]))
        _button(links, "Microchip archives", lambda: open_vendor(info["archive_url"]))
        info = {}

        def check_tool():
            info.update(pickit_dependency(launcher))
            if info["found"]:
                setup.pack_forget()
                tool_status.configure(text=info["message"], style="Muted.TLabel")
            else:
                setup.pack(before=buttons, fill="x")
                message = (f"IPECMD not found. PICkit 3 requires {info['name']} {info['version']}."
                           if info["missing"] else info["message"])
                tool_status.configure(text=message, style="Warn.TLabel")
                steps.configure(text=info["instructions"])
                download.configure(text=f"Download MPLAB X {info['version']}")
                enabled(download, bool(info["download_url"]))
            enabled(submit, info["found"])
            return info["found"]

        def choose_tool():
            nonlocal launcher
            name = filedialog.askopenfilename(
                parent=win, title="Choose Microchip MPLAB X IPE 6.20 launcher",
                filetypes=[("IPECMD", ("ipecmd.sh", "ipecmd", "ipecmd.exe")), ("All files", "*")],
            )
            if name:
                launcher = Path(name)
                change()

        def auto_detect():
            nonlocal launcher
            launcher = None
            change()

        _button(buttons, "Choose IPECMD…", choose_tool)
        _button(buttons, "Auto-detect", auto_detect)

        def change(*_):
            approved.set(False)
            power.set(False)
            kind = mode.get()
            notice.configure(text=warning)
            consent.pack(before=notice, anchor="w", pady=6)
            if kind == "pickit":
                tools.pack(before=consent, fill="x", pady=4)
                power_box.pack(before=consent, anchor="w")
                power_changed()
                check_tool()
            else:
                tools.pack_forget()
                power_box.pack_forget()
                consent.configure(text="Start a separate simulation." if kind == "unknown" else
                                  "Fixture checked, PICkit idle, bootloader running.")
                desc.configure(text="A simulated unsupported controller allows only backup and flash."
                               if kind == "unknown" else _J3 + " For OMF-BL v1.1, save settings from the "
                               "running application first. Older loaders need a PICkit backup.")
                enabled(submit, True)
            if kind == "loader":
                ports.pack(before=consent, fill="x", pady=4)
            else:
                ports.pack_forget()
            submit.configure(text={"unknown": "Start demo", "pickit": "Read PICkit 3", "loader": "Identify J3"}[kind])

        def connect():
            if not mode.get():
                return
            if not approved.get():
                notice.configure(text=warning + " Check the confirmation box to continue.")
                return
            if mode.get() == "loader" and not selected.get():
                notice.configure(text=warning + " Choose a serial port for J3.")
                return
            if mode.get() == "pickit" and not check_tool():
                return
            if not self.app._confirm_end(win):
                return
            params = {"mode": mode.get(), "ack": True}
            if mode.get() == "loader":
                params["port"] = selected.get()
            elif mode.get() == "pickit":
                if power.get():
                    if not messagebox.askokcancel("Supply 5.0 V to the socket?", _SOCKET,
                                                  default="cancel", parent=win):
                        power.set(False)
                        power_changed()
                        return
                    params.update(power_5v=True, socket_only=True)
                self.app.workspace.ipecmd = launcher
            win.destroy()
            self._run("service-open", **params)
        submit = _button(row, "Connect", connect, "Accent.TButton")
        _button(row, "Cancel", win.destroy)
        enabled(submit, False)
        mode.trace_add("write", change)

    @property
    def _conditions(self):
        if self.data.get("power_5v"):
            return _SOCKET
        return _J3 if self.data.get("mode") == "loader" else _J5

    def _backup(self, kind=None):
        if self.data["mode"] == "pickit" and not messagebox.askokcancel(
                "Back up with PICkit 3", self._conditions + "\n\nConfirm these conditions before reading the chip.",
                default="cancel", parent=self):
            return
        if self.data["mode"] == "loader":
            kind = "program"
            if not messagebox.askokcancel(
                "Back up over J3", _J3 + "\n\nUse the same controller in its OMF-BL v1.1 startup window. "
                "Two reads take about 40 seconds. Settings are separate.",
                default="cancel", parent=self,
            ):
                return
        self._run("service-backup", **({"kind": kind} if kind else {}))

    def _detect(self):
        mode = self.data["mode"]
        if mode in ("loader", "pickit"):
            message = self._conditions + (" The controller is already in the bootloader." if mode == "loader"
                                          else " PICkit 3 will read the whole chip.")
            if self.data.get("verification_pending"):
                message += " Verify the same controller used for the J3 update."
            if not messagebox.askokcancel("Detect", message + "\n\nConfirm before reading the chip.",
                                          default="cancel", parent=self):
                return
        self._run("service-detect")

    def _copy(self):
        if path := self.data.get("backup_path"):
            self.clipboard_clear()
            self.clipboard_append(path)
            self.app.note("Backup path copied.")

    def _choose(self, suffix):
        title = {"bootloader": "Choose a recognized bootloader HEX",
                 "restore": "Choose controller.hex from this controller's full backup"}.get(
                     self.operation_id, "Choose a matching firmware image")
        path = filedialog.askopenfilename(
            parent=self, title=title if suffix == "hex" else "Choose this controller's backup for the target format",
            filetypes=[(suffix.upper(), f"*.{suffix} *.{suffix.upper()}"), ("All files", "*")],
        )
        if not path:
            return
        try:
            with Path(path).open("rb") as f:
                data = f.read(524289)
            if not data or len(data) > 524288:
                raise ValueError("Choose a nonempty file up to 512 KiB.")
            text = data.decode("utf-8-sig")
        except (ValueError, OSError) as exc:
            messagebox.showerror("Could not open file", str(exc), parent=self)
            return
        if suffix == "hex":
            self.supplied, self.hex_name = text, Path(path).name
        else:
            self.settings_backup, self.settings_name = text, Path(path).name
        self._edited()

    def _clear(self):
        self.supplied = self.settings_backup = None
        self.hex_name = self.settings_name = ""
        self._edited()

    def _preview(self):
        op = self.operation_id
        params = {"route": "j3" if self.j3 else "j5", "operation": op}
        if op != "restore":
            params["loader"] = self.loader_id
        if op in ("firmware", "image"):
            params.update(version=self.version.get().lower(), patch=self.patch.get(),
                          update_format=self.version.get() != "Custom" and self.update_format.get())
            if self.settings_backup is not None:
                params["settings_backup"] = self.settings_backup
        if self.j3 and not self.data["simulated"] and self.data["mode"] != "loader":
            if not messagebox.askokcancel(
                "Review J3 firmware", _J5 + " PICkit 3 will read the controller again. "
                "Wait for the read to finish and reset to be released before using J3.", default="cancel", parent=self,
            ):
                return
            params["port"] = self.port.get()
        if self.supplied is not None:
            params["supplied"] = self.supplied
        self._run("service-plan", **params)

    def _report(self):
        if self.plan:
            show_text(self, "Firmware review", _review(self.plan, self.data.get("power_5v")), "update-review.txt")

    def _confirm(self):
        plan = self.plan
        if not plan or not plan["allowed"] or self.busy:
            return
        sim = self.data["simulated"]
        win = popup(self, "Confirm firmware update")
        body = ttk.Frame(win, padding=16)
        body.pack(fill="both", expand=True)
        _label(body, "Simulated update" if sim else "Write to this chip", "Heading.TLabel")
        _label(body, _target(plan, self.data.get("power_5v")), "Bold.TLabel")
        _label(body, _changes(plan))
        if self.j3 and plan["migration"].get("changed_bytes"):
            _label(body, "Keep J3 connected during the separate settings update after the firmware transfer.",
                   "Warn.TLabel").configure(wraplength=520)
        if (plan.get("migration") or {}).get("origin") == "saved-backup":
            _label(body, "This replaces the current settings with the selected settings backup.",
                   "Warn.TLabel").configure(wraplength=520)
        if plan["version"] == "custom":
            _label(body, "After this update only backup and flash will be available.",
                   "Warn.TLabel").configure(wraplength=520)
        warnings = (plan.get("migration") or {}).get("warnings", [])
        if warnings:
            _label(body, warnings[0], "Warn.TLabel").configure(wraplength=520)
        if not sim:
            prompt = (_J3 if self.j3 else self._conditions) + " This is the same chip as the current backup."
            if self.j3:
                prompt += (f" The bootloader is active on {plan['port']}. "
                           "J3 cannot verify which individual controller is attached.")
            _label(body, prompt, "Warn.TLabel").configure(wraplength=520)
        _label(body, f"Type exactly     {plan['confirm']}", "Bold.TLabel")
        entry = ttk.Entry(body, width=50)
        entry.pack(fill="x", pady=4)
        entry.focus_set()
        self.ack.set(False)
        if not sim:
            ttk.Checkbutton(body, text="I confirm the conditions above and accept the risk of damage.",
                            variable=self.ack).pack(anchor="w", pady=5)
        custom = tk.BooleanVar(win, plan["version"] != "custom")
        if not custom.get():
            ttk.Checkbutton(body, text="I verified the custom application and its settings compatibility.",
                            variable=custom).pack(anchor="w", pady=5)
        row = _row(body, 8)
        _button(row, "Cancel", win.destroy)

        def apply():
            if self.plan is plan and entry.get() == plan["confirm"] and (self.ack.get() or sim) and custom.get():
                value = entry.get()
                win.destroy()
                self._run("service-flash", token=plan["token"], confirm=value, ack=True)
            else:
                messagebox.showerror("Confirmation", "Check the confirmation and all required conditions.", parent=win)
        action = {"bootloader": "Write bootloader", "restore": "Restore backup",
                  "image": "Write image"}.get(plan.get("operation"), "Write firmware")
        _button(row, "Apply to simulator" if sim else action, apply, "Stop.TButton")

    @property
    def operation_id(self):
        return next(k for k, value in _OPERATIONS.items() if value == self.operation.get())

    @property
    def loader_id(self):
        return next(k for k, value in _LOADERS.items() if value == self.loader.get())

    @property
    def j3(self):
        return self.route.get() == _ROUTES[1]

    def activate(self):
        if not self.busy and not self._installed:
            self._run("service-info")
        self._installed = False

    def invalidate(self):
        # Settings edits elsewhere invalidate a preview even before the next device check.
        self.data = {}
        self.plan = None
        self._enable()

    def _run(self, action, *, prior_error=None, **params):
        if self.busy or self.app.switching:
            return
        self.busy = True
        self.plan = None
        self._enable()
        self.app._update_header()
        for name, page in self.app.pages.items():
            if name != "service":
                self.app.book.tab(page, state="disabled")
        self.result.configure(text={
            "service-plan": "Checking firmware and settings…",
            "service-flash": "Writing and verifying. Leave the connection in place.",
            "service-backup": ("Comparing two J3 reads. Allow about 40 seconds…"
                               if params.get("kind") == "program" else "Reading and verifying the backup…"),
        }.get(action, "Checking the controller…"), style="Bold.TLabel")
        previous = dict(self.app.connection)

        def finish():
            self.busy = False
            for page in self.app.pages.values():
                self.app.book.tab(page, state="normal")
            self.app._update_header()

        def failed(error):
            finish()
            self._enable()
            self.result.configure(text=error, style="Warn.TLabel")
            if action == "service-open":
                self.app._failed_connection(error)
            elif action != "service-info":
                # Some failures revoke the backup or invalidate the attached image.
                # Refresh permissions only. Never retry a write.
                self._run("service-info", prior_error=error)

        def ready(data):
            finish()
            if any(data["connection"].get(k) != previous.get(k)
                   for k in ("session_id", "restricted", "connected", "profile")):
                self.app._install(data, service=data)
            else:
                if action == "service-open":
                    self.data = {}
                self.load(data, reviewed=action == "service-plan")
            if prior_error:
                self._show_result(data, str(prior_error), error=True)
        self.app.call(action, ready, on_error=failed, **params)

    def _show_result(self, data, message, *, error=False):
        result = data.get("result") or {}
        status = result.get("settings_verification")
        verified = result.get("settings_bytes_verified")
        if status or (result.get("route") == "j3" and verified is not None):
            message += "\nSettings " + (status or "verification")
            if verified is not None:
                message += f"    ·    {verified} of 256 bytes verified"
            error = error or status != "verified"
        self.result.configure(text=message, style="Warn.TLabel" if error else "Bold.TLabel")

    def load(self, data, *, reviewed=False):
        initial = (not self.data or self.data["mode"] != data["mode"]
                   or self.data.get("power_5v") != data.get("power_5v"))
        new_backup = (self.data.get("backup_kind") != data.get("backup_kind")
                      or self.data.get("backup_path") != data.get("backup_path"))
        self.data = data
        self._installed = self.app.active != "service"
        mode = data["mode"]
        permitted = data["can_flash"]
        unsupported = data["unsupported"]
        version = data.get("version") or "Unknown"
        program = data.get("backup_kind") == "program"
        direct = mode == "loader" and data["loader"] == "omf11"
        if initial or new_backup:
            self._editing = True
            try:
                self.route.set(_ROUTES[1 if program or direct else 0])
                self.operation.set(_OPERATIONS["firmware" if self.j3 else "image"])
                self.version.set(version if version in self.versions else "")
                self.loader.set(_LOADERS[data["loader"] if data["loader"] != "unknown" else "stock"])
                self.patch.set(bool(data["patch"] == 1 and data["simulated"] and not program))
                self.update_format.set(not program or bool(data.get("settings_available")))
                if initial:
                    self.port.set("")
                self.supplied = self.settings_backup = None
                self.hex_name = self.settings_name = ""
            finally:
                self._editing = False
            self._edited()
        self.plan = data.get("plan") if reviewed else None
        source = "PICkit 3 · 5.0 V · Socket only" if data.get("power_5v") else _SOURCES[mode]
        self.heading.configure(text=f"{source}    /    {data['phase'].title()}")
        patch = data["patch"]
        marker = "Unknown" if patch is None else f"v{patch}" if patch else "No marker"
        self.details.configure(text=f"Firmware   {version}       Format   {_layout(data['format'])}       "
                               f"Bootloader   {_LOADERS[data['loader']]}       Patch   {marker}")
        if unsupported and not data.get("layout_warning"):
            self.contact.pack(before=self.result, fill="x", pady=2)
        else:
            self.contact.pack_forget()
        message = data["message"]
        if unsupported and PROJECT_CONTACT_EMAIL in message:
            # The separate contact banner covers the standard notice. Keep
            # useful evidence, especially a damaged application's CRC result.
            message = (message.partition("Unverified firmware.")[0].strip()
                       or "Only backup and flash are available. Keep all private identifiers out of reports.")
        if warning := data.get("layout_warning"):
            if warning not in message:
                message += "\n" + warning
        self._show_result(data, message, error=bool(data.get("layout_warning")))
        explanation = {
            "sim": "Back up the simulated controller to a local folder. Install OMF-BL v1.1 to try J3 readback.",
            "serial": "Save the settings here first. Then choose Service connection and identify OMF-BL v1.1 "
                      "on this same J3 port for a program backup, or use PICkit 3 for a full backup.",
            "disconnected": "Choose Service connection to read a PICkit 3 or identify a running J3 bootloader. "
                            "Use Connection above for regular monitoring or a simulator.",
            "pickit": "Back up firmware, bootloader, configuration, IDs and all 256 settings bytes locally. "
                      "Keep the same chip connected through the review.",
            "loader": "This loader needs a PICkit 3 backup before an update. Choose Service connection to switch.",
        }
        if direct or (data["simulated"] and data["loader"] == "omf11"):
            explanation[mode] = ("J3 compares two reads of the firmware and bootloader. Settings, user IDs and "
                                 "configuration are separate. Use a full PICkit 3 backup to restore the whole chip.")
        self.explain.configure(text=explanation[mode])
        self.backup.configure(text="Back up settings" if mode == "serial" else
                              "Back up program over J3" if direct else "Create full backup")
        if permitted:
            status = ("Program verified. Only J3 firmware updates are available." if program else
                      "Full backup verified. Choose an update.")
        else:
            status = "Flash is locked until a fresh backup is verified for this controller."
        self.backup_status.configure(text=status)
        self.path.configure(text=str(data.get("backup_path") or ""))
        self.boot_note.configure(text={
            "application": "Choose Detect to read the application patch marker.",
            "bootloader": "Choose Detect to confirm the bootloader identity.",
            "programmer": "Choose Detect to read the controller with PICkit 3 and check its firmware.",
        }.get(data["phase"], "Choose a service connection first."))
        if not permitted and self.book.select() == str(self.tabs["flash"]):
            self.book.select(self.tabs["backup"])
        self._enable()
        if data.get("verification_pending"):
            self.book.select(self.tabs["loader"])

    def _edited(self, *_):
        if self._editing:
            return
        self.plan = None
        self._editing = True
        try:
            if self.data.get("power_5v"):
                self.route.set("PICkit socket")
            elif self.data.get("backup_kind") == "program":
                self.route.set(_ROUTES[1])
            if self.j3:
                self.operation.set(_OPERATIONS["firmware"])
            op = self.operation_id
            if op != self._last_operation and {op, self._last_operation} != {"firmware", "image"}:
                # Never carry a loader or controller backup into a different operation.
                self.supplied, self.hex_name = None, ""
            self._last_operation = op
            if op == "firmware" and self.data:
                self.loader.set(_LOADERS[self.data["loader"]])
            elif op == "bootloader":
                self.version.set(self.data.get("version") or "")
            if self.version.get() == "Custom" and not (self.j3 and self.loader_id in ("omf1", "omf11")):
                self.version.set("")
            if op in ("bootloader", "restore") or self.version.get() == "Custom" or not self.update_format.get():
                self.settings_backup, self.settings_name = None, ""
            if (op in ("bootloader", "restore") or self.version.get() == "Custom"
                    or self.loader_id not in ("omf1", "omf11")):
                self.patch.set(False)
        finally:
            self._editing = False
        self._enable()

    def _enable(self):
        d = self.data
        ready = bool(d) and not self.busy
        supported = ready and not d["unsupported"]
        can_flash = ready and d["can_flash"]
        plan = self.plan
        enabled(self.connect, not self.busy)
        enabled(self.builder, not self.busy)
        verification = ready and d.get("verification_pending", False)
        for key, flag in (("loader", supported or verification), ("settings", supported), ("flash", can_flash)):
            # Leave the current page visible while a long operation is in progress.
            if not self.busy:
                self.book.tab(self.tabs[key], state="normal" if flag else "disabled")
        enabled(self.backup, ready and d["can_backup"] and not verification)
        show_program = d.get("simulated") and d["loader"] == "omf11"
        enabled(self.program_backup, ready and show_program and d["can_backup"])
        if show_program:
            self.program_backup.pack(side="left", before=self.saved, padx=(0, 8))
        else:
            self.program_backup.pack_forget()
        enabled(self.saved, supported and "backups" in self.app.pages)
        enabled(self.copy, ready and d["backup_path"])
        enabled(self.to_flash, can_flash)
        enabled(self.go_plan, can_flash)
        enabled(self.detect, verification or (supported and d["mode"] != "disconnected"))
        self.detect.configure(text="Detect and verify J3 update" if verification else "Detect")
        enabled(self.enter, supported and d["can_enter"])
        enabled(self.cycle, supported and d["can_cycle"])
        op = self.operation_id
        program = d.get("backup_kind") == "program"
        has_settings = not program or d.get("settings_available", False)
        firmware = op in ("firmware", "image")
        restore = op == "restore"
        enabled(self.inputs[0], can_flash and not program and not d.get("power_5v"))
        enabled(self.operation_box, can_flash and not self.j3)
        if restore:
            self.targets.pack_forget()
        elif not self.targets.winfo_manager():
            self.targets.pack(fill="x", before=self.files, pady=4)
        custom = self.version.get() == "Custom"
        offer_custom = self.j3 and d.get("loader") in ("omf1", "omf11")
        self.inputs[1].configure(values=self.versions + (["Custom"] if offer_custom else []))
        enabled(self.inputs[1], can_flash and firmware)
        enabled(self.inputs[2], can_flash and op in ("image", "bootloader"))
        if firmware and d.get("simulated"):
            self.apply_patch.pack(side="left", padx=6)
        else:
            self.apply_patch.pack_forget()
        enabled(self.apply_patch, can_flash and firmware and d["simulated"]
                and self.loader_id in ("omf1", "omf11") and not custom)
        enabled(self.file, can_flash)
        self.file.configure(text="Load controller.hex…" if restore else
                            "Load loader HEX…" if op == "bootloader" else "Load HEX…")
        if custom or not firmware:
            self.format_toggle.pack_forget()
        else:
            self.format_toggle.pack(side="left", padx=6)
        enabled(self.format_toggle, can_flash and has_settings and firmware and not custom)
        enabled(self.calibration, can_flash and has_settings and firmware and self.update_format.get() and not custom)
        enabled(self.clear, can_flash and (self.supplied is not None or self.settings_backup is not None))
        source = self.hex_name or ("Select controller.hex" if restore else
                                   "Load a complete HEX file" if custom else "Built-in")
        keep = op == "bootloader" or custom or not self.update_format.get()
        settings = self.settings_name or ("From backup" if restore else "Unchanged" if keep else "Automatic")
        self.origin.configure(text=f"Image   {source}      Settings   {settings}")
        needs_port = self.j3 and not d.get("simulated", True) and d.get("mode") != "loader"
        if needs_port:
            self.serial.pack(fill="x", before=self.files, pady=4)
        else:
            self.serial.pack_forget()
        for w in self.serial.winfo_children():
            enabled(w, can_flash)
        enabled(self.preview, can_flash and (not firmware or self.version.get())
                and (restore or self.loader_id != "unknown") and (not needs_port or self.port.get())
                and (not (custom or restore) or self.supplied is not None))
        enabled(self.report, bool(plan))
        enabled(self.details_btn, bool(plan))
        enabled(self.write, can_flash and plan and plan["allowed"])
        self.write.configure(text="Simulate flash…" if d.get("simulated") else "Flash…")
        self.change.configure(text=_changes(plan))
        migration = (plan or {}).get("migration") or {}
        warnings = migration.get("warnings") or []
        if warnings:
            summary = warnings[0]
        elif plan:
            summary = "Review the complete report for field details."
        else:
            summary = ("Select the target version on Flash. Choose Load settings to restore a previous backup "
                       "from this same controller for that version.")
        self.summary.configure(text=summary)
        self.review_note.configure(text=_changes(plan) if plan else
                                   "Check the target and settings before flashing.")
        warning = {
            "firmware": "Keep the installed bootloader. Review any settings changes before confirming.",
            "bootloader": "Keep the current firmware and settings. Choose a loader or supply a matching loader HEX.",
            "image": "PICkit 3 can replace the firmware, bootloader and settings.",
            "restore": "Select controller.hex from this controller’s earlier full backup. The settings will be replaced.",
        }[op]
        if custom:
            warning = "Custom HEX requires a complete application or PICkit dump. Only backup and flash will be available."
        elif program and not has_settings:
            warning = "No settings paired. Use a compatible layout or save settings first on this same J3 port."
        elif firmware and keep:
            warning = "All 256 settings bytes stay unchanged. The target firmware must use the same format."
        elif self.j3 and not program:
            warning = "J3 keeps the bootloader. Choose J5 to change it or restore a full backup."
        if plan:
            warning = plan.get("blocker") or (warnings[0] if warnings else "Ready for confirmation.")
            if (plan.get("migration") or {}).get("origin") == "saved-backup" and not plan.get("blocker"):
                warning = "The selected backup will replace all current settings."
            if plan.get("port") and plan["allowed"] and d.get("mode") == "pickit":
                warning = ("J5 readback matched. Use the same target on J3 once the PICkit is idle "
                           "and reset is released.")
        self.warning.configure(text=warning, style="Good.TLabel" if plan and plan["allowed"]
                               and not warnings else "Warn.TLabel")
