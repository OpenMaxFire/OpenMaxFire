"""Durable local service backup. Only the capturing session can use its grant."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import tempfile

from ..backup import build_eeprom_backup, parse_eeprom_backup
from ..client import StoveIdentity
from ..profiles import PROFILES
from .. import service_images as images


def digest(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def _encode(document: dict) -> bytes:
    return (json.dumps(document, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def _sync(folder: Path):
    if os.name == "posix":
        fd = os.open(folder, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _new(path: Path, data: bytes):
    with path.open("xb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def profile_settings(raw, version, simulated):
    # Record the expected profile from an exact application hash. Do not
    # claim the programmer observed a live controller response or baud rate.
    profile = next((p for p in PROFILES if p.firmware_version == version), None)
    if profile is None:
        return None
    identity = StoveIdentity(0, profile.data_format, profile.firmware_major, profile.firmware_minor,
                             profile.reserved, profile.version_readback)
    document = build_eeprom_backup(identity, dict(enumerate(raw)),
                                   port="SIM/PICkit" if simulated else "J5/PICkit 3",
                                   baudrate=profile.baudrates[0])
    document["evidence_boundary"] = (
        "Simulated controller." if simulated else "Full PICkit read."
    ) + " Register values and UART speed describe the matched firmware profile, not live UART observations."
    return document


@dataclass(frozen=True)
class Capture:
    path: Path
    manifest: bytes
    image: bytes | None
    program: bytes | None = None
    settings: bytes | None = None

    @property
    def kind(self):
        return "full" if self.image is not None else "program" if self.program is not None else "settings"

    def validate(self):
        """Check every original file against the in-memory receipt, even if a manifest was replaced."""
        if self.path.is_symlink() or not self.path.is_dir():
            raise ValueError("The backup folder is missing or changed. Back up again.")
        expected = json.loads(self.manifest)["files"]
        for name, expected_hash in {**expected, "manifest.json": digest(self.manifest)}.items():
            path = self.path / name
            if (path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024
                    or digest(path.read_bytes()) != expected_hash):
                raise ValueError(f"Backup file {name} is missing or changed. Back up again.")

    @contextmanager
    def progress(self):
        """Keep acknowledgements in order, without blocking the wire on a sync per row."""
        with (self.path / "j3-blocks.jsonl").open("xb") as out:
            def record(count, total):
                row = {"utc": datetime.now(timezone.utc).isoformat(), "ack": count, "total": total}
                out.write((json.dumps(row) + "\n").encode())
                if count % 32 == 0:
                    out.flush()
            try:
                yield record
            finally:
                out.flush()
                os.fsync(out.fileno())

    def archive_hex(self, role: str, data: bytes) -> str:
        """Save planned and observed bytes separately, even on mismatch."""
        if role not in ("planned", "observed"):
            raise ValueError("Unexpected programming artifact")
        file = self.path / f"{role}-{secrets.token_hex(6)}.hex"
        _new(file, data)
        _sync(self.path)
        if file.read_bytes() != data:
            raise OSError("Programming artifact failed readback")
        return file.name

    def journal(self, event: str, details: dict):
        record = {"utc": datetime.now(timezone.utc).isoformat(), "event": event, **details}
        _new(self.path / f"{event}-{secrets.token_hex(6)}.json", _encode(record))
        _sync(self.path)


def capture(directory: Path, *, simulated: bool, image: bytes | None = None,
            settings: dict | None = None, program: bytes | None = None) -> Capture:
    stamp = datetime.now(timezone.utc)
    files = {}
    info = {}
    if image is not None:
        if program is not None or settings is not None:
            raise ValueError("A full capture must come from one controller image.")
        info = images.inspect_dump(image)
        raw, loader = images.split_dump(image)
        files.update({"controller.hex": image, "loader.hex": loader, "settings.bin": raw,
                      "application.hex": images.application_hex(images.program_bytes(image))})
        settings = profile_settings(raw, info["version"], simulated)
    elif program is not None:
        info = images.inspect_program(program)
        if info["loader"] != "omf11":
            raise ValueError("Only OMF-BL v1.1 supports J3 program backup.")
        files.update({"program.hex": images.program_hex(program),
                      "application.hex": images.application_hex(program),
                      "loader.hex": images.loader_hex(program)})
    elif settings is None:
        raise ValueError("Cannot back up an empty controller.")
    if settings is not None:
        backup = parse_eeprom_backup(settings)
        if image is not None and files["settings.bin"] != backup.image.raw:
            raise ValueError("The saved settings differ from the controller dump.")
        files["settings.json"] = _encode(backup.to_dict())
        files["settings.bin"] = backup.image.raw
    manifest = _encode({
        "schema": "openmaxfire.service.backup.v1", "created_utc": stamp.isoformat(),
        "simulated": simulated, "complete": image is not None, "controller": info,
        "capture": "full" if image is not None else "program" if program is not None else "settings",
        "program_sha256": digest(program) if program is not None else None,
        "files": {name: digest(data) for name, data in files.items()},
        "notice": "Private controller archive. loader.hex alone is incomplete. Keep all files together.",
    })
    folder = directory.resolve() / "backups"
    folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    path = Path(tempfile.mkdtemp(prefix=stamp.strftime("%Y%m%d-%H%M%S-"), dir=folder))
    for name, content in files.items():
        _new(path / name, content)
    _new(path / "manifest.json", manifest)
    _sync(path)
    _sync(folder)
    _sync(folder.parent)
    receipt = Capture(path, manifest, image, program, files.get("settings.bin"))
    receipt.validate()
    return receipt
