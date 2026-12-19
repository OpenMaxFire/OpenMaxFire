"""Map known EEPROM fields into an update preview without touching a device.

The caller supplies the target firmware's complete settings template. A valid
checksum alone cannot establish which firmware or appliance owns those bytes.
See docs/reverse-engineering/configuration04.md and individualization.md.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import re

from .backup import _unique_keys, parse_eeprom_backup
from .configuration import ConfigurationField, ConfigurationImage, configuration_schema
from .individualization import preview_quickcal, quickcal_settings
from .profiles import PROFILES, ControllerProfile
from .simulator import default_eeprom


@dataclass(frozen=True, slots=True)
class SettingsMigration:
    data: bytes
    report: dict[str, object]


def simulation_template(version: str | ControllerProfile) -> bytes:
    """Generate the app simulator's settings, without any donor identity.

    The 5.x builds use their own QuickCal example values. No matched editor
    exists for 2.02, so its test profile uses the original simulator fixture.
    These examples are never a source of operating recommendations.
    """
    if isinstance(version, str):
        profile = next((p for p in PROFILES if p.firmware_version == version), None)
    else:
        profile = version
    if not isinstance(profile, ControllerProfile) or profile not in PROFILES:
        raise ValueError("Choose a supported, exact firmware version for the settings template")
    image = ConfigurationImage(default_eeprom(profile))
    if profile.data_format == 4:
        return image.raw
    forms = preview_quickcal(image, profile, quickcal_settings(model=0))
    return image.with_edits({**forms.fuel_a.values, **forms.fuel_b.values}).raw


def _image(raw: bytes, label: str) -> ConfigurationImage:
    image = ConfigurationImage(raw)
    if image.data_format not in (4, 5, 7):
        raise ValueError(f"Unsupported {label} settings format {image.data_format:02X}")
    if not image.checksum_valid:
        raise ValueError(f"The {label} EEPROM checksum is invalid or zero")
    return image


def _fields(image: ConfigurationImage) -> dict[str, ConfigurationField]:
    return {f.name: f for f in configuration_schema(image.data_format).fields
            if f.name.startswith(("fuel_a.", "fuel_b."))}


def _outside_editor_limits(image: ConfigurationImage, fields: dict[str, ConfigurationField]) -> list[str]:
    """Flag legacy settings for review. Never clamp or silently recalculate."""
    outliers = []
    for name, field in fields.items():
        if not field.writable:
            continue
        value = field.decode(image.raw)
        if ((field.minimum is not None and value < field.minimum)
                or (field.maximum is not None and value > field.maximum)
                or (name.endswith(".ash_dump_target_percent") and value > 100)):
            outliers.append(name)
    if image.data_format in (5, 7):
        for bank, address in (("a", 0x68), ("b", 0x98)):
            low, high = image.raw[address:address+2]
            if low > 130 or high < low + 40:
                outliers.append(f"fuel_{bank}.convection_points")
    return outliers


def field_values(before, after, copied, defaulted, dropped):
    """Decoded settings only. Identity and unassigned bytes stay in the backup."""
    old = _fields(before)
    new = _fields(after)

    def rows(names):
        return [{"field": name,
                 "before": old[name].decode(before.raw) if name in old else None,
                 "after": new[name].decode(after.raw) if name in new else None}
                for name in names]

    return {"retained": rows(copied), "reset": rows(defaulted), "dropped": rows(dropped)}


def migrate_settings(source: bytes, target: bytes) -> SettingsMigration:
    """Preview all 04/05/07 layout pairs, preserving byte encodings.

    Both inputs must be complete, checksummed EEPROM images. The caller must
    match them against their exact firmware profiles. 'safe' means that the
    EEPROM can be left unchanged. It never authorizes a write. A new layout
    always requires calibration review, including when every field has a name.
    """
    before = _image(source, "source")
    template = _image(target, "target")
    same = before.data_format == template.data_format
    old, new = _fields(before), _fields(template)
    # Retain identity, unknown bytes and spare bits at their original addresses.
    # Take all reads from immutable images because source and target overlap.
    raw = bytearray(before.raw)
    raw[2] = template.data_format
    copied, defaulted = [], []
    original_fields = bytearray(256)
    for field in old.values():
        original_fields[field.address] |= field.mask or 0xFF
    for name, dest in new.items():
        src = old.get(name)
        # 5.0.21 shows B thermostat A9A but skips it at initialization.
        # With 5.5 it becomes a real heat level. Never carry it across layouts.
        if (src is not None and src.kind == dest.kind and src.mask == dest.mask
                and (same or (src.writable and dest.writable))):
            value = before.raw[src.address]
            copied.append(name)
        else:
            value = template.raw[dest.address]
            defaulted.append(name)
        mask = dest.mask or 0xFF
        raw[dest.address] = (raw[dest.address] & ~mask) | (value & mask)

    result = ConfigurationImage(raw).with_checksum()
    if not result.checksum_valid:
        raise ValueError("Settings conversion produced an unusable checksum")
    if same and result.raw != before.raw:
        raise ValueError("Same-format conversion changed the original EEPROM")
    dropped = sorted(old.keys() - set(copied))
    changes = before.diff(result)
    repurposed = [f"A{c.address:02X}" for c in changes
                  if c.address >= 0x30 and (c.before ^ c.after) & ~original_fields[c.address]]
    warnings = []
    if not same:
        warnings.append("Preview only. Verify the target calibration before changing a real controller.")
        if defaulted:
            warnings.append(f"{len(defaulted)} fields use the target template. Review their values.")
        if dropped:
            warnings.append(f"{len(dropped)} original fields have no verified equivalent. Keep the backup.")
        if repurposed:
            warnings.append(f"{len(repurposed)} previously unmapped addresses change in the new layout.")
        if 5 in (before.data_format, template.data_format):
            warnings.append("Format 05 A9A has an unresolved meaning. Its value cannot be translated.")
        if 4 in (before.data_format, template.data_format):
            warnings.append("Format 04 field locations are known. Their operating ranges remain unverified.")
        if 7 in (before.data_format, template.data_format):
            warnings.append("Review both banks for thermostat, lean burn, trim and automatic restart changes.")
        if before.raw[0x13:0x23].rstrip(b"\x00\xff ") != template.raw[0x13:0x23].rstrip(b"\x00\xff "):
            warnings.append("The template has a different model label. Check model and fan selection.")
    elif template.data_format == 7:
        warnings.append("2.70 and 2.71 share format 07. Review calibration if changing versions.")
    outliers = _outside_editor_limits(result, new)
    if outliers:
        warnings.append("Review settings outside editor limits before use. No values were clamped.")
    return SettingsMigration(result.raw, {
        "origin": "unchanged" if same else "field-mapping",
        "source_format": before.data_format,
        "target_format": template.data_format,
        "safe": same,
        "values": field_values(before, result, copied, defaulted, dropped),
        "copied": len(copied), "copied_fields": copied,
        "defaulted": len(defaulted), "defaulted_fields": defaulted,
        "dropped": len(dropped), "dropped_fields": dropped,
        "changed_bytes": len(changes),
        "repurposed_addresses": repurposed,
        "outside_editor_limits": outliers,
        "warnings": warnings,
        "source_sha256": before.sha256,
        "template_sha256": template.sha256,
        "result_sha256": result.sha256,
        "checksum": f"{result.stored_checksum:04X}",
    })


# Only the Model 115 fields absent from format 04. The archived 2.06
# PICkit image and both September 9 live captures agree on all 13 bytes.
# A9A is unresolved in 05 and reads FF in those captures. Never reuse this
# value as a format 07 thermostat level. See tests/test_migration.py.
_MODEL115_05_EXTRA = {
    0x5B: 100, 0x62: 100, 0x63: 4, 0x64: 100, 0x68: 50, 0x69: 170,
    0x8B: 75, 0x92: 100, 0x93: 4, 0x94: 100, 0x98: 50, 0x99: 170, 0x9A: 0xFF,
}


def model115_bench_migration(
    source: bytes, target_format: int, *, target_version: str | None = None,
) -> SettingsMigration | None:
    """Map Model 115 settings for an isolated bench test only.

    The service must first verify the application, loader and source layout.
    Matching fields come from this controller. New fields come from the
    archived 2.06 values or the exact paired 5.5 QuickCal calculator.
    """
    before = _image(source, "source")
    if (before.data_format == target_format
            or before.raw[0x13:0x23].rstrip(b"\0\xff ") != b"Bixby Model 115"):
        return None
    # 07 has two different calculator builds. A format alone is ambiguous.
    profiles = [p for p in PROFILES if p.data_format == target_format
                and (target_version is None or p.firmware_version == target_version)]
    if len(profiles) != 1 or target_format not in (4, 5, 7):
        return None
    template = bytearray(before.raw)
    template[2] = target_format
    if target_format == 7:
        # Start the destination controls at zero as in BixCheck 5.5 Format.
        # This prevents a stale raw value with the same rounded display from
        # surviving. migrate_settings copies only the new controls, retaining
        # this controller's identity, spare bytes and unassigned flag bits.
        # See docs/reverse-engineering/{individualization,calculator-validation}.md.
        template[0x40:0x9F] = bytes(0x9F - 0x40)
        seed = ConfigurationImage(template).with_checksum()
        forms = preview_quickcal(seed, profiles[0], quickcal_settings(model=0))
        target = seed.with_edits({**forms.fuel_a.values, **forms.fuel_b.values}).raw
        provenance = (f"New fields use BixCheck {forms.fuel_a.bixcheck_version} defaults "
                      "for corn A and rich wood B. No physical format 07 calibration is on file.")
    else:
        if target_format == 5:
            for address, value in _MODEL115_05_EXTRA.items():
                template[address] = value
        target = ConfigurationImage(template).with_checksum().raw
        provenance = ("New fields use archived 2.06 values." if target_format == 5 else
                      "Keep the original backup for an exact restore.")
    result = migrate_settings(source, target)
    report = result.report
    expected = 58 if 4 in (before.data_format, target_format) else 70
    if (report["copied"] != expected or report["outside_editor_limits"]
            or result.data[3:0x30] != before.raw[3:0x30]):
        raise ValueError("Model 115 settings did not match the expected field layout and editor limits")
    report["origin"] = "model115-bench"
    report["target_version"] = profiles[0].firmware_version
    report["warnings"][0] = "Model 115 bench test only. Verify calibration before use. " + provenance
    return result


def require_physical_serial(raw: bytes) -> bytes:
    """Reject placeholders when planned settings must match a real controller."""
    serial = raw[3:11].rstrip(b"\x00\xff ").strip(b" ").upper()
    if (not serial or not all(32 <= x < 127 for x in serial)
            or not re.search(rb"[A-Z0-9]", serial)
            or serial in {b"UNKNOWN", b"N/A", b"NA", b"NONE", b"NULL", b"MISSING", b"UNSET"}
            or not serial.strip(b"0") or not serial.strip(b"X") or not serial.strip(b"F")):
        raise ValueError("A real, non-placeholder serial number is required to match settings")
    return serial


def _check_physical_identity(raw: bytes, document: dict) -> None:
    serial = require_physical_serial(raw)
    connection = document["connection"]
    if (serial.startswith((b"SIM", b"DEMO", b"TEST", b"MOCK"))
            or raw[0x13:0x23].strip().upper().startswith((b"SIMULATED", b"DEMO"))
            or re.search(r"\b(?:sim(?:ulat(?:ed|ion|or))?|demo|mock|test)\d*\b",
                         connection["port"].replace("_", " "), re.IGNORECASE)
            or document["evidence_boundary"].strip().casefold().startswith("simulated")
            or document.get("simulated") or connection.get("simulated")):
        raise ValueError("Simulated settings cannot be restored on a physical controller")


def migrate_with_backup(
    source: bytes, settings_backup: str, version: str, *, simulated: bool = False,
) -> SettingsMigration:
    """Use a complete, matching target backup in place of synthetic calibration.

    Settings include the controller's own raw EEPROM bytes at every address.
    Matching stored identity is a consistency check, never proof of origin.
    """
    if type(simulated) is not bool:
        raise TypeError("simulated must be a boolean")
    # The current image supplies only identity and the byte comparison. This
    # recovery path never imports settings from a damaged or unknown layout.
    before = ConfigurationImage(source)
    if not isinstance(settings_backup, str) or not settings_backup:
        raise ValueError("Supply a complete settings backup as JSON text")
    document = json.loads(settings_backup, object_pairs_hook=_unique_keys)
    backup = parse_eeprom_backup(document)
    profile = backup.identity.profile
    if profile is None or profile.firmware_version != version:
        raise ValueError("The backup must match the exact supported target firmware version")
    restored = _image(backup.image.raw, "backup")
    if restored.data_format != profile.data_format:
        raise ValueError("The settings format in the backup differs from the target firmware")
    if before.raw[3:0x23] != restored.raw[3:0x23]:
        raise ValueError("The backup serial number, production date or model differs from this controller")
    if not simulated:
        _check_physical_identity(before.raw, document)
    fields = _fields(restored)
    outliers = _outside_editor_limits(restored, fields)
    if outliers and not simulated:
        raise ValueError("Review settings outside editor limits before restoring " + ", ".join(outliers))
    warnings = [
        "The saved backup replaces all 256 current settings bytes, including calibration and spare data.",
        "Check the original controller and target calibration. A matching serial number alone cannot prove origin.",
    ]
    if before.data_format not in (4, 5, 7):
        warnings.append("Current settings format is unsupported. No current tuning values will be used.")
    elif not before.checksum_valid:
        warnings.append("Current settings checksum is invalid. No current tuning values will be used.")
    if outliers:
        warnings.append("The simulated backup contains settings outside editor limits.")
    return SettingsMigration(restored.raw, {
        "origin": "saved-backup",
        "source_format": before.data_format,
        "target_format": restored.data_format,
        "target_version": profile.firmware_version,
        "safe": True,
        "copied": len(fields), "copied_fields": list(fields),
        "defaulted": 0, "defaulted_fields": [],
        "dropped": 0, "dropped_fields": [],
        "changed_bytes": len(before.diff(restored)),
        "outside_editor_limits": outliers,
        "warnings": warnings,
        "source_sha256": before.sha256,
        "template_sha256": backup.sha256,
        "result_sha256": restored.sha256,
        "checksum": f"{restored.stored_checksum:04X}",
    })
