"""Recording, log review and read-only traffic replay for the desktop app."""

from __future__ import annotations

from datetime import datetime
import tkinter as tk
from tkinter import messagebox, ttk

from .widgets import Trend, enabled, open_file, popup, save_file, show_text

_PRESETS = {"essentials": "Everyday", "fuel": "Fuel & air", "safety": "Doors & alarms",
            "flue": "Flue", "bixcheck": "BixCheck"}
_NAMES = {
    "current_heat_level": "Heat level", "target_heat_level": "Requested heat level",
    "board_temperature_c": "Board temperature (°C)", "board_temperature_f": "Board temperature (°F)",
    "exhaust_fan_rpm": "Exhaust fan (RPM)", "exhaust_fan_count": "Exhaust fan (count)",
    "thermocouple_points": "Exhaust sensor (points)", "convection_percent": "Room fan (%)",
    "ash_estimate.log_value": "Time to ash dump (BixCheck hours)", "ash_estimate.seconds": "Time to ash dump (s)",
    "observed_utc": "Date and time (UTC)", "operating_state.phase": "Stove status",
    "physical_inputs.fuel_a_corn": "Fuel A selected", "physical_inputs.firebox_door_open": "Firebox door open",
    "physical_inputs.ash_drawer_open": "Ash drawer open",
}


def _name(key):
    short = key.removeprefix("telemetry.")
    text = short.replace("_", " ").replace(".", " · ")
    return _NAMES.get(short, text[:1].upper() + text[1:])


def _number(value):
    if value is not None and (abs(value) >= 1e7 or 0 < abs(value) < .001):
        return f"{value:.4g}"
    return "-" if value is None else f"{value:,.3f}".rstrip("0").rstrip(".")


def _hex(value):
    if value is not None and (abs(value) >= 1e7 or 0 < abs(value) < .001):
        return f"{value:.4g}"
    return "-" if value is None else f"{value:02X}"


def _stamp():
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


def _button(row, text, command, *, accent=False, side="left"):
    btn = ttk.Button(row, text=text, command=command, style="Accent.TButton" if accent else "TButton")
    btn.pack(side=side, padx=3)
    return btn


def _row(parent):
    frame = ttk.Frame(parent)
    frame.pack(fill="x", pady=4)
    return frame


def _right_button(widget, show, before=None):
    """Only put applicable commands on the toolbar."""
    if show and not widget.winfo_manager():
        widget.pack(side="right", padx=3, before=before)
    if not show:
        widget.pack_forget()


def _pick(parent, values, width, change):
    box = ttk.Combobox(parent, state="readonly", width=width, values=values)
    if values:
        box.current(0)
    box.bind("<<ComboboxSelected>>", lambda _: change())
    box.pack(side="left", padx=4)
    return box


def _sample_time(point, position):
    elapsed = point.get("elapsed_seconds")
    return f"+{_number(elapsed)} s" if elapsed is not None else f"Sample {position + 1}"


