"""Session-scoped monitoring, selected-column logging and offline replay."""

from __future__ import annotations

import json
import tempfile
import time
from collections import deque
from dataclasses import fields
from pathlib import Path

from ..ash import estimate_time_to_ash_dump
from ..configuration import ConfigurationImage
from ..diagnostics import collect_diagnostics
from ..faults import decode_format04_indicator_mask
from ..flue import FlueMonitor
from ..models import StoveSnapshot
from ..monitor import replay_capture
from ..session import ControllerSession
from ..telemetry_log import TelemetryRecorder
from .log_presets import log_presets
from .log_review import review_log


def _only(params: dict, *keys: str) -> None:
    if params.keys() - set(keys):
        raise ValueError("unexpected telemetry parameter")


def _label(name: str, unit: str) -> str:
    if unit:
        name = name.removesuffix({
            "°C": "_c", "°F": "_f", "s": "_seconds", "%": "_percent",
            "rpm": "_rpm", "points": "_points", "ticks": "_ticks",
        }.get(unit, ""))
    return (name.replace("_", " ").capitalize()
            .replace("Bixcheck", "BixCheck").replace("Iic", "I²C").replace(" led ", " LED "))


def _readings(snapshot: StoveSnapshot) -> list[dict]:
    """Attach display metadata to the API's values without decoding them again."""
    data = snapshot.to_dict()
    wire = {**data["controller_registers"], **data["telemetry_bytes"],
            **data["diagnostic_bytes"], **data["status_payloads"]}
    ages = snapshot.sample_age_seconds
    rows = []

    def add(key: str, source: str, unit: str = "", label: str | None = None) -> None:
        root, _, name = key.partition(".")
        value = data[root]
        if name and value is not None:
            value = value.get(name)
        keys = source.split("/")
        if value is None and not any(k in wire for k in keys):
            return
        complete = all(k in wire for k in keys)
        # Preserve individual wire bytes. An expired or split word may still
        # have both raw bytes, while the typed API rightly returns no value.
        raw = " ".join(wire[k] for k in keys) if complete else None
        age = max(ages[k] for k in keys) if all(k in ages for k in keys) else None
        rows.append({
            "key": key, "label": label or _label(name or root, unit),
            "value": value, "unit": unit, "source": source, "raw": raw,
            "age_seconds": age, "stale": any(k in snapshot.stale_fields for k in keys),
        })

    early = snapshot.data_format == 4
    if snapshot.data_format in (4, 5, 7):
        state = "T0C" if early else "T09"
        add("operating_state.label", state, label="Operating state")
        add("current_heat_level", state, label="Current heat level")
        add("target_heat_level", "T0B" if early else "T14", label="Selected heat level")
        alarm = "T08" if early else "T13"
        if early:
            add("alarms.indicator_active_mask", alarm)
            add("alarms.indicator_lights", alarm)
            add("alarms.fault_label", alarm)
            add("alarms.ash_drawer_warning", alarm)
            add("alarms.feeder_wheel_warning", alarm)
        else:
            add("alarms.raw", alarm, label="Alarm byte")
            add("igniter_state.label", "T08", label="Igniter status")
        add("alarms.firebox_door_warning", alarm)

    for name in data["physical_inputs"] or {}:
        if name != "raw":
            label = "Fuel A selected" if name == "fuel_a_corn" else None
            add(f"physical_inputs.{name}", "CR02", label=label)
    for button in ("on", "off", "up", "down"):
        add(f"panel_buttons.{button}", "CR01", label=f"{button.upper()} button")
    for key in ("thermostat_open", "thermostat_demand"):
        add(key, snapshot.thermostat_source or "CR06")

    t = snapshot.telemetry
    if snapshot.data_format in (4, 5, 7):
        temperature = t.board_temperature_source or ("T01" if early else "T00")
        fan = t.exhaust_fan_source or ("T06" if early else "T04")
        display = t.display_led_source or ("T08" if early else "T07")
        for key, source, unit in (
            ("board_temperature_c", temperature, "°C"),
            ("board_temperature_f", temperature, "°F"),
            ("board_temperature_raw", temperature, ""),
            ("thermocouple_points", "T02" if early else "T01", "points"),
            ("exhaust_fan_count", fan, "counts"),
            ("convection_percent", "T07" if early else "T06", "%"),
            ("display_led_raw", display, ""),
            ("ash_level", "T0D/T0E" if early else "T0A/T0B", "counts"),
        ):
            add(f"telemetry.{key}", source, unit)
        if early:
            for key, source, fallback in (
                ("fan_pot_raw", "CR09", "T03"), ("feed_pot_raw", "CR0A", "T04")
            ):
                if source not in wire or source in snapshot.stale_fields:
                    source = fallback
                add(f"telemetry.{key}", source)
            add("telemetry.format04_igniter_status_raw", "T09", label="Igniter byte")
            add("telemetry.format04_feed_on_raw", "T10/T11", label="Feed on count")
            add("telemetry.format04_feed_off_raw", "T12/T13", label="Feed off count")
        else:
            for key, source, unit in (
                ("fan_pot_raw", "T02", ""), ("fan_trim_percent", "T02", "%"),
                ("feed_pot_raw", "T03", ""), ("feed_trim_percent", "T03", "%"),
                ("exhaust_fan_rpm", fan, "rpm"), ("exhaust_phase_count", "T05", "counts"),
                ("bixcheck_exhaust_phase", "T05", ""), ("display_event_raw", "T20", ""),
                ("bixcheck_temperature_c", "T00", "°C"), ("bixcheck_temperature_f", "T00", "°F"),
                ("bixcheck_current_heat_level", "T09", ""),
                ("ash_target", "T0C/T0D", "counts"),
                ("feed_on_ticks", "T0E/T0F", "ticks"), ("feed_off_ticks", "T10/T11", "ticks"),
                ("feed_on_seconds", "T0E/T0F", "s"), ("feed_off_seconds", "T10/T11", "s"),
                ("feed_cycle_seconds", "T0E/T0F/T10/T11", "s"),
                ("iic_status_raw", "T12", ""), ("flag_status_raw", "T14", ""),
                ("fire_door_timer_raw", "T16", ""), ("ash_drawer_timer_raw", "T17", ""),
                ("igniter_current_raw", "T15", ""), ("fire_door_timer_seconds", "T16", "s"),
                ("ash_drawer_timer_seconds", "T17", "s"), ("exhaust_target_rpm", "T18", "rpm"),
                ("exhaust_target_count", "T18", "counts"),
                ("blocked_flue_drop_limit", "T19", ""),
                ("feed_cycle_table_ticks", "T1A/T1B", "ticks"),
                ("feed_cycle_table_seconds", "T1A/T1B", "s"),
                ("feed_cycle_calibration_ticks", "T1C/T1D", "ticks"),
                ("feed_cycle_calibration_seconds", "T1C/T1D", "s"),
                ("lean_burn_drop_limit", "T1E", ""),
            ):
                add(f"telemetry.{key}", source, unit)

    if snapshot.flue_monitor:
        for index, field in enumerate(fields(FlueMonitor)):
            add(f"flue_monitor.{field.name}", f"DW{index:02X}",
                label="Flue " + field.name.replace("_", " "))
    if log := snapshot.flue_log_fields:
        add("flue_log_fields.sample_maximum_raw", "DW06")
        add("flue_log_fields.low_temp_count_raw", "DW07")
        if log.recent_sample_address is not None:
            add("flue_log_fields.recent_sample_raw", f"DW{log.recent_sample_address:02X}")
    for section in ("controller_registers", "telemetry_bytes", "diagnostic_bytes", "status_payloads"):
        for address in data[section]:
            add(f"{section}.{address}", address, label=address)
    return rows


