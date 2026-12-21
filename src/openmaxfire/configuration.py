"""Typed EEPROM images, field schemas, diffs, and offline restore planning.

This module does not perform serial I/O.  It prepares validated plans above the
generic transaction layer; a future explicitly authorized service is required
to execute them against hardware.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field, replace
from enum import Enum
from types import MappingProxyType
from typing import TYPE_CHECKING, Mapping

if TYPE_CHECKING:
    from .backup import EepromBackup

from .profiles import PROFILES_BY_KEY, ControllerProfile
from .protocol import (
    CHECKSUM_END_BY_FORMAT,
    calculate_configuration_checksum,
    percentage_to_stove_multiply_parameter,
    stove_multiply_parameter_to_percentage,
)
from .transactions import TransactionOperation


class ConfigurationFieldKind(str, Enum):
    UINT8 = "uint8"
    STRING = "string"
    BIT = "bit"
    LEAN_THRESHOLD = "lean_threshold"
    LEAN_FAN = "lean_fan"
    LEAN_FEED = "lean_feed"


@dataclass(frozen=True, slots=True)
class ConfigurationField:
    name: str
    address: int
    kind: ConfigurationFieldKind
    minimum: int | None = None
    maximum: int | None = None
    length: int = 1
    mask: int = 0
    writable: bool = True
    evidence: str = "static BixCheck table"

    def decode(self, raw: bytes) -> object:
        if self.kind is ConfigurationFieldKind.STRING:
            return raw[self.address : self.address + self.length].rstrip(b"\0\xff ").decode(
                "ascii", errors="backslashreplace"
            )
        value = raw[self.address]
        if self.kind is ConfigurationFieldKind.BIT:
            return bool(value & self.mask)
        if self.kind in (
            ConfigurationFieldKind.LEAN_THRESHOLD,
            ConfigurationFieldKind.LEAN_FAN,
            ConfigurationFieldKind.LEAN_FEED,
        ):
            return stove_multiply_parameter_to_percentage(value, self.address)
        return value

    def encode_into(
        self,
        image: bytearray,
        value: object,
        *,
        allow_read_only: bool = False,
    ) -> None:
        # Multiple raw values can display identically. Preserve the exact
        # original bytes, including padded strings and legacy values.
        original = self.decode(image)
        if type(value) is type(original) and value == original:
            return
        if not self.writable and not (
            allow_read_only is True and self.name in ("serial_number", "model_name", "production_date")
        ):
            raise PermissionError(f"configuration field {self.name!r} is read-only")
        if self.kind is ConfigurationFieldKind.STRING:
            if not isinstance(value, str):
                raise ValueError(f"{self.name} must be an ASCII string")
            try:
                encoded = value.encode("ascii")
            except UnicodeEncodeError as exc:
                raise ValueError(f"{self.name} must contain only ASCII") from exc
            if not encoded or not all(32 <= b <= 126 for b in encoded):
                raise ValueError(f"{self.name} requires printable ASCII")
            if len(encoded) > self.length:
                raise ValueError(f"{self.name} cannot exceed {self.length} bytes")
            image[self.address : self.address + self.length] = encoded.ljust(
                self.length, b"\0"
            )
            return
        if self.kind is ConfigurationFieldKind.BIT:
            if not isinstance(value, bool):
                raise ValueError(f"{self.name} must be true or false")
            if value:
                image[self.address] |= self.mask
            else:
                image[self.address] &= ~self.mask & 0xFF
            return
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{self.name} must be an integer")
        if self.minimum is not None and value < self.minimum:
            raise ValueError(f"{self.name} must be at least {self.minimum}")
        if self.maximum is not None and value > self.maximum:
            raise ValueError(f"{self.name} must be at most {self.maximum}")
        if self.kind in (
            ConfigurationFieldKind.LEAN_THRESHOLD,
            ConfigurationFieldKind.LEAN_FAN,
            ConfigurationFieldKind.LEAN_FEED,
        ):
            image[self.address] = percentage_to_stove_multiply_parameter(
                value, self.address
            )
        else:
            if not 0 <= value <= 0xFF:
                raise ValueError(f"{self.name} must fit in one byte")
            image[self.address] = value


@dataclass(frozen=True, slots=True)
class ConfigurationSchema:
    data_format: int
    checksum_end: int
    fields: tuple[ConfigurationField, ...]

    @property
    def by_name(self) -> Mapping[str, ConfigurationField]:
        return MappingProxyType({field.name: field for field in self.fields})

    def fields_at(self, address: int) -> tuple[ConfigurationField, ...]:
        return tuple(
            field
            for field in self.fields
            if field.address <= address < field.address + field.length
        )


def _fuel_fields(
    bank: str,
    base: int,
    *,
    thermostat: bool,
    lean_burn: bool,
) -> list[ConfigurationField]:
    prefix = f"fuel_{bank}"
    fields: list[ConfigurationField] = []
    for offset, category in ((0x00, "fan"), (0x08, "feed"), (0x10, "ash_increment")):
        for level in range(1, 9):
            fields.append(
                ConfigurationField(
                    f"{prefix}.{category}.level_{level}",
                    base + offset + level - 1,
                    ConfigurationFieldKind.UINT8,
                    0,
                    255,
                )
            )
    for offset, name in (
        (0x18, "startup_fan"),
        (0x19, "startup_feed"),
        (0x1A, "startup_time_percent"),
        (0x1B, "igniter_time_percent"),
        (0x20, "ash_dump_fan"),
        (0x21, "ash_dump_feed"),
        (0x22, "ash_dump_time_percent"),
        (0x24, "ash_dump_target_percent"),
        (0x28, "convection_tc_25_percent"),
        (0x29, "convection_tc_100_percent"),
    ):
        fields.append(
            ConfigurationField(
                f"{prefix}.{name}",
                base + offset,
                ConfigurationFieldKind.UINT8,
                0,
                255,
            )
        )
    fields.append(
        ConfigurationField(
            f"{prefix}.ash_dump_heat_level",
            base + 0x23,
            ConfigurationFieldKind.UINT8,
            0,
            8,
        )
    )
    if thermostat:
        fields.append(
            ConfigurationField(
                f"{prefix}.thermostat_heat_level",
                base + 0x2A,
                ConfigurationFieldKind.UINT8,
                0,
                8,
                writable=lean_burn,
                evidence=("BixCheck 5.5 table" if lean_burn else
                          "BixCheck 5.0.21 omits the A9A control. Final checksum input with no operating lookup in 2.06"),
            )
        )
    if lean_burn:
        fields.extend(
            (
                ConfigurationField(
                    f"{prefix}.lean_burn_threshold_percent",
                    base + 0x2B,
                    ConfigurationFieldKind.LEAN_THRESHOLD,
                    0,
                    100,
                ),
                ConfigurationField(
                    f"{prefix}.lean_burn_fan_percent",
                    base + 0x2C,
                    ConfigurationFieldKind.LEAN_FAN,
                    -30,
                    30,
                ),
                ConfigurationField(
                    f"{prefix}.lean_burn_feed_percent",
                    base + 0x2D,
                    ConfigurationFieldKind.LEAN_FEED,
                    -30,
                    30,
                ),
                ConfigurationField(
                    f"{prefix}.ratio_ash_trimpot_mode",
                    base + 0x2E,
                    ConfigurationFieldKind.BIT,
                    mask=0x01,
                ),
                ConfigurationField(
                    f"{prefix}.disable_auto_restart",
                    base + 0x2E,
                    ConfigurationFieldKind.BIT,
                    mask=0x02,
                ),
            )
        )
    return fields


def _format04_fields() -> list[ConfigurationField]:
    """Raw byte edits for offline images. The PIC lookup at 04B8 adds 1D for B."""

    fields: list[ConfigurationField] = []
    # Each entry names the code constructing the address, in PIC word units.
    groups = (
        (0x00, "fan", 8, "06E2"),
        (0x08, "feed", 8, "1C51"),
        (0x10, "ash_increment", 8, "0D0B"),
        (0x18, "startup_fan", 1, "14BB"),
        (0x19, "startup_feed", 1, "1A6C"),
        (0x1A, "ash_dump_fan", 1, "1702"),
        (0x1B, "ash_dump_feed", 1, "1D69"),
        (0x1C, "startup_time_percent", 1, "1AA4"),
    )
    for bank, base in (("a", 0x30), ("b", 0x4D)):
        for offset, name, count, pc in groups:
            for index in range(count):
                suffix = f".level_{index + 1}" if count > 1 else ""
                fields.append(
                    ConfigurationField(
                        f"fuel_{bank}.{name}{suffix}",
                        base + offset + index,
                        ConfigurationFieldKind.UINT8,
                        0,
                        255,
                        evidence=f"2.02 PIC {pc} via 04B8, offline emulator address trace",
                    )
                )
    return fields


def _schema(data_format: int) -> ConfigurationSchema:
    if data_format not in CHECKSUM_END_BY_FORMAT:
        raise ValueError(f"unsupported configuration data format: {data_format:02X}")
    fields = [
        ConfigurationField(
            "data_format", 0x02, ConfigurationFieldKind.UINT8, 0, 255, writable=False
        ),
        ConfigurationField(
            "serial_number", 0x03, ConfigurationFieldKind.STRING, length=8, writable=False
        ),
        ConfigurationField(
            "production_date", 0x0B, ConfigurationFieldKind.STRING, length=8, writable=False
        ),
        ConfigurationField(
            "model_name", 0x13, ConfigurationFieldKind.STRING, length=16, writable=False
        ),
        ConfigurationField(
            "individualization_spare",
            0x23,
            ConfigurationFieldKind.STRING,
            length=13,
            writable=False,
        ),
    ]
    if data_format == 0x04:
        fields.extend(_format04_fields())
    elif data_format == 0x05:
        fields.extend(_fuel_fields("a", 0x40, thermostat=False, lean_burn=False))
        fields.extend(_fuel_fields("b", 0x70, thermostat=True, lean_burn=False))
    elif data_format == 0x07:
        fields.extend(_fuel_fields("a", 0x40, thermostat=True, lean_burn=True))
        fields.extend(_fuel_fields("b", 0x70, thermostat=True, lean_burn=True))
    return ConfigurationSchema(
        data_format=data_format,
        checksum_end=CHECKSUM_END_BY_FORMAT[data_format],
        fields=tuple(fields),
    )


SCHEMAS: Mapping[int, ConfigurationSchema] = MappingProxyType(
    {data_format: _schema(data_format) for data_format in CHECKSUM_END_BY_FORMAT}
)


def configuration_schema(data_format: int) -> ConfigurationSchema:
    try:
        return SCHEMAS[data_format]
    except KeyError as exc:
        raise ValueError(f"unsupported configuration data format: {data_format:02X}") from exc


@dataclass(frozen=True, slots=True)
class ConfigurationIssue:
    code: str
    message: str


@dataclass(frozen=True, slots=True)
class ConfigurationValidation:
    issues: tuple[ConfigurationIssue, ...]

    @property
    def valid(self) -> bool:
        return not self.issues

    def to_dict(self) -> dict[str, object]:
        return {
            "valid": self.valid,
            "issues": [{"code": issue.code, "message": issue.message} for issue in self.issues],
        }


@dataclass(frozen=True, slots=True)
class ConfigurationChange:
    address: int
    before: int
    after: int
    fields: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "address": f"A{self.address:02X}",
            "before": f"{self.before:02X}",
            "after": f"{self.after:02X}",
            "fields": list(self.fields),
        }


@dataclass(frozen=True, slots=True)
class ConfigurationImage:
    raw: bytes
    # Byte equality remains independent of where an image came from.
    source_profile_key: str | None = field(default=None, compare=False, repr=False)
    # A captured unsupported controller differs from a standalone byte dump
    # that carries no identity. Keep this distinction through in-memory edits.
    source_identity_unsupported: bool = field(default=False, compare=False, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.raw, (bytes, bytearray, memoryview)):
            raise TypeError("configuration must be bytes-like")
        object.__setattr__(self, "raw", bytes(self.raw))
        if len(self.raw) != 0x100:
            raise ValueError("configuration image must contain exactly 256 bytes")

    @classmethod
    def from_bytes(cls, raw: bytes | bytearray | memoryview) -> "ConfigurationImage":
        return cls(raw)

    @classmethod
    def from_mapping(cls, values: Mapping[int, int]) -> "ConfigurationImage":
        missing = [address for address in range(0x100) if address not in values]
        if missing:
            raise ValueError(f"configuration map is missing A{missing[0]:02X}")
        if len(values) != 256 or any(type(address) is not int for address in values):
            raise ValueError("configuration map must contain exactly integer addresses 0..255")
        raw = bytearray(0x100)
        for address in range(0x100):
            value = values[address]
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 0xFF:
                raise ValueError(f"configuration A{address:02X} is not a byte")
            raw[address] = value
        return cls(bytes(raw))

    @classmethod
    def from_backup_document(cls, document: Mapping[str, object]) -> "ConfigurationImage":
        """Validate full backups, or decode standalone byte copies for inspection."""
        if "schema" in document or "controller_identity" in document:
            from .backup import parse_eeprom_backup

            return parse_eeprom_backup(document).image
        return cls(cls._backup_bytes(document))

    @staticmethod
    def _backup_bytes(document: Mapping[str, object]) -> bytes:
        raw = None
        if "raw_hex" in document:
            text = document["raw_hex"]
            if not isinstance(text, str) or not re.fullmatch(r"[a-fA-F0-9]{512}", text):
                raise ValueError("backup raw_hex must contain 256 hexadecimal bytes")
            raw = bytes.fromhex(text)
        if "eeprom" in document:
            values = document["eeprom"]
            if not isinstance(values, Mapping) or len(values) != 256:
                raise ValueError("backup eeprom must contain exactly A00 through AFF")
            mapped = bytearray()
            for address in range(256):
                key = f"A{address:02X}"
                value = values.get(key)
                if not isinstance(value, str) or not re.fullmatch(r"[a-fA-F0-9]{2}", value):
                    raise ValueError(f"backup {key} missing or invalid hexadecimal byte")
                byte = int(value, 16)
                if raw is not None and raw[address] != byte:
                    raise ValueError(f"backup raw_hex and eeprom disagree at {key}")
                mapped.append(byte)
            raw = bytes(mapped)
        if raw is None:
            raise ValueError("backup must contain raw_hex or an eeprom mapping")
        if "raw_sha256" in document and hashlib.sha256(raw).hexdigest() != document["raw_sha256"]:
            raise ValueError("backup raw_sha256 does not match the EEPROM bytes")
        return raw

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.raw).hexdigest()

    @property
    def data_format(self) -> int:
        return self.raw[0x02]

    @property
    def stored_checksum(self) -> int:
        return (self.raw[0x00] << 8) | self.raw[0x01]

    @property
    def calculated_checksum(self) -> int:
        return calculate_configuration_checksum(self.data_format, self.raw[0x02:])

    @property
    def checksum_valid(self) -> bool:
        """A matching zero word is still unusable for controller verification."""
        return self.stored_checksum == self.calculated_checksum != 0

    def decoded(self) -> dict[str, object]:
        schema = configuration_schema(self.data_format)
        return {field.name: field.decode(self.raw) for field in schema.fields}

    def validate(self, profile: ControllerProfile | None = None) -> ConfigurationValidation:
        issues: list[ConfigurationIssue] = []
        try:
            calculated = self.calculated_checksum
        except ValueError as exc:
            issues.append(ConfigurationIssue("unsupported_format", str(exc)))
        else:
            if self.stored_checksum == calculated == 0:
                issues.append(ConfigurationIssue("zero_checksum", "zero is not a usable checksum"))
            if self.stored_checksum != calculated:
                issues.append(
                    ConfigurationIssue(
                        "checksum_mismatch",
                        f"stored {self.stored_checksum:04X} != calculated {calculated:04X}",
                    )
                )
        if self.source_identity_unsupported:
            issues.append(ConfigurationIssue(
                "unsupported_source", "source controller identity has no supported profile",
            ))
        if profile and self.source_profile_key not in (None, profile.key):
            issues.append(ConfigurationIssue(
                "profile_mismatch", f"source profile {self.source_profile_key} differs from {profile.key}",
            ))
        if profile and profile.data_format != self.data_format:
            issues.append(
                ConfigurationIssue(
                    "profile_format_mismatch",
                    f"profile {profile.key} expects format {profile.data_format:02X}, "
                    f"image contains {self.data_format:02X}",
                )
            )
        return ConfigurationValidation(tuple(issues))

    def with_checksum(self) -> "ConfigurationImage":
        updated = bytearray(self.raw)
        checksum = calculate_configuration_checksum(self.data_format, updated[0x02:])
        updated[0x00] = checksum >> 8
        updated[0x01] = checksum & 0xFF
        return replace(self, raw=bytes(updated))

    def with_edits(
        self,
        edits: Mapping[str, object],
        *,
        allow_identity: bool = False,
    ) -> "ConfigurationImage":
        if type(allow_identity) is not bool:
            raise TypeError("allow_identity must be a boolean")
        schema = configuration_schema(self.data_format)
        fields = schema.by_name
        unknown = sorted(name for name in edits if name not in fields)
        if unknown:
            raise ValueError(f"unknown configuration field: {unknown[0]}")
        updated = bytearray(self.raw)
        for name, value in edits.items():
            fields[name].encode_into(updated, value, allow_read_only=allow_identity)
        if updated == self.raw:
            return self
        if not self.checksum_valid:
            raise ValueError("cannot edit an image with a mismatched or zero checksum")
        if updated[0x02] != self.data_format:
            raise ValueError("configuration edits cannot change data format")
        edited = replace(self, raw=bytes(updated)).with_checksum()
        if edited.stored_checksum == 0:
            raise ValueError("configuration edits would produce an unusable zero checksum")
        for issue in _changed_settings(self, edited):
            if not (allow_identity and issue.code == "protected_identity"):
                raise ValueError(issue.message)
        return edited

    def diff(self, other: "ConfigurationImage") -> tuple[ConfigurationChange, ...]:
        """Compare bytes, naming settings only when both images share a layout."""
        schema = configuration_schema(other.data_format) if self.data_format == other.data_format else None
        changes: list[ConfigurationChange] = []
        for address, (before, after) in enumerate(zip(self.raw, other.raw)):
            if before == after:
                continue
            names = tuple(
                field.name for field in (schema.fields_at(address) if schema else ())
                if not field.mask or (before ^ after) & field.mask
            )
            if address in (0x00, 0x01):
                names = ("stored_checksum",)
            changes.append(ConfigurationChange(address, before, after, names))
        return tuple(changes)


@dataclass(frozen=True, slots=True)
class ConfigurationPlan:
    profile_key: str
    current: ConfigurationImage
    target: ConfigurationImage
    changes: tuple[ConfigurationChange, ...]
    operations: tuple[TransactionOperation, ...]
    verify_addresses: tuple[int, ...]
    prewrite_backup_required: bool = True
    intent: str = "update"
    recovery_from: ConfigurationPlan | None = field(default=None, repr=False)

    @property
    def has_writes(self) -> bool:
        return bool(self.operations)

    def to_dict(self) -> dict[str, object]:
        return {
            "schema": "openmaxfire.configuration-plan.v2",
            "intent": self.intent,
            "source_sha256": self.current.sha256,
            "target_sha256": self.target.sha256,
            "profile_key": self.profile_key,
            "prewrite_backup_required": self.prewrite_backup_required,
            "source_checksum": f"{self.current.stored_checksum:04X}",
            "target_checksum": f"{self.target.stored_checksum:04X}",
            "changes": [change.to_dict() for change in self.changes],
            "operations": [operation.to_dict() for operation in self.operations],
            "verify_addresses": [f"A{address:02X}" for address in self.verify_addresses],
            "execution_supported": False,
            "evidence_boundary": (
                "Offline plan only; no EEPROM restore/write workflow is live-validated."
            ),
        }


def _changed_settings(
    current: ConfigurationImage, target: ConfigurationImage
) -> list[ConfigurationIssue]:
    """Validate only changed values. Never normalize an unrelated legacy byte."""
    schema = configuration_schema(target.data_format)
    issues = []
    changes = current.diff(target)
    changed = {change.address for change in changes}
    for change in changes:
        address = change.address
        if address < 2:
            continue
        if address < 0x30:
            issues.append(ConfigurationIssue(
                "protected_identity", f"A{address:02X} is part of the protected identity or spare area"
            ))
            continue
        allowed = 0
        for field in schema.fields_at(address):
            if not field.writable:
                continue
            allowed |= field.mask or 0xFF
            value = field.decode(target.raw)
            if (
                (field.minimum is not None and value < field.minimum)
                or (field.maximum is not None and value > field.maximum)
                or (field.name.endswith(".ash_dump_target_percent") and value > 100)
            ):
                issues.append(ConfigurationIssue(
                    "out_of_range", f"{field.name} value {value} is outside the edit range"
                ))
        if (change.before ^ change.after) & ~allowed:
            issues.append(ConfigurationIssue(
                "protected_bits", f"A{address:02X} contains changed reserved or unsupported bits"
            ))
    if target.data_format in (5, 7):
        for address in (0x68, 0x98):
            if changed.intersection((address, address + 1)):
                low, high = target.raw[address:address + 2]
                if low > 130 or high < low + 40:
                    issues.append(ConfigurationIssue(
                        "convection_points",
                        f"A{address:02X} must be at most 130 and A{address+1:02X} at least 40 points higher",
                    ))
    return issues


def _target_image(backup: EepromBackup | ConfigurationImage) -> ConfigurationImage:
    from .backup import EepromBackup

    if isinstance(backup, EepromBackup):
        return backup.image
    if isinstance(backup, ConfigurationImage):
        return backup
    raise TypeError("expected a parsed backup or configuration image")


def preflight_configuration_restore(
    current: ConfigurationImage,
    backup: EepromBackup | ConfigurationImage,
    profile: ControllerProfile,
) -> ConfigurationValidation:
    """List all compatibility and adjustment conflicts without issuing commands."""
    target = _target_image(backup)
    issues: list[ConfigurationIssue] = []
    if PROFILES_BY_KEY.get(profile.key) != profile:
        issues.append(ConfigurationIssue("unsupported_profile", "unknown controller profile"))
    if target.source_profile_key is None:
        issues.append(ConfigurationIssue("missing_source", "restore requires an exact source profile"))
    for name, image in (("current", current), ("backup", target)):
        issues.extend(
            ConfigurationIssue(issue.code, f"{name} image: {issue.message}")
            for issue in image.validate(profile).issues
        )
    if current.data_format == target.data_format == profile.data_format:
        issues.extend(_changed_settings(current, target))
    return ConfigurationValidation(tuple(issues))


def _plan(
    current: ConfigurationImage,
    target: ConfigurationImage,
    profile: ControllerProfile,
    *,
    intent: str = "update",
    recovery_from: ConfigurationPlan | None = None,
) -> ConfigurationPlan:
    if PROFILES_BY_KEY.get(profile.key) != profile:
        raise ValueError("unknown controller profile")
    current_issues = current.validate(profile).issues
    if intent in ("repair_checksum", "recover"):
        current_issues = tuple(
            issue for issue in current_issues if issue.code not in ("checksum_mismatch", "zero_checksum")
        )
    issues = current_issues + target.validate(profile).issues
    if issues:
        raise ValueError(issues[0].message)
    if intent in ("update", "restore"):
        conflicts = _changed_settings(current, target)
        if conflicts:
            raise ValueError(conflicts[0].message)
    changes = current.diff(target)
    changed = {change.address for change in changes}
    # Undo in reverse order so an interruption during recovery leaves a
    # shorter prefix of the same forward plan, recoverable from the same file.
    order = sorted((address for address in changed if address >= 2), reverse=intent == "recover")
    operations = tuple(
        TransactionOperation(
            op="write",
            unit="A",
            address=address,
            value=target.raw[address],
            verify=True,
            settle_delay=0.10,
        )
        for address in order
    )
    if order or current != target:
        # CW01 ignores its supplied value, recomputes the format-specific
        # checksum in firmware, and persists EEPROM A00/A01.  Keep that proven
        # controller operation after every A-space data write rather than
        # writing checksum bytes directly.
        operations += (
            TransactionOperation(
                op="write",
                unit="C",
                address=0x01,
                value=0x00,
                verify=False,
            ),
        )
    return ConfigurationPlan(
        profile_key=profile.key,
        current=current,
        target=target,
        changes=changes,
        operations=operations,
        verify_addresses=tuple(range(0x100)),
        intent=intent,
        recovery_from=recovery_from,
    )


def plan_configuration_update(
    current: ConfigurationImage,
    edits: Mapping[str, object],
    profile: ControllerProfile,
) -> ConfigurationPlan:
    """Build a no-I/O field edit plan with checksum bytes written last."""

    return _plan(current, current.with_edits(edits), profile)


def plan_configuration_restore(
    current: ConfigurationImage,
    target: ConfigurationImage | EepromBackup,
    profile: ControllerProfile,
    *,
    allow_identity_changes: bool = False,
) -> ConfigurationPlan:
    """Restore compatible settings only. Identity changes require separate expert review."""
    target = _target_image(target)
    if current.data_format != target.data_format:
        raise ValueError("restore cannot change the controller data format")
    if allow_identity_changes or current.raw[2:0x30] != target.raw[2:0x30]:
        raise PermissionError("normal restore cannot change identity or reserved bytes")
    validation = preflight_configuration_restore(current, target, profile)
    if not validation.valid:
        raise ValueError(validation.issues[0].message)
    return _plan(current, target, profile, intent="restore")


def plan_checksum_repair(
    current: ConfigurationImage,
    profile: ControllerProfile,
) -> ConfigurationPlan:
    """Preview a checksum-only recalculation. The original data must be independently trusted."""
    return _plan(current, current.with_checksum(), profile, intent="repair_checksum")


def plan_configuration_recovery(
    observed: ConfigurationImage,
    backup: EepromBackup,
    interrupted: ConfigurationPlan,
    profile: ControllerProfile,
) -> ConfigurationPlan:
    """Return to a validated pre-write backup only from a known interrupted prefix."""
    from .backup import EepromBackup

    if not isinstance(backup, EepromBackup) or backup.identity.profile != profile:
        raise ValueError("recovery requires a matching verified backup")
    return _recovery_plan(observed, backup.image, interrupted, profile)


def _recovery_plan(
    observed: ConfigurationImage,
    target: ConfigurationImage,
    interrupted: ConfigurationPlan,
    profile: ControllerProfile,
) -> ConfigurationPlan:
    if target.source_profile_key != profile.key:
        raise ValueError("recovery requires an exact source pairing")
    if interrupted.intent not in ("update", "restore") or not interrupted.has_writes:
        raise ValueError("recovery requires an original edit or restore plan")
    _verify_plan(interrupted, profile)
    if target != interrupted.current:
        raise ValueError("backup does not match the original pre-write image")
    prefix = bytearray(target.raw)
    possible = observed.raw[2:] == target.raw[2:]
    for op in interrupted.operations:
        if op.unit == "A":
            prefix[op.address] = op.value
            possible |= prefix[2:] == observed.raw[2:]
    # A stopped checksum store can leave one old and one new byte. These
    # may remain during a second interruption while the prefix is shrinking.
    possible &= all(observed.raw[i] in (target.raw[i], interrupted.target.raw[i])
                    for i in (0, 1))
    if not possible:
        raise ValueError("observed image is not a possible prefix of the interrupted plan")
    return _plan(observed, target, profile, intent="recover", recovery_from=interrupted)


def _verify_plan(plan: ConfigurationPlan, profile: ControllerProfile) -> ConfigurationPlan:
    """Reconstruct allowed operations independently of the supplied operation list."""
    if plan.profile_key != profile.key:
        raise ValueError("configuration plan profile does not match session")
    if plan.intent == "update":
        schema = configuration_schema(profile.data_format)
        edits = {
            name: schema.by_name[name].decode(plan.target.raw)
            for change in plan.current.diff(plan.target) if change.address >= 2
            for name in change.fields
        }
        canonical = plan_configuration_update(plan.current, edits, profile)
    elif plan.intent == "restore":
        canonical = plan_configuration_restore(plan.current, plan.target, profile)
    elif plan.intent == "repair_checksum":
        canonical = plan_checksum_repair(plan.current, profile)
    elif plan.intent == "recover" and plan.recovery_from is not None:
        canonical = _recovery_plan(plan.current, plan.target, plan.recovery_from, profile)
    else:
        raise ValueError("unknown configuration plan intent")
    if (plan != canonical or plan.target.source_profile_key != canonical.target.source_profile_key
            or plan.target.source_identity_unsupported != canonical.target.source_identity_unsupported):
        raise ValueError("configuration plan differs from validated operations")
    return canonical


def plan_saved_recovery(
    observed: ConfigurationImage, backup: EepromBackup, profile: ControllerProfile,
) -> ConfigurationPlan:
    """Reconstruct a simulator rollback after reopening its pre-write backup."""
    from .backup import EepromBackup

    if not isinstance(backup, EepromBackup) or backup.identity.profile != profile:
        raise ValueError("recovery requires a matching verified backup")
    record = backup.to_dict().get("simulated_change")
    if not isinstance(record, dict) or set(record) != {
        "intent", "source_sha256", "target_sha256", "target_hex",
    }:
        raise ValueError("missing or invalid simulated change record")
    if record["intent"] not in ("update", "restore") or record["source_sha256"] != backup.sha256:
        raise ValueError("invalid recovery intent or source digest")
    raw = ConfigurationImage._backup_bytes(
        {"raw_hex": record["target_hex"], "raw_sha256": record["target_sha256"]}
    )
    target = ConfigurationImage(raw, source_profile_key=profile.key)
    interrupted = _plan(backup.image, target, profile, intent=record["intent"])
    return plan_configuration_recovery(observed, backup, interrupted, profile)
