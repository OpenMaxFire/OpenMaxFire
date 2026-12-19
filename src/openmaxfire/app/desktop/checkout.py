"""Factory Checkout. Use the same session, scoring and output gates as the CLI."""

from __future__ import annotations

from datetime import date
import json
import tkinter as tk
from tkinter import messagebox, ttk

from .widgets import Table, enabled, modal_owner, open_file, popup, save_file, show_text


RESULTS = {"pass": "Passed", "fail": "Failed", "indeterminate": "Unclear", "not_run": "Not run"}
KINDS = {"verification": "Setup", "passive": "Input", "manual": "Observation", "actuator": "Output"}
SOURCES = {
    "simulated": "Simulator", "synthetic": "Example", "live_read_only": "Read only",
    "offline_input": "Recording", "offline_observation": "Observation",
    "offline_sequence": "Recording", "none": "",
}
GROUPS = (
    (3, "Connection and settings"), (10, "Buttons and lights"), (14, "Door and ash drawer"),
    (19, "Burn plates and pump"), (24, "Room fan"), (32, "Temperature and trim knobs"),
    (37, "Thermostat, wiring and fuel"), (45, "Automatic checks"),
)


def _group(n):
    return next(name for end, name in GROUPS if n <= end)


def _title(row):
    n = row["number"]
    if 20 <= n <= 23:
        return f"Room fan at {(n - 19) * 25}%"
    if 26 <= n <= 31:
        knob = "Fan" if n < 29 else "Feed"
        position = ("left", "right", "center")[(n - 26) % 3]
        return f"{knob} knob · {position}"
    return {24: "Room fan off", 25: "Control board temperature"}.get(n, row["title"])


def _question(row):
    n = row["number"]
    if n <= 3:
        return ("Can the computer reach the controller?",
                "Did the stored settings pass the checksum test?",
                "Do the settings match this firmware?")[n - 1]
    if n >= 38:
        return "Grade a recording of this test. No hardware will run."
    if 5 <= n <= 8:
        key = ("ON", "OFF", "UP", "DOWN")[n - 5]
        return f"Was {key} the only button pressed?"
    if n == 16:
        return "Are both drive signals off? This reading cannot confirm that the motor stopped."
    if row["kind"] == "passive":
        return "Expected reading · " + row["title"]
    if 20 <= n <= 23:
        return f"Did the room fan run at {(n - 19) * 25}% power?"
    if 26 <= n <= 31:
        knob = "fan" if n < 29 else "feed"
        position = ("all the way left", "all the way right", "in the middle click")[(n - 26) % 3]
        return f"Has the {knob} knob settled {position}?"
    return {
        9: "Did all the front panel lights turn on?", 10: "Did all the panel lights turn off?",
        15: "Did the plate motor run?", 17: "Were the plates in the burn position?",
        18: "Did the air pump run?", 19: "Did the air pump stop?",
        24: "Did the room fan stop?", 25: "Does the board temperature look reasonable?",
        32: "Was the thermocouple connected?",
        35: "Did a qualified technician confirm the power inlet wiring?",
    }.get(n, row["instruction"])


def _hint(row):
    if row["outcome"] == "indeterminate":
        if row["number"] in (18, 19):
            return "A pump pass also needs matching fresh feedback."
        if row["observations"].get("register_outcome") in ("pass", "fail"):
            return "The reading and your answer disagree. Check both again."
        return "Insufficient evidence. Review the details before trying again."
    if row["outcome"] == "fail":
        if row["kind"] == "passive" and row["number"] != 16:
            return "This position did not match when sampled. A mismatch alone does not confirm a fault."
        return "Check " + row["failure_hint"]
    return ""


def _button(frame, text, command, primary=False):
    button = ttk.Button(frame, text=text, command=command,
                        style="Accent.TButton" if primary else "TButton")
    button.pack(side="left", padx=(0, 5))
    return button


def _line(parent):
    row = ttk.Frame(parent)
    row.pack(fill="x", pady=4)
    return row


