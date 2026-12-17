"""Read-only configuration-backup artifacts."""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Mapping

from ._version import __version__
from .client import StoveIdentity
from .configuration import ConfigurationImage


BACKUP_SCHEMA = "openmaxfire.eeprom-backup.v1"


def _diagnostics(
    identity: StoveIdentity, image: ConfigurationImage, *, legacy_padding: bool = False
) -> dict[str, object]:
    def _fixed_ascii(raw: bytes) -> str:
        if legacy_padding:
            # Old v1 captures escaped FF padding before stripping it.
            return raw.decode("ascii", errors="backslashreplace").rstrip("\0\xff ")
        return raw.rstrip(b"\0\xff ").decode("ascii", errors="backslashreplace")

    try:
        calculated_checksum = image.calculated_checksum
    except ValueError:
        calculated_checksum = None

    return {
        "individualization": {
            "data_format": f"{image.data_format:02X}",
            "controller_and_eeprom_format_match": image.data_format == identity.data_format,
            "serial_number": _fixed_ascii(image.raw[0x03:0x0B]),
            "production_date": _fixed_ascii(image.raw[0x0B:0x13]),
            "model_name": _fixed_ascii(image.raw[0x13:0x23]),
        },
        "checksum": {
            "stored": f"{image.stored_checksum:04X}",
            "calculated": (
                f"{calculated_checksum:04X}" if calculated_checksum is not None else None
            ),
            "matches": (
                image.stored_checksum == calculated_checksum
                if calculated_checksum is not None
                else None
            ),
        },
    }


def build_eeprom_backup(
    identity: StoveIdentity,
    values: Mapping[int, int],
    *,
    port: str,
    baudrate: int,
    created_utc: str | None = None,
) -> dict[str, object]:
    """Build a complete, lossless A00-AFF backup with checksum diagnostics."""

    image = ConfigurationImage.from_mapping(values)
    return {
        "schema": BACKUP_SCHEMA,
        "created_utc": created_utc or datetime.now(timezone.utc).isoformat(),
        "openmaxfire_version": __version__,
        "connection": {"port": port, "baudrate": baudrate},
        "controller_identity": identity.to_dict(),
        **_diagnostics(identity, image),
        "eeprom": {f"A{address:02X}": f"{value:02X}" for address, value in enumerate(image.raw)},
        "raw_hex": image.raw.hex().upper(),
        "raw_sha256": image.sha256,
        "evidence_boundary": (
            "Read-only artifact from statically reconstructed protocol; physical J3 behavior "
            "and this controller's values require live validation."
        ),
    }


def _check_metadata(name: str, actual: object, expected: object) -> None:
    """Compare JSON values without Python treating 1 as True or 0 as False."""

    if isinstance(expected, dict) and isinstance(actual, dict) and actual.keys() == expected.keys():
        for key, value in expected.items():
            _check_metadata(f"{name}.{key}", actual[key], value)
        return
    if type(actual) is not type(expected) or actual != expected:
        raise ValueError(f"inconsistent backup metadata in {name}")


def _read_identity(document: dict[str, object]) -> StoveIdentity:
    source = document.get("controller_identity")
    if not isinstance(source, dict) or not isinstance(source.get("registers"), dict):
        raise ValueError("backup requires controller_identity.registers")
    values = []
    for key in ("CR00", "CR08", "CR0B", "CR0C", "CR0D", "CR0E"):
        value = source["registers"].get(key)
        if not isinstance(value, str) or not re.fullmatch("[0-9A-F]{2}", value):
            raise ValueError(f"invalid controller_identity register {key}")
        values.append(int(value, 16))
    identity = StoveIdentity(*values)
    expected = identity.to_dict()
    # The earliest preserved format-04 capture predates profile recognition.
    # Preserve that historical decision while deriving today's profile from CR bytes.
    version = document["openmaxfire_version"]
    if version == "0.2.0" and expected["profile_key"] == "fw202-format04":
        expected.pop("profile_key")
        expected["recognized_static_pairing"] = False
    if version in ("0.2.0", "0.9.0", "0.10.0") and "support" not in source:
        expected.pop("support")
    _check_metadata("controller_identity", source, expected)
    return identity


