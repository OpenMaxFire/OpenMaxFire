"""Native fuel controls, readback and recovery. Writes use the simulator's guarded plans."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from .widgets import Table, enabled, open_file, popup, save_file, show_text


_LEVELS = ("fan", "feed", "ash_increment")
_LABELS = {
    "fan": "Exhaust fan",
    "feed": "Fuel feed",
    "ash_increment": "Ash per feed",
    "convection_tc_25_percent": "TC at 25% fan",
    "convection_tc_100_percent": "TC at full fan",
    "ratio_ash_trimpot_mode": "Ratio / ash trim mode",
    "disable_auto_restart": "Disable auto restart",
    "thermostat_heat_level": "Thermostat heat",
    "ash_dump_heat_level": "Dump heat level",
    "data_format": "Data format",
    "individualization_spare": "Identity spare",
}


def field_label(name, with_bank=False):
    parts = name.split(".")
    bank = parts.pop(0)[-1].upper() if parts[0] in ("fuel_a", "fuel_b") else None
    key = parts[0]
    text = _LABELS.get(key, key.removesuffix("_percent").replace("_", " ").capitalize())
    if len(parts) > 1:
        text += " · " + parts[1].replace("_", " ")
    return f"Fuel {bank} · {text}" if bank and with_bank else text


def field_value(value, unit=""):
    if value is None or value == "":
        return "-"
    if type(value) is bool:
        return "Yes" if value else "No"
    return str(value) + (unit if unit == "%" else f" {unit}" if unit else "")


def _status(state):
    check = state["checksum"]
    return (f"Format {state['image_format']}   ·   Expected {state['data_format']}         "
            f"Checksum {check['stored']}   ·   Calculated {check['calculated'] or 'unknown'}")


def _issues(review):
    return "\n".join(issue["message"] for issue in review["issues"])


def _readback(state):
    lines = ["OpenMaxFire settings", _status(state), f"SHA-256   {state['sha256']}", ""]
    if not state["validation"]["valid"]:
        lines.extend([_issues(state["validation"]), ""])
    lines.append(f"{'Setting':41} {'Saved':20} {'Address':8} Raw bytes")
    for field in state["fields"]:
        value = field_value(field["value"], field["unit"])
        lines.append(f"{field_label(field['name'], True):41} {value:20} {field['address']:8} {field['raw']}")
    return "\n".join(lines)


def _backup(parent, app):
    def save(result):
        if save_file(parent, f"openmaxfire-{result['firmware_version']}-backup.json", result["document"]):
            app.note("Saved all 256 bytes of the current settings.")
    app.call("backup", save)


def _diff_rows(changes):
    return [(field_label(row["name"], True), field_value(row["before"], row["unit"]),
             field_value(row["after"], row["unit"])) for row in changes]


def _changes(parent, data, *, verified=False):
    tabs = ttk.Notebook(parent)
    tabs.pack(fill="both", expand=True, pady=10)
    rows = _diff_rows(data["field_changes"])
    if rows:
        labels = ("Before", "Readback") if verified else ("Stored", "Proposed")
        fields = Table(tabs, [("Setting", 298), (labels[0], 132), (labels[1], 132)], height=7)
        fields.rows(rows)
        tabs.add(fields, text=f"Settings ({len(rows)})")
    raw = Table(tabs, [("Address", 75), ("Setting", 302), ("Before", 84), ("After", 84)], height=7)
    raw.rows([(row["address"], ", ".join(field_label(k, True) for k in row["fields"]) or "Unmapped byte",
               row["before"], row["after"]) for row in data["plan"]["changes"]])
    tabs.add(raw, text="Changed bytes")
    source = data.get("loaded_backup")
    if source:
        loaded = Table(tabs, [("Setting", 304), ("Saved value", 170), ("Address", 85)], height=7)
        loaded.rows([(field_label(f["name"], True), field_value(f["value"], f["unit"]), f["address"])
                     for f in source["fields"]])
        tabs.add(loaded, text="Loaded backup")


def _receipt(parent, result):
    execution = result["execution"]
    done = result["applied"]
    win = popup(parent, "Verified in simulator" if done else "Review simulator result")
    box = ttk.Frame(win, padding=14)
    box.pack(fill="both", expand=True)
    ttk.Label(box, text=execution["message"], wraplength=550,
              style="Good.TLabel" if done else "Warn.TLabel").pack(anchor="w")
    if execution.get("observed_checksum"):
        ttk.Label(box, text=f"Checksum read back   {execution['observed_checksum']}").pack(anchor="w")
    if execution.get("recovery_required"):
        ttk.Label(box, text="Save the original backup below and use Recover under Backups.",
                  style="Warn.TLabel").pack(anchor="w")
    _changes(box, result, verified=done)
    actions = ttk.Frame(box)
    actions.pack(fill="x")
    if result.get("backup_document"):
        ttk.Button(actions, text="Save original backup...", command=lambda: save_file(
            win, f"before-{result['plan']['intent']}-{result['firmware_version']}.json",
            result["backup_document"])).pack(side="left")
    record = {k: result[k] for k in ("firmware_version", "simulated", "execution", "plan", "field_changes")}
    ttk.Button(actions, text="Save result...", command=lambda: save_file(
        win, "openmaxfire-result.json", record)).pack(side="left", padx=6)
    ttk.Button(actions, text="Done", command=win.destroy).pack(side="right")


def review_change(parent, app, data, action, params, *, on_verified=None):
    """Show the source-bound plan. Accept only an explicit simulator confirmation."""
    if not parent.winfo_exists():
        return
    if not data["preflight"]["valid"]:
        reason = _issues(data["preflight"])
        if data.get("loaded_backup"):
            show_text(parent, "Backup rejected", reason + "\n\n" + _readback(data["loaded_backup"]))
        else:
            messagebox.showerror("Change blocked", reason, parent=parent)
        return
    plan = data["plan"]
    repair = plan["intent"] == "repair_checksum"
    if not plan["operations"]:
        messagebox.showinfo("Already verified", "Stored and calculated checksums match." if repair else
                            "These settings already match the readback.", parent=parent)
        return
    title = {"recover": "Review recovery", "restore": "Review restore",
             "repair_checksum": "Review checksum repair"}.get(plan["intent"], "Review fuel changes")
    win = popup(parent, title)
    box = ttk.Frame(win, padding=14)
    box.pack(fill="both", expand=True)
    session = app.connection["session_id"]
    can_apply = app.simulated and data["simulated"] and not app.connection.get("read_only")
    ttk.Label(box, text=f"{len(plan['changes'])} changed bytes     ·     "
              f"Checksum   {plan['source_checksum']}  to  {plan['target_checksum']}",
              style="Heading.TLabel").pack(anchor="w")
    _changes(box, data)
    note = ("An automatic backup precedes this change. All 256 bytes will be checked afterward."
            if can_apply else "Read-only preview. Hardware writes are disabled.")
    ttk.Label(box, text=note, wraplength=560).pack(anchor="w")
    actions = ttk.Frame(box)
    actions.pack(fill="x", pady=(10, 0))
    ttk.Button(actions, text="Cancel" if can_apply else "Close", command=win.destroy).pack(side="right")
    if not can_apply:
        return

    def finish(result):
        if not parent.winfo_exists() or app.connection["session_id"] != session:
            return
        if not result["preflight"]["valid"]:
            messagebox.showerror("Change blocked", _issues(result["preflight"]), parent=parent)
            return
        if result["applied"] and on_verified:
            on_verified(result)
        app.settings_changed()
        _receipt(parent, result)

    def apply():
        win.destroy()
        if not app.simulated or app.connection["session_id"] != session:
            app.note("Connection changed. Read back the settings again.")
            return
        request = {**params, "source_sha256": data["source_sha256"], "apply": True}
        app.call(action, finish, **request)

    confirm = ttk.Button(actions, text="Apply to simulator", command=apply, style="Accent.TButton")
    confirm.pack(side="right", padx=8)
    if repair:
        enabled(confirm, False)
        acknowledged = tk.BooleanVar(win)
        ttk.Checkbutton(box, text="I verified the stored values against a known backup.",
                        variable=acknowledged,
                        command=lambda: enabled(confirm, acknowledged.get())).pack(anchor="w")


class _ReadbackPage(ttk.Frame):
    """Cache one verified read per connection until a change or a manual refresh."""

    def __init__(self, parent, app):
        super().__init__(parent, padding=(12, 8))
        self.app = app
        self.data = None
        self.reading = False
        self.generation = 0
        self.status_text = tk.StringVar(self, "Waiting for readback.")

    def activate(self):
        if self.data is None and self.app.connected:
            self._read()

    def invalidate(self):
        self.generation += 1
        self.data = None
        self.status_text.set("Read the settings again.")
        self._ready(False)

    def _read(self):
        if self.reading or not self.app.connected:
            return
        generation = self.generation
        self.reading = True
        self.data = None
        self._ready(False)
        self.status_text.set("Reading settings...")

        def failed(message):
            if self.winfo_exists():
                self.reading = False
                self.status_text.set("Readback failed. Try again.")
                messagebox.showerror("Settings", message, parent=self)

        def received(data):
            if not self.winfo_exists():
                return
            self.reading = False
            if self.generation != generation:
                self._read()
                return
            self.data = data
            self.status_text.set(_status(data) if data["validation"]["valid"] else _issues(data["validation"]))
            self._loaded()
            self._ready(True)

        self.app.call("settings", received, on_error=failed)

    def _checksum(self):
        if not self.data:
            return
        params = {"source_sha256": self.data["sha256"], "checksum_review": True}
        self.app.call("settings", lambda data: review_change(self, self.app, data, "settings", params), **params)

    def _details(self):
        if self.data:
            show_text(self, "Stored settings", _readback(self.data),
                      f"settings-{self.data['firmware_version']}.txt")



class SettingsPage(_ReadbackPage):
    """Edit a single value or both fuel tables without losing drafts between pages."""

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.bank = tk.StringVar(self, "A")
        self.level = tk.IntVar(self, 1)
        self.selected = None
        self.requested = None
        self.fields = {}
        self.variables = {}
        self.draft = {}
        self.invalid = set()
        self.controls = {}
        self.steppers = {}
        self.search = tk.StringVar(self)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        bar = ttk.Frame(self)
        bar.grid(sticky="ew", pady=(0, 6))
        for bank in "AB":
            ttk.Radiobutton(bar, text=f"Fuel {bank}", variable=self.bank, value=bank,
                            command=self._build).pack(side="left", padx=(0, 12))
        self.switch = ttk.Label(bar, text="Switch unknown", style="Muted.TLabel")
        self.switch.pack(side="left")
        self.presets = ttk.Button(bar, text="Fuel presets", command=lambda: app.show("presets"))
        self.presets.pack(side="right")
        enabled(self.presets, app.connection.get("format") != "04")
        ttk.Button(bar, text="Save backup...", command=lambda: _backup(self, app)).pack(side="right", padx=5)
        self.read = ttk.Button(bar, text="Readback", command=self._read)
        self.read.pack(side="right")
        self.tabs = ttk.Notebook(self)
        self.tabs.grid(row=1, column=0, sticky="nsew")
        self.tabs.bind("<<NotebookTabChanged>>", self._tab_changed)
        self.hint = ttk.Label(self, textvariable=self.status_text, style="Muted.TLabel", wraplength=780)
        self.hint.grid(row=2, column=0, sticky="ew", pady=5)
        footer = ttk.Frame(self)
        footer.grid(row=3, column=0, sticky="ew")
        self.summary = ttk.Label(footer, text="No pending changes.")
        self.summary.pack(side="left")
        self.review = ttk.Button(footer, text="Review changes", command=self._review, style="Accent.TButton")
        self.review.pack(side="right")
        self.one = ttk.Button(footer, text="Review this field", command=lambda: self._review(True))
        self.one.pack(side="right", padx=5)
        self.reset = ttk.Button(footer, text="Discard", command=self._discard)
        self.reset.pack(side="right")
        self._ready(False)

    def tick(self, status):
        snap = status.get("snapshot", {})
        corn = snap.get("physical_inputs", {}).get("fuel_a_corn")
        if corn is None or not snap.get("fresh") or self.app.paused or self.app.failed:
            self.stale()
        else:
            self.switch.configure(text=f"Stove set to Fuel {'A' if corn else 'B'}")

    def stale(self):
        self.switch.configure(text="Switch unknown")

    def focus_level(self, bank, level):
        """Can be called before the asynchronous initial read has completed."""
        if bank not in ("A", "B") or level not in range(1, 9):
            return
        self.bank.set(bank)
        self.level.set(level)
        self.requested = f"fuel_{bank.lower()}.fan.level_{level}"
        if self.data:
            self._build()

    def _ready(self, ready):
        enabled(self.read, self.app.connected and not self.reading)
        if not ready:
            for minus, plus in self.steppers.values():
                enabled(minus, False)
                enabled(plus, False)
            for group in self.controls.values():
                for widget in group:
                    enabled(widget, False)
        self._summary()

    def _loaded(self):
        # A change on another page must never silently overwrite an edit.
        fields = {f["name"]: f for f in self.data["fields"]}
        removed = []
        for name in list(self.draft):
            if (name not in fields or not fields[name]["editable"]
                    or fields[name]["value"] != self.fields[name]["value"]):
                removed.append(name)
                self.draft.pop(name)
                self.invalid.discard(name)
        if removed:
            self.app.note("Stored settings changed. Cleared conflicting drafts for " +
                          ", ".join(field_label(k, True) for k in removed))
        self.fields = fields
        self.variables = {}
        for name, field in fields.items():
            initial = self.draft.get(name, field_value(field["value"]))
            var = tk.StringVar(self, initial)
            self.variables[name] = var
            if field["editable"]:
                var.trace_add("write", lambda *_args, key=name: self._changed(key))
        self._build()

    def _current(self):
        tab = self.tabs.select()
        return self.tabs.tab(tab, "text") if tab else None

    def _build(self):
        if not self.data:
            return
        current = self._current()
        for child in self.tabs.winfo_children():
            child.destroy()
        self.selected = None
        self.controls = {}
        self.steppers = {}
        self.locations = {}
        self.quick = None
        self.raw = None
        self.bank_fields = [f for f in self.fields.values() if f["bank"] == self.bank.get()]
        self.status_text.set(_status(self.data) if self.data["validation"]["valid"] else
                             _issues(self.data["validation"]))
        if self.bank_fields:
            self._heat_tab()
            self._options_tab("Startup & ash", (("Startup", ("startup", "igniter")),
                                               ("Ash dump", ("ash_dump",))))
            self._options_tab("Fan & options", (("Convection & thermostat", ("convection", "thermostat")),
                                                ("Lean burn & trim", ("lean", "disable", "ratio"))))
        self._advanced_tab()
        if self.requested in self.locations:
            name, self.requested = self.requested, None
            self._go(name)
        elif current:
            for tab in self.tabs.tabs():
                if self.tabs.tab(tab, "text") == current:
                    self.tabs.select(tab)
        self._summary()

    def _control(self, parent, field, *, compact=False):
        name = field["name"]
        var = self.variables[name]
        if field["kind"] == "bit":
            widget = ttk.Combobox(parent, values=("No", "Yes"), textvariable=var, width=6,
                                  state="readonly")
        elif compact:
            widget = ttk.Entry(parent, textvariable=var, width=5, justify="center")
        else:
            widget = ttk.Spinbox(parent, textvariable=var, width=7, justify="center",
                                 from_=field["minimum"], to=field["maximum"], increment=1)
        enabled(widget, field["editable"])
        widget.bind("<FocusIn>", lambda _: self._select(name))
        widget.bind("<Return>", lambda _: self._review(True) if self.one.instate(["!disabled"]) else None)
        widget.bind("<Escape>", lambda _: self._undo(name))
        self.controls.setdefault(name, []).append(widget)
        self._mark(name)
        return widget

    def _heat_tab(self):
        frame = ttk.Frame(self.tabs, padding=(10, 8))
        self.tabs.add(frame, text="Heat levels")
        self.heat = frame
        for field in self.bank_fields:
            if ".level_" in field["name"]:
                self.locations[field["name"]] = frame
        self.quick = ttk.Frame(frame)
        self.quick.pack(fill="x")
        self._show_level()
        grid = ttk.Frame(frame)
        grid.pack(fill="x", pady=10)
        ttk.Label(grid, text="Heat level", style="Muted.TLabel").grid(row=0, column=0, sticky="w")
        for number in range(1, 9):
            grid.columnconfigure(number, weight=1, uniform="level")
            ttk.Radiobutton(grid, text=str(number), variable=self.level, value=number,
                            command=self._choose_level).grid(row=0, column=number, pady=2)
        for i, key in enumerate(_LEVELS, 1):
            unit = self.fields[self._level_name(key, 1)]["unit"]
            ttk.Label(grid, text=f"{_LABELS[key]} ({unit})").grid(row=i, column=0, sticky="w", padx=(0, 10))
            for number in range(1, 9):
                field = self.fields[self._level_name(key, number)]
                self._control(grid, field, compact=True).grid(row=i, column=number, sticky="ew", padx=3, pady=2)
        note = ("These are raw values. Firmware 2.02 has no paired BixCheck calculator."
                if self.data["image_format"] == "04" else
                "100% uses the baseline rate. Ash counts accumulate with each feed until the dump target is reached.")
        ttk.Label(frame, text=note, style="Muted.TLabel", wraplength=750).pack(anchor="w", pady=2)

    def _level_name(self, key, level):
        return f"fuel_{self.bank.get().lower()}.{key}.level_{level}"

    def _choose_level(self):
        if self.data:
            self._show_level()
            self.controls[self._level_name("fan", self.level.get())][-1].focus_set()

    def _step(self, name, delta):
        if self.data is None or name in self.invalid:
            return
        field = self.fields[name]
        number = int(self.variables[name].get()) + delta
        if field["editable"] and field["minimum"] <= number <= field["maximum"]:
            self.variables[name].set(str(number))
            self.controls[name][-1].focus_set()

    def _show_level(self):
        self.steppers = {}
        for child in self.quick.winfo_children():
            child.destroy()
        for name in self.controls:
            self.controls[name] = [widget for widget in self.controls[name] if widget.winfo_exists()]
        number = self.level.get()
        for column, key in enumerate(_LEVELS):
            self.quick.columnconfigure(column, weight=1, uniform="quick")
            field = self.fields[self._level_name(key, number)]
            card = ttk.LabelFrame(self.quick, text=f"{_LABELS[key]} · Level {number}", padding=7)
            card.grid(row=0, column=column, sticky="ew", padx=3)
            card.columnconfigure(1, weight=1)
            name = field["name"]
            minus = ttk.Button(card, text="-", width=3, command=lambda k=name: self._step(k, -1))
            plus = ttk.Button(card, text="+", width=3, command=lambda k=name: self._step(k, 1))
            self.steppers[name] = minus, plus
            minus.grid(row=0, column=0)
            self._control(card, field, compact=True).grid(row=0, column=1, sticky="ew", padx=6, ipady=4)
            plus.grid(row=0, column=2)
            value = field_value(field["value"], field["unit"])
            ttk.Label(card, text=f"Saved {value}", style="Muted.TLabel").grid(
                row=1, column=0, columnspan=3, pady=(4, 0))

    def _options_tab(self, title, groups):
        sections = [(label, [f for f in self.bank_fields if f["name"].split(".")[1].startswith(keys)])
                    for label, keys in groups]
        if not any(fields for _, fields in sections):
            return
        page = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(page, text=title)
        for column, (heading, fields) in enumerate(sections):
            page.columnconfigure(column, weight=1, uniform="options")
            if not fields:
                continue
            group = ttk.LabelFrame(page, text=heading, padding=8)
            group.grid(row=0, column=column, sticky="new", padx=4)
            group.columnconfigure(0, weight=1)
            for i, field in enumerate(fields):
                name = field["name"]
                self.locations[name] = page
                caption = field_label(name)
                if field["unit"] and field["unit"] != "level":
                    caption += f" ({field['unit']})"
                ttk.Label(group, text=caption).grid(row=i, column=0, sticky="w", pady=3)
                self._control(group, field).grid(row=i, column=1, padx=4, pady=3)
                saved = field_value(field["value"]) if field["editable"] else "Read only"
                ttk.Label(group, text=saved, style="Muted.TLabel", width=9).grid(row=i, column=2)
        ttk.Label(page, text="Saved values are shown on the right. Select a field for its limits. Esc restores that field.",
                  style="Muted.TLabel", wraplength=730).grid(row=1, column=0, columnspan=2, sticky="w", pady=9, padx=4)

    def _advanced_tab(self):
        page = ttk.Frame(self.tabs, padding=7)
        self.tabs.add(page, text="Readback & raw values")
        self.advanced = page
        header = ttk.Frame(page)
        header.pack(fill="x", pady=(0, 6))
        ttk.Label(header, text="Filter").pack(side="left")
        search = ttk.Entry(header, textvariable=self.search, width=22)
        search.pack(side="left", padx=6)
        search.bind("<KeyRelease>", lambda _: self._rows())
        ttk.Button(header, text="View & print...", command=self._details).pack(side="right")
        ttk.Button(header, text="Check checksum", command=self._checksum).pack(side="right", padx=5)
        ttk.Button(header, text="Edit selected", command=self._jump).pack(side="right")
        self.raw = Table(page, [("Address", 74), ("Setting", 245), ("Stored", 129),
                                ("Pending", 88), ("Raw bytes", 136)], height=5)
        self.raw.pack(fill="both", expand=True)
        self.raw.tree.bind("<Double-1>", lambda _: self._jump())
        self.raw.tree.bind("<Return>", lambda _: self._jump())
        self._rows()

    def _rows(self):
        query = self.search.get().strip().casefold()
        self.filtered = []
        rows = []
        for f in self.fields.values():
            name = f["name"]
            caption = field_label(name, True)
            if query and query not in f"{name} {caption} {f['address']}".casefold():
                continue
            self.filtered.append(name)
            rows.append((f["address"], caption, field_value(f["value"], f["unit"]),
                         self.draft.get(name, ""), f["raw"]))
        self.raw.rows(rows)

    def _jump(self):
        index = self.raw.index()
        if index is None or not self.data:
            return
        name = self.filtered[index]
        field = self.fields[name]
        if not field["editable"]:
            self.status_text.set(f"{field_label(name, True)} is read only. {field['description']}")
            return
        self.bank.set(field["bank"])
        self.requested = name
        self._build()

    def _go(self, name):
        self.tabs.select(self.locations[name])
        if ".level_" in name:
            self.level.set(int(name.rsplit("_", 1)[1]))
            self._show_level()
        control = self.controls[name][-1]
        self._select(name)
        control.focus_set()
        control.selection_range(0, "end")

    def _tab_changed(self, _event):
        if not self.data:
            return
        if self.tabs.select() == str(self.advanced):
            self._rows()
        if self.selected and self.tabs.select() != str(self.locations.get(self.selected)):
            self.selected = None
            self.status_text.set(_status(self.data))
            self._summary()

    def _select(self, name):
        field = self.fields[name]
        if ".level_" in name and self.level.get() != int(name.rsplit("_", 1)[1]):
            self.level.set(int(name.rsplit("_", 1)[1]))
            self._show_level()
        self.selected = name
        limits = "" if field["kind"] == "bit" else f"   {field['minimum']} to {field['maximum']}."
        self.status_text.set(f"{field['description']}{limits}  {field['constraint'] or ''}")
        self._summary()

    def _mark(self, name):
        color = "#b91c1c" if name in self.invalid else "#b0460a" if name in self.draft else "#172631"
        for widget in self.controls.get(name, ()):
            widget.configure(foreground=color)
        if name in self.steppers:
            field = self.fields[name]
            minus, plus = self.steppers[name]
            change = name not in self.invalid and field["editable"]
            enabled(minus, change and int(self.variables[name].get()) > field["minimum"])
            enabled(plus, change and int(self.variables[name].get()) < field["maximum"])

    def _changed(self, name):
        field = self.fields[name]
        text = self.variables[name].get()
        self.invalid.discard(name)
        self.draft.pop(name, None)
        if text != field_value(field["value"]):
            self.draft[name] = text
            if field["kind"] != "bit":
                try:
                    number = int(text)
                    if not field["minimum"] <= number <= field["maximum"]:
                        self.invalid.add(name)
                    elif number == field["value"]:
                        self.draft.pop(name)
                except ValueError:
                    self.invalid.add(name)
        self._mark(name)
        self._summary()

    def _summary(self):
        pending = len(self.draft)
        bad = len(self.invalid)
        if bad:
            text = f"Check {field_label(sorted(self.invalid)[0], True)}"
        elif pending:
            a = sum(k.startswith("fuel_a.") for k in self.draft)
            text = f"{pending} pending    ·    Fuel A ({a})    Fuel B ({pending-a})"
        else:
            text = "Editing leaves the switch and operating heat unchanged."
        if not self.app.simulated and not pending:
            text = "Read-only connection. You can preview edits."
        self.summary.configure(text=text, style="Warn.TLabel" if bad else "Muted.TLabel")
        ready = self.data is not None and self.data["validation"]["valid"]
        enabled(self.review, ready and pending > 0 and not bad)
        enabled(self.one, ready and self.selected in self.draft and self.selected not in self.invalid)
        enabled(self.reset, ready and pending > 0)

    def _undo(self, name):
        self.variables[name].set(field_value(self.fields[name]["value"]))

    def _discard(self):
        for name in list(self.draft):
            self._undo(name)
        self._rows()

    def _review(self, single=False):
        if not self.data:
            return
        chosen = {self.selected: self.draft[self.selected]} if single else dict(self.draft)
        edits = {k: (v == "Yes") if self.fields[k]["kind"] == "bit" else int(v) for k, v in chosen.items()}
        params = {"edits": edits, "source_sha256": self.data["sha256"]}

        def verified(_result):
            for name, text in chosen.items():
                if self.draft.get(name) == text:
                    self.draft.pop(name)

        def preview(data):
            if self.winfo_exists():
                review_change(self, self.app, data, "edit", params, on_verified=verified)

        self.app.call("edit", preview, **params)



def _report_rows(data):
    def value(name, item):
        if name == "stored_checksum" and isinstance(item, int):
            return f"{item:04X}"
        return field_value(item)

    return [(field_label(name, True), value(name, before), value(name, after))
            for name, (before, after) in data["differences"].items()]


class BackupsPage(_ReadbackPage):
    """Whole-image backups and BixCheck text reports serve different purposes."""

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.comparison = None
        self.columnconfigure(0, weight=1, uniform="panel")
        self.columnconfigure(1, weight=1, uniform="panel")
        self.rowconfigure(3, weight=1)
        bar = ttk.Frame(self)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.identity = ttk.Label(bar, text="Controller settings", style="Heading.TLabel")
        self.identity.pack(side="left")
        self.read = ttk.Button(bar, text="Readback", command=self._read)
        self.read.pack(side="right")
        self.check = ttk.Button(bar, text="Check checksum", command=self._checksum)
        self.check.pack(side="right", padx=5)
        self.details = ttk.Button(bar, text="View settings...", command=self._details)
        self.details.pack(side="right")
        ttk.Label(self, textvariable=self.status_text, style="Muted.TLabel", wraplength=788).grid(
            row=1, column=0, columnspan=2, sticky="ew", pady=(6, 8))
        full = ttk.LabelFrame(self, text="Complete OpenMaxFire backup", padding=9)
        full.grid(row=2, column=0, sticky="nsew", padx=(0, 4))
        ttk.Label(full, text="Save every byte for this controller. Review any differences before restoring.",
                  wraplength=350).pack(anchor="w")
        buttons = ttk.Frame(full)
        buttons.pack(fill="x", pady=6)
        self.save = ttk.Button(buttons, text="Save backup...", command=lambda: _backup(self, app),
                               style="Accent.TButton")
        self.save.pack(side="left")
        self.restore = ttk.Button(buttons, text="Review restore...", command=self._restore)
        self.restore.pack(side="left", padx=5)
        self.recover = ttk.Button(full, text="Recover interrupted change...", command=lambda: self._restore(True))
        self.recover.pack(anchor="w")
        text = ttk.LabelFrame(self, text="BixCheck text report", padding=9)
        text.grid(row=2, column=1, sticky="nsew", padx=(4, 0))
        self.pair = ttk.Label(text, text="Checking compatibility...", wraplength=350)
        self.pair.pack(anchor="w")
        buttons = ttk.Frame(text)
        buttons.pack(fill="x", pady=6)
        self.view = ttk.Button(buttons, text="View & print...", command=self._report)
        self.view.pack(side="left")
        self.export = ttk.Button(buttons, text="Save report...", command=lambda: self._report(True))
        self.export.pack(side="left", padx=5)
        self.compare = ttk.Button(text, text="Compare saved report...", command=self._compare)
        self.compare.pack(anchor="w")
        lower = ttk.Frame(self)
        lower.grid(row=3, column=0, columnspan=2, sticky="nsew", pady=(8, 0))
        lower.rowconfigure(1, weight=1)
        lower.columnconfigure(0, weight=1)
        self.info = ttk.Label(lower, text="Open a report to compare it with the stored settings.", wraplength=545)
        self.info.grid(row=0, column=0, sticky="w")
        self.result = ttk.Button(lower, text="View comparison...", command=self._comparison)
        self.result.grid(row=0, column=1)
        self.rows = Table(lower, [("Setting", 370), ("Report", 176), ("Stored", 176)], height=3)
        self.rows.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(5, 0))
        self._ready(False)

    def _ready(self, ready):
        enabled(self.read, self.app.connected and not self.reading)
        enabled(self.save, self.app.connected and not self.reading)
        for widget in (self.check, self.details, self.restore, self.recover):
            enabled(widget, ready)
        supports_report = ready and self.data["bixcheck_version"] and self.data["validation"]["valid"]
        for widget in (self.view, self.export, self.compare):
            enabled(widget, supports_report)
        if not ready:
            self.comparison = None
            self.info.configure(text="Choose a saved report to compare it with the stored settings.")
            self.rows.rows([])
            enabled(self.result, False)

    def _loaded(self):
        version = self.data["bixcheck_version"]
        identity = {f["name"]: f["value"] for f in self.data["fields"] if not f["bank"]}
        self.identity.configure(text=f"Firmware {self.data['firmware_version']}   ·   "
                                f"Serial {identity.get('serial_number') or 'unknown'}")
        if not version:
            self.pair.configure(text="Firmware 2.02 has no paired BixCheck report. View settings to print a readback.")
            self.info.configure(text="Use a complete OpenMaxFire backup to restore this profile.")
        elif not self.data["validation"]["valid"]:
            self.pair.configure(text="A valid readback is required for BixCheck reports.")
        else:
            self.pair.configure(text=f"Use BixCheck {version} for this firmware. Text reports omit some settings "
                                "and cannot restore a controller.")

    def _restore(self, recover=False):
        if not self.data:
            return
        if recover and not messagebox.askokcancel(
            "Recover an interrupted change",
            "Choose the automatic backup saved before the interrupted simulator operation. "
            "It contains the intended change record. Recovery checks the partial update against this record.",
            parent=self,
        ):
            return
        document = open_file(self, "*.json")
        if document is None or not self.data:
            return
        params = {"document": document, "recover": recover, "source_sha256": self.data["sha256"]}
        self.app.call("restore", lambda data: review_change(self, self.app, data, "restore", params), **params)

    def _report(self, save=False):
        def receive(data):
            filename = f"bixcheck-{data['firmware_version']}-report.txt"
            if save:
                if save_file(self, filename, data["text"]):
                    self.app.note("Report saved.")
            else:
                show_text(self, "BixCheck report", data["text"], filename)
        self.app.call("report", receive)

    def _compare(self):
        document = open_file(self, "*.txt")
        if document is None:
            return
        self.rows.rows([])
        self.comparison = None
        enabled(self.result, False)
        self.info.configure(text="Choose a saved report to compare it with the stored settings.")

        def display(data):
            if not self.data:
                return
            report = data["report"]
            rows = _report_rows(data)
            caption = "All reported values match"
            if rows:
                caption = f"{len(rows)} differences" if len(rows) != 1 else "1 difference"
            self.info.configure(text=f"{caption}   ·   {len(report['reported_values'])} reported adjustments   ·   "
                                f"{len(report['omitted_adjustments'])} omitted")
            self.rows.rows(rows)
            self.comparison = data
            enabled(self.result, True)

        self.app.call("report", display, text=document)

    def _comparison(self):
        report = self.comparison["report"]
        lines = [f"BixCheck {report['bixcheck_version']}    ·    {report['model_name']}    ·    "
                 f"{report['serial_number']}", self.info.cget("text"),
                 "Values are in original report units. A match cannot verify the full controller image.",
                 "", f"{'Field':44} {'Report':16} Stored"]
        for name, before, after in _report_rows(self.comparison):
            lines.append(f"{name:44} {before:16} {after}")
        if report["omitted_adjustments"]:
            lines.extend(["", "Omitted from the text report"])
            lines.extend(field_label(name, True) for name in report["omitted_adjustments"])
        show_text(self, "Report comparison", "\n".join(lines), "report-comparison.txt")
