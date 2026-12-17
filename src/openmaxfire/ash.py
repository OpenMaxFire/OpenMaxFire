"""Read-only reconstruction of BixCheck's time-to-ash-dump display."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from struct import pack, unpack
from typing import Literal

from .configuration import ConfigurationImage, configuration_schema
from .models import StoveSnapshot
from .profiles import PROFILES_BY_KEY, TelemetryLayout


@dataclass(frozen=True, slots=True)
class AshEstimate:
    """A vendor display estimate, never an indication that service is safe."""

    status: Literal["estimated", "imminent", "unavailable"]
    display: str | None = None
    log_value: str | None = None
    reason: str | None = None
    fuel: str | None = None
    level: int | None = None
    increment: int | None = None
    remaining_cycles: int | None = None
    seconds: float | None = None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _binary32(value: float) -> float:
    """Match the vendor's single-precision stores before truncation."""

    return unpack("<f", pack("<f", value))[0]


def estimate_time_to_ash_dump(
    snapshot: StoveSnapshot, configuration: ConfigurationImage | None = None
) -> AshEstimate:
    """Estimate from one complete later-format sweep and the stove's own EEPROM.

    This pure function never reads a serial port. The caller must supply the
    configuration for this particular controller. See the evidence and limits
    in docs/reverse-engineering/ash-estimate.md.
    """

    profile = PROFILES_BY_KEY.get(snapshot.profile_key)
    if (
        profile is None
        or profile.telemetry_layout is not TelemetryLayout.BIXCHECK_5
        or profile.data_format != snapshot.data_format
        or profile.firmware_version != snapshot.firmware_version
    ):
        return AshEstimate("unavailable", reason="unsupported_profile")
    state = snapshot.operating_state
    if not snapshot.fresh or state is None or "T09" in snapshot.stale_fields:
        return AshEstimate("unavailable", reason="missing_or_stale_state")

    # BixCheck caches the first hexadecimal digit before masking the state.
    # Do not infer a countdown from the normalized phase when bit 7 is set.
    family = state.raw >> 4
    if family == 6:
        return AshEstimate("imminent", display="Imminent", log_value="Imminent")
    if family not in (3, 4, 5):
        return AshEstimate("unavailable", reason="inactive_or_unknown_state")
    if snapshot.physical_inputs is None or "CR02" in snapshot.stale_fields:
        return AshEstimate("unavailable", reason="missing_or_stale_fuel")
    t = snapshot.telemetry
    if (
        t.ash_level is None or t.ash_target is None
        or t.feed_on_ticks is None or t.feed_off_ticks is None
        or not snapshot.same_sweep(*range(0x09, 0x12))
    ):
        return AshEstimate("unavailable", reason="incomplete_sweep")
    if configuration is None:
        return AshEstimate("unavailable", reason="missing_configuration")
    if not configuration.validate(profile).valid:
        return AshEstimate("unavailable", reason="invalid_configuration")

    fuel = "A" if snapshot.physical_inputs.fuel_a_corn else "B"
    level = 1 if family == 3 else (state.raw & 7) + 1
    key = f"fuel_{fuel.lower()}.ash_increment.level_{level}"
    address = configuration_schema(profile.data_format).by_name[key].address
    increment = max(1, configuration.raw[address])
    remaining = max(0, t.ash_target - max(100, t.ash_level))
    cycles = remaining // increment
    seconds = cycles * _binary32((t.feed_on_ticks + t.feed_off_ticks) / 120)
    hours = int(seconds / 3600)
    if hours > 255:
        # BixCheck stores hours in one byte. A wrapped ETA would be misleading.
        return AshEstimate("unavailable", reason="hours_overflow")
    minutes = int((seconds - hours * 3600) / 60)
    # The logging path reloads the total from binary32 and truncates hundredths.
    hundredths = int((_binary32(seconds) - hours * 3600) / 36)
    return AshEstimate(
        "estimated",
        display=f"{hours:02d}:{minutes:02d}",
        log_value=f"{hours:02d}.{hundredths:02d}",
        fuel=fuel,
        level=level,
        increment=increment,
        remaining_cycles=cycles,
        seconds=seconds,
    )
