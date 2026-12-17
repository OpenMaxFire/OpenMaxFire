"""Offline QuickCal and expert identity previews. No format or write executor."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date

from .calibration import (
    CalibrationPreview, CalibrationSelection, calculate_fuel_preset, calibration_choices,
)
from .checkout import checkout_host
from .configuration import ConfigurationChange, ConfigurationImage, configuration_schema
from .profiles import ControllerProfile


def _version(image: ConfigurationImage, profile: ControllerProfile) -> str:
    if not isinstance(image, ConfigurationImage) or not isinstance(profile, ControllerProfile):
        raise TypeError("expected a ConfigurationImage and ControllerProfile")
    version = checkout_host(profile)
    if version not in ("5.0.21", "5.5.00", "5.5.01"):
        raise ValueError("QuickCal requires an exact paired BixCheck 5.x profile")
    validation = image.validate(profile)
    if not validation.valid:
        raise ValueError(validation.issues[0].message)
    return version


def _choice(name: str, value: int, count: int) -> int:
    if type(value) is not int or not 0 <= value < count:
        raise ValueError(f"{name} must be an index from 0 through {count - 1}")
    return value


def _production_date(value: date | str) -> str:
    if type(value) is date:
        return f"{value.month:02d}{value.day:02d}{value.year:04d}"
    if isinstance(value, str) and len(value) == 8 and value.isascii() and value.isdigit():
        try:
            date(int(value[4:]), int(value[:2]), int(value[2:4]))
        except ValueError as exc:
            raise ValueError("production_date must be a valid MMDDYYYY calendar date") from exc
        return value
    raise ValueError("production_date must be a date or eight MMDDYYYY digits")


@dataclass(frozen=True, slots=True)
class IndividualizationPreview:
    """Hypothetical identity changes. The checksum covers only this preview."""

    profile_key: str
    bixcheck_version: str
    source_sha256: str
    serial_number: str
    production_date: str
    model_name: str
    changes: tuple[ConfigurationChange, ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": "openmaxfire.individualization-preview.v1",
            **asdict(self),
            "warnings": list(self.warnings),
            "changes": [change.to_dict() for change in self.changes],
            "execution_supported": False,
        }


def preview_individualization(
    image: ConfigurationImage,
    profile: ControllerProfile,
    *,
    model: int,
    production_date: date | str,
    serial_number: str | None = None,
) -> IndividualizationPreview:
    """Review the Individualize fields separately from both fuel calculations.

    Model index 0 denotes 115 and 1 denotes 110. Pass the intended local date
    explicitly. Retain the existing serial text unless a replacement is given.
    """

    version = _version(image, profile)
    models = calibration_choices(profile)["model"]
    name = models[_choice("model", model, len(models))]
    stamp = _production_date(production_date)
    warnings = []
    stored = image.raw[3:11].rstrip(b"\x00\xff ")
    if serial_number is None:
        if not stored:
            serial_number = "Unknown"
        elif not all(32 <= b < 127 for b in stored):
            raise ValueError("invalid stored serial, supply an explicit replacement for preview")
        else:
            serial_number = stored.decode("ascii")
    if (
        not isinstance(serial_number, str) or not serial_number.strip()
        or len(serial_number) > 8 or not serial_number.isascii() or not serial_number.isprintable()
    ):
        raise ValueError("serial_number requires 1 to 8 printable ASCII characters")
    if serial_number.strip().casefold() == "unknown":
        warnings.append("Unknown is a placeholder and cannot identify an appliance")
    if stored and stored != serial_number.encode("ascii"):
        warnings.append("proposed serial differs from stored text")
    previous = image.raw[19:35].rstrip(b"\x00\xff ")
    if previous and previous != name.encode("ascii"):
        warnings.append("selected model differs from stored text")
    if image.raw[11:19].rstrip(b"\x00\xff ") not in (b"", stamp.encode("ascii")):
        warnings.append("proposed date differs from stored text")
    # Only the three text fields and the host-computed checksum are projected.
    # Never expose this local scratch image as a restoration target.
    proposed = image.with_edits({
        "serial_number": serial_number, "production_date": stamp, "model_name": name,
    }, allow_identity=True)
    return IndividualizationPreview(
        profile.key, version, image.sha256, serial_number, stamp, name,
        image.diff(proposed), tuple(warnings),
    )


@dataclass(frozen=True, slots=True)
class FormatImpact:
    """Potential loss of existing data in the separate vendor Format path."""

    profile_key: str
    bixcheck_version: str
    source_sha256: str
    full_zero_pass: bool
    fuel_controls: tuple[int, int]
    unrepresented_nonzero_bits: tuple[tuple[int, int], ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": "openmaxfire.format-impact.v1",
            "profile_key": self.profile_key,
            "bixcheck_version": self.bixcheck_version,
            "source_sha256": self.source_sha256,
            "full_zero_pass": self.full_zero_pass,
            "fuel_controls": dict(zip(("A", "B"), self.fuel_controls)),
            "unrepresented_nonzero_bits": {
                f"A{address:02X}": f"{value:02X}"
                for address, value in self.unrepresented_nonzero_bits
            },
            "execution_supported": False,
        }


def preview_format_impact(image: ConfigurationImage, profile: ControllerProfile) -> FormatImpact:
    """List nonzero bits outside the fields represented in vendor initialization.

    Only the 5.5 builds have an observed full zero pass. The list for 5.0.21
    describes gaps in coverage, not evidence that those bytes are cleared.
    """

    version = _version(image, profile)
    full_zero_pass = version != "5.0.21"
    # A00–A02 are checksum and format, A03–A22 the three text fields.
    described = bytearray(256)
    described[:0x23] = b"\xff" * 0x23
    for field in configuration_schema(image.data_format).fields:
        if not field.name.startswith(("fuel_a.", "fuel_b.")):
            continue
        if not full_zero_pass and field.address == 0x9A:
            # 5.0.21 invokes 24 + 11 controls per bank. Index 70 is omitted.
            continue
        described[field.address] |= field.mask or 0xFF
    remaining = tuple(
        (addr, byte & ~described[addr])
        for addr, byte in enumerate(image.raw) if byte & ~described[addr]
    )
    return FormatImpact(
        profile.key, version, image.sha256, full_zero_pass,
        (41, 41) if full_zero_pass else (35, 35), remaining,
    )


@dataclass(frozen=True, slots=True)
class QuickCalSettings:
    """One model, altitude and fan selection shared across two independent fuels."""

    model: int
    altitude: int
    fuel_a: int
    fuel_b: int
    fan_curve: int

    def __post_init__(self) -> None:
        _choice("model", self.model, 2)
        _choice("altitude", self.altitude, 3)
        _choice("fuel_a", self.fuel_a, 5)
        _choice("fuel_b", self.fuel_b, 5)
        _choice("fan_curve", self.fan_curve, 2)


def quickcal_settings(
    *, model: int, altitude: int = 0, fuel_a: int = 0, fuel_b: int = 4, fan_curve: int | None = None,
) -> QuickCalSettings:
    """Resolve model defaults and optional subsequent radio selections."""

    return QuickCalSettings(model, altitude, fuel_a, fuel_b, model if fan_curve is None else fan_curve)


@dataclass(frozen=True, slots=True)
class QuickCalPreview:
    """Independent button previews relative to one baseline, never a combined image."""

    settings: QuickCalSettings
    fuel_a: CalibrationPreview
    fuel_b: CalibrationPreview
    individualization: IndividualizationPreview | None
    format_impact: FormatImpact

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": "openmaxfire.quickcal-preview.v1",
            "settings": asdict(self.settings),
            "fuel_a": self.fuel_a.to_dict(),
            "fuel_b": self.fuel_b.to_dict(),
            "individualization": self.individualization.to_dict() if self.individualization else None,
            "format_impact": self.format_impact.to_dict(),
            "execution_supported": False,
        }


def preview_quickcal(
    image: ConfigurationImage, profile: ControllerProfile, settings: QuickCalSettings, *,
    production_date: date | str | None = None, serial_number: str | None = None,
) -> QuickCalPreview:
    """Preview Calculate A/B and optionally Individualize. No automatic date choice."""

    if not isinstance(settings, QuickCalSettings):
        raise TypeError("expected QuickCalSettings")
    if serial_number is not None and production_date is None:
        raise ValueError("a serial preview requires an explicit production date")
    impact = preview_format_impact(image, profile)
    identity = None
    if production_date is not None:
        identity = preview_individualization(
            image, profile, model=settings.model, production_date=production_date,
            serial_number=serial_number,
        )

    def calculate(bank: str, fuel: int) -> CalibrationPreview:
        # The QuickCal panel has no visible feed-wheel selector.
        selection = CalibrationSelection(settings.model, settings.altitude, fuel, settings.fan_curve, 0)
        return calculate_fuel_preset(image, profile, bank, selection)

    return QuickCalPreview(
        settings, calculate("A", settings.fuel_a), calculate("B", settings.fuel_b), identity, impact,
    )
