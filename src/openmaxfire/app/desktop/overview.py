"""The everyday controls. All requests go through the shared session."""
from __future__ import annotations

from functools import partial
from importlib.resources import files
import time
import tkinter as tk
from tkinter import font, messagebox, ttk

from .widgets import enabled, popup, save_file, show_text, Table

RUNNING = {"operating", "ramping", "prefill", "starting", "started", "ignited"}
PHASES = {"operating": "Operating", "off": "Off", "ramping": "Changing heat",
          "cooldown": "Cooling down", "ash_dump": "Emptying ash", "startup_error": "Start failed"}
SETTINGS = (("fan", "Exhaust fan"), ("feed", "Fuel feed"), ("ash_increment", "Ash per feed"))


def _state(value, yes, no):
    return "Unknown" if value is None else yes if value else no


def _eta(estimate):
    if estimate["seconds"] is None:
        return "No estimate"
    minutes = int(estimate["seconds"] // 60)
    if minutes < 1:
        return "Under 1 min"
    return f"~{minutes//60} h {minutes%60} min" if minutes >= 60 else f"~{minutes} min"


def _setting_keys(bank, level):
    return [f"fuel_{bank.lower()}.{key}.level_{level}" for key, _ in SETTINGS]


class OverviewPage(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=(14, 11))
        self.app = app
        self.image = None
        self.reading = self.busy = False
        self.receipts = []
        self.last_backup = None
        self.bank = self.level = None
        self.basefont = font.nametofont("TkDefaultFont", self).actual("family")
        for i, weight in enumerate([43, 57]):
            self.columnconfigure(i, weight=weight, uniform="main")
        self.rowconfigure(0, weight=3)
        self.rowconfigure(1, weight=2)
        self._hero()
        self._controls()
        self._status()
        self._fuel()
        self._meters()

    def _hero(self):
        navy = "#203746"
        hero = tk.Frame(self, bg=navy)
        hero.grid(row=0, column=0, sticky="nsew", padx=(0, 7), pady=(2, 6))
        self.art = [tk.PhotoImage(master=hero, data=files(__package__).joinpath(name).read_bytes(), format="png")
                    for name in ("cold.png", "lit.png")]
        self.stove = tk.Label(hero, bg=navy, image=self.art[0], borderwidth=0)
        self.stove.place(relx=1, rely=.5, anchor="e", x=-2)
        box = tk.Frame(hero, bg=navy)
        box.pack(side="left", padx=(17, 0), pady=6)
        self.phase = tk.Label(box, text="Reading...", bg=navy, fg="#86ebc1", font=(self.basefont, 11, "bold"))
        self.phase.pack(anchor="w")
        tk.Label(box, text="Bixby MaxFire", bg=navy, fg="white",
                 font=(self.basefont, 16, "bold")).pack(anchor="w", pady=(3, 8))
        tk.Label(box, text="Current heat", bg=navy, fg="#c3d6e0").pack(anchor="w")
        self.current = tk.Label(box, bg=navy, fg="white", font=(self.basefont, 21, "bold"))
        self.current.pack(anchor="w")
        self.bar = tk.Canvas(box, bg=navy, width=144, height=9, highlightthickness=0)
        self.bar.pack(anchor="w", pady=4)

    def _controls(self):
        frame = ttk.LabelFrame(self, text="Stove controls", padding=(12, 7))
        frame.grid(row=0, column=1, sticky="nsew", padx=(7, 0), pady=(0, 6))
        power = ttk.Frame(frame)
        power.pack(fill="x", expand=True, pady=3)
        for i, (label, action, style) in enumerate([("Start stove", "on", "Start"), ("Stop stove", "off", "Stop")]):
            power.columnconfigure(i, weight=1, uniform="power")
            btn = ttk.Button(power, text=label, style=style+".TButton", command=partial(self.control, action))
            btn.grid(row=0, column=i, sticky="ew", ipady=4, padx=(0, 5) if not i else (5, 0))
            setattr(self, action, btn)
        row = ttk.Frame(frame)
        row.pack(fill="x", expand=True)
        self.target = ttk.Label(row, text="Heat level", style="Bold.TLabel")
        self.target.pack(side="left")
        ttk.Button(row, text="History", command=self._history).pack(side="right")
        group = ttk.Frame(frame)
        group.pack(fill="x", expand=True, pady=3)
        buttons = []
        for i in range(10):
            group.columnconfigure(i, weight=1, uniform="steps")
            action = partial(self.control, "heat", i) if 0 < i < 9 else partial(self.control, "up" if i else "down")
            btn = ttk.Button(group, text="-" if not i else "+" if i == 9 else str(i), width=1, command=action)
            btn.grid(row=0, column=i, padx=2, sticky="ew", ipady=3)
            enabled(btn, False)
            buttons.append(btn)
        self.down, *self.levels, self.up = buttons
        self.hint = ttk.Label(frame, text="Reading stove...", style="Muted.TLabel", width=1)
        self.hint.pack(fill="x", pady=(4, 0))
        enabled(self.on, False)
        enabled(self.off, False)

    def _status(self):
        section = ttk.LabelFrame(self, text="Stove status", padding=(12, 7))
        section.grid(row=1, column=0, sticky="nsew", padx=(0, 7), pady=(4, 6))
        section.columnconfigure(1, weight=1)
        self.states = []
        for i, name in enumerate(("Fuel switch", "Thermostat", "Door / drawer", "Next ash dump")):
            section.rowconfigure(i, weight=1)
            ttk.Label(section, text=name, style="Muted.TLabel").grid(row=i, column=0, sticky="w", pady=4)
            if self.app.simulated and i < 2:
                item = ttk.Combobox(section, state="readonly", width=16,
                                   values=("Fuel A", "Fuel B") if not i else ("Calling for heat", "Satisfied"))
                item.bind("<<ComboboxSelected>>", self._switch)
                enabled(item, False)
            else:
                item = ttk.Label(section, style="Bold.TLabel")
            item.grid(row=i, column=1, sticky="e", pady=2)
            self.states.append(item)
        row = ttk.Frame(section)
        row.grid(row=4, columnspan=2, sticky="ew", pady=(6, 0))
        self.faults = ttk.Button(row, text="Faults", command=partial(self._monitor, "faults"))
        self.faults.pack(side="left")
        if self.app.simulated:
            self.inputs = ttk.Button(row, text="Switches & trim", command=self._inputs)
            self.inputs.pack(side="right")
            enabled(self.inputs, False)
        else:
            ttk.Button(row, text="Diagnostics", command=partial(self._monitor, "diagnostics")).pack(side="right")

    def _fuel(self):
        section = ttk.LabelFrame(self, text="Fuel & airflow", padding=(12, 7))
        section.grid(row=1, column=1, sticky="nsew", padx=(7, 0), pady=(4, 6))
        row = ttk.Frame(section)
        row.pack(fill="x")
        self.scope = ttk.Label(row, style="Bold.TLabel", text="Selected level")
        self.scope.pack(side="left")
        self.all_settings = ttk.Button(row, text="All settings", command=self._open_settings)
        self.all_settings.pack(side="right")
        self.steps = []
        for i, (_, label) in enumerate(SETTINGS):
            row = ttk.Frame(section)
            row.pack(fill="x", expand=True, pady=2)
            ttk.Label(row, text=label).pack(side="left")
            lower = ttk.Button(row, text="-", width=2, command=partial(self._adjust, i, -1))
            value = ttk.Label(row, text="--", width=9, anchor="center", style="Heading.TLabel")
            higher = ttk.Button(row, text="+", width=2, command=partial(self._adjust, i, 1))
            for item in (higher, value, lower):
                item.pack(side="right")
            enabled(lower, False)
            enabled(higher, False)
            self.steps.append((lower, value, higher))
        row = ttk.Frame(section)
        row.pack(fill="x", pady=(4, 0))
        self.fuel_note = ttk.Label(row, text="Reading settings...", style="Muted.TLabel")
        self.fuel_note.pack(side="left")
        self.saved = ttk.Button(row, text="Last backup", command=lambda:
                                save_file(self, "before-fuel-change.json", self.last_backup))
        if not self.app.simulated:
            self.fuel_note.configure(text="Serial settings are read-only.")
            ttk.Button(row, text="Read settings", command=self.read_fuel).pack(side="right")

    def _meters(self):
        row = ttk.Frame(self)
        row.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.meters = []
        for i, label in enumerate(("Board temperature", "Exhaust fan", "Room fan", "Exhaust sensor")):
            row.columnconfigure(i, weight=1, uniform="metrics")
            cell = ttk.Frame(row)
            cell.grid(row=0, column=i, sticky="ew")
            ttk.Label(cell, text=label, style="Muted.TLabel").pack()
            value = ttk.Label(cell, text="--", style="Heading.TLabel")
            value.pack()
            self.meters.append(value)
        ttk.Button(row, text="All readings", command=partial(self._monitor, "telemetry")).grid(row=0, column=4)

    def _monitor(self, page):
        self.app.show("monitor")
        self.app.pages["monitor"].select(page)

    def _open_settings(self):
        self.app.show("settings")
        if self.bank and self.level:
            self.app.pages["settings"].focus_level(self.bank, self.level)

    def activate(self):
        if not self.image and self.app.simulated:
            self.read_fuel()

    def invalidate(self):
        self.image = None
        self._show_settings()

    def read_fuel(self):
        if self.reading:
            return
        self.reading = True

        def received(data):
            self.reading = False
            self.image = data
            self._show_settings()

        def failed(message):
            self.reading = False
            self.fuel_note.configure(text="Settings unavailable. See Fuel settings.")
            self.app.note(message)

        self.app.call("settings", received, on_error=failed)

    def _fresh(self):
        return (self.app.connected and not self.app.switching and not self.app.failed and
                not self.app.paused and self.app.status and self.app.status["snapshot"]["fresh"])

    def _fields(self):
        if not self.image or not self.bank or not self.level:
            return []
        lookup = {field["name"]: field for field in self.image["fields"]}
        return [lookup[key] for key in _setting_keys(self.bank, self.level) if key in lookup]

    def _show_settings(self):
        fields = self._fields()
        self.scope.configure(text=f"Fuel {self.bank}   /   Level {self.level}" if self.bank and self.level
                             else "Waiting for a fuel and level")
        for i, (lower, value, higher) in enumerate(self.steps):
            field = fields[i] if len(fields) == 3 else None
            can = (field and self._fresh() and self.app.simulated and field["editable"]
                   and self.image["validation"]["valid"])
            if field:
                value.configure(text=str(field["value"])+("%" if field["unit"] == "%" else ""))
            else:
                value.configure(text="--")
            enabled(lower, can and field["value"] > field["minimum"])
            enabled(higher, can and field["value"] < field["maximum"])
        if self.image:
            self.fuel_note.configure(text="Adjust the selected level." if self.app.simulated else "Read only.")

    def tick(self, status):
        s = status["snapshot"]
        p = s["physical_inputs"] or {}
        alarms = s["alarms"] or {}
        phase = (s["operating_state"] or {}).get("phase")
        current, level = s["current_heat_level"], s["target_heat_level"]
        self.level = level
        self.bank = _state(p.get("fuel_a_corn"), "A", "B") if p.get("fuel_a_corn") is not None else None
        fresh = self._fresh()
        name = PHASES.get(phase, "Starting up" if phase in RUNNING else "Check status")
        self.phase.configure(text=name if fresh else "Last reading",
                             fg="#88ebc3" if fresh and phase == "operating" else "#fcce92")
        self.current.configure(text=f"{current} / 8" if current else "--")
        self.stove.configure(image=self.art[int(bool(fresh and phase == "operating"))])
        self.bar.delete("all")
        for i in range(8):
            self.bar.create_rectangle(i*18, 0, i*18+14, 7, outline="",
                                      fill="#ff8c48" if i < (current or 0) else "#49626e")
        self.target.configure(text=f"Heat level   {level or '--'}")
        door, drawer = p.get("firebox_door_open"), p.get("ash_drawer_open")
        block = door or drawer or alarms.get("fault_code") or alarms.get("firebox_door_warning")
        ready = fresh and not self.busy
        adjustable = ready and phase in RUNNING and level and not block
        enabled(self.on, ready and phase == "off" and not block)
        enabled(self.off, ready and phase in RUNNING | {"ash_dump", "startup_error"})
        enabled(self.down, adjustable and level > 1)
        enabled(self.up, adjustable and level < 8)
        for i, btn in enumerate(self.levels, 1):
            btn.configure(style="Accent.TButton" if level == i else "TButton")
            enabled(btn, adjustable)
        if not fresh:
            tip = "Resume fresh readings to use the controls."
        elif not self.app.simulated:
            tip = "Read only. Select a control to preview it."
        elif block:
            tip = "Close the door and drawer." if door or drawer else "Check the current warning."
        elif phase == "off":
            tip = "Start the stove to change the heat."
        elif phase == "cooldown":
            tip = "Cooling down. Wait for the stove to turn off."
        elif s["thermostat_demand"] is False and current != level:
            tip = "Thermostat satisfied. Your selected level is saved."
        else:
            tip = "Choose a level or use - and + to change the heat."
        self.hint.configure(text=tip)
        a = status["alarm_summary"]
        warning = "Door open" if door else "Drawer open" if drawer else a["title"]
        self.faults.configure(text=warning if len(warning) <= 19 else "View warning",
                              style="Accent.TButton" if door or drawer or a["active"] else "TButton")
        fuel, demand, doors, ash = self.states
        if self.app.simulated:
            demo = status["demo"]
            fuel.current(int(demo["fuel"] == "B"))
            demand.current(int(not demo["thermostat_demand"]))
            for item in (fuel, demand, self.inputs):
                enabled(item, ready)
        else:
            fuel.configure(text="Fuel " + self.bank if self.bank else "--")
            demand.configure(text=_state(s["thermostat_demand"], "Calling for heat", "Satisfied"))
        doors.configure(text=f"{_state(door, 'Open', 'Closed')} / {_state(drawer, 'Open', 'Closed')}",
                        style="Warn.TLabel" if door or drawer else "Bold.TLabel")
        ash.configure(text=_eta(status["ash_estimate"]))
        t = s["telemetry"]
        early = self.app.connection["format"] == "04"
        metrics = [("board_temperature_"+self.app.unit.lower(), " °"+self.app.unit),
                   ("exhaust_fan_count", " counts") if early else ("exhaust_fan_rpm", " RPM"),
                   ("convection_percent", "%"), ("thermocouple_points", " pts")]
        for widget, (key, suffix) in zip(self.meters, metrics):
            v = t[key]
            widget.configure(text="--" if v is None else f"{v:,.1f}".removesuffix(".0")+suffix)
        self._show_settings()

    def _complete(self, message=""):
        self.busy = False
        if self.app.status:
            self.tick(self.app.status)
        if message:
            self.app.note(message)

    def _error(self, message):
        self._complete(message)
        self.app.refresh()

    def control(self, command, level=None):
        if self.busy or not self._fresh():
            return
        params = {"command": command}
        if level is not None:
            params["level"] = level
        self.busy = True
        self.tick(self.app.status)
        if self.app.simulated and not self.app.review:
            self._apply(params)
        else:
            self.app.call("control", lambda data: self._preview(params, data["plan"]),
                          on_error=self._error, **params)

    def _preview(self, params, plan):
        self._complete()
        win = popup(self, "Review command")
        body = ttk.Frame(win, padding=16)
        body.pack(fill="both", expand=True)
        text = {"heat": f"Select heat level {params.get('level')}", "on": "Start stove", "off": "Stop stove",
                "down": "Decrease heat", "up": "Increase heat"}[params["command"]]
        ttk.Label(body, text=text, style="Heading.TLabel").pack(anchor="w")
        hint = ("Already selected." if plan["already_satisfied"] else
                f"Simulated button presses: {len(plan['operations'])}" if self.app.simulated else
                "Serial connection is read-only. This is a preview.")
        ttk.Label(body, text=hint, wraplength=390).pack(anchor="w", pady=8)
        if plan["blockers"] and (not self.app.simulated or not plan["operations"]):
            ttk.Label(body, text="\n".join(plan["blockers"]), wraplength=390).pack(anchor="w", pady=6)
        row = ttk.Frame(body)
        row.pack(fill="x", pady=(6, 0))
        ttk.Button(row, text="Save plan", command=lambda: save_file(win, "control-plan.json", plan)).pack(side="left")
        ttk.Button(row, text="Close", command=win.destroy).pack(side="left", padx=6)

        def accept():
            win.destroy()
            self._apply(params)
        # The planner's executable flag describes live permission. Only the simulator
        # has its own guarded command path, identical to one-tap operation.
        if self.app.simulated and plan["operations"] and not plan["already_satisfied"]:
            ttk.Button(row, text="Apply to simulator", command=accept, style="Accent.TButton").pack(side="right")

    def _apply(self, params):
        if not self.app.simulated or not self._fresh():
            self._complete("Resume fresh simulator readings before making changes.")
            return
        self.busy = True

        def finished(data):
            result = data["result"]
            self.receipts.insert(0, {"time": time.strftime("%Y-%m-%d %H:%M:%S"), **params, "result": result})
            del self.receipts[100:]
            text = {"on": "Stove starting.", "off": "Stove off."}.get(params["command"], "Heat level updated.")
            if result["outcome"] != "verified":
                text = result["message"]
            self._complete(text)
            self.app.refresh()
        self.app.call("control", finished, on_error=self._error, **params, apply=True)

    def _history(self):
        win = popup(self, "Control history")
        body = ttk.Frame(win, padding=12)
        body.pack(fill="both", expand=True)
        if not self.receipts:
            ttk.Label(body, text="Commands from this session will appear here.").pack(pady=10)
            ttk.Button(body, text="Close", command=win.destroy).pack()
            return
        records = self.receipts.copy()
        table = Table(body, [("Time", 185), ("Command", 140), ("Result", 160)])
        table.pack(fill="both", expand=True, pady=(0, 8))
        table.rows([(r["time"], f"{r['command'].capitalize()} {r.get('level', '')}",
                     r["result"]["outcome"].replace("_", " ").capitalize()) for r in records])
        table.tree.selection_set("0")

        def details(_event=None):
            if table.index() is not None:
                show_text(win, "Control result", records[table.index()])
        table.tree.bind("<Double-1>", details)
        ttk.Button(body, text="Details", command=details).pack(side="left")
        ttk.Button(body, text="Save history", command=lambda:
                   save_file(win, "control-history.json", records)).pack(side="left", padx=6)
        ttk.Button(body, text="Close", command=win.destroy).pack(side="right")

    def _switch(self, event):
        item = event.widget
        if item is self.states[0]:
            self._demo(fuel="AB"[item.current()])
        else:
            self._demo(thermostat_demand=item.current() == 0)

    def _demo(self, **changes):
        if self.busy or not self._fresh() or not self.app.simulated:
            return
        self.busy = True

        def finished(_data):
            self._complete("Simulator inputs updated.")
            self.app.refresh()
        self.app.call("demo", finished, on_error=self._error, **changes)

    def _inputs(self):
        if not self.app.simulated or not self._fresh():
            return
        win = popup(self, "Simulator switches and trim")
        inputs = self.app.status["demo"]
        frame = ttk.Frame(win, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Simulator only", style="Heading.TLabel").pack(anchor="w")
        ttk.Label(frame, text="Use the physical switches on a real stove.", style="Muted.TLabel").pack(
            anchor="w", pady=(4, 10))
        door, drawer = tk.BooleanVar(win, inputs["door_open"]), tk.BooleanVar(win, inputs["drawer_open"])
        ttk.Checkbutton(frame, variable=door, text="Firebox door open").pack(anchor="w", pady=4)
        ttk.Checkbutton(frame, variable=drawer, text="Ash drawer open").pack(anchor="w", pady=4)
        trim = {}
        for key, name in [("fan_trim", "Exhaust fan trim"), ("feed_trim", "Fuel feed trim")]:
            row = ttk.Frame(frame)
            row.pack(fill="x", pady=6)
            ttk.Label(row, text=name, width=18).pack(side="left")
            display = ttk.Label(row, width=9, anchor="e")
            display.pack(side="right")

            def update(v, label=display):
                raw = round(float(v))
                if self.app.connection["format"] == "04":
                    label.configure(text=str(raw))
                else:
                    label.configure(text="Center" if raw == 128 else f"{raw*60/255-30:+.1f}%")
            slider = ttk.Scale(row, from_=0, to=255, orient="horizontal", length=180, command=update)
            slider.pack(side="right", padx=8)
            slider.set(inputs[key])
            trim[key] = slider

        def reset():
            door.set(False)
            drawer.set(False)
            for slider in trim.values():
                slider.set(128)

        def apply():
            values = {key: round(slider.get()) for key, slider in trim.items()}
            values.update(door_open=door.get(), drawer_open=drawer.get())
            win.destroy()
            self._demo(**values)

        ttk.Button(frame, text="Reset", command=reset).pack(side="left", pady=(10, 0))
        ttk.Button(frame, text="Update simulator", command=apply, style="Accent.TButton").pack(
            side="right", pady=(10, 0))

    def _adjust(self, position, delta):
        if not self._fresh() or not self.app.simulated or self.busy:
            return
        fields = self._fields()
        if len(fields) != 3 or not all(field["editable"] for field in fields):
            return
        digest = self.image["sha256"]
        win = popup(self, "Adjust fuel and airflow")
        body = ttk.Frame(win, padding=16)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=f"Fuel {self.bank}   /   Level {self.level}", style="Heading.TLabel").pack(anchor="w")
        values = {}
        for i, (field, (_, name)) in enumerate(zip(fields, SETTINGS)):
            row = ttk.Frame(body)
            row.pack(fill="x", pady=6)
            ttk.Label(row, text=name, width=17).pack(side="left")
            change = delta if i == position else 0
            variable = tk.StringVar(win, str(field["value"] + change))
            values[field["name"]] = variable
            ttk.Spinbox(row, from_=field["minimum"], to=field["maximum"], width=7,
                        textvariable=variable).pack(side="left", padx=6)
            suffix = "%" if field["unit"] == "%" else ""
            ttk.Label(row, text=f"{suffix}    Saved {field['value']}{suffix}", style="Muted.TLabel").pack(side="left")
        ttk.Label(body, text="Only this level will change. A backup is saved first.", style="Muted.TLabel").pack(
            anchor="w", pady=10)
        actions = ttk.Frame(body)
        actions.pack(fill="x")
        ttk.Button(actions, text="Cancel", command=win.destroy).pack(side="left")

        def apply():
            if not self.app.simulated or not self._fresh():
                win.destroy()
                return
            edits = {}
            for field in fields:
                try:
                    value = int(values[field["name"]].get())
                    if not field["minimum"] <= value <= field["maximum"]:
                        raise ValueError
                except ValueError:
                    messagebox.showerror("Check the value",
                        f"Enter a whole number between {field['minimum']} and {field['maximum']}.", parent=win)
                    return
                if value != field["value"]:
                    edits[field["name"]] = value
            win.destroy()
            if not edits:
                return
            self.busy = True
            self.app.call("edit", saved, on_error=failed, source_sha256=digest, edits=edits, apply=True)

        def failed(message):
            self._complete(message)
            self.app.settings_changed()

        def saved(result):
            if result.get("backup_document"):
                self.last_backup = result["backup_document"]
                self.saved.pack(side="right")
            if not result.get("applied"):
                failed("Settings could not be verified. Check Fuel settings before continuing.")
                return
            self._complete("Saved and verified the new simulator settings.")
            self.app.settings_changed()
        ttk.Button(actions, text="Save to simulator", command=apply, style="Accent.TButton").pack(side="right")
