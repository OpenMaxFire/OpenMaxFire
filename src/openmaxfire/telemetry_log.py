"""Selected-column exports for typed snapshots. No transport or polling."""

from __future__ import annotations

import csv
import json
import re
from collections.abc import Sequence
from dataclasses import fields, is_dataclass
from typing import Literal, TextIO, get_args, get_type_hints

from .models import StoveSnapshot


def _snapshot_fields() -> set[str]:
    # Optional sections can be absent for an entire recording. Validate against
    # the model, independently of the first controller or sample encountered.
    names = set()
    for name, annotation in get_type_hints(StoveSnapshot).items():
        names.add(name)
        for model in (annotation, *get_args(annotation)):
            if is_dataclass(model):
                names.update(f"{name}.{field.name}" for field in fields(model))
    return names


_FIELDS = _snapshot_fields()
_SAMPLE_KEY = r"(?:CR|T|DW)[0-9A-F]{2}|[MI]"
_MAP_KEYS = {
    "controller_registers": r"CR[0-9A-F]{2}",
    "telemetry_bytes": r"T[0-9A-F]{2}",
    "diagnostic_bytes": r"DW[0-9A-F]{2}",
    "telemetry_sweeps": r"T[0-9A-F]{2}",
    "status_payloads": r"[MI]",
    "sample_age_seconds": _SAMPLE_KEY,
    "sample_monotonic_ns": _SAMPLE_KEY,
}


def _validate_field(name: str) -> None:
    if isinstance(name, str):
        if name in _FIELDS:
            return
        root, _, key = name.partition(".")
        if root in _MAP_KEYS and re.fullmatch(_MAP_KEYS[root], key):
            return
    raise ValueError(f"unknown telemetry field: {name!r}")


class TelemetryRecorder:
    """Write one selected row per accepted snapshot to a caller-owned text stream."""

    DEFAULT_FIELDS = (
        "observed_utc", "profile_key", "firmware_version", "data_format",
        "fresh", "age_seconds", "stale_fields", "operating_state.phase",
        "current_heat_level", "target_heat_level", "telemetry.board_temperature_c",
        "telemetry.thermocouple_points", "telemetry.exhaust_fan_rpm",
        "alarms.raw", "alarms.fault_code",
    )

    def __init__(
        self,
        stream: TextIO,
        *,
        fields: Sequence[str] | None = None,
        format: Literal["csv", "json", "jsonl"] = "csv",
    ):
        if format not in ("csv", "json", "jsonl"):
            raise ValueError("format must be csv, json or jsonl")
        if fields is None:
            fields = self.DEFAULT_FIELDS
        if not isinstance(fields, Sequence) or isinstance(fields, (str, bytes)) or not fields:
            raise ValueError("fields must be a nonempty ordered sequence of field names")
        self._fields = tuple(fields)
        for name in self._fields:
            _validate_field(name)
        if len(set(self._fields)) != len(self._fields):
            raise ValueError("duplicate telemetry fields")

        self._stream = stream
        self._format = format
        self._paused = False
        self._closed = False
        self._first = True
        self._csv = csv.writer(stream) if format == "csv" else None
        if self._csv is not None:
            self._csv.writerow(self._fields)
        elif format == "json":
            stream.write("[")

    @property
    def fields(self) -> tuple[str, ...]:
        return self._fields

    @property
    def paused(self) -> bool:
        return self._paused

    def _ensure_open(self) -> None:
        if self._closed:
            raise ValueError("telemetry recorder is closed")

    def pause(self) -> None:
        self._ensure_open()
        self._paused = True

    def resume(self) -> None:
        self._ensure_open()
        self._paused = False

    def record(self, snapshot: StoveSnapshot) -> bool:
        """Return False while paused. Missing fields stay in their original columns."""
        self._ensure_open()
        if not isinstance(snapshot, StoveSnapshot):
            raise TypeError("record requires a StoveSnapshot")
        if self._paused:
            return False
        source = snapshot.to_dict()
        row = {}
        for name in self._fields:
            root, _, key = name.partition(".")
            value = source[root]
            if key and value is not None:
                value = value.get(key)
            row[name] = value

        if self._csv is not None:
            self._csv.writerow(
                json.dumps(v, separators=(",", ":"), allow_nan=False)
                if isinstance(v, (dict, list, tuple)) else v
                for v in row.values()
            )
        else:
            text = json.dumps(row, separators=(",", ":"), allow_nan=False)
            if self._format == "jsonl":
                self._stream.write(text + "\n")
            else:
                self._stream.write(("" if self._first else ",") + text)
                self._first = False
        self._stream.flush()
        return True

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            if self._format == "json":
                self._stream.write("]\n")
            self._stream.flush()

    def __enter__(self) -> TelemetryRecorder:
        self._ensure_open()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
