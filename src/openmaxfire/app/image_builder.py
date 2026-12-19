"""Local PIC16F877A file operations. No programmer, session or write grant.

The offline directory is deliberately separate from Service receipts. Callers
supply file contents, never paths to open on a browser server.
"""
from __future__ import annotations

from datetime import datetime, timezone
from itertools import groupby
import json
import os
from pathlib import Path
import secrets
import struct
from zlib import crc32

from .. import service_images as images
from ..configuration import ConfigurationImage
from ..firmware import FirmwareImage
from ..profiles import PROFILES
from .service import plan_replacement, plan_settings, startup_warnings
from .service_files import digest


_FORMATS = {p.firmware_version: p.data_format for p in PROFILES}
_REGIONS = {
    "reset": range(4),
    "application": range(4, 0x1E80),
    "integrity": range(0x1E80, 0x1E84),
    "startup": range(0x1E84, 0x1E88),
    "resident": range(0x1E88, 0x2000),
    "user_ids": range(0x2000, 0x2004),
    "configuration": (0x2007,),
    "eeprom": range(0x2100, 0x2200),
}
_LIMIT = 512 * 1024


def _bytes(value):
    if isinstance(value, str) and value.isascii():
        value = value.encode("ascii")
    if not isinstance(value, bytes) or not 0 < len(value) <= _LIMIT:
        raise ValueError("Choose a nonempty Intel HEX file of at most 512 KiB.")
    return value


def _inspect(raw, fixture):
    summary = dict(kind="unknown", version=None, loader="unknown", loader_valid=False, format=None,
                   checksum_valid=False, patch=None, sha256=digest(raw), fixture=fixture,
                   program_words=0, blockers=[])
    blockers = summary["blockers"]
    try:
        p = FirmwareImage.parse(raw)
        words = p.intel_hex.words
    except ValueError as exc:
        blockers.append(str(exc))
        return summary, None
    summary["program_words"] = len(p.program_words)
    summary["kind"] = "partial" if words else "unknown"
    # The general archive parser accepts comments and repeated identical records.
    # A build input must be unambiguous and must not specify another entry.
    try:
        images.check_records(raw.removeprefix(images.FIXTURE_MARK.rstrip()).lstrip(b"\r\n"), p)
    except ValueError as exc:
        blockers.append(str(exc))
    complete = len(p.program_words) == 8192
    if complete:
        program = struct.pack("<8192H", *(p.program_words[i] for i in range(8192)))
        try:
            summary.update(images.inspect_program(program))
        except ValueError as exc:
            blockers.append(str(exc))
        summary["resident_sha256"] = digest(program[2*0x1E88:])
        summary["kind"] = "program"
        if summary["loader"] == "omf1-h1":
            summary["variant"] = "H1 local derivative (v1.0 protocol)"
        for name in ("reset", "integrity", "startup"):
            summary[name] = [f"{words[i]:04X}" for i in _REGIONS[name]]
    if len(p.eeprom_words) == 256:
        settings = bytes(p.eeprom_words[i] for i in range(256))
        config = ConfigurationImage(settings)
        summary.update(format=settings[2], checksum_valid=config.checksum_valid,
                       eeprom_sha256=digest(settings), checksum=f"{config.stored_checksum:04X}")
    origin = images.fixture_origin(raw, p)
    if origin or summary["patch"]:
        summary.update(fixture=True, provenance=origin or "simulation")
    if not (complete and len(p.user_id_words) == 4 and p.configuration_word is not None
            and len(p.eeprom_words) == 256):
        blockers.append("A full backup needs 8,192 program words, four IDs, configuration and 256 EEPROM bytes.")
        return summary, None
    summary.update(kind="full", configuration=f"{p.configuration_word:04X}",
                   user_ids=[f"{p.user_id_words[i]:04X}" for i in _REGIONS["user_ids"]],
                   device_id=None if p.device_id_word is None else f"{p.device_id_word:04X}")
    if summary["fixture"] and not fixture:
        blockers.append("Reference or simulation image. Select offline fixture mode for file tests only.")
    try:
        images.parse_dump(raw)
    except ValueError as exc:
        blockers.append(str(exc))
        return summary, None
    if not summary["loader_valid"]:
        blockers.append("Unknown reset or loader, or invalid application integrity record.")
    if not summary["version"]:
        blockers.append("Application does not match a verified logical image.")
    elif _FORMATS[summary["version"]] != summary["format"]:
        blockers.append("Stored EEPROM format differs from the verified application.")
    if not summary["checksum_valid"]:
        blockers.append("EEPROM checksum is invalid or zero.")
    if summary["patch"] and summary["loader"] == "stock":
        blockers.append("The simulation patch requires OMF-BL.")
    return summary, p