_FLUE_LABELS = (
    "Flue warning", "Blockage detected", "Shutdown flag", "Warning count",
    "Overtemperature pullback", "History index", "History maximum", "Sample timer",
    "Adjustment start", "Adjustment end", "Adjustment", "Ramp start",
    "Reset countdown", "Current level byte", "Target level byte", "Low temperature timer",
)
_FLUE_ALERTS = {
    2: "Flue shutdown indicated",
    1: "Possible flue blockage detected",
    0: "Flue warning",
    4: "Overtemperature pullback",
}
_FLUE_HINT = (
    "Check the stove panel. A loss of fuel or a lean fire can also trigger a flue warning. "
    "Have the stove, vent and end cap inspected before restarting after a flue shutdown."
)


def _flue(snapshot: StoveSnapshot, history=None) -> dict:
    """Render BixCheck's two eight-byte windows without assigning them time order."""
    values = snapshot.diagnostic_bytes
    supported = snapshot.profile_key in ("fw206-format05", "fw270-format07", "fw271-format07")
    later = snapshot.firmware_version in ("2.70", "2.71")
    newest = snapshot.firmware_version == "2.71"

    def raw(index):
        if supported and snapshot.fresh and f"DW{index:02X}" not in snapshot.stale_fields:
            return values.get(index)
        return None

    alerts = [title for index, title in _FLUE_ALERTS.items() if raw(index) == 1]
    rows = []
    for index, label in enumerate(_FLUE_LABELS):
        address = f"DW{index:02X}"
        note = ""
        if index == 5:
            note = "The controller tracks the last slot it updated, from 0 to 7."
        elif index == 3 and later:
            note = "This firmware sends a constant zero here. A warning count is unavailable."
        elif index == 7 and newest:
            label = "Low temperature count"
            note = "BixCheck 5.5.01 logs this event in place of the earlier sample timer."
        elif index == 7:
            note = "Countdown to the next sample."
        elif index in (8, 9):
            note = "Probe reading at the start or end of a heat level change."
        elif index == 10:
            note = "Correction applied to the history during a heat level change."
        elif index in (13, 14):
            note = "No confirmed sender for this field. See the Overview for heat levels."
        elif index in (6, 11):
            note = "Raw byte. The temperature scale is unknown."
        elif index == 12:
            note = "A nonzero value indicates a history reset."
        if supported:
            rows.append({
                "address": address, "label": label, "value": raw(index),
                "note": note, "flag": index in _FLUE_ALERTS,
                "age_seconds": snapshot.sample_age_seconds.get(address),
                "stale": address in snapshot.stale_fields,
            })
    if history is not None and supported:
        history.append({
            "time": int(time.time() * 1000),
            "thermocouple_points": snapshot.telemetry.thermocouple_points,
            "history_maximum_raw": raw(6), "warning_raw": raw(0), "detected_raw": raw(1),
            "shutdown_raw": raw(2), "lowtemp_timer_raw": raw(15),
            "exhaust_fan_rpm": snapshot.telemetry.exhaust_fan_rpm,
        })
    return {
        "supported": supported, "alerts": alerts, "fields": rows,
        "warning_history": [raw(i) for i in range(0x10, 0x18)],
        "normal_history": [raw(i) for i in range(0x18, 0x20)],
        "samples": list(history or []) if supported else [],
    }