class _Plot(ttk.Frame):
    """One selection and scrubber for both log files and decoded traffic."""

    def __init__(self, parent, changed):
        super().__init__(parent)
        self.points = []
        self.measures = []
        row = _row(self)
        self.metric = _pick(row, (), 32, lambda: changed(self.measures[self.metric.current()]))
        self.stats = ttk.Label(row, style="Muted.TLabel")
        self.stats.pack(side="right")
        self.graph = Trend(self, height=105)
        self.graph.pack(fill="both", expand=True, pady=3)
        self.controls = _row(self)
        self.previous = _button(self.controls, "Previous", lambda: self.inspect(self.position - 1))
        self.next = _button(self.controls, "Next", lambda: self.inspect(self.position + 1), side="right")
        self.slider = ttk.Scale(self.controls, from_=0, to=1, orient="horizontal")
        self.slider.pack(fill="x", expand=True, padx=8, side="left")
        self.readout = ttk.Label(self, anchor="center")
        self.readout.pack(fill="x")

    def select(self, keys, key):
        self.measures = keys
        self.metric["values"] = [_name(k) for k in keys]
        if keys:
            self.metric.current(keys.index(key))
        else:
            self.metric.set("")
        enabled(self.metric, bool(keys))

    def draw(self, points, field, *, summary=None, live=False, position=None):
        self.points, self.field = points, field
        values = [row.get(field) for row in points]
        self.graph.plot(values)
        if (live or not points) and self.graph.marker is not None:
            self.graph.mark(None)
        numbers = [x for x in values if x is not None]
        if summary:
            low, mean, high = (summary[k] for k in ("minimum", "average", "maximum"))
        elif numbers:
            low, mean, high = min(numbers), sum(numbers) / len(numbers), max(numbers)
        else:
            low = mean = high = None
        self.stats["text"] = f"Low  {_number(low)}     Average  {_number(mean)}     High  {_number(high)}"
        if live or not points:
            self.controls.pack_forget()
            self.readout["text"] = f"Latest reading   {_number(values[-1])}" if values else "No readings yet"
            return
        self.controls.pack(before=self.readout, fill="x", pady=3)
        self.slider.configure(to=max(1, len(points) - 1))
        enabled(self.slider, len(points) > 1)
        self.inspect(len(points) - 1 if position is None else position)
        self.slider.configure(command=lambda text: self.inspect(round(float(text))))

    def inspect(self, position):
        self.position = max(0, min(position, len(self.points) - 1))
        enabled(self.previous, self.position > 0)
        enabled(self.next, self.position < len(self.points) - 1)
        if round(self.slider.get()) != self.position:
            self.slider.set(self.position)
        self.graph.mark(self.position)
        row = self.points[self.position]
        value = _number(row.get(self.field))
        if "index" in row:
            when = ""
            if row["time"] is not None:
                try:
                    when = datetime.fromtimestamp(row["time"] / 1000).strftime("%Y-%m-%d %H:%M:%S")
                except (OverflowError, OSError, ValueError):
                    pass
            self.readout["text"] = f"Row {row['index']:,}     {when}      Value   {value}"
        else:
            phase = _name(row["phase"]) if row["phase"] else "Unknown state"
            self.readout["text"] = (
                f"{_sample_time(row, self.position)}   ·   {phase}   ·   Heat {_number(row['current_heat_level'])}"
                f"   ·   Target {_number(row['target_heat_level'])}   ·   Alarm {_hex(row['alarm'])}"
                f"   ·   Reading {value}" + ("" if row["fresh"] else "   ·   Stale")
            )


class _Columns:
    """Choose and reorder recorder fields without typing exact field IDs."""

    def __init__(self, parent, available, selected, defaults, apply):
        window = popup(parent, "Choose readings")
        area = ttk.Frame(window, padding=12)
        area.pack(fill="both", expand=True)
        self.selected = list(selected)
        self.available = available
        search = _row(area)
        ttk.Label(search, text="Find a reading").pack(side="left")
        self.search = tk.StringVar()
        entry = ttk.Entry(search, textvariable=self.search)
        entry.pack(side="left", fill="x", expand=True, padx=8)
        _button(search, "Defaults", lambda: self.update(defaults))
        _button(search, "Clear list", lambda: self.update([]))
        body = ttk.Frame(area)
        body.pack(fill="both", expand=True, pady=6)
        self.left = self._list(body, "Available readings")
        self.right = self._list(body, "Columns in saved order")
        self.left.bind("<Double-Button-1>", lambda _: self.add())
        self.right.bind("<Double-Button-1>", lambda _: self.remove())
        self.left.bind("<Return>", lambda _: self.add())
        self.right.bind("<Delete>", lambda _: self.remove())
        self.search.trace_add("write", lambda *_: self.update(self.selected))
        tools = _row(area)
        _button(tools, "Add selected", self.add)
        _button(tools, "Add matches", lambda: self.update(self.selected + self.matches))
        _button(tools, "Remove", self.remove)
        _button(tools, "Move up", lambda: self.move(-1))
        _button(tools, "Move down", lambda: self.move(1))
        bottom = _row(area)
        self.total = ttk.Label(bottom, style="Muted.TLabel")
        self.total.pack(side="left")

        def confirm():
            apply(self.selected)
            window.destroy()

        self.confirm = _button(bottom, "Use readings", confirm, accent=True, side="right")
        _button(bottom, "Cancel", window.destroy, side="right")
        self.update(self.selected)
        entry.focus_set()

    @staticmethod
    def _list(body, title):
        frame = ttk.LabelFrame(body, text=title, padding=4)
        frame.pack(side="left", padx=3, fill="both", expand=True)
        box = tk.Listbox(frame, width=38, height=11, exportselection=False, selectmode="extended")
        vertical = ttk.Scrollbar(frame, orient="vertical", command=box.yview)
        horizontal = ttk.Scrollbar(frame, orient="horizontal", command=box.xview)
        box.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        horizontal.pack(side="bottom", fill="x")
        vertical.pack(side="right", fill="y")
        box.pack(fill="both", expand=True)
        return box

    def update(self, selected):
        self.selected = list(selected)
        words = self.search.get().lower().split()
        chosen = set(selected)
        self.matches = [key for key in self.available if key not in chosen and
                        all(word in (key + " " + _name(key)).lower() for word in words)]
        for box, fields in ((self.left, self.matches), (self.right, self.selected)):
            box.delete(0, "end")
            if fields:
                box.insert("end", *(f"{_name(k)}   ·   {k}" for k in fields))
        self.total["text"] = f"{len(self.selected):,} selected     ·     {len(self.matches):,} available"
        enabled(self.confirm, bool(selected))

    def add(self):
        self.update(self.selected + [self.matches[i] for i in self.left.curselection()])

    def remove(self):
        remove = set(self.right.curselection())
        self.update([v for i, v in enumerate(self.selected) if i not in remove])

    def move(self, delta):
        selected = self.right.curselection()
        if not selected or selected[0] + delta < 0 or selected[-1] + delta >= len(self.selected):
            return
        for i in selected if delta < 0 else reversed(selected):
            self.selected.insert(i + delta, self.selected.pop(i))
        self.update(self.selected)
        for i in selected:
            self.right.selection_set(i + delta)
        self.right.see(selected[0] + delta)


