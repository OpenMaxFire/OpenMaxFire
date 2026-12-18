"""Configuration actions shared by the application and command line.

Only an explicit simulator apply reaches the library's guarded executor.
The caller supplies the backup directory. Imported documents are always text.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import uuid4

from ..backup import EepromBackup, load_eeprom_backup, parse_eeprom_backup
from ..calibration import calculate_fuel_preset, calibration_choices
from ..checkout import checkout_host
from ..configuration import (
    ConfigurationField, ConfigurationImage, ConfigurationIssue, ConfigurationValidation,
    configuration_schema, plan_checksum_repair, plan_configuration_restore, plan_configuration_update,
    plan_saved_recovery, preflight_configuration_restore,
)
from ..configuration_report import (
    compare_configuration_report, format_configuration_report, parse_configuration_report,
)
from ..configuration_runner import execute_configuration_plan
from ..individualization import preview_quickcal, quickcal_settings
from ..profiles import ControllerProfile
from ..session import ControllerSession


_PARAMS = {
    "settings": {"checksum_review", "source_sha256", "apply"},
    "backup": set(),
    "edit": {"edits", "apply", "source_sha256"},
    "restore": {"document", "recover", "apply", "source_sha256"},
    "report": {"text"},
    "calibration": {
        "model", "altitude", "fuel_a", "fuel_b", "fan_curve", "feed_wheel",
        "production_date", "serial_number", "bank", "apply", "source_sha256",
    },
}


def _choices(profile: ControllerProfile) -> dict[str, list[str]]:
    return {k: list(labels) for k, labels in calibration_choices(profile).items()}


_HINTS = {
    "fan": "Exhaust fan adjustment for this heat level. 100% uses the baseline speed.",
    "feed": "Feed rate adjustment for this heat level. 100% uses the baseline rate.",
    "ash_increment": "Added to the ash counter on each feed cycle. Reaching the target starts an ash dump.",
    "startup_feed": "Feed adjustment during startup.",
    "startup_fan": "Exhaust fan adjustment during startup.",
    "startup_time_percent": "Scales one part of startup. 100% uses its default duration.",
    "igniter_time_percent": "Scales igniter duration. The controller also considers other conditions.",
    "ash_dump_time_percent": "Scales part of the dump cycle. 100% uses its default duration.",
    "ash_dump_fan": "Exhaust fan adjustment during the dump cycle.",
    "ash_dump_feed": "Feed adjustment during the dump cycle.",
    "ash_dump_heat_level": "0 keeps the current heat level during an ash dump.",
    "ash_dump_target_percent": "A smaller percentage shortens the interval between dumps.",
    "thermostat_heat_level": "Heat setting for thermostat operation. Separate from the selected heat level.",
    "convection_tc_25_percent": "Thermocouple reading at 25% convection fan output.",
    "convection_tc_100_percent": "Thermocouple reading at full convection fan output.",
    "lean_burn_threshold_percent": "Threshold for lean burn detection.",
    "lean_burn_fan_percent": "Signed fan correction during lean burn.",
    "lean_burn_feed_percent": "Signed feed correction during lean burn.",
    "ratio_ash_trimpot_mode": "Select ratio and ash trim instead of separate fan and feed trims.",
    "disable_auto_restart": "Yes disables automatic restart for this fuel bank.",
}


def _help(field: ConfigurationField, image: ConfigurationImage) -> tuple[str, str]:
    if not field.name.startswith(("fuel_a.", "fuel_b.")):
        return "", field.evidence
    if image.data_format == 4:
        return "raw", "The controller uses this byte. BixCheck adjustment units are unknown for 2.02."
    if not field.writable:
        return "raw", "Stored byte only. The paired BixCheck calculator skips this value."
    key = field.name.split(".")[1]
    unit = "points" if key.startswith("convection_tc") else "level" if key.endswith("heat_level") else "%"
    if key == "ash_increment":
        unit = "counts/feed"
    if field.mask:
        unit = ""
    return unit, _HINTS[key]


def _field_changes(current: ConfigurationImage, target: ConfigurationImage) -> list[dict]:
    changes = []
    for field in configuration_schema(current.data_format).fields:
        before, after = field.decode(current.raw), field.decode(target.raw)
        if before != after:
            unit, _ = _help(field, current)
            changes.append({"name": field.name, "before": before, "after": after, "unit": unit})
    return changes


def _describe(field: ConfigurationField, image: ConfigurationImage, valid: bool) -> dict:
    # Show application limits alongside the original field metadata. TC limits
    # permit editing both points together. The library checks the final pair.
    minimum, maximum = field.minimum, field.maximum
    constraint = None
    if field.name.endswith(".ash_dump_target_percent"):
        maximum = 100
    if field.name.endswith((".convection_tc_25_percent", ".convection_tc_100_percent")):
        if field.name.endswith("_25_percent"):
            maximum = 130
        else:
            minimum = 40
        constraint = "The 100% point must be at least 40 above the 25% point."
    unit, description = _help(field, image)
    group = field.name.partition(".")[0]
    return {
        "name": field.name,
        "unit": unit,
        "description": description,
        "bank": {"fuel_a": "A", "fuel_b": "B"}.get(group),
        "address": f"A{field.address:02X}",
        "kind": field.kind.value,
        "value": field.decode(image.raw),
        "raw": image.raw[field.address:field.address + field.length].hex().upper(),
        "mask": field.mask,
        "minimum": minimum,
        "maximum": maximum,
        "constraint": constraint,
        "schema_minimum": field.minimum,
        "schema_maximum": field.maximum,
        "editable": valid and field.writable,
        "evidence": field.evidence,
    }


def _settings(image: ConfigurationImage, profile: ControllerProfile) -> dict:
    validation = image.validate(profile)
    unsupported = any(i.code == "unsupported_format" for i in validation.issues)
    # An invalid A02 must never cause us to label bytes using the wrong layout.
    fields = []
    if image.data_format == profile.data_format:
        schema = configuration_schema(profile.data_format)
        fields = [
            _describe(field, image, validation.valid)
            for field in sorted(schema.fields, key=lambda f: (f.address, f.mask))
        ]
    return {
        "fields": fields,
        "sha256": image.sha256,
        "image_format": f"{image.data_format:02X}",
        "validation": validation.to_dict(),
        "checksum": {
            "stored": f"{image.stored_checksum:04X}",
            "calculated": None if unsupported else f"{image.calculated_checksum:04X}",
            "valid": not unsupported and image.checksum_valid,
        },
        "bixcheck_version": checkout_host(profile) if profile.data_format != 4 else None,
        "calibration_choices": _choices(profile) if validation.valid and profile.data_format != 4 else None,
    }


def _backup_from_text(document: str) -> EepromBackup:
    # Match the file loader's rejection of duplicate names at every level,
    # including names with escaped characters. No temporary input file.
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("duplicate JSON key in EEPROM backup")
        return result

    if not isinstance(document, str):
        raise ValueError("document must be the full EEPROM backup as JSON text")
    try:
        return parse_eeprom_backup(json.loads(document, object_pairs_hook=unique))
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("invalid EEPROM backup JSON") from exc


def _change(
    session: ControllerSession, action: str, params: dict, directory: Path,
    current: ConfigurationImage | None = None,
) -> dict:
    apply = params.get("apply", False)
    recover = params.get("recover", False)
    if type(apply) is not bool or type(recover) is not bool:
        raise ValueError("apply and recover must be booleans")
    if apply and not session.simulated_backend:
        raise PermissionError("Settings changes are simulator-only. Hardware writes are disabled.")

    profile = session.profile
    if action == "edit":
        edits = params.get("edits")
        if not isinstance(edits, dict) or not edits or not all(isinstance(k, str) for k in edits):
            raise ValueError("edits must be a nonempty object of named configuration fields")
    elif action == "restore":
        backup = _backup_from_text(params.get("document"))

    if current is None:
        current = session.read_configuration_image()
    if "source_sha256" in params and params["source_sha256"] != current.sha256:
        raise ValueError("Configuration changed since preview. Read the settings again.")
    plan = None
    if action == "edit":
        plan = plan_configuration_update(current, edits, profile)
        review = current.validate(profile)
    elif action == "settings":
        plan = plan_checksum_repair(current, profile)
        review = plan.target.validate(profile)
    elif recover:
        # Recovery has different rules from restore. A known partial edit may
        # have a stale checksum and must match the original change record.
        try:
            plan = plan_saved_recovery(current, backup, profile)
        except ValueError as exc:
            review = ConfigurationValidation((ConfigurationIssue("recovery_conflict", str(exc)),))
        else:
            review = plan.target.validate(profile)
    else:
        review = preflight_configuration_restore(current, backup, profile)
        if review.valid:
            plan = plan_configuration_restore(current, backup, profile)

    execution = None
    saved = None
    if apply and plan is not None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = directory / f"before-{plan.intent}-{stamp}-{uuid4().hex}.json"
        execution = execute_configuration_plan(session, plan, authorize=True, backup_path=path)
        if execution.backup_path is not None:
            # Include the saved recovery record, even on interrupted execution.
            # Browser clients can download it without supplying a path.
            try:
                captured = load_eeprom_backup(path)
                if captured.sha256 == current.sha256 and captured.identity == session.identity:
                    saved = captured.to_dict()
            except (OSError, ValueError):
                # Preserve the execution receipt even if the file disappeared.
                pass
    return {
        "loaded_backup": _settings(backup.image, profile) if action == "restore" else None,
        "source_sha256": current.sha256,
        "field_changes": _field_changes(current, plan.target) if plan is not None else [],
        "preflight": review.to_dict(),
        "plan": plan.to_dict() if plan is not None else None,
        "execution": execution.to_dict() if execution is not None else None,
        "backup_document": saved,
        "applied": execution is not None and execution.verified,
    }


def _report(image: ConfigurationImage, profile: ControllerProfile, params: dict) -> dict:
    text = format_configuration_report(image, profile, run_date=datetime.now())
    supplied = params.get("text")
    if supplied is not None and not isinstance(supplied, str):
        raise ValueError("text must be a BixCheck report")
    report = parse_configuration_report(text if supplied is None else supplied, profile=profile)
    differences = compare_configuration_report(report, image, profile)
    return {
        "text": text,
        "report": report.to_dict(),
        "compared": supplied is not None,
        "differences": {name: list(pair) for name, pair in differences.items()},
    }


def _rehearse_initialization(image: ConfigurationImage, profile: ControllerProfile, preview) -> dict:
    """Rehearse the known Format steps on a discarded image, never a restore target.

    Preserve bytes outside the documented 5.0.21 controls. For the 5.5 builds
    start with zeroes, restoring only the format marker before editing.
    """
    scratch = image
    if preview.format_impact.full_zero_pass:
        raw = bytearray(256)
        raw[2] = image.data_format
        scratch = ConfigurationImage.from_bytes(raw).with_checksum()
    identity = preview.individualization
    scratch = scratch.with_edits({
        "model_name": identity.model_name,
        "serial_number": identity.serial_number,
        "production_date": identity.production_date,
    }, allow_identity=True)
    scratch = scratch.with_edits({**preview.fuel_a.values, **preview.fuel_b.values})
    return {
        "disposable": True,
        "validation": scratch.validate(profile).to_dict(),
        "checksum": f"{scratch.stored_checksum:04X}",
        "changed_bytes": len(image.diff(scratch)),
        "field_changes": _field_changes(image, scratch),
    }


def _calibration(image: ConfigurationImage, profile: ControllerProfile, params: dict, *, simulated: bool) -> dict:
    selection = quickcal_settings(
        model=params.get("model", 0), altitude=params.get("altitude", 0),
        fuel_a=params.get("fuel_a", 0), fuel_b=params.get("fuel_b", 4),
        fan_curve=params.get("fan_curve"),
    )
    preview = preview_quickcal(
        image, profile, selection,
        production_date=params.get("production_date"), serial_number=params.get("serial_number"),
    )
    # QuickCal always uses the regular wheel. The standalone calculator also
    # exposes the archived secondary coefficients as a synthetic preview.
    result = {"choices": _choices(profile), "quickcal": preview.to_dict()}
    if simulated and preview.individualization is not None and not params.get("feed_wheel"):
        result["rehearsal"] = _rehearse_initialization(image, profile, preview)
    for form in (preview.fuel_a, preview.fuel_b):
        selected = replace(form.selection, feed_wheel=params.get("feed_wheel", 0))
        if selected != form.selection:
            form = calculate_fuel_preset(image, profile, form.bank, selected)
        result[f"fuel_{form.bank.lower()}"] = form.to_dict()
    return result


def handle(session: ControllerSession, action: str, params: dict, directory: Path) -> dict:
    """Run a settings workflow and return JSON data. All mutations require apply=true."""
    if not isinstance(action, str) or action not in _PARAMS:
        raise ValueError(f"Unknown settings action {action!r}")
    if not isinstance(params, dict) or not params.keys() <= _PARAMS[action]:
        raise ValueError(f"Unexpected parameters for {action}")
    profile = session.profile
    if action == "settings" and params:
        if params.get("checksum_review") is not True:
            raise ValueError("Only an explicit checksum review accepts parameters")
        result = _change(session, action, params, directory)
    elif action == "backup":
        result = {"document": session.configuration_backup_document()}
    elif action in ("edit", "restore"):
        result = _change(session, action, params, directory)
    else:
        if action in ("report", "calibration") and profile.data_format == 4:
            raise ValueError("Firmware 2.02 has no paired BixCheck report or calibration calculator.")
        bank = params.get("bank")
        if action == "calibration":
            if bank is None:
                if {"apply", "bank", "source_sha256"} & params.keys():
                    raise ValueError("Choose Fuel A, Fuel B or both for a calibration plan")
            elif bank not in ("A", "B", "both"):
                raise ValueError("bank must be A, B or both")
            elif params.get("feed_wheel") or params.get("serial_number") or params.get("production_date"):
                raise ValueError("Identity and experimental wheel selections are preview only")
            elif params.get("apply") and not session.simulated_backend:
                raise PermissionError("Calibration is simulator-only. Hardware writes are disabled.")
        image = session.read_configuration_image()
        if action == "settings":
            result = _settings(image, profile)
        elif action == "report":
            result = _report(image, profile, params)
        else:
            result = _calibration(image, profile, params, simulated=session.simulated_backend)
            if bank is not None:
                # Combine named adjustments only. Keep the protected identity and
                # spare bytes intact and let the existing executor verify readback.
                edits = {}
                for selected in ("AB" if bank == "both" else bank):
                    edits.update(result[f"fuel_{selected.lower()}"]["values"])
                change = {"edits": edits, "apply": params.get("apply", False),
                          "source_sha256": params.get("source_sha256", image.sha256)}
                result.update(_change(session, "edit", change, directory, current=image))
                result["bank"] = bank
    return {
        "action": action,
        "profile_key": profile.key,
        "simulated": session.simulated_backend,
        "firmware_version": profile.firmware_version,
        "data_format": f"{profile.data_format:02X}",
        **result,
    }