def _alarm_summary(snapshot: StoveSnapshot, flue: dict) -> dict:
    """Distinguish live switch positions, retained indicators and flue flags."""
    a = snapshot.alarms
    p = snapshot.physical_inputs
    raw = a.indicator_active_mask if snapshot.data_format == 4 else a.raw

    def result(title, hint, tone):
        return {
            "title": title, "hint": hint, "tone": tone,
            "active": None if tone == "unknown" else tone != "good",
        }

    if not snapshot.fresh:
        return result("Alarm state unavailable", "Wait for current readings before checking alarms.", "unknown")
    if flue["alerts"]:
        title = flue["alerts"][0]
        hint = ("Check the panel and the manufacturer’s overtemperature guidance."
                if title == _FLUE_ALERTS[4] else _FLUE_HINT)
        return result(title, hint, "bad")
    if a.fault_label:
        hints = {
            "empty_hopper_or_possible_blocked_flue": _FLUE_HINT,
            "firebox_door_open": "Check the door switch below. A flashing lamp can remain visible after closing.",
            "ash_drawer_open": "Check the drawer switch below. A flashing lamp can remain visible after closing.",
            "feeder_wheel_failure": "Check light 8 on the panel and consult the feeder wheel service instructions.",
            "operating_temperature_not_reached": "Check for a failed startup on the panel and review the exhaust probe trend.",
            "exhaust_or_hopper_overtemperature": "Check the stove panel and follow the manual’s overheating instructions.",
            "exhaust_fan_failure": "Review fan readings and have the exhaust system checked before restarting.",
            "firepot_mechanical_malfunction": "Have the fire pot mechanism inspected before restarting.",
            "left_igniter_failure": "The lamp pattern points to the left igniter. Confirm it at the stove.",
            "right_igniter_failure": "The lamp pattern points to the right igniter. Confirm it at the stove.",
            "both_igniters_failed": "The lamp pattern points to both igniters. Confirm it at the stove.",
            "internal_or_igniter_electrical_fault": "Record the lights and have a qualified technician check the stove.",
            "power_interruption": "Confirm the current operating state at the stove after a power interruption.",
        }
        return result(a.fault_label, hints.get(a.fault_code,
            "Compare the flashing lights with the owner’s manual. A matching pattern alone cannot confirm a failure."),
            "warn")
    if a.firebox_door_warning:
        return result("Firebox door warning",
                      "The alarm can stay active after the door closes. Check its current switch position.", "warn")
    if raw:
        if snapshot.data_format == 4:
            return result("Unrecognized flashing lights",
                          "Compare the retained lights with the stove panel. The flashing pattern may change.", "warn")
        if snapshot.profile_key and raw & 0x10:
            return result("Check the alarm indicator",
                          "This flag has multiple causes. Check the actual ash drawer position separately.", "warn")
        return result("Controller alarm indicator",
                      "Check the panel and save a traffic log. This alarm byte has no confirmed interpretation.", "warn")
    if p and (p.firebox_door_open or p.ash_drawer_open):
        return result("Firebox door open" if p.firebox_door_open else "Ash drawer open",
                      "The switch reports an open position. Alarm timing is tracked separately.", "warn")
    if raw is None:
        return result("Alarm state unavailable", "No fresh alarm reading has arrived.", "unknown")
    return result("No active faults", "The latest controller alarm reading is clear.", "good")


