"""Native monitor views over the workspace's read-only snapshots and diagnostics."""

from __future__ import annotations

import csv
import io
import json
import re
import tkinter as tk
from datetime import datetime, timezone
from tkinter import ttk

from .widgets import Table, Trend, enabled, save_file, show_text


_GROUPS = {
    "All readings": "", "Telemetry": "telemetry.", "Switches": "physical_inputs.",
    "Buttons": "panel_buttons.", "Alarms": "alarms.", "Flue": "flue",
    "DW bytes": "diagnostic_bytes.", "T bytes": "telemetry_bytes.",
    "Registers": "controller_registers.",
}
_READING_COLUMNS = (
    ("Reading", 205), ("Value", 140), ("Source", 120), ("Raw hex", 118), ("Age at poll", 92),
    ("Field name", 265),
)
_FLUE_SERIES = {
    "Exhaust probe": ("thermocouple_points", "points"),
    "Exhaust speed": ("exhaust_fan_rpm", "rpm"),
    "History maximum": ("history_maximum_raw", "raw"),
    "Low temperature timer": ("lowtemp_timer_raw", "raw"),
    "Warning flag": ("warning_raw", ""),
    "Detection flag": ("detected_raw", ""),
    "Shutdown flag": ("shutdown_raw", ""),
}


def _fmt(value, unit=""):
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, float):
        value = f"{value:.3f}".rstrip("0").rstrip(".")
    if isinstance(value, (list, tuple, dict)):
        value = json.dumps(value, ensure_ascii=False)
    return f"{value} {unit}".rstrip()


def _hex(value):
    return "-" if value is None else f"{value:02X}"


def _switch(value, yes="Open", no="Closed"):
    return "-" if value is None else yes if value else no


def _time(iso):
    if not iso:
        return "Unknown"
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def _ash(estimate):
    if estimate.get("display"):
        return _fmt(estimate["display"], "hh:mm" if estimate["seconds"] is not None else "")
    return {
        "missing_configuration": "Run diagnostics", "invalid_configuration": "Check settings",
        "inactive_or_unknown_state": "Inactive", "hours_overflow": "Over 255 hours",
        "incomplete_sweep": "Waiting for data", "unsupported_profile": "Unavailable",
    }.get(estimate.get("reason"), "-")


def _position(snapshot, door):
    p, t = snapshot["physical_inputs"] or {}, snapshot["telemetry"]
    switch, timer = (("firebox_door_open", "fire_door_timer_seconds") if door
                     else ("ash_drawer_open", "ash_drawer_timer_seconds"))
    position = _switch(p.get(switch))
    return position if t[timer] is None else f"{position}  ·  {_fmt(t[timer], 's')}"


def _lights(mask):
    if mask is None:
        return "-"
    return "  ".join(str(i + 1) for i in range(8) if mask & (1 << i)) or "None"


def _readings(rows, prefix="", term=""):
    query = term.strip().casefold()
    return [
        (row["label"], _fmt(row["value"], row["unit"]), row["source"] or "-",
         row["raw"] or "-", _age(row), row["key"])
        for row in rows if row["key"].startswith(prefix)
        and query in f"{row['key']} {row['label']} {row['source']}".casefold()
    ]


def _age(row):
    if row["stale"]:
        return "Stale"
    return "-" if row["age_seconds"] is None else f"{row['age_seconds']:.2f} s"


def _register(text):
    match = re.fullmatch(r"([ACD])R?([0-9A-F]{2})", text.strip().upper())
    if not match:
        raise ValueError("Enter a register such as CR02, A40 or DR01.")
    return {"unit": match[1], "address": int(match[2], 16)}


