"""Selected-column exports for typed snapshots. No transport or polling."""

from __future__ import annotations

import csv
import json
from collections.abc import Sequence
from dataclasses import fields, is_dataclass
from functools import cache
from typing import Literal, TextIO, get_args, get_type_hints

from .ash import AshEstimate
from .models import StoveSnapshot


@cache
def _snapshot_fields() -> frozenset[str]:
    # Optional sections can be absent for an entire recording. Validate against
    # the model, independently of the first controller or sample encountered.
    names = {"ash_estimate.log_value", "ash_estimate.seconds", "ash_estimate.status",
             "telemetry.feed_cycle_ticks"}
    for name, annotation in get_type_hints(StoveSnapshot).items():
        names.add(name)
        for model in (annotation, *get_args(annotation)):
            if is_dataclass(model):
                names.update(f"{name}.{field.name}" for field in fields(model))
    sample_keys = {"M", "I"}
    names.update(f"status_payloads.{key}" for key in sample_keys)
    for root, prefix in (
        ("controller_registers", "CR"),
        ("telemetry_bytes", "T"),
        ("diagnostic_bytes", "DW"),
        ("telemetry_sweeps", "T"),
    ):
        for index in range(256):
            key = f"{prefix}{index:02X}"
            names.add(f"{root}.{key}")
            sample_keys.add(key)
    for root in ("sample_age_seconds", "sample_monotonic_ns"):
        names.update(f"{root}.{key}" for key in sample_keys)
    return frozenset(names)


class TelemetryRecorder:
    """Write one selected row per accepted snapshot to a caller-owned text stream."""

    DEFAULT_FIELDS = (
        "observed_utc", "profile_key", "firmware_version", "data_format",
        "fresh", "age_seconds", "stale_fields", "operating_state.phase",
        "current_heat_level", "target_heat_level", "telemetry.board_temperature_c",
        "telemetry.thermocouple_points", "telemetry.exhaust_fan_rpm",
        "alarms.raw", "alarms.fault_code",
    )

    @classmethod
    def available_fields(cls) -> tuple[str, ...]:
        """All selectable names in sorted order, including optional and raw fields.

        A name is selectable even when a particular profile never emits a value.
        """
        return tuple(sorted(_snapshot_fields()))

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
            if not isinstance(name, str) or name not in _snapshot_fields():
                raise ValueError(f"unknown telemetry field: {name!r}")
        if len(set(self._fields)) != len(self._fields):
            raise ValueError("duplicate telemetry fields")

        self._stream = stream
        self._format = format
        self._paused = False
        self._closed = False
        self._first = True
        # A Windows text stream may translate LF to CRLF. Supplying CRLF to
        # such a stream produces CRCRLF and an extra empty row on readback.
        self._csv = csv.writer(stream, lineterminator="\n") if format == "csv" else None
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

    def record(self, snapshot: StoveSnapshot, *, ash_estimate: AshEstimate | None = None) -> bool:
        """Return False while paused. Missing fields stay in their original columns."""
        self._ensure_open()
        if not isinstance(snapshot, StoveSnapshot):
            raise TypeError("record requires a StoveSnapshot")
        if self._paused:
            return False
        if ash_estimate is not None and not isinstance(ash_estimate, AshEstimate):
            raise TypeError("ash_estimate must be an AshEstimate")
        source = snapshot.to_dict()
        # Virtual BixCheck channels. An estimate requires the same stove's
        # validated configuration. Leave it blank if the caller has none.
        source["ash_estimate"] = ash_estimate.to_dict() if ash_estimate is not None else None
        t = snapshot.telemetry
        row = {}
        for name in self._fields:
            if name == "telemetry.feed_cycle_ticks":
                row[name] = (
                    t.feed_on_ticks + t.feed_off_ticks
                    if t.feed_cycle_seconds is not None and t.feed_on_ticks is not None
                    and t.feed_off_ticks is not None else None
                )
                continue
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