def _changes(before, after):
    a, b = images.writable_words(before), images.writable_words(after)
    regions = {}
    for name, addresses in _REGIONS.items():
        changed = [i for i in addresses if a[i] != b[i]]
        ranges = []
        for _, run in groupby(enumerate(changed), lambda pair: pair[1] - pair[0]):
            points = [i for _, i in run]
            ranges.append(f"{points[0]:04X}" + (f"–{points[-1]:04X}" if len(points) > 1 else ""))
        regions[name] = dict(total=len(addresses), changed=len(changed), ranges=ranges)
    return regions


def _save_delta(folder, before, after):
    """Keep exact before/after values privately without filling the UI with hex."""
    a, b = images.writable_words(before), images.writable_words(after)
    rows = ["region,word_address_hex,before_hex,after_hex"]
    for region, addresses in _REGIONS.items():
        width = 2 if region == "eeprom" else 4
        rows.extend(f"{region},{i:04X},{a[i]:0{width}X},{b[i]:0{width}X}"
                    for i in addresses if a[i] != b[i])
    return str(_save(folder, "changes.csv", ("\n".join(rows) + "\n").encode("ascii")))


def _check(summary):
    if summary["blockers"]:
        raise ValueError(" ".join(summary["blockers"]))


def _plan(base, source, before, inputs, options, fixture):
    _check(source)
    operation = options.get("operation")
    if operation not in ("firmware", "bootloader", "both", "restore"):
        raise ValueError("Choose firmware, bootloader, both or restore.")
    version = options.get("version") or source["version"]
    loader = options.get("loader") or source["loader"]
    change_app = operation in ("firmware", "both")
    change_loader = operation in ("bootloader", "both")
    if (not isinstance(version, str) or version not in _FORMATS or loader not in images.LOADERS
            or change_app != bool(options.get("version")) or change_loader != bool(options.get("loader"))
            or (operation == "restore") != ("restore" in inputs)):
        raise ValueError("Select only the inputs needed for this operation.")
    migrate = options.get("migrate", True)
    if type(migrate) is not bool:
        raise ValueError("Choose whether to migrate settings.")
    if source["loader"] == "omf1-h1" and operation != "bootloader":
        raise ValueError("Use a loader-only replacement first for the H1 bench derivative.")
    if not change_app:
        saved = inputs.get("restore")
        if saved:
            restored, _ = _inspect(saved, fixture)
            _check(restored)
            version, loader = restored["version"], restored["loader"]
        output, _, report = plan_replacement(base, operation, loader, saved, simulated=fixture)
    else:
        settings = images.split_dump(base)[0]
        converted, mapping = plan_settings(settings, version, simulated=fixture, verified=True)
        report = converted.report
        if not migrate and settings != converted.data:
            raise ValueError("A layout change requires settings migration.")
        if not fixture and not report["safe"] and mapping is None:
            raise ValueError("No verified physical settings migration for this controller.")
        output = images.compose_image(base, version, loader, False, converted.data, simulated=fixture)
        if images.split_dump(output)[0] != converted.data:
            raise ValueError("Composed settings differ from the approved conversion.")
    output = images._encode(images.writable_words(images.parse_dump(output)))
    if fixture:
        output = images.FIXTURE_MARK + output
    target, after = _inspect(output, fixture)
    _check(target)
    if (target["version"], target["loader"]) != (version, loader):
        raise ValueError("Reopened image differs from selected application or bootloader.")
    changes = _changes(before, after)
    protected = {"reset", "configuration", "user_ids"}
    if operation == "bootloader":
        protected.update(("application", "startup", "eeprom"))
    if operation == "firmware":
        protected.add("resident")
    if any(changes[k]["changed"] for k in protected):
        raise ValueError("Plan changed a protected section.")
    logical = images.logical_application(output)
    crc = crc32(struct.pack("<7808H", *logical))
    if loader in images.OMF_LOADERS and target["integrity"] != [
            f"{0x2A00 | b:04X}" for b in crc.to_bytes(4, "little")]:
        raise ValueError("Reopened integrity record failed independent CRC check.")
    warnings = list(report.get("warnings", []))
    warnings.extend(startup_warnings(version, loader))
    warnings.append("J5 can erase and rewrite the entire PIC. A file comparison cannot prove its physical origin.")
    if fixture:
        warnings.insert(0, "Offline fixture only. Never program this file.")
    plan = dict(operation=operation, source=source, target=target, changes=changes, warnings=warnings,
                migration={"values": report.get("values", {}), "retained": report.get("copied_fields", []), "reset": report.get("defaulted_fields", []),
                           "dropped": report.get("dropped_fields", []), "origin": report["origin"]},
                logical_crc32=f"{crc:08X}", fixture=fixture, migrate=migrate,
                inputs={name: digest(raw) for name, raw in inputs.items()})
    plan["preview_id"] = digest(json.dumps(plan, sort_keys=True).encode())
    return plan, output


