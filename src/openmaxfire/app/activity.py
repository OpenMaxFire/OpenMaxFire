"""Bounded, local activity history shared by the three app interfaces.

Only explicitly selected fields enter the log. Never serialize requests, replies,
serial numbers, paths, settings, authorization values or exception messages.
The service backup journal remains the authoritative record of a write.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import re
import stat
import threading
import time
from uuid import uuid4

from .._version import __version__
from ..control import ControlOutcome
from ..j3_service import J3TransferError
from ..programmer import IpecmdFailure


_LIMIT = 2 * 1024 * 1024
_LOCK = threading.Lock()
_LOG = logging.getLogger(__name__)
_ACTIONS = frozenset("""
    image-inspect image-preserve image-preview image-export image-compare
    info ports audit disconnect connect demo control check-patch status read diagnostics
    replay log checkout settings backup restore edit report calibration
    service-open service-info service-dependencies service-backup service-detect service-plan service-enter service-flash
""".split())
_CHOICES = {
    "mode": ("disconnected", "serial", "pickit", "loader", "sim", "unknown"),
    "operation": ("firmware", "bootloader", "image", "both", "restore"),
    "route": ("j3", "j5"),
    "loader": ("stock", "omf1", "omf11", "unknown"),
    "kind": ("full", "settings", "program"),
    "command": ("on", "off", "up", "down", "heat"),
    "control_result": tuple(outcome.value for outcome in ControlOutcome),
    "log": ("status", "start", "pause", "resume", "stop", "fields", "review", "export"),
    "checkout": ("list", "read", "manual", "simulate", "report", "reset", "prepare", "practice",
                 "automatic", "print"),
}
_VERIFICATION = (
    "verified", "program_readback_verified", "independent_readback_verified", "verification_pending",
    "separate_settings_conversion", "applied",
)
_COUNTS = (
    "words", "blocks", "program_words_compared", "settings_bytes_verified", "settings_fields_written",
    "eeprom_blocks", "eeprom_bytes", "rows",
)


def _append(directory: Path, record: dict) -> None:
    """One line per write. Rotate only the three fixed files owned by the app."""
    data = (json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n").encode()
    folder = directory / "logs"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    if folder.is_symlink():
        raise OSError("Unsafe activity log directory")
    folder.mkdir(exist_ok=True, mode=0o700)
    current, last, oldest = (folder / name for name in
                             ("activity.jsonl", "activity.1.jsonl", "activity.2.jsonl"))
    if current.is_symlink():
        raise OSError("Unsafe activity log file")
    if current.exists() and current.stat().st_size + len(data) > _LIMIT:
        if last.exists():
            last.replace(oldest)
        current.replace(last)
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(current, flags, 0o600), "ab", buffering=0) as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise OSError("Unsafe activity log file")
        if os.name == "posix" and info.st_mode & 0o077:
            os.fchmod(handle.fileno(), 0o600)
        if handle.write(data) != len(data):
            raise OSError("Incomplete activity log entry")
        if record["action"].startswith("service-") and record["action"] != "service-info":
            os.fsync(handle.fileno())


def _choice(record, key, value, *, field=None):
    if type(value) is str and value in _CHOICES[key]:
        record[field or key] = value


def _version(record, field, value):
    if type(value) is str and re.fullmatch(r"(?:[0-9]{1,3}\.[0-9]{1,3}|custom)", value):
        record[field] = value


def _plan(record, source):
    _choice(record, "operation", source.get("operation"))
    _choice(record, "route", source.get("route"))
    _choice(record, "loader", source.get("loader"), field="target_loader")
    _version(record, "target_version", source.get("version"))
    for key in ("patch", "update_format", "allowed"):
        if type(source.get(key)) is bool:
            record[key] = source[key]


class Activity:
    """Record a single serialized Workspace.run call, including validation failures."""

    def __init__(self, directory, action, params, service):
        self.directory = directory
        self.start = time.monotonic_ns()
        if type(action) is not str or action not in _ACTIONS:
            action = "unknown"
        self.event = e = {"action": action, "app_version": __version__, "id": uuid4().hex}
        _choice(e, "mode", service.mode)
        _version(e, "version", service.version)
        _choice(e, "loader", service.loader)
        if service.mode == "pickit":
            e["power_5v"] = service.power_5v
        if action == "service-open":
            _choice(e, "mode", params.get("mode"), field="requested_mode")
            if params.get("mode") == "pickit":
                e["requested_power_5v"] = params.get("power_5v") is True
        elif action == "service-backup":
            _choice(e, "kind", params.get("kind"), field="requested_backup")
        elif action == "service-plan":
            _plan(e, params)
        elif action == "service-flash" and service.plan is not None:
            _plan(e, service.plan.summary)
        elif action == "control":
            _choice(e, "command", params.get("command"))
        elif action in ("log", "checkout"):
            _choice(e, action, params.get("operation" if action == "log" else "mode"), field="operation")
        if type(params.get("apply")) is bool:
            e["apply"] = params["apply"]
        if action in ("service-plan", "service-flash"):
            self._link_backup(service)

    def _link_backup(self, service):
        # A short digest lets the user match this operation to manifest.json
        # without revealing the path or controller's identity.
        receipt = service.receipt
        if receipt is not None and str(receipt.path) == service.path:
            self.event["manifest_id"] = sha256(receipt.manifest).hexdigest()[:16]
            self.event["backup_kind"] = receipt.kind
            if receipt.program is not None:
                self.event["settings_paired"] = receipt.settings is not None
                if self.event["action"] == "service-backup":
                    self.event["program_words_compared"] = len(receipt.program) // 2

    def _save(self, outcome):
        record = {**self.event, "utc": datetime.now(timezone.utc).isoformat(), "outcome": outcome}
        if outcome != "started":
            record["duration_ms"] = (time.monotonic_ns() - self.start) // 1_000_000
        try:
            with _LOCK:
                _append(self.directory, record)
        except OSError:
            # Never turn a verified write into a retry, or hide the original failure.
            _LOG.warning("Activity log unavailable. Check the workspace permissions and free disk space.")

    def __enter__(self):
        if self.event["action"].startswith("service-"):
            self._save("started")
        return self

    def result(self, service, response):
        e = self.event
        _choice(e, "mode", service.mode, field="result_mode")
        _version(e, "result_version", service.version)
        _choice(e, "loader", service.loader, field="result_loader")
        action = e["action"]
        if action == "service-open" and service.mode == "pickit":
            e["result_power_5v"] = service.power_5v
        if action == "service-dependencies":
            e["ipecmd_found"] = response["pickit"]["found"]
        if action == "control":
            _choice(e, "control_result", (response.get("result") or {}).get("outcome"))
            if "plan" in response:
                e["allowed"] = response["plan"]["executable"]
        if action == "service-plan":
            _plan(e, response.get("plan") or {})
        if action == "service-backup":
            self._link_backup(service)
            _choice(e, "kind", service.backup_kind, field="backup_kind")
        data = response
        if action in ("service-flash", "service-detect", "service-backup"):
            data = {**response, **(response.get("result") or {})}
        for key in _VERIFICATION:
            if type(data.get(key)) is bool:
                e[key] = data[key]
        for key in _COUNTS:
            if type(data.get(key)) is int and 0 <= data[key] <= 2**31:
                e[key] = data[key]

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self._save("blocked" if self.event.get("allowed") is False else "completed")
        else:
            self.event["error_type"] = exc_type.__name__
            failure = IpecmdFailure.from_exception(exc)
            if failure and failure.action in ("read", "program") and type(failure.code) is int:
                self.event["ipecmd_operation"] = failure.action
                self.event["ipecmd_exit"] = failure.code
                self.event["ipecmd_category"] = failure.category
            transfer = exc if isinstance(exc, J3TransferError) else exc.__cause__
            if isinstance(transfer, J3TransferError):
                self.event["blocks_acknowledged"] = transfer.acknowledged
                if re.fullmatch(r"starting|BEGIN|COMMIT|exit|post-commit readback|word 0x[0-9A-F]{4}", transfer.step):
                    self.event["step"] = transfer.step
            self._save("rejected" if not failure and isinstance(exc, (ValueError, PermissionError)) else "failed")