def _validate_document(document: dict[str, object]) -> tuple[StoveIdentity, ConfigurationImage]:
    if document.get("schema") != BACKUP_SCHEMA:
        raise ValueError("unknown EEPROM backup schema")
    for key in ("created_utc", "openmaxfire_version", "evidence_boundary"):
        if not isinstance(document.get(key), str) or not document[key].strip():
            raise ValueError(f"missing or invalid backup {key}")
    try:
        created = datetime.fromisoformat(document["created_utc"])
    except ValueError as exc:
        raise ValueError("invalid backup created_utc") from exc
    if created.utcoffset() != timedelta(0):
        raise ValueError("backup created_utc must be a UTC timestamp")
    connection = document.get("connection")
    if not isinstance(connection, dict):
        raise ValueError("missing backup connection")
    port, baud = connection.get("port"), connection.get("baudrate")
    if not isinstance(port, str) or not port.strip() or type(baud) is not int or baud <= 0:
        raise ValueError("invalid backup connection")
    identity = _read_identity(document)
    if "raw_hex" not in document or "eeprom" not in document:
        raise ValueError("a complete backup requires both raw_hex and the addressed eeprom map")
    raw = ConfigurationImage._backup_bytes(document)
    image = ConfigurationImage(
        raw, source_profile_key=identity.profile.key if identity.profile else None,
        source_identity_unsupported=identity.profile is None,
    )
    for key, expected in _diagnostics(identity, image).items():
        if (key == "individualization" and "raw_sha256" not in document
                and document.get(key) != expected):
            expected = _diagnostics(identity, image, legacy_padding=True)[key]
        _check_metadata(key, document.get(key), expected)
    return identity, image


@dataclass(frozen=True, slots=True, init=False)
class EepromBackup:
    """An internally consistent v1 capture. Its controller checksum may be bad."""

    identity: StoveIdentity
    image: ConfigurationImage
    _json: str = field(repr=False)

    def __init__(self, document: Mapping[str, object]):
        if not isinstance(document, Mapping):
            raise ValueError("expected an EEPROM backup object")
        # Retain an immutable copy, including historical annotations and metadata.
        try:
            encoded = json.dumps(dict(document), sort_keys=True, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("backup must contain JSON data") from exc
        identity, image = _validate_document(json.loads(encoded))
        object.__setattr__(self, "identity", identity)
        object.__setattr__(self, "image", image)
        object.__setattr__(self, "_json", encoded)

    @property
    def sha256(self) -> str:
        """Digest of the 256 original bytes, including any uncovered tail."""

        return self.image.sha256

    def to_dict(self) -> dict[str, object]:
        """Return an independent copy of the complete original document."""

        return json.loads(self._json)


def parse_eeprom_backup(document: Mapping[str, object]) -> EepromBackup:
    """Validate both byte representations, controller identity and derived metadata."""

    return EepromBackup(document)


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key in EEPROM backup: {key!r}")
        result[key] = value
    return result


def load_eeprom_backup(path: str | Path) -> EepromBackup:
    """Read a UTF-8 JSON backup, rejecting duplicate keys at every depth."""

    with Path(path).open(encoding="utf-8") as stream:
        return parse_eeprom_backup(json.load(stream, object_pairs_hook=_unique_keys))


def _sync_directory(directory: Path) -> None:
    if os.name == "posix":
        fd = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def save_json_document(
    document: Mapping[str, object],
    path: str | Path,
    *,
    overwrite: bool = False,
) -> Path:
    """Publish a synced JSON file atomically. Default to exclusive creation."""

    if type(overwrite) is not bool:
        raise ValueError("overwrite must be a boolean")
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".openmaxfire-", dir=destination.parent)
    moved = False
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(dict(document), stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(temporary, destination)
            moved = True
        elif os.name == "nt":
            # Windows rename rejects an existing destination.
            os.rename(temporary, destination)
            moved = True
        else:
            # Atomic no-clobber publication, including a competing writer or symlink.
            os.link(temporary, destination)
    finally:
        if not moved:
            Path(temporary).unlink(missing_ok=True)
    _sync_directory(destination.parent)
    return destination