class LogsPage(ttk.Frame):
    """Keep measurement recordings separate from raw serial traffic."""

    def __init__(self, parent, app):
        super().__init__(parent, padding=8)
        self.app = app
        self.catalog = self.review = self.report = None
        self.preset_keys = []
        self.fields = []
        self.busy = False
        self.saved_rows = 0
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True)
        self.record = ttk.Frame(self.tabs, padding=9)
        self.replay = ttk.Frame(self.tabs, padding=9)
        self.tabs.add(self.record, text="Record & graph")
        self.tabs.add(self.replay, text="Replay traffic")
        self._record_widgets()
        self._replay_widgets()
        self._sync()

    def _record_widgets(self):
        top = _row(self.record)
        self.state_label = ttk.Label(top, style="Heading.TLabel")
        self.state_label.pack(side="left")
        self.save = _button(top, "Save copy...", self._save, side="right")
        self.finish = _button(top, "Stop & save...", lambda: self._change("stop", save=True), side="right")
        self.stop = _button(top, "Stop", lambda: self._change("stop"), side="right")
        self.start = _button(top, "Start logging", self._start, accent=True, side="right")
        row = _row(self.record)
        ttk.Label(row, text="Record").pack(side="left")
        self.preset = _pick(row, (), 16, self._preset_changed)
        self.custom = _button(row, "Choose readings...", self._choose)
        self.count = ttk.Label(row, style="Muted.TLabel")
        self.count.pack(side="left", padx=5)
        ttk.Label(row, text="File type").pack(side="left", padx=(10, 0))
        self.format = _pick(row, ("CSV", "JSON", "JSONL"), 7, lambda: None)
        self.hint = ttk.Label(self.record, style="Muted.TLabel")
        self.hint.pack(fill="x", pady=3)
        ttk.Separator(self.record).pack(fill="x", pady=6)
        row = _row(self.record)
        self.source = ttk.Label(row, text="Live readings", style="Heading.TLabel")
        self.source.pack(side="left")
        self.open = _button(row, "Open log...", self._open, side="right")
        self.view = _button(row, "View recording", lambda: self._export(self._review_recording), side="right")
        self.live = _button(row, "Back to live", self._live, side="right")
        self.plot = _Plot(self.record, self._metric)
        self.plot.pack(fill="both", expand=True)
        self.detail = ttk.Label(self.record, style="Muted.TLabel")
        self.detail.pack(fill="x", pady=(3, 0))

    def _replay_widgets(self):
        row = _row(self.replay)
        self.replay_current = _button(row, "Replay this session", self._current, accent=True)
        self.replay_open = _button(row, "Open traffic file...", self._open_traffic)
        self.audit_save = _button(row, "Save traffic...", self._save_traffic, side="right")
        self.audit_info = _button(row, "Audit details", self._audit, side="right")
        ttk.Label(self.replay, text="Review a copy of serial traffic. No commands are sent. "
                  "Raw files can include stove identifiers.", style="Muted.TLabel").pack(fill="x", pady=3)
        ttk.Separator(self.replay).pack(fill="x", pady=5)
        self.capture = ttk.Label(self.replay, text="Choose this session or a saved JSONL file.",
                                 style="Heading.TLabel")
        self.capture.pack(fill="x", pady=3)
        self.warning = ttk.Label(self.replay, style="Warn.TLabel", wraplength=750)
        self.warning.pack(fill="x")
        self.history = _Plot(self.replay, self._replay_metric)
        self.history.pack(fill="both", expand=True)
        self.empty = ttk.Label(self.replay, anchor="center", justify="center", style="Muted.TLabel",
                               text="Replay shows heat levels, state changes and alarms.\n"
                               "For a CSV or BixCheck log, choose Record & graph, then Open log.")
        row = _row(self.replay)
        self.replay_summary = _button(row, "State changes & alarms", self._events)
        self.replay_readings = _button(row, "Final readings", self._readings)
        self.replay_clear = _button(row, "Close replay", self._close_replay, side="right")
        self.replay_save = _button(row, "Save report...", self._save_report, side="right")
        self._close_replay()

    def activate(self):
        if self.catalog is None and not self.busy:
            self._call("log", self._loaded, operation="fields")
        self._sync()

    def _loaded(self, data):
        self.catalog = data
        self._remember(data)
        self.preset_keys = list(data["presets"])
        self.preset["values"] = [_PRESETS[key] for key in self.preset_keys]
        self._set_fields(data["presets"]["essentials"] if data["state"] == "idle" else data["fields"])
        self.format.set(data["format"].upper())
        self._live()

    def _remember(self, data):
        self.app.log = {key: data[key] for key in ("state", "fields", "rows", "format")}
        self._sync()

    def _set_fields(self, fields):
        self.fields = list(fields)
        self.count["text"] = f"{len(fields):,} {'column' if len(fields) == 1 else 'columns'}"
        match = next((k for k, group in self.catalog["presets"].items() if group == fields), None)
        self.preset.set(_PRESETS.get(match, "Custom"))

    def _preset_changed(self):
        self._set_fields(self.catalog["presets"][self.preset_keys[self.preset.current()]])

    def _choose(self):
        choices = list(dict.fromkeys([*self.fields, *self.catalog["default_fields"], *self.catalog["available_fields"]]))
        _Columns(self, choices, self.fields, self.catalog["default_fields"], self._set_fields)

    def _call(self, action, done, **params):
        if self.busy:
            self.app.note("Please wait for the current log action to finish.")
            return
        self.busy = True
        self._sync()

        def success(data):
            self.busy = False
            done(data)
            self._sync()

        def error(message):
            self.busy = False
            self._sync()
            messagebox.showerror("Logs", message, parent=self)

        self.app.call(action, success, on_error=error, **params)

    def tick(self, status):
        self._sync()
        if self.catalog and not self.review:
            self._draw_live()

    def stale(self):
        self._sync()
        if not self.review:
            self.source["text"] = "Last readings"

    def _sync(self):
        log = self.app.log or {}
        state = log.get("state", "idle")
        rows = log.get("rows", 0)
        active = state in ("recording", "paused")
        ready = self.catalog is not None and not self.busy
        title = "Ready" if state == "idle" else state.capitalize()
        self.state_label.configure(text=f"{title}   ·   {rows:,} {'row' if rows == 1 else 'rows'}",
                             style="Good.TLabel" if state == "recording" else "Heading.TLabel")
        self.start["text"] = {"recording": "Pause log", "paused": "Resume log",
                              "stopped": "New log"}.get(state, "Start logging")
        _right_button(self.save, rows > 0, self.finish if self.finish.winfo_manager() else self.start)
        _right_button(self.finish, active, self.start)
        _right_button(self.stop, active, self.start)
        _right_button(self.view, rows > 0, self.live if self.live.winfo_manager() else None)
        _right_button(self.live, self.review is not None)
        enabled(self.start, ready and self.app.connected)
        for control in (self.preset, self.custom, self.format):
            enabled(control, ready and not active)
        for control in (self.stop, self.finish):
            enabled(control, ready and active)
        for control in (self.view, self.save):
            enabled(control, ready and rows > 0)
        enabled(self.live, ready and self.review is not None)
        enabled(self.open, ready)
        for control in (self.replay_current, self.replay_open, self.audit_save, self.audit_info):
            enabled(control, not self.busy)
        if not self.app.connected:
            hint = "Connect to record readings. You can still open saved logs."
        elif state == "paused":
            hint = "Logging is paused. New readings are skipped until you resume."
        elif state == "stopped" and rows and self.saved_rows == rows:
            hint = "Saved. You can start a new recording or review this one."
        elif state == "stopped":
            hint = f"Stopped. Save this {log['format'].upper()} log before switching connections or closing the app."
        elif self.app.paused or self.app.failed:
            hint = "Live updates are paused. Resume updates to collect new readings."
        else:
            hint = "One row per update. Save your log before switching connections or closing the app."
        self.hint["text"] = hint

    def _start(self):
        log = self.app.log
        state = log["state"]
        if state in ("recording", "paused"):
            self._change("pause" if state == "recording" else "resume")
            return
        if log["rows"] > self.saved_rows and not messagebox.askokcancel(
            "Replace recording?", "Starting a new log discards unsaved readings. Cancel to save a copy first.",
            parent=self, default="cancel",
        ):
            return
        self._change("start", format=self.format.get().lower(), fields=self.fields)

    def _change(self, operation, save=False, **params):
        def changed(data):
            self._remember(data)
            if operation == "start":
                self.saved_rows = 0
                self._live()
                self.app.refresh()
            if save:
                self._save()

        self._call("log", changed, operation=operation, **params)

    def _export(self, done):
        self._call("log", done, operation="export")

    def _save(self):
        def save(data):
            if save_file(self, f"openmaxfire-{_stamp()}.{data['format']}", data["text"]):
                self.saved_rows = data["rows"]
                self.app.note(f"Saved {data['rows']:,} rows.")

        self._export(save)

    def _live(self):
        self.review = None
        temperature = "board_temperature_f" if self.app.unit == "F" else "board_temperature_c"
        fan = "exhaust_fan_count" if self.app.connection.get("format") == "04" else "exhaust_fan_rpm"
        self.plot.select([temperature, "current_heat_level", "thermocouple_points", fan,
                          "convection_percent"], temperature)
        self._draw_live()
        self._sync()

    def _draw_live(self):
        history = self.app.history
        temperature = "board_temperature_f" if self.app.unit == "F" else "board_temperature_c"
        if self.plot.measures[0] != temperature:
            keys = [temperature, *self.plot.measures[1:]]
            self.plot.select(keys, keys[self.plot.metric.current()])
        points = [p for p in history if p["time"] >= history[-1]["time"] - 300]
        self.source["text"] = ("Live readings" if self.app.connected and not self.app.paused
                               and not self.app.failed else "Last readings")
        self.detail["text"] = "Last 5 minutes   ·   Use Open log for OpenMaxFire exports and BixCheck text files."
        self.plot.draw(points, self.plot.measures[self.plot.metric.current()], live=True)

    def _metric(self, field):
        if self.review:
            text, title, data = self.review
            self.plot.metric.current(self.plot.measures.index(data["field"]))
            self._review(text, title, field)
        else:
            self._draw_live()

    def _open(self):
        text = open_file(self, "*.csv *.txt *.json *.jsonl *.ndjson")
        if text is not None:
            self._review(text, "Saved log")

    def _review_recording(self, data):
        self._review(data["text"], datetime.now().strftime("Recording as of %H:%M:%S"))

    def _review(self, text, title, field=None):
        def display(data):
            self.review = text, title, data
            self.source["text"] = title
            self.plot.select(data["measures"], data["field"])
            self.plot.draw(data["points"], "value", summary=data["summary"])
            note = "Chart sampled. Statistics use all rows." if data["sampled"] else "Readings in file order."
            self.detail["text"] = f"{data['rows']:,} rows   ·   {data['summary']['count']:,} readings   ·   {note}"

        self._call("log", display, operation="review", text=text, field=field)

    def _current(self):
        self._call("audit", lambda data: self._decode(data["jsonl"], "This session"))

    def _open_traffic(self):
        text = open_file(self, "*.jsonl *.ndjson *.txt")
        if text is not None:
            self._decode(text, "Saved traffic")

    def _audit(self):
        def details(data):
            # The raw data is available through Save traffic. Keep the overview compact.
            summary = {k: v for k, v in data["audit"].items() if k != "events"}
            show_text(self, "Current session audit", summary, "audit-summary.json")

        self._call("audit", details)

    def _save_traffic(self):
        def save(data):
            if save_file(self, f"openmaxfire-traffic-{_stamp()}.jsonl", data["jsonl"]):
                self.app.note("Traffic saved for replay.")

        self._call("audit", save)

    def _save_report(self):
        save_file(self, f"openmaxfire-replay-{_stamp()}.json", self.report)

    def _close_replay(self):
        self.report = None
        self.history.select([], None)
        self.history.draw([], None)
        self.capture["text"] = "Choose this session or a saved JSONL file."
        self.warning["text"] = ""
        self._report_buttons(False)

    def _report_buttons(self, flag):
        if flag:
            self.empty.pack_forget()
            self.history.pack(before=self.replay_summary.master, fill="both", expand=True)
        else:
            self.history.pack_forget()
            self.empty.pack(before=self.replay_summary.master, fill="both", expand=True)
        for btn in (self.replay_summary, self.replay_readings, self.replay_save, self.replay_clear):
            enabled(btn, flag)

    def _decode(self, text, title):
        def decoded(data):
            self.report = {key: value for key, value in data.items() if key not in ("connection", "session_features")}
            snapshot = data["snapshot"]
            profile = snapshot["firmware_version"] or "Unknown firmware"
            if data["session_metadata"].get("simulated") is True:
                title_text = title + " (simulator)"
            else:
                title_text = title
            self.capture["text"] = (
                f"{title_text}   ·   {profile}   ·   {data['parsed_frames']:,} frames"
                f"   ·   Alarm observations   {len(data['alarm_history']):,}"
            )
            notes = []
            if not data["parsed_frames"]:
                notes.append("No complete incoming frames.")
            elif not snapshot["fresh"]:
                notes.append("Final readings expired.")
            if data["last_monotonic_ns"] is None:
                notes.append("No timing data.")
            if data["history_sampled"]:
                notes.append("Chart sampled. Short changes may be missing.")
            if data["malformed_lines"]:
                notes.append(f"Skipped {data['malformed_lines']:,} invalid lines.")
            if data["trailing_bytes_hex"]:
                notes.append("Incomplete last frame.")
            if data["session_metadata"].get("discarded_events"):
                notes.append("Earlier events omitted.")
            self.warning["text"] = " ".join(notes)
            keys = ["board_temperature_c", "current_heat_level", "target_heat_level", "thermocouple_points",
                    "exhaust_fan_rpm", "alarm"]
            points = data["history"]
            keys = [k for k in keys if any(p[k] is not None for p in points)]
            field = keys[0] if keys else None
            self.history.select(keys, field)
            self.history.draw(points, field)
            self._report_buttons(True)

        self._call("replay", decoded, text=text)

    def _replay_metric(self, field):
        self.history.draw(self.report["history"], field, position=self.history.position)

    def _events(self):
        lines = ["State changes", "Offset          State                      Requested heat"]
        last = None
        for index, row in enumerate(self.report["history"]):
            if row["phase"] and row["phase"] != last:
                lines.append(f"{_sample_time(row, index):<16}{_name(row['phase']):<27}{_number(row['target_heat_level'])}")
            last = row["phase"]
        if len(lines) == 2:
            lines.append("No state changes found.")
        lines.extend(["", "Alarm observations", "Time (UTC)                    Source    Raw    Held mask    Observation"])
        for alarm in self.report["alarm_history"]:
            gap = " (after gap)" if alarm["after_gap"] else ""
            lines.append(f"{(alarm['observed_utc'] or '-')[:26]:<30}{alarm['source']:<10}{_hex(alarm['raw']):<7}"
                         f"{_hex(alarm['indicator_mask']):<13}{alarm['title']}{gap}")
        if not self.report["alarm_history"]:
            lines.append("No alarm observations found.")
        show_text(self, "State changes and alarms", "\n".join(lines), "replay-events.txt")

    def _readings(self):
        snapshot = self.report["snapshot"]
        lines = [f"Final readings   ·   {snapshot['observed_utc'] or 'Time unknown'}",
                 f"{self.report['rx_bytes']:,} bytes received", "",
                 "Reading                             Value              Unit        Source            Raw             Age"]
        for row in self.report["readings"]:
            age = "-" if row["age_seconds"] is None or self.report["last_monotonic_ns"] is None else (
                f"{row['age_seconds']:.2f} s")
            value = row["value"] if row["value"] is not None else "-"
            lines.append(f"{row['label']:<36}{str(value):<19}{row['unit']:<12}{row['source']:<18}"
                         f"{str(row['raw'] if row['raw'] is not None else '-'):<16}{'Stale' if row['stale'] else age}")
        show_text(self, "Final readings", "\n".join(lines), "replay-readings.txt")