def _live_groups(status, unit):
    s = status["snapshot"]
    t, p, a = s["telemetry"], s["physical_inputs"] or {}, s["alarms"]
    early = s["data_format"] == "04"
    buttons = s["panel_buttons"]
    pressed = [k.title() for k in ("on", "off", "up", "down") if buttons and buttons[k]]

    def trim(name):
        raw, percent = t[name + "_pot_raw"], t[name + "_trim_percent"]
        if percent is None:
            return _fmt(raw, "counts")
        return f"{_fmt(percent, '%')}  ·  {_fmt(raw)} raw"

    def feed(name):
        if early:
            return _fmt(t[f"format04_feed_{name}_raw"], "counts")
        return _fmt(t[f"feed_{name}_seconds"], "s")

    return (
        (
            ("Operating state", _fmt((s["operating_state"] or {}).get("label"))),
            ("Heat now / selected", f"{_fmt(s['current_heat_level'])} / {_fmt(s['target_heat_level'])}"),
            ("Thermostat", _switch(s["thermostat_demand"], "Calling for heat", "Idle")),
            ("Fuel switch", _switch(p.get("fuel_a_corn"), "Fuel A", "Fuel B")),
            ("Pressed buttons", (", ".join(pressed) or "None") if buttons else "-"),
            ("Held lights" if early else "Panel lights",
             _lights(a["indicator_active_mask"] if early else t["display_led_raw"])),
            ("Flash byte" if early else "I²C / alarm / flags (hex)",
             _hex(a["indicator_instantaneous_raw"]) if early else
             " / ".join(map(_hex, (t["iic_status_raw"], a["raw"], t["flag_status_raw"])))),
        ),
        (
            ("Control board", _fmt(t[f"board_temperature_{unit.lower()}"], "°" + unit)),
            ("Exhaust probe", _fmt(t["thermocouple_points"], "points")),
            ("Exhaust speed", _fmt(t["exhaust_fan_count"], "counts") if early
             else _fmt(t["exhaust_fan_rpm"], "rpm")),
            ("Exhaust target", _fmt(t["exhaust_target_rpm"], "rpm")),
            ("Convection fan", _fmt(t["convection_percent"], "%")),
            ("Igniter status", _fmt(t["format04_igniter_status_raw"], "raw") if early
             else _fmt((s["igniter_state"] or {}).get("label"))),
            ("Igniter current", _fmt(t["igniter_current_raw"], "raw")),
        ),
        (
            ("Feed on / off", f"{feed('on')} / {feed('off')}"),
            ("Feed cycle", _fmt(t["feed_cycle_seconds"], "s")),
            ("Table cycle", _fmt(t["feed_cycle_table_seconds"], "s")),
            ("Calibrated cycle", _fmt(t["feed_cycle_calibration_seconds"], "s")),
            ("Ash counter", _fmt(t["ash_level"])),
            ("Dump target", _fmt(t["ash_target"])),
            ("Next dump · est.", _ash(status["ash_estimate"])),
        ),
        (
            ("Firebox door", _position(s, True)), ("Ash drawer", _position(s, False)),
            ("Feeder wheel sensor", _switch(p.get("feeder_wheel_sensor"), "On", "Off")),
            ("Burn drive limit", _switch(p.get("burn_drive_limit"), "On", "Off")),
            ("Fan dial", trim("fan")), ("Feed dial", trim("feed")),
            ("Exhaust fan phase", _fmt(t["bixcheck_exhaust_phase"])),
        ),
    )


def _selector(parent, names, callback, width=20):
    combo = ttk.Combobox(parent, values=tuple(names), state="readonly", width=width)
    combo.current(0)
    combo.bind("<<ComboboxSelected>>", lambda _event: callback())
    combo.pack(side="left", padx=(0, 8))
    return combo


def _button(parent, text, command, *, side="right", accent=False):
    btn = ttk.Button(parent, text=text, command=command, style="Accent.TButton" if accent else "TButton")
    btn.pack(side=side, padx=(5, 0) if side == "right" else (0, 5))
    return btn


