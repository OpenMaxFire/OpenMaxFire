"""Decode BixCheck's auxiliary flue-monitor bytes on known later profiles."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from .profiles import PROFILES_BY_KEY, ControllerProfile, TelemetryLayout


@dataclass(frozen=True, slots=True)
class FlueMonitor:
    """Wire bytes named by the vendor's Bixby115FlueMonitorDescriptions.

    Missing or expired samples remain None. Some table entries have no known
    producer and others changed meaning between firmware releases. The names
    describe the display fields and do not certify a fault, a safe condition,
    a completed shutdown or a heat-level change.
    """

    warning_raw: int | None = None
    detected_raw: int | None = None
    shutdown_raw: int | None = None
    warning_count_raw: int | None = None
    overtemp_pullback_raw: int | None = None
    history_index_raw: int | None = None
    history_maximum_raw: int | None = None
    sample_timer_raw: int | None = None
    adjustment_start_raw: int | None = None
    adjustment_end_raw: int | None = None
    adjustment_raw: int | None = None
    ramp_start_raw: int | None = None
    reset_countdown_raw: int | None = None
    current_level_raw: int | None = None
    target_level_raw: int | None = None
    lowtemp_timer_raw: int | None = None


@dataclass(frozen=True, slots=True)
class FlueLogFields:
    """The three extra BixCheck 5.5.01 log values and the recent DW address."""

    low_temp_count_raw: int | None = None
    sample_maximum_raw: int | None = None
    recent_sample_raw: int | None = None
    recent_sample_address: int | None = None


def _validate_auxiliary(auxiliary: Mapping[int, int]) -> None:
    # A boolean or float key could otherwise alias an actual DW address.
    for address, value in auxiliary.items():
        if type(address) is not int or not 0 <= address <= 255:
            raise ValueError("DW addresses must be integer bytes")
        if type(value) is not int or not 0 <= value <= 255:
            raise ValueError("DW values must be integer bytes")


def decode_flue_log_fields(
    profile: ControllerProfile | None,
    auxiliary: Mapping[int, int],
    latest_sample_address: int | None,
) -> FlueLogFields | None:
    """Reproduce the vendor's FD–FF log columns for an identified 2.71.

    Supply fresh DW samples and the last DW18–DW1F address in receipt order.
    Never infer arrival order from a mapping or reuse an expired sample.
    """

    if profile != PROFILES_BY_KEY["fw271-format07"]:
        return None
    _validate_auxiliary(auxiliary)
    if latest_sample_address is not None and (
        type(latest_sample_address) is not int or not 0 <= latest_sample_address <= 255
    ):
        raise ValueError("latest sample address must be an integer byte")
    recent = None
    if latest_sample_address is not None and 0x18 <= latest_sample_address <= 0x1F:
        recent = auxiliary.get(latest_sample_address)
    if recent is None and 0x06 not in auxiliary and 0x07 not in auxiliary:
        return None
    return FlueLogFields(
        low_temp_count_raw=auxiliary.get(0x07),
        sample_maximum_raw=auxiliary.get(0x06),
        recent_sample_raw=recent,
        recent_sample_address=latest_sample_address if recent is not None else None,
    )


def decode_flue_monitor(
    profile: ControllerProfile | None, auxiliary: Mapping[int, int]
) -> FlueMonitor | None:
    """Decode fresh, unsolicited DW samples supplied by the caller.

    D10 and above include history, events and unresolved addresses. The
    separate log decoder uses some of these on firmware 2.71.
    """

    if (
        profile is None
        or profile.telemetry_layout is not TelemetryLayout.BIXCHECK_5
        or PROFILES_BY_KEY.get(profile.key) != profile
    ):
        return None
    _validate_auxiliary(auxiliary)
    if not any(address in auxiliary for address in range(16)):
        return None
    return FlueMonitor(
        warning_raw=auxiliary.get(0x00),
        detected_raw=auxiliary.get(0x01),
        shutdown_raw=auxiliary.get(0x02),
        warning_count_raw=auxiliary.get(0x03),
        overtemp_pullback_raw=auxiliary.get(0x04),
        history_index_raw=auxiliary.get(0x05),
        history_maximum_raw=auxiliary.get(0x06),
        sample_timer_raw=auxiliary.get(0x07),
        adjustment_start_raw=auxiliary.get(0x08),
        adjustment_end_raw=auxiliary.get(0x09),
        adjustment_raw=auxiliary.get(0x0A),
        ramp_start_raw=auxiliary.get(0x0B),
        reset_countdown_raw=auxiliary.get(0x0C),
        current_level_raw=auxiliary.get(0x0D),
        target_level_raw=auxiliary.get(0x0E),
        lowtemp_timer_raw=auxiliary.get(0x0F),
    )