class CheckoutPage(ttk.Frame):
    """One current report. The table remains useful offline and after disconnect."""

    def __init__(self, parent, app):
        super().__init__(parent, padding=10)
        self.app = app
        self.data = None
        self.visible = []
        self.busy = False
        self.operator = tk.StringVar(self)
        self.query = tk.StringVar(self)
        self.kind = tk.StringVar(self, "All types")
        self.outcome = tk.StringVar(self, "All results")

        top = _line(self)
        self.guide = _button(top, "Start guide", self.start, True)
        self.demo = _button(top, "Full simulation", self.simulate) if app.simulated else None
        ttk.Label(top, text="Operator").pack(side="left", padx=(8, 5))
        ttk.Entry(top, textvariable=self.operator, width=14).pack(side="left", fill="x", expand=True, padx=(0, 12))
        self.report = _button(top, "View report", self.preview)
        self.export = _button(top, "Save JSON", lambda: self.request("report", self._save))
        self.reset = _button(top, "Reset", self.clear)

        progress = _line(self)
        self.progress = ttk.Progressbar(progress, maximum=45, length=138)
        self.progress.pack(side="left", padx=(0, 12))
        self.counts = ttk.Label(progress, text="Loading checks...")
        self.counts.pack(side="left")
        self.source = ttk.Label(self, style="Muted.TLabel", wraplength=798)
        self.source.pack(fill="x", pady=(0, 4))

        filters = _line(self)
        ttk.Label(filters, text="Find a check").pack(side="left", padx=(0, 5))
        ttk.Entry(filters, textvariable=self.query, width=16).pack(side="left", expand=True, fill="x", padx=(0, 8))
        for variable, labels in ((self.kind, KINDS), (self.outcome, RESULTS)):
            ttk.Combobox(filters, width=13, textvariable=variable, state="readonly",
                         values=[variable.get(), *labels.values()]).pack(side="left", padx=(0, 8))
        _button(filters, "Clear filters", self.unfilter)
        self.match_count = ttk.Label(filters, width=9, anchor="e")
        self.match_count.pack(side="right")

        bottom = ttk.Frame(self)
        bottom.pack(side="bottom", fill="x", pady=(8, 0))
        self.open_check = _button(bottom, "Open check", self.open_selected, True)
        self.evidence = _button(bottom, "Details", self.details)
        self.read = _button(bottom, "Read inputs", self.read_inputs)
        self.auto = _button(bottom, "Automatic checks", lambda: _Dialog(self).group(38))
        self.table = Table(self, [("No.", 44), ("Check", 280), ("Type", 105),
                                  ("Result", 100), ("Source", 105), ("Notes", 115)], height=7)
        self.table.pack(fill="both", expand=True)
        self.table.tree.bind("<Double-1>", lambda event: self.open_selected())
        self.table.tree.bind("<Return>", lambda event: self.open_selected())
        self.table.tree.bind("<<TreeviewSelect>>", lambda event: self._buttons())
        for variable in (self.query, self.kind, self.outcome):
            variable.trace_add("write", self.filter)
        self._buttons()

    def activate(self):
        if self.data is None:
            self.request("list")

    def _buttons(self):
        ready = bool(self.data and not self.busy)
        connected = ready and self.app.connected
        for control in (self.guide, self.read, self.auto, self.demo):
            if control is not None:
                enabled(control, connected)
        for control in (self.open_check, self.evidence):
            enabled(control, ready and self.selected() is not None)
        for control in (self.report, self.export):
            enabled(control, ready and bool(self.data["report"]))
        enabled(self.reset, ready and bool(self.data["counts"]["executed"]))

    def request(self, mode, callback=None, **params):
        if self.busy:
            return
        if mode != "list":
            params["operator"] = "" if mode == "reset" else self.operator.get().strip()

        def success(data):
            if not self.winfo_exists():
                return
            self.busy = False
            self.data = data
            if mode == "reset":
                self.operator.set("")
                self.unfilter()
            elif mode == "list" and not self.operator.get():
                self.operator.set((data["report"] or {}).get("operator_id") or "")
            self._update()
            if callback:
                callback(data)

        def error(message):
            if self.winfo_exists():
                self.busy = False
                self._buttons()
                messagebox.showerror("Checkout", message, parent=modal_owner(self) or self)

        self.busy = True
        self._buttons()
        self.app.call("checkout", success, on_error=error, mode=mode, **params)

    def _update(self):
        c = self.data["counts"]
        self.progress.configure(value=c["executed"])
        self.counts.configure(text=f'{c["executed"]} of 45 checked   ·   ' + "   ·   ".join(
            f"{c[key]} {label.lower()}" for key, label in RESULTS.items()))
        if self.data["synthetic"]:
            source = "Includes examples. No stove was tested."
        elif not self.app.connected:
            source = "Disconnected. Connect to run new checks."
        elif self.app.simulated:
            source = "Simulator. Work through each check or try all 45 with sample readings."
        else:
            source = "Only check a cold, idle stove. Hardware output commands are disabled."
        self.source.configure(text=source)
        caption = "Start guide"
        if c["executed"] and not self.is_demo:
            caption = "Continue guide" if c["not_run"] else "Review guide"
        self.guide.configure(text=caption)
        self.filter()

    @property
    def is_demo(self):
        return (self.data["report"] or {}).get("source") == "synthetic"

    def selected(self):
        index = self.table.index()
        if index is not None and 0 <= index < len(self.visible):
            return self.visible[index]
        return None

    def filter(self, *_):
        if not self.data:
            return
        before = (self.selected() or {}).get("number")
        query = self.query.get().strip().casefold()
        self.visible = []
        for row in self.data["rows"]:
            if self.kind.get() not in ("All types", KINDS[row["kind"]]):
                continue
            if self.outcome.get() not in ("All results", RESULTS[row["outcome"]]):
                continue
            n = row["number"]
            fields = [f"{n:02}", _title(row), row["title"], row["key"], _group(n),
                      row["instruction"], row["observations"].get("operator_note", ""),
                      *(e["register"] for e in row["expectations"])]
            if any(query in value.casefold() for value in fields):
                self.visible.append(row)
        self.table.rows([
            (f'{row["number"]:02}', _title(row), KINDS[row["kind"]], RESULTS[row["outcome"]],
             SOURCES.get(row["source"], row["source"]), row["observations"].get("operator_note", ""))
            for row in self.visible
        ])
        self.match_count.configure(text=f"{len(self.visible)} of 45")
        if self.visible:
            self.select(before)
        self._buttons()

    def select(self, number):
        index = next((i for i, r in enumerate(self.visible) if r["number"] == number), 0)
        tree = self.table.tree
        tree.selection_set(str(index))
        tree.focus(str(index))
        tree.see(str(index))

    def unfilter(self):
        self.query.set("")
        self.outcome.set("All results")
        self.kind.set("All types")

    def open_selected(self):
        row = self.selected()
        if row and not self.busy:
            _Dialog(self).test(row["number"])

    def details(self):
        row = self.selected()
        if row:
            show_text(self, _title(row), row, f'check-{row["number"]:02}.json')

    def replacing_demo(self, parent):
        return not self.is_demo or messagebox.askokcancel(
            "Start a new report?", "This replaces the sample report. Save it first to keep a copy.", parent=parent
        )

    def start(self):
        if not self.replacing_demo(self):
            return
        missing = next((r["number"] for r in self.data["rows"] if r["outcome"] == "not_run"), None)
        if self.is_demo or (missing and missing <= 3):
            self.request("prepare", lambda data: _Dialog(self).group(1))
        else:
            _Dialog(self).guide(missing or 1)

    def read_inputs(self):
        if self.replacing_demo(self) and messagebox.askokcancel(
            "Read inputs", "Read the current inputs once. Opposite switch positions cannot both pass at "
            "the same time. This replaces previous readings for these checks.", parent=self
        ):
            self.request("read")

    def simulate(self):
        if messagebox.askokcancel("Run all 45 examples?", "Replace the report with simulated results. "
                                  "The active controller stays unchanged.", parent=self):
            self.request("simulate", apply=True)

    def clear(self):
        if messagebox.askokcancel("Reset checkout?", "Clear all results and notes for this session?", parent=self):
            self.request("reset")

    @staticmethod
    def _report_name(data):
        return f'checkout-{data["report"]["source"]}-{date.today().isoformat()}'

    def _save(self, data):
        save_file(self, self._report_name(data) + ".json", data["report"])

    def preview(self):
        self.request("print", lambda d: show_text(
            self, "Checkout report", d["print_text"], self._report_name(d) + ".txt"
        ))