def _save(folder, name, raw):
    path = folder / name
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    if path.read_bytes() != raw:
        raise OSError("Saved file failed exact readback")
    return path


def _report(folder, result):
    _save(folder, "report.json", (json.dumps(result, sort_keys=True, indent=2)+"\n").encode())
    from .service_files import _sync
    _sync(folder)


class ImageBuilder:
    """File-only API. Source data and comparison receipts never grant device access."""

    def __init__(self, directory: Path):
        self.folder = Path(directory) / "images"

    def run(self, action, **params):
        actions = {"image-inspect", "image-preserve", "image-preview", "image-export", "image-compare"}
        if action not in actions:
            raise ValueError("Unknown image action.")
        inputs = {"source": _bytes(params.pop("source", None))}
        fixture = params.pop("fixture", False)
        if type(fixture) is not bool:
            raise ValueError("Fixture mode must be explicit.")
        if action == "image-compare":
            inputs["readback"] = _bytes(params.pop("readback", None))
        if action in ("image-preview", "image-export"):
            if "restore" in params:
                inputs["restore"] = _bytes(params.pop("restore"))
            allowed = {"operation", "version", "loader", "migrate"}
            if action == "image-export":
                allowed.add("preview_id")
        else:
            allowed = set()
        if params.keys() - allowed:
            raise ValueError("Unexpected image options.")
        if self.folder.is_symlink():
            raise OSError("Unsafe image directory")
        self.folder.mkdir(parents=True, mode=0o700, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        folder = self.folder / f"{stamp}-{action[6:]}-{secrets.token_hex(4)}"
        folder.mkdir(mode=0o700)
        record = dict(action=action, utc=stamp, directory=str(folder), hardware_verified=False,
                      inputs={k: digest(v) for k, v in inputs.items()})
        try:
            # Archive bytes as received, even when validation fails.
            for name, raw in inputs.items():
                _save(folder, name + ".hex.original", raw)
            result = self._run(action, inputs, fixture, params, folder)
        except (OSError, ValueError) as exc:
            _report(folder, {**record, "error": str(exc), "success": False})
            raise
        result.update(record)
        _report(folder, {k: v for k, v in result.items() if k != "hex"})
        return result

    @staticmethod
    def _run(action, inputs, fixture, options, folder):
        base = inputs["source"]
        source, before = _inspect(base, fixture)
        result = dict(source=source, fixture=source["fixture"], sha256=source["sha256"])
        if action == "image-inspect":
            return result
        if action == "image-preserve":
            return dict(result, path=str(folder / "source.hex.original"))
        if action == "image-compare":
            _check(source)
            observed, after = _inspect(inputs["readback"], fixture)
            if after is None:
                _check(observed)
            changes = _changes(before, after)
            warnings = ["Content comparison only. Confirm the read came from a separate hardware session."]
            warnings.extend(observed["blockers"])
            device_match = (before.device_id_word == after.device_id_word
                            if None not in (before.device_id_word, after.device_id_word) else None)
            if device_match is False:
                warnings.append("Silicon ID differs between exports.")
            elif device_match is None:
                warnings.append("Silicon ID is unavailable in one or both files.")
            matched = not any(r["changed"] for r in changes.values()) and device_match is not False
            return dict(result, readback=observed, matches=matched and not observed["blockers"],
                        changes=changes, warnings=warnings, device_id_matches=device_match,
                        delta_path=_save_delta(folder, before, after),
                        program_words_compared=8192, eeprom_bytes_compared=256)
        plan, output = _plan(base, source, before, inputs, options, fixture)
        if action == "image-export":
            if options.get("preview_id") != plan["preview_id"]:
                raise ValueError("Preview the current inputs and choices again before exporting.")
            filename = "fixture.hex.offline" if fixture else "target.hex"
            path = _save(folder, filename, output)
            again, _ = _inspect(path.read_bytes(), fixture)
            if again != plan["target"]:
                raise ValueError("Reopened export failed verification.")
            plan.update(path=str(path), sha256=digest(output), hex=output.decode("ascii"))
        plan["delta_path"] = _save_delta(folder, before, images.parse_dump(output))
        return plan
