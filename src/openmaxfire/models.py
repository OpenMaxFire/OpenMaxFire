"""Typed controller state returned by the reusable Python API."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Mapping

from .faults import decode_format04_indicator_mask
from .flue import FlueLogFields, FlueMonitor, decode_flue_log_fields, decode_flue_monitor
from .profiles import ControllerProfile, TelemetryLayout
from .protocol import (
    IgniterState,
    OperatingState,
    combine_telemetry_word,
    decode_igniter_state,
    decode_operating_state,
)


def _signed_byte(value: int) -> int:
    return value - 0x100 if value & 0x80 else value


def _word(
    values: Mapping[int, int], high: int, sweeps: Mapping[int, int] | None
) -> int | None:
    if sweeps is not None and (high not in sweeps or sweeps[high] != sweeps.get(high + 1)):
        return None
    if high not in values or high + 1 not in values:
        return None
    return combine_telemetry_word(values[high], values[high + 1])


def _seconds(ticks: int | None) -> float | None:
    return round(ticks / 120.0, 6) if ticks is not None else None


@dataclass(frozen=True, slots=True)
class PanelButtons:
    raw: int
    off: bool
    on: bool
    up: bool
    down: bool


@dataclass(frozen=True, slots=True)
class PhysicalInputs:
    raw: int
    burn_drive_limit: bool
    bit_1_unresolved: bool
    fuel_a_corn: bool
    feeder_wheel_sensor: bool
    firebox_door_open: bool
    ash_drawer_open: bool
    bit_7_unresolved: bool


@dataclass(frozen=True, slots=True)
class AlarmState:
    # ``raw`` remains the later-format BixCheck T13 Alarm status byte.  Format
    # 04 uses the explicit indicator fields below because its live T13 value
    # did not change between cold/off and the feeder-wheel fault.
    raw: int | None = None
    raw_source: str | None = None
    indicator_source: str | None = None
    indicator_instantaneous_raw: int | None = None
    indicator_active_mask: int | None = None
    indicator_hold_seconds: float | None = None
    indicator_lights: tuple[int, ...] = ()
    fault_code: str | None = None
    fault_label: str | None = None
    fault_evidence: str | None = None
    firebox_door_warning: bool | None = None
    ash_drawer_warning: bool | None = None
    feeder_wheel_warning: bool | None = None


@dataclass(frozen=True, slots=True)
class TelemetryMeasurements:
    board_temperature_raw: int | None = None
    board_temperature_c: int | None = None
    board_temperature_f: int | None = None
    thermocouple_points: int | None = None
    fan_pot_raw: int | None = None
    fan_trim_percent: float | None = None
    feed_pot_raw: int | None = None
    feed_trim_percent: float | None = None
    exhaust_fan_count: int | None = None
    exhaust_fan_rpm: int | None = None
    exhaust_phase_count: int | None = None
    exhaust_phase_microseconds: float | None = None
    convection_percent: int | None = None
    display_led_raw: int | None = None
    ash_level: int | None = None
    ash_target: int | None = None
    feed_on_ticks: int | None = None
    feed_on_seconds: float | None = None
    feed_off_ticks: int | None = None
    feed_off_seconds: float | None = None
    feed_cycle_seconds: float | None = None
    iic_status_raw: int | None = None
    flag_status_raw: int | None = None
    flag_mode: int | None = None
    igniter_current_raw: int | None = None
    fire_door_timer_raw: int | None = None
    ash_drawer_timer_raw: int | None = None
    exhaust_target_count: int | None = None
    exhaust_target_rpm: int | None = None
    blocked_flue_drop_limit: int | None = None
    feed_cycle_table_ticks: int | None = None
    feed_cycle_table_seconds: float | None = None
    feed_cycle_calibration_ticks: int | None = None
    feed_cycle_calibration_seconds: float | None = None
    lean_burn_drop_limit: int | None = None
    format04_firebox_related_raw: int | None = None
    format04_state_raw: int | None = None
    format04_t09_raw: int | None = None
    # Backward-compatible alias retained for callers that consumed the former
    # provisional T09 state candidate before the exact 2.02 image was mapped.
    format04_state_unresolved_raw: int | None = None
    display_event_raw: int | None = None
    display_led_source: str | None = None
    fire_door_timer_seconds: float | None = None
    ash_drawer_timer_seconds: float | None = None
    bixcheck_current_heat_level: int | None = None
    bixcheck_temperature_c: int | None = None
    bixcheck_temperature_f: int | None = None
    bixcheck_exhaust_phase: float | None = None
    board_temperature_source: str | None = None
    exhaust_fan_source: str | None = None
    format04_feed_on_raw: int | None = None
    format04_feed_off_raw: int | None = None
    format04_igniter_status_raw: int | None = None


@dataclass(frozen=True, slots=True)
class Format04StateCandidate:
    """Format-04 state interpretation with its compatibility evidence."""

    code: str
    label: str
    t09_raw: int | None
    t0c_raw: int | None
    t15_raw: int | None
    t09_discriminating: bool | None
    control_verification_eligible: bool
    evidence: str


def decode_format04_state_candidate(
    telemetry: Mapping[int, int],
) -> Format04StateCandidate | None:
    """Decode the exact firmware-2.02 state source at T0C.

    The recovered image loads T0C from RAM 0x4C at program word 0x0E46, and
    the main state dispatcher reads the same RAM byte and masks 0x70 at
    0x191F. T09 instead comes from RAM 0x2D. T15 has no producer assignment
    and repeats the preceding selected value in the real periodic sequence,
    so neither T09 nor T15 participates in state decoding.
    """

    t09 = telemetry.get(0x09)
    t0c = telemetry.get(0x0C)
    t15 = telemetry.get(0x15)
    if t09 is None and t0c is None and t15 is None:
        return None
    t09_discriminating = False if t09 is not None else None
    if t0c is not None:
        state = decode_operating_state(t0c)
        code = state.phase
        label = state.label
        eligible = state.family in range(1, 7)
        evidence = (
            "exact firmware 2.02: T0C reads state RAM 0x4C at 0x0E46; "
            "dispatcher 0x191F masks its 0x70 family bits"
        )
    else:
        code = "unclassified"
        label = "Unclassified format-04 state"
        eligible = False
        evidence = "T0C has not been observed; T09 and T15 are not state sources"
    return Format04StateCandidate(
        code=code,
        label=label,
        t09_raw=t09,
        t0c_raw=t0c,
        t15_raw=t15,
        t09_discriminating=t09_discriminating,
        control_verification_eligible=eligible,
        evidence=evidence,
    )


@dataclass(frozen=True, slots=True)
class StoveSnapshot:
    profile_key: str | None
    firmware_version: str | None
    data_format: int | None
    fresh: bool
    age_seconds: float | None
    observed_utc: str | None
    panel_buttons: PanelButtons | None
    physical_inputs: PhysicalInputs | None
    thermostat_open: bool | None
    alarms: AlarmState
    operating_state: OperatingState | None
    format04_state_candidate: Format04StateCandidate | None
    igniter_state: IgniterState | None
    current_heat_level: int | None
    target_heat_level: int | None
    telemetry: TelemetryMeasurements
    controller_registers: Mapping[int, int]
    telemetry_bytes: Mapping[int, int]
    status_payloads: Mapping[str, bytes]
    evidence: str
    flue_monitor: FlueMonitor | None = None
    flue_log_fields: FlueLogFields | None = None
    diagnostic_bytes: Mapping[int, int] = field(default_factory=dict)
    sample_monotonic_ns: Mapping[str, int] = field(default_factory=dict)
    sample_age_seconds: Mapping[str, float] = field(default_factory=dict)
    thermostat_demand: bool | None = None
    thermostat_source: str | None = None
    stale_fields: tuple[str, ...] = ()
    telemetry_sweeps: Mapping[int, int] = field(default_factory=dict)

    def same_sweep(self, *indices: int) -> bool:
        """Were these fresh slots received in one continuous periodic sequence?"""
        if not indices or not self.fresh:
            return False
        sweep = self.telemetry_sweeps.get(indices[0])
        return sweep is not None and all(
            index in self.telemetry_bytes
            and self.telemetry_sweeps.get(index) == sweep
            and f"T{index:02X}" not in self.stale_fields
            for index in indices
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "profile_key": self.profile_key,
            "firmware_version": self.firmware_version,
            "data_format": (
                f"{self.data_format:02X}" if self.data_format is not None else None
            ),
            "fresh": self.fresh,
            "age_seconds": self.age_seconds,
            "observed_utc": self.observed_utc,
            "panel_buttons": asdict(self.panel_buttons) if self.panel_buttons else None,
            "physical_inputs": asdict(self.physical_inputs) if self.physical_inputs else None,
            "thermostat_open": self.thermostat_open,
            "thermostat_demand": self.thermostat_demand,
            "thermostat_source": self.thermostat_source,
            "alarms": asdict(self.alarms),
            "operating_state": (
                asdict(self.operating_state) if self.operating_state else None
            ),
            "format04_state_candidate": (
                asdict(self.format04_state_candidate)
                if self.format04_state_candidate
                else None
            ),
            "igniter_state": asdict(self.igniter_state) if self.igniter_state else None,
            "current_heat_level": self.current_heat_level,
            "target_heat_level": self.target_heat_level,
            "telemetry": asdict(self.telemetry),
            "controller_registers": {
                f"CR{address:02X}": f"{value:02X}"
                for address, value in sorted(self.controller_registers.items())
            },
            "telemetry_bytes": {
                f"T{address:02X}": f"{value:02X}"
                for address, value in sorted(self.telemetry_bytes.items())
            },
            "flue_log_fields": asdict(self.flue_log_fields) if self.flue_log_fields else None,
            "flue_monitor": asdict(self.flue_monitor) if self.flue_monitor else None,
            "diagnostic_bytes": {
                f"DW{address:02X}": f"{value:02X}"
                for address, value in sorted(self.diagnostic_bytes.items())
            },
            "sample_monotonic_ns": dict(self.sample_monotonic_ns),
            "sample_age_seconds": dict(self.sample_age_seconds),
            "stale_fields": list(self.stale_fields),
            "telemetry_sweeps": {
                f"T{index:02X}": sweep for index, sweep in self.telemetry_sweeps.items()
            },
            "status_payloads": {
                kind: payload.decode("ascii", errors="backslashreplace")
                for kind, payload in sorted(self.status_payloads.items())
            },
            "evidence": self.evidence,
        }


def decode_stove_snapshot(
    profile: ControllerProfile | None,
    controller: Mapping[int, int],
    telemetry: Mapping[int, int],
    status: Mapping[str, bytes],
    *,
    fresh: bool,
    age_seconds: float | None,
    observed_utc: str | None,
    format04_indicator_mask: int | None = None,
    format04_indicator_hold_seconds: float | None = None,
    diagnostic_bytes: Mapping[int, int] | None = None,
    latest_sample_address: int | None = None,
    telemetry_sweeps: Mapping[int, int] | None = None,
    profile_confirmed: bool = True,
    display_led_source: str | None = None,
    sample_monotonic_ns: Mapping[str, int] | None = None,
    sample_age_seconds: Mapping[str, float] | None = None,
    stale_fields: tuple[str, ...] = (),
) -> StoveSnapshot:
    """Decode a single coherent set of samples, or use MonitorState for streams.

    Direct callers without sweep metadata supply an already assembled sample.
    Expired readings are retained only in the raw maps.
    """

    raw_controller = dict(controller)
    raw_telemetry = dict(telemetry)
    raw_diagnostics = dict(diagnostic_bytes or {})
    expired = set(stale_fields)
    if not fresh:
        expired.update(f"CR{k:02X}" for k in controller)
        expired.update(f"T{k:02X}" for k in telemetry)
        expired.update(f"DW{k:02X}" for k in raw_diagnostics)
        expired.update(status)
    if expired:
        controller = {k: v for k, v in controller.items() if f"CR{k:02X}" not in expired}
        telemetry = {k: v for k, v in telemetry.items() if f"T{k:02X}" not in expired}
        diagnostic_bytes = {
            k: v for k, v in raw_diagnostics.items() if f"DW{k:02X}" not in expired
        }
    buttons = None
    if (raw := controller.get(0x01)) is not None:
        buttons = PanelButtons(
            raw=raw,
            off=bool(raw & 0x01),
            on=bool(raw & 0x02),
            up=bool(raw & 0x04),
            down=bool(raw & 0x08),
        )

    inputs = None
    if (raw := controller.get(0x02)) is not None:
        inputs = PhysicalInputs(
            raw=raw,
            burn_drive_limit=bool(raw & 0x01),
            bit_1_unresolved=bool(raw & 0x02),
            fuel_a_corn=bool(raw & 0x04),
            feeder_wheel_sensor=bool(raw & 0x10),
            firebox_door_open=bool(raw & 0x20),
            ash_drawer_open=bool(raw & 0x40),
            bit_7_unresolved=bool(raw & 0x80),
        )

    thermostat_open = (
        bool(controller[0x06] & 0x04) if 0x06 in controller else None
    )
    data_format = profile.data_format if profile else raw_controller.get(0x08)
    later_layout = bool(profile and profile.telemetry_layout is TelemetryLayout.BIXCHECK_5)

    operating_state = None
    format04_state_candidate = None
    igniter_state = None
    current_level = None
    target_level = None
    alarm_raw = None
    alarm_raw_source = None
    indicator_source = None
    indicator_instantaneous_raw = None
    indicator_active_mask = None
    indicator_lights: tuple[int, ...] = ()
    fault_code = None
    fault_label = None
    fault_evidence = None
    firebox_warning = None
    ash_warning = None
    feeder_warning = None
    values: dict[str, object] = {}

    if profile:
        # The two layouts share CR04/CR05 sources but use different T slots.
        # Prefer fresh periodic values, with exact-profile register fallbacks.
        temp_slot, tc_slot, fan_slot = (0, 1, 4) if later_layout else (1, 2, 6)
        if temp_slot in telemetry or (profile_confirmed and 0x04 in controller):
            source = f"T{temp_slot:02X}" if temp_slot in telemetry else "CR04"
            raw_temp = telemetry[temp_slot] if temp_slot in telemetry else controller[0x04]
            celsius = _signed_byte(raw_temp)
            values.update(
                board_temperature_source=source,
                board_temperature_raw=raw_temp,
                board_temperature_c=celsius,
                board_temperature_f=int(celsius * 9 / 5) + 32,
            )
            if later_layout and profile_confirmed and temp_slot in telemetry:
                # 5.0.21 zero-extends T00. 5.5.x narrows Fahrenheit to a signed byte.
                legacy_c = raw_temp if profile.data_format == 5 else celsius
                legacy_f = int(legacy_c * 9 / 5) + 32
                values["bixcheck_temperature_c"] = legacy_c
                values["bixcheck_temperature_f"] = (
                    legacy_f if profile.data_format == 5 else _signed_byte(legacy_f & 0xFF)
                )
        if tc_slot in telemetry:
            values["thermocouple_points"] = telemetry[tc_slot]
        if fan_slot in telemetry or (profile_confirmed and 0x05 in controller):
            source = f"T{fan_slot:02X}" if fan_slot in telemetry else "CR05"
            count = telemetry[fan_slot] if fan_slot in telemetry else controller[0x05]
            values.update(exhaust_fan_source=source, exhaust_fan_count=count)
            if later_layout:
                values["exhaust_fan_rpm"] = count * 24

    if later_layout:
        if 0x08 in telemetry:
            igniter_state = decode_igniter_state(telemetry[0x08])
        if 0x09 in telemetry:
            operating_state = decode_operating_state(telemetry[0x09])
            # The vendor edit also updates when these bits describe startup.
            values["bixcheck_current_heat_level"] = (telemetry[0x09] & 7) + 1
            if operating_state.phase == "operating":
                current_level = operating_state.level

        for index, prefix in ((0x02, "fan"), (0x03, "feed")):
            if index in telemetry:
                raw_pot = telemetry[index]
                values[f"{prefix}_pot_raw"] = raw_pot
                values[f"{prefix}_trim_percent"] = round(raw_pot * 60 / 255 - 30, 1)
        if 0x05 in telemetry:
            values["exhaust_phase_count"] = telemetry[0x05]
            # Keep the historical API field. BixCheck's unit is unverified.
            values["bixcheck_exhaust_phase"] = round(8.0 - telemetry[0x05] * 0.0264, 1)
            values["exhaust_phase_microseconds"] = round(
                8.0 - telemetry[0x05] * 0.0264, 4
            )
        scalar_fields = {
            0x06: "convection_percent",
            0x20: "display_event_raw",
            0x12: "iic_status_raw",
            0x14: "flag_status_raw",
            0x15: "igniter_current_raw",
            0x16: "fire_door_timer_raw",
            0x17: "ash_drawer_timer_raw",
            0x19: "blocked_flue_drop_limit",
        }
        for index, name in scalar_fields.items():
            if index in telemetry:
                values[name] = telemetry[index]
        if profile_confirmed and profile.telemetry_last_periodic >= 0x1E and 0x1E in telemetry:
            values["lean_burn_drop_limit"] = telemetry[0x1E]
        # T20 is an asynchronous change notification for the same display byte.
        if 0x20 in telemetry and (display_led_source == "T20" or 0x07 not in telemetry):
            values.update(display_led_raw=telemetry[0x20], display_led_source="T20")
        elif 0x07 in telemetry:
            values.update(display_led_raw=telemetry[0x07], display_led_source="T07")
        if 0x16 in telemetry:
            values["fire_door_timer_seconds"] = round(telemetry[0x16] / 3, 6)
        if 0x17 in telemetry:
            values["ash_drawer_timer_seconds"] = round(telemetry[0x17] * 16 / 3, 6)
        if 0x13 in telemetry:
            alarm_raw = telemetry[0x13]
            alarm_raw_source = "T13"
            if profile_confirmed:
                # Alarm flags differ from instantaneous CR02 switch readings.
                firebox_warning = bool(alarm_raw & 0x08)
                # Bit 4 also occurs on a thermocouple path. Leave it unresolved.
        if 0x14 in telemetry:
            # BixCheck updates the Target edit from T14, independent of T09.
            target_level = (telemetry[0x14] & 0x07) + 1
            values["flag_mode"] = target_level  # Compatibility alias.
        if 0x18 in telemetry:
            values["exhaust_target_count"] = telemetry[0x18]
            values["exhaust_target_rpm"] = telemetry[0x18] * 24

        pairs = {
            0x0A: ("ash_level", None),
            0x0C: ("ash_target", None),
            0x0E: ("feed_on_ticks", "feed_on_seconds"),
            0x10: ("feed_off_ticks", "feed_off_seconds"),
            0x1A: ("feed_cycle_table_ticks", "feed_cycle_table_seconds"),
            0x1C: (
                "feed_cycle_calibration_ticks",
                "feed_cycle_calibration_seconds",
            ),
        }
        for high, (raw_name, seconds_name) in pairs.items():
            if (combined := _word(telemetry, high, telemetry_sweeps)) is not None:
                values[raw_name] = combined
                if seconds_name:
                    values[seconds_name] = _seconds(combined)
        feed_on = values.get("feed_on_ticks")
        feed_off = values.get("feed_off_ticks")
        if isinstance(feed_on, int) and isinstance(feed_off, int) and (
            telemetry_sweeps is None or telemetry_sweeps[0x0E] == telemetry_sweeps[0x10]
        ):
            values["feed_cycle_seconds"] = _seconds(feed_on + feed_off)
        evidence = profile.evidence
    elif profile and profile.telemetry_layout is TelemetryLayout.FORMAT_04:
        format04_state_candidate = decode_format04_state_candidate(telemetry)
        if 0x0C in telemetry:
            operating_state = decode_operating_state(telemetry[0x0C])
            values["format04_state_raw"] = telemetry[0x0C]
            if operating_state.phase == "operating":
                current_level = operating_state.level
        # Format 04 sends the selection from RAM 5C separately from state 4C.
        if 0x0B in telemetry:
            target_level = (telemetry[0x0B] & 7) + 1
        if 0x03 in telemetry:
            values["fan_pot_raw"] = telemetry[0x03]
        if 0x04 in telemetry:
            values["feed_pot_raw"] = telemetry[0x04]
        if 0x06 in telemetry:
            # Preserve the provisional name as an alias for T06, now traced to CR05.
            values["format04_firebox_related_raw"] = telemetry[0x06]
        if 0x07 in telemetry:
            values["convection_percent"] = telemetry[0x07]
        values["ash_level"] = _word(telemetry, 0x0D, telemetry_sweeps)
        # The 2.02 feed countdown path scales the on value differently.
        values["format04_feed_on_raw"] = _word(telemetry, 0x10, telemetry_sweeps)
        values["format04_feed_off_raw"] = _word(telemetry, 0x12, telemetry_sweeps)
        if 0x08 in telemetry:
            values.update(display_led_raw=telemetry[0x08], display_led_source="T08")
            indicator_source = "T08"
            indicator_instantaneous_raw = telemetry[0x08]
            indicator_active_mask = (
                telemetry[0x08]
                if format04_indicator_mask is None
                else format04_indicator_mask
            )
            indication = decode_format04_indicator_mask(indicator_active_mask)
            indicator_lights = indication.lights
            fault_code = indication.code
            fault_label = indication.label
            fault_evidence = indication.evidence
            firebox_warning = bool(indicator_active_mask & 0x08)
            ash_warning = bool(indicator_active_mask & 0x10)
            feeder_warning = bool(indicator_active_mask & 0x80)
        if 0x09 in telemetry:
            values["format04_t09_raw"] = telemetry[0x09]
            values["format04_igniter_status_raw"] = telemetry[0x09]
            values["format04_state_unresolved_raw"] = telemetry[0x09]
        if thermostat_open is None and 0x0C in telemetry:
            thermostat_open = bool(telemetry[0x0C] & 0x08)
        if 0x09 in controller:
            values["fan_pot_raw"] = controller[0x09]
        if 0x0A in controller:
            values["feed_pot_raw"] = controller[0x0A]
        evidence = profile.evidence
    else:
        evidence = "unknown profile; only common controller inputs were decoded"

    if profile and not profile_confirmed:
        evidence = "Layout inferred from controller data format. Exact firmware unconfirmed."
    return StoveSnapshot(
        profile_key=profile.key if profile and profile_confirmed else None,
        firmware_version=profile.firmware_version if profile and profile_confirmed else None,
        telemetry_sweeps=dict(telemetry_sweeps or {}),
        diagnostic_bytes=raw_diagnostics,
        sample_monotonic_ns=dict(sample_monotonic_ns or {}),
        sample_age_seconds=dict(sample_age_seconds or {}),
        stale_fields=tuple(sorted(expired)),
        flue_monitor=decode_flue_monitor(
            profile if profile_confirmed else None, diagnostic_bytes or {}
        ),
        flue_log_fields=decode_flue_log_fields(
            profile if profile_confirmed else None, diagnostic_bytes or {}, latest_sample_address
        ),
        data_format=data_format,
        fresh=fresh,
        age_seconds=age_seconds,
        observed_utc=observed_utc,
        panel_buttons=buttons,
        physical_inputs=inputs,
        thermostat_open=thermostat_open,
        thermostat_demand=not thermostat_open if thermostat_open is not None else None,
        thermostat_source=(
            "CR06" if 0x06 in controller else "T0C" if thermostat_open is not None else None
        ),
        alarms=AlarmState(
            raw=alarm_raw,
            raw_source=alarm_raw_source,
            indicator_source=indicator_source,
            indicator_instantaneous_raw=indicator_instantaneous_raw,
            indicator_active_mask=indicator_active_mask,
            indicator_hold_seconds=(
                format04_indicator_hold_seconds
                if indicator_source is not None
                else None
            ),
            indicator_lights=indicator_lights,
            fault_code=fault_code,
            fault_label=fault_label,
            fault_evidence=fault_evidence,
            firebox_door_warning=firebox_warning,
            ash_drawer_warning=ash_warning,
            feeder_wheel_warning=feeder_warning,
        ),
        operating_state=operating_state,
        format04_state_candidate=format04_state_candidate,
        igniter_state=igniter_state,
        current_heat_level=current_level,
        target_heat_level=target_level,
        telemetry=TelemetryMeasurements(**values),
        controller_registers=raw_controller,
        telemetry_bytes=raw_telemetry,
        status_payloads=dict(status),
        evidence=evidence,
    )