class _Dialog:
    """One reusable window for stepping through the guide and opening a single test."""

    def __init__(self, page):
        self.page = page
        self.window = popup(page, "Checkout")
        self.content = ttk.Frame(self.window, padding=16)
        self.content.pack(fill="both", expand=True)
        self.window.minsize(510, 180)

    def _begin(self, title, step=None):
        for child in self.content.winfo_children():
            child.destroy()
        self.window.title(title)
        if step:
            ttk.Progressbar(self.content, maximum=45, value=step).pack(fill="x", pady=(0, 8))
        self.label(title, "Heading.TLabel")

    def label(self, text, style="TLabel"):
        ttk.Label(self.content, text=text, wraplength=475, justify="left", style=style).pack(fill="x", pady=4)

    def _move(self, n):
        if not self.page.busy:
            self.guide(n)

    def nav(self, before, after, complete):
        ttk.Separator(self.content).pack(fill="x", pady=8)
        line = _line(self.content)
        enabled(_button(line, "Back", lambda: self._move(before)), bool(before))
        _button(line, "Pause guide", self.window.destroy)
        caption = "Skip" if not complete else ("Finish" if after > 45 else "Next")
        ttk.Button(line, text=caption, command=lambda: self._move(after),
                   style="Accent.TButton" if complete else "TButton").pack(side="right")

    def guide(self, n):
        if n <= 3 or 38 <= n <= 45:
            self.group(1 if n <= 3 else 38)
        elif n > 45:
            self._begin("Checkout summary", 45)
            self.label(self.page.counts.cget("text"))
            self.label(self.page.source.cget("text"), "Muted.TLabel")
            line = _line(self.content)
            _button(line, "View report", self._finish, True)
            _button(line, "Return to list", self.window.destroy)
        else:
            self.test(n, guided=True)

    def _finish(self):
        self.window.destroy()
        self.page.preview()

    def group(self, start):
        first = start == 1
        rows = self.page.data["rows"][:3] if first else self.page.data["rows"][37:]
        end = rows[-1]["number"]
        self._begin(f"{start}-{end} of 45   ·   {_group(start)}", end)
        if first:
            self.label("These checks read the controller and verify its stored settings.")
            operator = _line(self.content)
            ttk.Label(operator, text="Operator (optional)").pack(side="left", padx=(0, 8))
            ttk.Entry(operator, textvariable=self.page.operator).pack(side="left", fill="x", expand=True)
        elif self.page.app.simulated:
            self.label("Simulate all eight fan, igniter and feed checks with example readings. "
                       "This replaces earlier results for these eight checks.")
        else:
            self.label("Open an individual check to grade recorded measurements. "
                       "This connection cannot run hardware outputs.")
        for row in rows:
            line = ttk.Frame(self.content)
            line.pack(fill="x", pady=2)
            outcome = row["outcome"]
            ttk.Label(line, text=f'{row["number"]:02}   {_title(row)}').pack(side="left")
            style = {"pass": "Good.TLabel", "fail": "Warn.TLabel", "indeterminate": "Warn.TLabel"}
            ttk.Label(line, text=RESULTS[outcome], style=style.get(outcome, "Muted.TLabel")).pack(side="right")
        line = _line(self.content)

        def refresh():
            if self.page.busy or not self.page.replacing_demo(self.window):
                return
            self.page.request("prepare" if first else "automatic",
                              lambda d: self.window.winfo_exists() and self.group(start), apply=not first)

        if first or self.page.app.simulated:
            _button(line, "Check again" if first else "Simulate all eight", refresh, True)
        _button(line, "Individual checks", lambda: self._show_rows(start))
        self.nav(None if first else 37, 4 if first else 46, all(r["outcome"] != "not_run" for r in rows))

    def _show_rows(self, start):
        self.window.destroy()
        self.page.unfilter()
        self.page.select(start)
        self.page.table.tree.focus_set()

    def test(self, n, guided=False):
        row = self.page.data["rows"][n - 1]
        kind, result = row["kind"], row["outcome"]
        app = self.page.app
        self._begin(f"{n} of 45   ·   {_title(row)}", n if guided else None)
        source = SOURCES.get(row["source"], row["source"])
        self.label("   ·   ".join(filter(None, (_group(n), RESULTS[result], source))), "Muted.TLabel")
        self.label(_question(row))
        if hint := _hint(row):
            self.label(hint, "Warn.TLabel")
        if not app.connected:
            self.label("Connect to record a check. Details are available in the test list.")
            _button(_line(self.content), "Close", self.window.destroy)
            return

        if 25 <= n <= 31:
            self.label(self._monitor(n) + " Recording your answer also reads the current sensor.")
        if n >= 38:
            self._timed(n)
        elif kind == "passive":
            self.label("Read only when the stove is cold and idle. Skip if you cannot confirm the position.",
                       "Muted.TLabel")
        elif kind != "verification":
            self.label("Yes and No record your own observation. Skip if unsure.", "Muted.TLabel")
            if n in (18, 19):
                self._feedback()
        line = _line(self.content)
        ttk.Label(line, text="Note").pack(side="left", padx=(0, 8))
        self.note = ttk.Entry(line, width=32)
        self.note.pack(side="left", expand=True, fill="x")
        self.note.insert(0, row["observations"].get("operator_note", ""))
        actions = _line(self.content)

        def run(mode, **params):
            self._record(n, guided, mode, params)

        if kind in ("verification", "passive"):
            _button(actions, "Read now", lambda: run("read"), True)
        if n >= 38:
            _button(actions, "Grade trace", lambda: run("manual"), True)
        elif kind != "verification" and (not guided or kind != "passive"):
            _button(actions, "Yes", lambda: run("manual", observed=True), kind != "passive")
            _button(actions, "No", lambda: run("manual", observed=False))
        if app.simulated and 4 <= n <= 37:
            _button(actions, "Try example", lambda: run("practice", apply=True))
            self.label("Examples use preset readings in a separate simulator.", "Muted.TLabel")
        if app.simulated and kind == "actuator" and n != 15 and not guided:
            caption = "Use example trace" if n >= 41 else "Simulate output"
            _button(actions, caption, lambda: run("simulate", apply=True))
        if guided:
            self.nav(1 if n == 4 else n - 1, n + 1, result != "not_run")
        else:
            bottom = _line(self.content)
            _button(bottom, "Close", self.window.destroy)
            _button(bottom, "Test details", lambda: show_text(self.window, _title(row), row, f"check-{n:02}.json"))

    def _feedback(self):
        self.label("A pump pass also needs a fresh feedback reading.", "Muted.TLabel")
        line = _line(self.content)
        ttk.Label(line, text="Recorded CR03 byte (0-255)").pack(side="left")
        self.byte = ttk.Entry(line, width=6)
        self.byte.pack(side="left", padx=8)
        self.fresh = tk.BooleanVar(self.window)
        ttk.Checkbutton(line, text="Fresh reading", variable=self.fresh).pack(side="left")

    def _timed(self, n):
        fields = "CR05" if n <= 40 else "CR07" if n == 45 else "SCAN, CR03 and CR06" if n <= 42 else "CR06"
        paired = " One trace grades both sides." if 41 <= n <= 44 else ""
        self.label(f"Paste a JSON array of {fields} readings with elapsed_ms, register, value and fresh.{paired}",
                   "Muted.TLabel")
        self.trace = tk.Text(self.content, width=50, height=4, wrap="word", font="TkFixedFont")
        self.trace.pack(fill="both", expand=True)

        def load():
            text = open_file(self.window, "*.json")
            if text is not None:
                self.trace.delete("1.0", "end")
                self.trace.insert("1.0", text)

        _button(_line(self.content), "Load trace...", load)

    def _monitor(self, n):
        app = self.page.app
        snapshot = (app.status or {}).get("snapshot") or {}
        key = "CR04" if n == 25 else "CR09" if n <= 28 else "CR0A"
        raw = snapshot.get("controller_registers", {}).get(key)
        if (app.failed or app.paused or not snapshot.get("fresh") or not raw or
                snapshot.get("profile_key") != app.connection.get("profile_key") or
                key in snapshot.get("stale_fields", ())):
            return "No recent reading."
        value = int(raw, 16)
        telemetry = snapshot.get("telemetry") or {}
        if n == 25 and telemetry.get("board_temperature_raw") == value:
            temperature = telemetry.get("board_temperature_" + app.unit.lower())
            if temperature is not None:
                return f"Last reading {temperature} °{app.unit}."
        if n != 25:
            knob = "fan" if n <= 28 else "feed"
            trim = telemetry.get(knob + "_trim_percent")
            if trim is not None and telemetry.get(knob + "_pot_raw") == value:
                return f"Last {knob} trim {trim:+.1f}% (reading {value})."
        return f"Last reading {value} (raw)."

    def _record(self, n, guided, mode, params):
        if self.page.busy:
            return
        if mode == "manual" and n >= 38:
            try:
                trace = json.loads(self.trace.get("1.0", "end"))
                if isinstance(trace, dict):
                    trace = trace.get("trace")
                if not isinstance(trace, list):
                    raise ValueError
                params["observations"] = {"trace": trace}
            except (ValueError, RecursionError):
                messagebox.showerror("Recorded trace", "Load or enter a JSON array of readings.", parent=self.window)
                return
        if mode == "manual" and n in (18, 19) and self.byte.get().strip():
            try:
                byte = int(self.byte.get())
                if not 0 <= byte <= 255:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Pump feedback", "Enter a whole number from 0 to 255.", parent=self.window)
                return
            params["observations"] = {"CR03": byte, "fresh": self.fresh.get()}
        if mode == "simulate" and n < 38:
            answer = messagebox.askyesnocancel(
                "Simulated output", "Should the simulator report that you observed the expected result?",
                parent=self.window
            )
            if answer is None:
                return
            params["observed"] = answer
        if not self.page.replacing_demo(self.window):
            return

        def done(data):
            outcome = data["rows"][n - 1]["outcome"]
            self.page.app.note(f"Check {n} · {RESULTS[outcome]}")
            if self.window.winfo_exists():
                if guided and outcome == "pass":
                    self.guide(n + 1)
                else:
                    self.test(n, guided)

        self.page.request(mode, done, number=n, note=self.note.get().strip(), **params)
