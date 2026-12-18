"""Shared selections for day-to-day logging and the three BixCheck 5.x pairs."""

from ..telemetry_log import TelemetryRecorder


def log_presets(firmware_version: str | None) -> dict[str, list[str]]:
    """Return a fresh ordered catalogue, using only supported recorder columns."""
    early = firmware_version == "2.02"
    basic = [
        "observed_utc", "profile_key", "firmware_version", "data_format", "fresh",
        "age_seconds", "stale_fields", "operating_state.phase", "current_heat_level",
        "target_heat_level",
    ]
    fan = "telemetry.exhaust_fan_count" if early else "telemetry.exhaust_fan_rpm"
    readings = ["telemetry.board_temperature_c", "telemetry.board_temperature_f",
                "telemetry.thermocouple_points", fan, "telemetry.convection_percent"]
    alarms = (["alarms.indicator_active_mask", "alarms.fault_label"] if early
              else ["alarms.raw", "alarms.fault_code"])
    door = ["physical_inputs.firebox_door_open", "physical_inputs.ash_drawer_open"]
    presets = {
        "essentials": basic + readings + ["thermostat_demand", "physical_inputs.fuel_a_corn"] + alarms,
        "fuel": basic + ["physical_inputs.fuel_a_corn", "telemetry.thermocouple_points", fan,
                         "telemetry.ash_level", "telemetry.fan_pot_raw", "telemetry.feed_pot_raw"],
        "safety": basic + alarms + door + ["alarms.firebox_door_warning", "physical_inputs.feeder_wheel_sensor",
                                            "physical_inputs.burn_drive_limit", "thermostat_demand"],
    }
    if early:
        presets["fuel"] += ["telemetry.format04_feed_on_raw", "telemetry.format04_feed_off_raw"]
        presets["safety"] += ["alarms.ash_drawer_warning", "alarms.feeder_wheel_warning"]
    if firmware_version not in ("2.06", "2.70", "2.71"):
        return presets
    presets["fuel"] += ["telemetry.ash_target", "telemetry.fan_trim_percent",
                        "telemetry.feed_trim_percent", "telemetry.feed_on_seconds",
                        "telemetry.feed_off_seconds", "telemetry.feed_cycle_ticks", "telemetry.feed_cycle_seconds",
                        "telemetry.exhaust_target_rpm"]
    presets["safety"] += ["telemetry.fire_door_timer_seconds", "telemetry.ash_drawer_timer_seconds",
                          "flue_monitor.warning_raw", "flue_monitor.detected_raw", "flue_monitor.shutdown_raw"]
    presets["flue"] = basic + ["telemetry.thermocouple_points", fan, "telemetry.exhaust_target_rpm",
                               "telemetry.blocked_flue_drop_limit"]
    presets["flue"] += [k for k in TelemetryRecorder.available_fields() if k.startswith("flue_monitor.")]
    # Mapped columns, in the order used by archived BixCheck telemetry tables.
    # Keep both normalized readings and the original host's legacy display values.
    presets["bixcheck"] = basic + [
        "telemetry.board_temperature_c", "telemetry.board_temperature_f",
        "telemetry.bixcheck_temperature_c", "telemetry.bixcheck_temperature_f",
        "telemetry.thermocouple_points", "telemetry.fan_pot_raw", "telemetry.fan_trim_percent",
        "telemetry.feed_pot_raw", "telemetry.feed_trim_percent", "telemetry.exhaust_fan_count",
        "telemetry.exhaust_fan_rpm", "telemetry.exhaust_phase_count", "telemetry.bixcheck_exhaust_phase",
        "telemetry.convection_percent", "telemetry.display_led_raw", "igniter_state.raw",
        "igniter_state.label", "telemetry.bixcheck_current_heat_level",
        "operating_state.raw", "operating_state.label", "telemetry.ash_level", "telemetry.ash_target",
        "telemetry.feed_on_ticks", "telemetry.feed_on_seconds", "telemetry.feed_off_ticks",
        "telemetry.feed_off_seconds", "telemetry.feed_cycle_ticks", "telemetry.feed_cycle_seconds", "telemetry.iic_status_raw",
        "alarms.raw", "alarms.fault_label", "telemetry.flag_status_raw", "telemetry.flag_mode",
        "telemetry.igniter_current_raw", "telemetry.fire_door_timer_raw", "telemetry.ash_drawer_timer_raw",
        "telemetry.exhaust_target_count", "telemetry.exhaust_target_rpm", "telemetry.blocked_flue_drop_limit",
        "telemetry.feed_cycle_table_ticks", "telemetry.feed_cycle_table_seconds",
        "telemetry.feed_cycle_calibration_ticks", "telemetry.feed_cycle_calibration_seconds",
    ]
    presets["bixcheck"] += ["ash_estimate.log_value", "ash_estimate.seconds", "ash_estimate.status"]
    presets["fuel"] += ["ash_estimate.seconds"]
    if firmware_version == "2.71":
        extra = ["telemetry.lean_burn_drop_limit", "flue_log_fields.low_temp_count_raw",
                 "flue_log_fields.sample_maximum_raw", "flue_log_fields.recent_sample_raw"]
        presets["bixcheck"] += extra
        presets["flue"] += extra
    return presets
