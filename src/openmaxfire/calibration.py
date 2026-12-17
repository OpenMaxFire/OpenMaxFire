"""Offline previews of the three archived BixCheck 5.x fuel calculators.

These are reproductions of host-side form edits. They carry no recommendation
for a stove and perform no communication or write planning.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from types import MappingProxyType
from typing import Mapping

from .checkout import checkout_host
from .configuration import ConfigurationChange, ConfigurationImage
from .profiles import ControllerProfile


_CHOICES = {
    "model": ("Bixby Model 115", "Bixby Model 110"),
    "altitude": ("Low altitude", "Medium altitude", "High altitude"),
    "fuel": ("Corn", "5% ash Biomass", "2% ash Biomass", "Wood - Lean", "Wood - Rich"),
    "fan_curve": ("High output fan", "Regular fan"),
    "feed_wheel": ("Regular wheel; 4.0 ci", "Beveled wheel; 5.3 ci"),
}


def _version(profile: ControllerProfile) -> str:
    if not isinstance(profile, ControllerProfile):
        raise TypeError("profile must be a ControllerProfile")
    version = checkout_host(profile)
    if version not in ("5.0.21", "5.5.00", "5.5.01"):
        raise ValueError("calibration requires an exact profile paired with BixCheck 5.x")
    return version


def calibration_choices(profile: ControllerProfile) -> Mapping[str, tuple[str, ...]]:
    """Return zero-based radio labels for either fuel bank of this host."""
    choices = dict(_CHOICES)
    if _version(profile) == "5.5.01":
        fuels = choices["fuel"]
        choices["fuel"] = (*fuels[:2], "Wheat", *fuels[3:])
    return MappingProxyType(choices)


def _check_bank(bank: str) -> None:
    if bank not in ("A", "B"):
        raise ValueError("fuel bank must be 'A' or 'B'")


@dataclass(frozen=True, slots=True)
class CalibrationSelection:
    """Zero-based indices local to one bank.

    Feed wheel 1 is a synthetic input to the archived arithmetic. The
    QuickCal panel exposes no known way to select it.
    """

    model: int
    altitude: int
    fuel: int
    fan_curve: int
    feed_wheel: int

    def __post_init__(self) -> None:
        for name, labels in _CHOICES.items():
            index = getattr(self, name)
            if type(index) is not int or not 0 <= index < len(labels):
                raise ValueError(f"{name} must be an integer in 0..{len(labels) - 1}")

    @classmethod
    def defaults(cls, bank: str, *, model: int = 0) -> CalibrationSelection:
        """QuickCal defaults on selecting a model with the other controls unset."""
        _check_bank(bank)
        return cls(model, 0, 0 if bank == "A" else 4, model, 0)


@dataclass(frozen=True, slots=True)
class CalibrationPreview:
    """Displayed form values and the resulting in-memory configuration image."""

    profile_key: str
    bixcheck_version: str
    bank: str
    selection: CalibrationSelection
    labels: Mapping[str, str]
    values: Mapping[str, int | bool]
    source_sha256: str
    configuration: ConfigurationImage
    changes: tuple[ConfigurationChange, ...]

    def to_dict(self) -> dict[str, object]:
        warnings = []
        if self.selection.feed_wheel:
            warnings.append("The beveled wheel is a simulated input absent from the QuickCal panel.")
        return {
            "schema": "openmaxfire.calibration-preview.v1",
            "profile_key": self.profile_key,
            "bixcheck_version": self.bixcheck_version,
            "bank": self.bank,
            "selection": asdict(self.selection),
            "labels": dict(self.labels),
            "values": dict(self.values),
            "source_sha256": self.source_sha256,
            "target_sha256": self.configuration.sha256,
            "checksum": f"{self.configuration.stored_checksum:04X}",
            "changes": [change.to_dict() for change in self.changes],
            "warnings": warnings,
            "offline_only": True,
            "execution_supported": False,
            "hardware_verified": False,
        }


# Active 24-byte fuel records, each grouped as 8 fan, 8 feed and 8 ash
# coefficients. Ash is constant across all levels. See calibration-calculator.md.
_FUEL = (
    ((100,) * 8, (100, 103, 106, 109, 112, 115, 118, 121), 18),
    ((100,) * 8, (85,) * 8, 145),
    ((125,) * 8, (85,) * 8, 58),
    ((115,) * 8, (85,) * 8, 10),
    ((130, 126, 122, 118, 113, 109, 105, 100), (100,) * 8, 9),
)
_WHEAT = ((115,) * 8, (120,) * 8, 30)


def _form_values(version: str, selection: CalibrationSelection) -> dict[str, int | bool]:
    fuel = selection.fuel
    wheat = version == "5.5.01" and fuel == 2
    fans, feeds, ash = _WHEAT if wheat else _FUEL[fuel]
    altitude = (100, 125, 150)[selection.altitude]
    fan_curve = (70, 100)[selection.fan_curve]
    feed_factor, ash_factor = ((100, 100), (75, 133))[selection.feed_wheel]

    # Omit neutral 100% factors. The combined product truncates *before*
    # the model correction. Truncating each factor separately loses precision.
    fan_levels = [value * altitude * fan_curve // 10_000 for value in fans]
    feed_levels = [value * feed_factor // 100 for value in feeds]
    ash_level = ash * ash_factor // 100
    if fuel == 0:
        if selection.model == 1:
            feed_levels = [value * 80 // 100 for value in feed_levels]
        else:
            ash_level = ash_level * 100 // 125

    values: dict[str, int | bool] = {}
    for group, levels in (
        ("fan", fan_levels),
        ("feed", feed_levels),
        ("ash_increment", [ash_level] * 8),
    ):
        for index, value in enumerate(levels, 1):
            values[f"{group}.level_{index}"] = min(value, 255)

    # The scalar loop uses level 1 of altitude/fuel and level 8 of fan/wheel.
    # Fan and wheel are constant per group, so these match the first levels.
    fan = fan_levels[0]
    startup_feed = ash_feed = feed_levels[0]
    if wheat:
        fan = fan * 100 // 80
        ash_feed = ash_feed * 140 // 120
    elif fuel == 4:
        fan = (80, 114)[selection.fan_curve]
        startup_feed = 150
        ash_feed = 85

    values.update(
        startup_fan=min(fan, 255),
        startup_feed=min(startup_feed, 255),
        startup_time_percent=75 if fuel == 4 else 100,
        igniter_time_percent=75 if fuel in (3, 4) else 100,
        ash_dump_fan=min(fan, 255),
        ash_dump_feed=min(ash_feed, 255),
        ash_dump_time_percent=100,
        ash_dump_heat_level=0 if wheat else 4,
        ash_dump_target_percent=50 if fuel == 1 else 100,
        convection_tc_25_percent=50,
        convection_tc_100_percent=170,
    )
    # 5.0.21 stops at adjustment row 34 in both banks, skipping B's A9A.
    if version != "5.0.21":
        values.update(
            thermostat_heat_level=1,
            lean_burn_threshold_percent=25 if version == "5.5.00" else 35,
            lean_burn_fan_percent=-10 if version == "5.5.00" else 0,
            lean_burn_feed_percent=20,
            ratio_ash_trimpot_mode=False,
            disable_auto_restart=False,
        )
    return values


def calculate_fuel_preset(
    configuration: ConfigurationImage,
    profile: ControllerProfile,
    bank: str,
    selection: CalibrationSelection,
) -> CalibrationPreview:
    """Preview the selected A or B form edits on a matching, checksum-valid image."""
    _check_bank(bank)
    if not isinstance(configuration, ConfigurationImage):
        raise TypeError("configuration must be a ConfigurationImage")
    if not isinstance(selection, CalibrationSelection):
        raise TypeError("selection must be a CalibrationSelection")
    version = _version(profile)
    validation = configuration.validate(profile)
    if not validation.valid:
        raise ValueError(validation.issues[0].message)
    labels = {
        name: choices[getattr(selection, name)]
        for name, choices in calibration_choices(profile).items()
    }
    values = {
        f"fuel_{bank.lower()}.{name}": value
        for name, value in _form_values(version, selection).items()
    }
    updated = configuration.with_edits(values)
    return CalibrationPreview(
        profile_key=profile.key,
        bixcheck_version=version,
        bank=bank,
        selection=selection,
        labels=MappingProxyType(labels),
        values=MappingProxyType(values),
        source_sha256=configuration.sha256,
        configuration=updated,
        changes=configuration.diff(updated),
    )