def _alarm_observations(events, *, confirmed: bool):
    rows = []
    for event in events:
        if event.source == "T08" and event.indicator_mask is not None:
            info = decode_format04_indicator_mask(event.indicator_mask)
            title = info.label or ("No held lights" if not event.indicator_mask else "Unrecognized light pattern")
        elif confirmed and event.source == "T13" and event.raw & 8:
            title = "Firebox door warning"
        else:
            title = "Alarm byte set" if event.raw else "Clear reading"
        rows.append({**event.to_dict(), "title": title})
    return rows


def _replay(text: str) -> dict:
    """Replay supplied bytes in isolation. No live session or log is consulted."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("replay requires JSONL capture text")
    history: list[dict] = []
    start_ns = None
    last_point = None
    count, stride = 0, 1

    def sample(view: StoveSnapshot, *, final_ns: int | None = None) -> None:
        nonlocal start_ns, last_point, count, stride
        now = final_ns if final_ns is not None else max(view.sample_monotonic_ns.values(), default=None)
        if start_ns is None:
            start_ns = now
        point = {
            "phase": view.operating_state.phase if view.operating_state else None,
            "current_heat_level": view.current_heat_level,
            "target_heat_level": view.target_heat_level,
            "board_temperature_c": view.telemetry.board_temperature_c,
            "thermocouple_points": view.telemetry.thermocouple_points,
            "exhaust_fan_rpm": view.telemetry.exhaust_fan_rpm,
            "alarm": (view.alarms.indicator_active_mask if view.data_format == 4
                      else view.alarms.raw),
            "fresh": view.fresh,
        }
        elapsed = (now - start_ns) / 1e9 if now is not None else None
        if last_point and all(last_point[k] == v for k, v in point.items()):
            previous = last_point["elapsed_seconds"]
            if previous == elapsed or (
                final_ns is None and previous is not None and elapsed is not None
                and elapsed - previous < 1
            ):
                return
        last_point = {**point, "observed_utc": view.observed_utc, "elapsed_seconds": elapsed}
        # Keep memory bounded even on long or very noisy recordings. Double
        # the sample spacing whenever the intermediate chart fills up.
        if count % stride == 0:
            history.append(last_point)
            if len(history) > 2048:
                del history[1::2]
                stride *= 2
        count += 1

    # Close the uploaded copy before replay opens it, including on Windows.
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "capture.jsonl"
        path.write_text(text.removeprefix("\ufeff"), encoding="utf-8", newline="")
        result = replay_capture(path, on_snapshot=sample)
    snapshot = result.typed_snapshot()
    if result.parsed_frames:
        sample(snapshot, final_ns=result.last_monotonic_ns)
        if history[-1] is not last_point:
            history.append(last_point)
    if result.last_monotonic_ns is None:
        for point in history:
            point["elapsed_seconds"] = None
    # Bound the chart payload independently of the API's alarm history.
    if len(history) > 1024:
        history = [history[i * (len(history) - 1) // 1023] for i in range(1024)]
    report = result.to_dict()
    json.dumps(report["session_metadata"], allow_nan=False)
    report.update(readings=_readings(snapshot), history=history, history_sampled=count > 1024)
    report["alarm_history"] = _alarm_observations(
        result.state.alarm_history, confirmed=snapshot.profile_key is not None
    )
    report["flue"] = _flue(snapshot)
    report["alarm_summary"] = _alarm_summary(snapshot, report["flue"])
    return report


class Telemetry:
    """One application's log state. Only explicit status requests add rows."""

    def __init__(self) -> None:
        self._simulated_image: ConfigurationImage | None = None
        self._diagnostic_image: ConfigurationImage | None = None
        self._diagnostic_session: ControllerSession | None = None
        self._flue_samples = deque(maxlen=180)
        self._recorder: TelemetryRecorder | None = None
        self._stream = None
        self._format = "csv"
        self._state = "idle"
        self._rows = 0

    def set_simulated_image(self, image: ConfigurationImage) -> None:
        """Use the current simulated EEPROM without adding any serial traffic."""
        self._simulated_image = image

    def close(self) -> None:
        """Release the temporary log on workspace replacement or shutdown."""
        if self._stream is not None:
            self._stream.close()
        self._stream = self._recorder = None
        self._state, self._rows = "idle", 0

    def _log_status(self) -> dict:
        fields = self._recorder.fields if self._recorder else TelemetryRecorder.DEFAULT_FIELDS
        return {"state": self._state, "rows": self._rows,
                "fields": list(fields), "format": self._format}

    def _log(self, params: dict) -> dict:
        op = params.get("operation", "status")
        if op == "review":
            _only(params, "operation", "text", "field")
            return review_log(params.get("text"), params.get("field"))
        if op == "start":
            _only(params, "operation", "format", "fields")
            if self._state in ("recording", "paused"):
                raise ValueError("stop the current log before starting another")
            fmt = params.get("format", "csv")
            # Keep long watches off the heap until an export is requested.
            stream = tempfile.SpooledTemporaryFile(
                max_size=1 << 20, mode="w+", encoding="utf-8", newline=""
            )
            try:
                recorder = TelemetryRecorder(stream, fields=params.get("fields"), format=fmt)
            except BaseException:
                stream.close()
                raise
            self.close()
            self._stream, self._recorder, self._format = stream, recorder, fmt
            self._state, self._rows = "recording", 0
            return self._log_status()
        _only(params, "operation")
        if op == "status":
            return self._log_status()
        if op == "fields":
            return {**self._log_status(), "available_fields": list(TelemetryRecorder.available_fields()),
                    "default_fields": list(TelemetryRecorder.DEFAULT_FIELDS)}
        if self._recorder is None or self._stream is None:
            raise ValueError("start a telemetry log first")
        if op == "export":
            self._stream.seek(0)
            try:
                text = self._stream.read()
            finally:
                self._stream.seek(0, 2)
            if self._format == "json" and self._state != "stopped":
                text += "]\n"  # Finish the exported copy without closing the live array.
            return {**self._log_status(), "text": text}
        if op == "pause" and self._state == "recording":
            self._recorder.pause()
            self._state = "paused"
        elif op == "resume" and self._state == "paused":
            self._recorder.resume()
            self._state = "recording"
        elif op == "stop" and self._state in ("paused", "recording"):
            self._recorder.close()
            self._state = "stopped"
        else:
            raise ValueError(f"invalid log operation {op!r} while {self._state}")
        return self._log_status()

    def handle(
        self, session: ControllerSession | None, action: str, params: dict, directory: Path,
    ) -> dict:
        if not isinstance(params, dict):
            raise ValueError("expected telemetry parameters")
        if action == "replay":
            _only(params, "text")
            return _replay(params.get("text"))
        if action == "log":
            result = self._log(params)
            if params.get("operation") == "fields":
                result["presets"] = log_presets(session.profile.firmware_version if session else None)
            return result
        if session is None:
            raise ValueError("connect to a controller first")
        if action == "read":
            _only(params, "unit", "address")
            unit, address = params.get("unit", "C"), params.get("address")
            if unit not in ("A", "C", "D") or type(address) is not int or not 0 <= address <= 255:
                raise ValueError("read requires unit A, C or D and one integer byte address")
            value = session.read_register(address, unit=unit)
            return {"unit": unit, "address": address, "register": f"{unit}R{address:02X}",
                    "value": value, "hex": f"{value:02X}"}
        _only(params)
        delay = 0.0 if session.simulated_backend else 0.10
        if action == "diagnostics":
            # Only a successful read of this connection can seed the live estimate.
            self._diagnostic_session = self._diagnostic_image = None
            report = collect_diagnostics(session, request_delay=delay)
            self._diagnostic_session = session
            self._diagnostic_image = report.backup.image
            return {**report.to_dict(), "readings": _readings(report.snapshot),
                    "log": self._log_status()}
        if action != "status":
            raise ValueError("unknown telemetry action")
        snapshot = session.poll_snapshot(request_delay=delay)
        configuration = self._diagnostic_image if session is self._diagnostic_session else None
        if session.simulated_backend and self._simulated_image is not None:
            configuration = self._simulated_image
        ash_estimate = estimate_time_to_ash_dump(snapshot, configuration)
        flue = _flue(snapshot, self._flue_samples)
        if self._state == "recording" and self._recorder:
            if self._recorder.record(snapshot, ash_estimate=ash_estimate):
                self._rows += 1
        return {
            "snapshot": snapshot.to_dict(),
            "readings": _readings(snapshot),
            "alarm_history": _alarm_observations(
                session.monitor.alarm_history, confirmed=snapshot.profile_key is not None
            ),
            "alarm_summary": _alarm_summary(snapshot, flue),
            "flue": flue,
            "ash_estimate": ash_estimate.to_dict(),
            "log": self._log_status(),
        }
