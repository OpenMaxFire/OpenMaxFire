"""Offline BixCheck configuration comparisons. Reports cannot restore an EEPROM.

The 5.5 Monitor writer and the three LoadReport readers use different layouts.
See docs/reverse-engineering/configuration-reports.md for the byte semantics.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import MappingProxyType
from typing import Literal

from .configuration import ConfigurationField, ConfigurationImage, configuration_schema
from .profiles import PROFILES_BY_KEY, ControllerProfile


_Layout = Literal["monitor", "loader"]
_BUILDS = {
    "fw206-format05": "5.0.21",
    "fw270-format07": "5.5.00",
    "fw271-format07": "5.5.01",
}
_MAX_SIZE = 4096
_TITLE = "COM {}: Bixby Energy 110 / 115 Monitor {}"
_GROUPED_TITLE = "OpenMaxFire comparison for BixCheck {} LoadReport"
_DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
_MONTHS = (
    "January February March April May June July August September October November December"
).split()
_IDENTITY = (
    ("Serial Number", "serial_number"),
    ("Production Date", "production_date"),
    ("Model", "model_name"),
)
_LEVELS = (("Fan Levels ", 8), ("Feed Levels", 8), ("Ash Levels ", 8))
_GROUPS = (("Startup Adjustments ", 2), ("Ash Dump Adjustments", 2), ("Other Adjustments   ", 7))
_SCALARS = (
    "Startup fan", "Startup feed", "Startup time %", "Igniter time %",
    "Ash dump fan", "Ash dump feed", "Ash dump time %", "Ash dump heat level",
    "Ash dump target %", "TC for 25% fan", "TC for 100% fan", "Thermostat heat level",
    "LB threshold %", "LB fan adjustment", "LB feed adjustment",
    "Ratio / Ash trimpot mode", "Disable auto restart",
)


def _build(profile: ControllerProfile) -> str:
    if profile.key not in _BUILDS or PROFILES_BY_KEY[profile.key] != profile:
        raise ValueError("configuration reports require an exact BixCheck 5.x pairing")
    return _BUILDS[profile.key]


def _version(profile: ControllerProfile) -> str:
    registers = (
        profile.firmware_major, profile.firmware_minor, profile.reserved, profile.version_readback,
    )
    return ".".join(f"{n:02X}" for n in registers)


def _date(value: datetime) -> str:
    # BixCheck FormatTime uses English literals irrespective of the host locale.
    return (
        f"{_DAYS[value.weekday()]} {_MONTHS[value.month - 1]} "
        f"{value.day} {value.year}, {value:%H:%M:%S}"
    )


def _parse_date(text: str) -> datetime:
    m = re.fullmatch(r"\w+ (\w+) (\d{1,2}) (\d{1,4}), (\d\d):(\d\d):(\d\d)", text)
    if m and m[1] in _MONTHS:
        date = datetime(int(m[3]), _MONTHS.index(m[1]) + 1, int(m[2]), *map(int, m.groups()[3:]))
        if _date(date) == text:
            return date
    raise ValueError("invalid BixCheck run date")


def _rows(
    profile: ControllerProfile, layout: _Layout
) -> Iterator[tuple[str, tuple[ConfigurationField, ...]]]:
    # The edit array is ordered by address, then bit mask within a shared byte.
    schema = configuration_schema(profile.data_format)
    groups = _GROUPS if layout == "loader" else tuple((label, 1) for label in _SCALARS)
    for bank in ("a", "b"):
        fields = sorted(
            (f for f in schema.fields if f.name.startswith(f"fuel_{bank}.")),
            key=lambda f: (f.address, f.mask),
        )
        yield "", ()
        offset = 0
        for label, count in _LEVELS + groups:
            yield f"{label} {bank.upper()}:", tuple(fields[offset : offset + count])
            offset += count


def _signed(field: ConfigurationField) -> bool:
    return field.address in (0x6C, 0x6D, 0x9C, 0x9D)


def _value(field: ConfigurationField, image: ConfigurationImage) -> int | bool:
    # getUnit0Data returns raw integers, including for the three lean-burn rows.
    byte = image.raw[field.address]
    if field.mask:
        return bool(byte & field.mask)
    return byte - 256 if _signed(field) and byte >= 128 else byte


def _token(value: int | bool) -> str:
    if type(value) is bool:
        return " Checked" if value else " Unchecked"
    return f" {value:3d}"


def _parse_token(field: ConfigurationField, token: str) -> int | bool:
    if field.mask:
        if token in (" Checked", " Unchecked"):
            return token == " Checked"
    elif re.fullmatch(r" {1,3}-?\d{1,3}", token):
        value = int(token)
        low, high = (-128, 127) if _signed(field) else (0, 255)
        if low <= value <= high and token == _token(value):
            return value
    raise ValueError(f"invalid report value for {field.name}")


def _identity(image: ConfigurationImage, profile: ControllerProfile) -> dict[str, str]:
    _build(profile)
    if (image.source_identity_unsupported or image.data_format != profile.data_format
            or image.source_profile_key not in (None, profile.key)):
        raise ValueError("image does not match the report profile")
    schema = configuration_schema(image.data_format).by_name
    result = {}
    for _, key in _IDENTITY:
        field = schema[key]
        raw = image.raw[field.address : field.address + field.length].split(b"\0", 1)[0]
        if any(byte < 32 or byte > 126 for byte in raw):
            raise ValueError(f"non-printable report identity field {key}")
        result[key] = raw.decode("ascii")
    return result


@dataclass(frozen=True, slots=True)
class ConfigurationReport:
    """Partial observations in vendor units. Never pass these as editor inputs."""

    layout: _Layout
    profile_key: str
    com_port: int | None
    run_date: datetime | None
    stored_checksum: int | None
    serial_number: str
    production_date: str
    model_name: str
    reported_values: Mapping[str, int | bool]

    def __post_init__(self) -> None:
        object.__setattr__(self, "reported_values", MappingProxyType(dict(self.reported_values)))

    @property
    def is_lossless(self) -> bool:
        return False

    @property
    def omitted_adjustments(self) -> tuple[str, ...]:
        schema = configuration_schema(PROFILES_BY_KEY[self.profile_key].data_format)
        return tuple(
            f.name for f in schema.fields
            if f.name.startswith("fuel_") and f.name not in self.reported_values
        )

    def to_dict(self) -> dict[str, object]:
        profile = PROFILES_BY_KEY[self.profile_key]
        return {
            "layout": self.layout, "profile_key": self.profile_key, "bixcheck_version": _build(profile),
            "version": _version(profile), "data_format": profile.data_format, "com_port": self.com_port,
            "run_date": self.run_date.isoformat() if self.run_date else None,
            "stored_checksum": self.stored_checksum, "serial_number": self.serial_number,
            "production_date": self.production_date, "model_name": self.model_name,
            "reported_values": dict(self.reported_values),
            "omitted_adjustments": list(self.omitted_adjustments), "is_lossless": self.is_lossless,
        }


def format_configuration_report(
    image: ConfigurationImage, profile: ControllerProfile, *, run_date: datetime,
    layout: _Layout | None = None, com_port: int = 0,
) -> str:
    """Render a comparison with CRLF endings. COM 0 denotes an offline source."""
    identity = _identity(image, profile)
    if not image.checksum_valid:
        raise ValueError("cannot export an image with a mismatched or zero checksum")
    if not isinstance(run_date, datetime):
        raise TypeError("run_date must be a datetime")
    if type(com_port) is not int or not 0 <= com_port <= 255:
        raise ValueError("com_port must be a byte")
    host = _build(profile)
    if layout is None:
        layout = "loader" if host == "5.0.21" else "monitor"
    if layout == "loader" and com_port == 0:
        title = _GROUPED_TITLE.format(host)
    elif layout == "monitor" and host != "5.0.21":
        title = _TITLE.format(com_port, host)
    else:
        raise ValueError("unsupported configuration report layout or COM port")
    lines = [
        title, f"Run Date: {_date(run_date)}", f"Version: {_version(profile)}",
        f"Checksum: {image.stored_checksum:04x}", f"Data Format: {image.data_format:02x}",
        *(f"{label}: {identity[key]}" for label, key in _IDENTITY),
    ]
    for prefix, fields in _rows(profile, layout):
        lines.append(prefix + ",".join(_token(_value(field, image)) for field in fields))
    return "\r\n".join(lines) + "\r\n"


def parse_configuration_report(
    text: str | bytes, *, profile: ControllerProfile | None = None
) -> ConfigurationReport:
    """Parse a complete report or a grouped identity/adjustment section with a profile."""
    if not isinstance(text, (str, bytes)):
        raise TypeError("expected report text or bytes")
    if len(text) > _MAX_SIZE:
        raise ValueError("configuration report is too large")
    if isinstance(text, bytes):
        text = text.decode("ascii")
    if "\r\n" in text and "\n" in text.replace("\r\n", ""):
        raise ValueError("mixed report line endings")
    text = text.replace("\r\n", "\n")
    if not re.fullmatch(r"[ -~\n]+", text):
        raise ValueError("expected printable ASCII report")
    lines = iter(text.removesuffix("\n").split("\n"))

    def take(prefix: str) -> str:
        line = next(lines, None)
        if line is None or not line.startswith(prefix):
            raise ValueError(f"expected report row {prefix!r}")
        return line[len(prefix):]

    port = date = checksum = None
    layout: _Layout = "loader"
    if text.startswith("Serial Number: "):
        if profile is None:
            raise ValueError("a headerless grouped section requires an explicit profile")
        _build(profile)
    else:
        title = take("")
        match = re.fullmatch(r"COM (0|[1-9]\d{0,2}): .*", title)
        if match:
            port = int(match[1])
            layout = "monitor"
        candidates = {
            (_GROUPED_TITLE.format(v) if port is None else _TITLE.format(port, v)): PROFILES_BY_KEY[k]
            for k, v in _BUILDS.items()
            if port is None or (port <= 255 and v != "5.0.21")
        }
        if title not in candidates or (profile is not None and profile != candidates[title]):
            raise ValueError("unknown report title or mismatched profile")
        profile = candidates[title]
        date = _parse_date(take("Run Date: "))
        if take("Version: ") != _version(profile):
            raise ValueError("version does not match the report profile")
        digits = take("Checksum: ")
        if not re.fullmatch("[0-9a-fA-F]{4}", digits):
            raise ValueError("invalid report checksum")
        checksum = int(digits, 16)
        if take("Data Format: ") != f"{profile.data_format:02x}":
            raise ValueError("data format does not match the report profile")
    identity = {}
    schema = configuration_schema(profile.data_format).by_name
    for label, key in _IDENTITY:
        identity[key] = take(f"{label}: ")
        if len(identity[key]) > schema[key].length:
            raise ValueError(f"report field {label} is too long")
    values = {}
    for prefix, fields in _rows(profile, layout):
        row = take(prefix)
        if not fields:
            if row:
                raise ValueError("expected a blank line before the fuel bank")
            continue
        for field, token in zip(fields, row.split(","), strict=True):
            values[field.name] = _parse_token(field, token)
    if next(lines, None) is not None:
        raise ValueError("unexpected trailing report content")
    return ConfigurationReport(
        layout=layout, profile_key=profile.key, com_port=port, run_date=date,
        stored_checksum=checksum, reported_values=values, **identity,
    )


def compare_configuration_report(
    report: ConfigurationReport, image: ConfigurationImage, profile: ControllerProfile
) -> dict[str, tuple[object, object]]:
    """Return differences as (reported, image) pairs only for represented fields."""
    if report.profile_key != profile.key:
        raise ValueError("configuration report profile mismatch")
    identity = _identity(image, profile)
    expected: dict[str, object] = {key: getattr(report, key) for key in identity}
    actual: dict[str, object] = dict(identity)
    if report.stored_checksum is not None:
        expected["stored_checksum"] = report.stored_checksum
        actual["stored_checksum"] = image.stored_checksum
    for _, fields in _rows(profile, report.layout):
        for field in fields:
            actual[field.name] = _value(field, image)
    expected.update(report.reported_values)
    if actual.keys() != expected.keys():
        raise ValueError("incomplete or unexpected report fields")
    return {k: (v, actual[k]) for k, v in expected.items() if actual[k] != v}


def read_configuration_report(
    path: str | Path, *, profile: ControllerProfile | None = None
) -> ConfigurationReport:
    with Path(path).open("rb") as source:
        return parse_configuration_report(source.read(_MAX_SIZE + 1), profile=profile)


def write_configuration_report(
    path: str | Path, image: ConfigurationImage, profile: ControllerProfile, *,
    run_date: datetime, layout: _Layout | None = None, com_port: int = 0, overwrite: bool = False,
) -> None:
    if type(overwrite) is not bool:
        raise TypeError("overwrite must be a boolean")
    text = format_configuration_report(
        image, profile, run_date=run_date, layout=layout, com_port=com_port,
    )
    with Path(path).open("wb" if overwrite else "xb") as destination:
        destination.write(text.encode("ascii"))