def _bar(parent, bottom=False):
    row = ttk.Frame(parent)
    row.pack(side="bottom" if bottom else "top", fill="x", pady=(6, 0) if bottom else (0, 6))
    return row


def _line(parent, muted=False, wrap=770):
    label = ttk.Label(parent, style="Muted.TLabel" if muted else "TLabel", wraplength=wrap)
    label.pack(fill="x", pady=(1, 4))
    return label


class MonitorPage(ttk.Frame):
    """Present live values, recent changes and explicit reads without starting a poller."""

    def __init__(self, parent, app):
        super().__init__(parent, padding=4)
        self.app = app
        self.status = app.status
        self.report = None
        self.notice = ttk.Label(self, style="Warn.TLabel")
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True)
        self.views = {}
        for key, name in (
            ("telemetry", "Live readings"), ("graphs", "Graphs"), ("flue", "Flue monitor"),
            ("faults", "Fault history"), ("diagnostics", "Diagnostics"), ("readings", "All readings"),
        ):
            frame = ttk.Frame(self.tabs, padding=7)
            self.tabs.add(frame, text=name)
            self.views[key] = frame
            getattr(self, "_build_" + key)(frame)
        self.tabs.bind("<<NotebookTabChanged>>", lambda _event: self._update())

    def activate(self):
        if not self.app.status:
            self.notice.configure(text="Waiting for a controller reading.")
            self.notice.pack(before=self.tabs, fill="x", padx=6, pady=3)
        elif self.app.failed:
            self.stale()

    def select(self, key):
        self.tabs.select(self.views[key])
        self._update()

    def tick(self, status):
        self.status = status
        self.notice.pack_forget()
        if self.app.failed or self.app.paused or not status["snapshot"]["fresh"]:
            self.stale()
        self._update()

    def stale(self):
        paused = self.app.paused and not self.app.failed
        message = ("Polling paused. Showing the last readings." if paused else
                   "Readings are out of date. Check the connection and refresh.")
        self.notice.configure(text=message)
        self.notice.pack(before=self.tabs, fill="x", padx=6, pady=3)

    def _update(self):
        if not self.status:
            return
        key = tuple(self.views)[self.tabs.index("current")]
        if key != "diagnostics":
            getattr(self, "_show_" + key)()

    def _save(self, name, data):
        if data is not None:
            save_file(self, name + ".json", data)

    def _build_telemetry(self, parent):
        top = _bar(parent)
        _button(top, "Save snapshot...", lambda: self._save("telemetry", self.status))
        _button(top, "View faults", lambda: self.select("faults"))
        self.alarm = ttk.Label(top)
        self.alarm.pack(side="left", fill="x", expand=True)
        grid = ttk.Frame(parent)
        grid.pack(fill="both", expand=True)
        self.groups = []
        for i, name in enumerate(("Control panel", "Air & ignition", "Fuel & ash", "Switches & trims")):
            box = ttk.LabelFrame(grid, text=name, padding=(9, 3))
            box.grid(row=i // 2, column=i % 2, sticky="nsew", padx=3, pady=2)
            grid.rowconfigure(i // 2, weight=1, uniform="height")
            grid.columnconfigure(i % 2, weight=1, uniform="width")
            box.columnconfigure(1, weight=1)
            cells = []
            for j in range(7):
                box.rowconfigure(j, weight=1)
                title = ttk.Label(box, style="Muted.TLabel")
                value = ttk.Label(box, anchor="e")
                title.grid(row=j, column=0, sticky="w")
                value.grid(row=j, column=1, sticky="ew", padx=(6, 0))
                cells.append((title, value))
            self.groups.append(cells)
            if i == 0:
                lamps = ttk.Frame(box)
                lamps.grid(row=5, column=1, sticky="e")
                self.lamps = []
                for n in range(8):
                    light = ttk.Label(lamps, width=2, anchor="center")
                    light.pack(side="left", padx=1)
                    self.lamps.append(light)
                cells[5][1].grid_remove()

    def _show_telemetry(self):
        self._show_alarm(self.alarm)
        s = self.status["snapshot"]
        mask = s["alarms"]["indicator_active_mask"] if s["data_format"] == "04" else s["telemetry"]["display_led_raw"]
        for i, light in enumerate(self.lamps):
            on = bool(mask is not None and mask & (1 << i))
            light.configure(text=str(i + 1) if mask is not None else "-",
                            foreground="#ffffff" if on else "#556676",
                            background="#b94b14" if on else "#e8eef2")
        for cells, rows in zip(self.groups, _live_groups(self.status, self.app.unit)):
            for (title, value), (name, text) in zip(cells, rows):
                title.configure(text=name)
                value.configure(text=text)

    def _show_alarm(self, label):
        summary = self.status["alarm_summary"]
        style = {"good": "Good.TLabel", "unknown": "Muted.TLabel"}.get(summary["tone"], "Warn.TLabel")
        label.configure(text=summary["title"], style=style)

    def _build_graphs(self, parent):
        top = _bar(parent)
        self.series = {
            "Control board": ("board_temperature_c", "°C"),
            "Exhaust probe": ("thermocouple_points", "points"),
            "Exhaust fan": ("exhaust_fan_rpm", "rpm"),
            "Convection fan": ("convection_percent", "%"),
            "Current heat": ("current_heat_level", ""),
        }
        self.channel = _selector(top, self.series, self._update)
        self.window = _selector(top, ("Last 60", "Last 180", "Last 600", "All samples"), self._update, 14)
        _button(top, "Save series...", self._save_series)
        self.graph_summary = _line(parent)
        self.graph_time = _line(parent, True)
        inspect = _bar(parent, bottom=True)
        self.sample_text = ttk.Label(inspect, width=32)
        self.sample_text.pack(side="right", padx=(8, 0))
        self.sample_time = None
        self.scrub = ttk.Scale(inspect, from_=0, to=1, command=self._inspect)
        self.scrub.pack(side="left", fill="x", expand=True)
        self.graph = Trend(parent, height=165)
        self.graph.pack(expand=True, fill="both")
        self.series_rows = []

    def _inspect(self, position):
        if not self.series_rows:
            self.sample_text.configure(text="")
            return
        i = min(round(float(position)), len(self.series_rows) - 1)
        sample = self.series_rows[i]
        self.sample_time = None if i == len(self.series_rows) - 1 else sample["time"]
        stamp = datetime.fromtimestamp(sample["time"]).strftime("%H:%M:%S")
        value = _fmt(sample.get(self.series_key), self.graph.unit)
        self.sample_text.configure(text=f"{stamp}    {value}")
        self.graph.mark(i)

    def _show_graphs(self):
        key, unit = self.series[self.channel.get()]
        if key == "board_temperature_c" and self.app.unit == "F":
            key, unit = "board_temperature_f", "°F"
        if key == "exhaust_fan_rpm" and self.status["snapshot"]["data_format"] == "04":
            key, unit = "exhaust_fan_count", "counts"
        n = (60, 180, 600, None)[self.window.current()]
        rows = list(self.app.history)
        if n:
            rows = rows[-n:]
        self.series_key = key
        self.series_rows = rows
        values = [row.get(key) for row in rows]
        self.graph.plot(values, unit)
        end_pos = len(rows) - 1
        self.scrub.configure(to=max(1, end_pos))
        enabled(self.scrub, len(rows) > 1)
        # Keep the chosen sample under the marker while new readings arrive.
        pos = next((i for i, row in enumerate(rows) if row["time"] == self.sample_time), end_pos)
        self.scrub.set(max(0, pos))
        valid = [v for v in values if v is not None]
        if not valid:
            self.graph_summary.configure(text="Waiting for data from this channel.")
            self.graph_time.configure(text="")
            return
        self.graph_summary.configure(text=(
            f"Latest   {_fmt(values[-1], unit)}       Low   {_fmt(min(valid), unit)}       "
            f"High   {_fmt(max(valid), unit)}       Average   {_fmt(sum(valid) / len(valid), unit)}"
        ))
        start, end = (datetime.fromtimestamp(row["time"]).strftime("%H:%M:%S") for row in (rows[0], rows[-1]))
        self.graph_time.configure(text=f"{len(valid)} readings from {start} to {end} in sample order.")

    def _save_series(self):
        if not self.series_rows:
            self.app.note("Wait for a reading before saving a graph.")
            return
        out = io.StringIO(newline="")
        writer = csv.writer(out)
        writer.writerow(("observed_utc", self.series_key))
        for sample in self.series_rows:
            stamp = datetime.fromtimestamp(sample["time"], timezone.utc).isoformat()
            writer.writerow((stamp, sample.get(self.series_key)))
        save_file(self, self.series_key + ".csv", out.getvalue())

    def _build_flue(self, parent):
        self.early_note = ttk.Frame(parent)
        _line(self.early_note).configure(
            text="This firmware lacks the BixCheck 5 flue display. Check the retained panel lights "
                 "and the exhaust probe readings instead."
        )
        buttons = _bar(self.early_note)
        _button(buttons, "Fault history", lambda: self.select("faults"), side="left")
        _button(buttons, "Live readings", lambda: self.select("telemetry"), side="left")
        self.flue = ttk.Frame(parent)
        top = _bar(self.flue)
        self.flue_channel = _selector(top, _FLUE_SERIES, self._update, 23)
        _button(top, "Save flue data...", self._save_flue)
        self.flue_title = ttk.Label(top)
        self.flue_title.pack(side="left", fill="x", expand=True)
        self.flue_hint = _line(self.flue, True)
        self.flue_numbers = _line(self.flue)
        body = ttk.Frame(self.flue)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        charts = ttk.Frame(body)
        charts.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        self.flue_chart = Trend(charts, height=85)
        self.flue_chart.pack(fill="both", expand=True)
        self.flue_recent = _line(charts, wrap=365)
        self.slots = {}
        for key, label in (("normal", "Normal 18-1F"), ("warning", "Warning 10-17")):
            row = ttk.Frame(charts)
            row.pack(fill="x", pady=1)
            ttk.Label(row, text=label, width=15, style="Muted.TLabel").pack(side="left")
            self.slots[key] = []
            for _ in range(8):
                slot = ttk.Label(row, anchor="center", width=3)
                slot.pack(side="left", fill="x", expand=True)
                self.slots[key].append(slot)
        _line(charts, True, 370).configure(
            text="DW slots in address order. A dash means missing or expired. Some slots also carry events."
        )
        details = ttk.Frame(body)
        details.grid(row=0, column=1, sticky="nsew")
        self.flue_table = Table(details, (("Signal", 165), ("Byte", 58), ("Value", 70), ("Age", 68)), height=7)
        self.flue_note = ttk.Label(details, style="Muted.TLabel", wraplength=365)
        self.flue_note.pack(side="bottom", fill="x", pady=(4, 0))
        self.flue_table.pack(fill="both", expand=True)
        self.flue_table.tree.bind("<<TreeviewSelect>>", self._show_field_note)

    def _show_field_note(self, _event=None):
        index = self.flue_table.index()
        fields = self.status["flue"]["fields"] if self.status else []
        note = fields[index]["note"] if index is not None and index < len(fields) else ""
        self.flue_note.configure(text=note or "Select a field for any firmware-specific notes.")

    def _show_flue(self):
        f, s = self.status["flue"], self.status["snapshot"]
        if not f["supported"]:
            self.flue.pack_forget()
            self.early_note.pack(fill="x")
            return
        self.early_note.pack_forget()
        self.flue.pack(fill="both", expand=True)
        flags = [r["value"] for r in f["fields"] if r["flag"]]
        title = "No active flue flags" if flags and all(v == 0 for v in flags) else "Waiting for flue flags"
        hint = ("A sudden exhaust drop can indicate low fuel, a lean fire or a blocked vent. "
                "Always check the stove panel.")
        if f["alerts"]:
            title = f["alerts"][0]
            hint = self.status["alarm_summary"]["hint"]
        if f["fields"][12]["value"]:
            hint += " History reset in progress."
        self.flue_title.configure(text=title, style="Warn.TLabel" if f["alerts"] else "Heading.TLabel")
        self.flue_hint.configure(text=hint)
        t = s["telemetry"]
        self.flue_numbers.configure(text=(
            f"Probe   {_fmt(t['thermocouple_points'], 'points')}      "
            f"Fan   {_fmt(t['exhaust_fan_rpm'], 'rpm')}      "
            f"Flue drop limit   {_fmt(t['blocked_flue_drop_limit'])}      "
            f"Lean burn limit   {_fmt(t['lean_burn_drop_limit'])}"
        ))
        key, unit = _FLUE_SERIES[self.flue_channel.get()]
        self.flue_chart.plot([row.get(key) for row in f["samples"]], unit)
        log = s["flue_log_fields"] or {}
        recent = f"History maximum   {_fmt(f['fields'][6]['value'])}"
        if log.get("recent_sample_raw") is not None:
            recent += f"     Latest   {log['recent_sample_raw']} at DW{_hex(log['recent_sample_address'])}"
        self.flue_recent.configure(text=recent)
        for group, slots in self.slots.items():
            for slot, value in zip(slots, f[group + "_history"]):
                slot.configure(text=_fmt(value))
        rows = []
        for field in f["fields"]:
            value = field["value"]
            text = _fmt(value)
            if field["flag"] and value in (0, 1):
                text = "Active" if value else "Off"
            if field["address"] == "DW03" and s["data_format"] == "07":
                text = "N/A"
            rows.append((field["label"], field["address"], text, _age(field)))
        self.flue_table.rows(rows)
        self._show_field_note()

    def _save_flue(self):
        if self.status:
            s = self.status["snapshot"]
            self._save("flue", {
                **self.status["flue"], "firmware": s["firmware_version"],
                "observed_utc": s["observed_utc"], "log_fields": s["flue_log_fields"],
                "diagnostic_bytes": s["diagnostic_bytes"],
            })

    def _build_faults(self, parent):
        top = _bar(parent)
        _button(top, "Save history...", self._save_faults)
        _button(top, "Raw flags", self._raw_flags)
        _button(top, "Flue monitor", lambda: self.select("flue"))
        self.fault_title = ttk.Label(top)
        self.fault_title.pack(side="left", fill="x", expand=True)
        self.fault_hint = _line(parent)
        self.switches = _line(parent)
        self.flags = _line(parent)
        self.evidence = _line(parent, True)
        self.fault_table = Table(parent, (
            ("Observed locally", 155), ("Indication", 255), ("Source", 64), ("Raw byte", 85),
            ("Held mask", 90), ("Continuity", 94),
        ), height=6)
        self.fault_table.pack(fill="both", expand=True)
        _line(parent, True).configure(
            text="One event can cause several changes. A gap means the controller was unobserved."
        )

    def _show_faults(self):
        self._show_alarm(self.fault_title)
        s = self.status["snapshot"]
        a, f = s["alarms"], self.status["flue"]
        self.fault_hint.configure(text=self.status["alarm_summary"]["hint"])
        self.switches.configure(text=f"Firebox door   {_position(s, True)}       Ash drawer   {_position(s, False)}")
        if s["data_format"] == "04":
            flags = (f"Held lights   {_lights(a['indicator_active_mask'])}       "
                     f"Hold time   {_fmt(a['indicator_hold_seconds'], 's')}       "
                     f"Latest flash byte   {_hex(a['indicator_instantaneous_raw'])}")
            evidence = a["fault_evidence"] or "Waiting for a panel reading."
        else:
            flag_fields = [r for r in f["fields"] if r["flag"]]
            flue = ", ".join(f["alerts"]) or (
                "Off" if flag_fields and all(r["value"] == 0 for r in flag_fields) else "Unknown"
            )
            flags = (f"Door warning   {_switch(a['firebox_door_warning'], 'Active', 'Off')}       "
                     f"Alarm byte   {_hex(a['raw'])}       Flue   {flue}")
            evidence = ("Warnings can persist after closing. Only the door warning is confirmed "
                        "for this alarm byte. Check the drawer switch separately.")
        self.flags.configure(text=flags)
        self.evidence.configure(text=evidence)
        self.fault_table.rows([
            (_time(e["observed_utc"]), e["title"], e["source"], _hex(e["raw"]),
             _hex(e["indicator_mask"]), "After gap" if e["after_gap"] else "Observed")
            for e in reversed(self.status["alarm_history"])
        ])

    def _raw_flags(self):
        if self.status:
            show_text(self, "Alarm evidence", self.status["snapshot"]["alarms"], "alarm-flags.json")

    def _save_faults(self):
        if self.status:
            s = self.status["snapshot"]
            self._save("alarm-history", {
                "connection": self.app.connection, "alarms": s["alarms"], "switches": s["physical_inputs"],
                "summary": self.status["alarm_summary"], "flue_alerts": self.status["flue"]["alerts"],
                "events": self.status["alarm_history"],
            })

    def _build_diagnostics(self, parent):
        top = _bar(parent)
        self.diagnose = _button(top, "Run diagnostics", self._diagnose, side="left", accent=True)
        _button(top, "Connection details", self._info, side="left")
        self.save_report = _button(top, "Save report...", lambda: self._save("diagnostics", self.report))
        self.full_report = _button(top, "Full report", lambda: show_text(
            self, "Diagnostics report", self.report, "diagnostics.json",
        ))
        self.progress = _line(parent)
        self.progress.configure(
            text="Read the controller identity, sensors and all 256 settings bytes. This leaves settings unchanged."
        )
        patch_row = _bar(parent)
        self.check_patch = _button(patch_row, "Check firmware patch", self._check_patch, side="left")
        self.patch_result = ttk.Label(patch_row, text="Optional read-only check for the OpenMaxFire patch.",
                                      style="Muted.TLabel", wraplength=545)
        self.patch_result.pack(side="left", fill="x", expand=True)
        self.identity = _line(parent, True)
        self.checks = Table(parent, (("Check", 238), ("Result", 75), ("Evidence", 450)), height=3)
        self.checks.pack(fill="x")
        self.check_note = _line(parent, True)
        self.check_note.configure(text="Sensor values at the time of the check will appear below.")
        self.sensors = Table(parent, _READING_COLUMNS, height=4)
        self.sensors.pack(fill="both", expand=True)
        self._report_buttons()

    def _check_patch(self):
        def finish(message, warning=False):
            enabled(self.check_patch, True)
            self.patch_result.configure(text=message, style="Warn.TLabel" if warning else "TLabel")

        enabled(self.check_patch, False)
        self.patch_result.configure(text="Checking the firmware patch...", style="Muted.TLabel")
        self.app.call("check-patch", lambda d: finish(d["message"], d["status"] not in ("detected", "absent")),
                      on_error=lambda message: finish("Patch check failed. " + message, True))

    def _info(self):
        def show(data):
            info = {k: v for k, v in data.items() if k != "history"}
            show_text(self, "Connection details", info, "connection.json")
        self.app.call("info", show)

    def _report_buttons(self):
        for button in (self.save_report, self.full_report):
            enabled(button, self.report is not None)

    def _diagnose(self):
        enabled(self.diagnose, False)
        self.report = None
        self._report_buttons()
        self.progress.configure(text="Reading the full settings image. A serial connection can take a while.",
                                style="Muted.TLabel")
        self.identity.configure(text="")
        self.check_note.configure(text="")
        self.checks.rows([])
        self.sensors.rows([])
        self.app.call("diagnostics", self._report, on_error=self._diagnostic_error)

    def _diagnostic_error(self, message):
        enabled(self.diagnose, True)
        self.progress.configure(text="Diagnostics could not finish. " + message, style="Warn.TLabel")

    def _report(self, data):
        enabled(self.diagnose, True)
        self.report = data
        self._report_buttons()
        s, checks = data["snapshot"], data["checks"]
        passed = sum(ch["outcome"] == "pass" for ch in checks)
        self.progress.configure(
            text=(f"{passed} of {len(checks)} checks passed     ·     {_time(s['observed_utc'])}     ·     "
                  f"Estimated ash dump   {_ash(data['ash_estimate'])}"),
            style="Good.TLabel" if passed == len(checks) else "Warn.TLabel",
        )
        fields = data["configuration"]["fields"]
        self.identity.configure(text=(
            f"{fields['model_name']}      Serial {fields['serial_number']}      "
            f"Built {fields['production_date']}      Firmware {s['firmware_version']}"
        ) if fields else "Settings failed validation. Identity fields are unavailable.")
        self.checks.rows([(ch["title"], ch["outcome"].title(), ch["message"]) for ch in checks])
        self.check_note.configure(text="Backup SHA-256   " + data["backup_sha256"])
        self.sensors.rows(_readings(data["readings"]))

    def _build_readings(self, parent):
        top = _bar(parent)
        self.group = _selector(top, _GROUPS, self._update, 15)
        ttk.Label(top, text="Filter").pack(side="left", padx=3)
        self.search = tk.StringVar(self)
        self.search.trace_add("write", lambda *_: self._update())
        ttk.Entry(top, textvariable=self.search, width=19).pack(side="left")
        self.count = ttk.Label(top, style="Muted.TLabel")
        self.count.pack(side="left", padx=7)
        _button(top, "Save snapshot...", lambda: self._save("telemetry", self.status))
        _button(top, "Raw snapshot", self._raw_status)
        bottom = _bar(parent, bottom=True)
        ttk.Label(bottom, text="Register").pack(side="left", padx=(0, 5))
        self.address = ttk.Entry(bottom, width=9)
        self.address.insert(0, "CR02")
        self.address.pack(side="left", padx=(0, 6))
        self.address.bind("<Return>", lambda _event: self._read())
        self.read = _button(bottom, "Read byte", self._read, side="left")
        self.byte = ttk.Label(bottom, text="Examples include CR02, A40 and DR01.")
        self.byte.pack(side="left", padx=5, fill="x", expand=True)
        self.readings = Table(parent, _READING_COLUMNS, height=7)
        self.readings.pack(fill="both", expand=True)

    def _show_readings(self):
        rows = _readings(self.status["readings"], _GROUPS[self.group.get()], self.search.get())
        self.count.configure(text=f"{len(rows)} fields")
        self.readings.rows(rows)

    def _raw_status(self):
        if self.status:
            show_text(self, "Controller snapshot", self.status, "telemetry.json")

    def _read(self):
        if self.read.instate(["disabled"]):
            return
        try:
            params = _register(self.address.get())
        except ValueError as exc:
            self.byte.configure(text=str(exc), style="Warn.TLabel")
            return
        self.byte.configure(text="Reading...", style="Muted.TLabel")
        enabled(self.read, False)

        def success(result):
            enabled(self.read, True)
            self.byte.configure(text=f"{result['register']} = {result['value']}  (0x{result['hex']})", style="TLabel")

        def failure(message):
            enabled(self.read, True)
            self.byte.configure(text=message, style="Warn.TLabel")

        self.app.call("read", success, on_error=failure, **params)
