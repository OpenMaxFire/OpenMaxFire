"""Review selected-column telemetry exports locally, independent of raw serial replay."""

from __future__ import annotations

import csv
from datetime import datetime
from io import StringIO
import json
from statistics import fmean

POINT_LIMIT = 1_024
_IGNORE = {"observed_utc", "profile_key", "firmware_version", "data_format", "Date", "Time"}
_HEX = ("controller_registers.", "telemetry_bytes.", "diagnostic_bytes.")


def _object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Repeated field in log record")
    return obj


def _rows(text: str, fmt: str):
    if fmt == "CSV":
        reader = csv.reader(StringIO(text, newline=""), strict=True, skipinitialspace=True)
        try:
            header = [field.strip() for field in next(reader)]
            # Some legacy tools add a trailing delimiter to every row.
            if header[-1:] == [""]:
                header.pop()
            if not header or len(set(header)) != len(header) or "" in header:
                raise ValueError("Expected a unique name for each CSV column")
            for row in reader:
                if not row:
                    continue
                if len(row) == len(header) + 1 and row[-1] == "":
                    row.pop()
                if len(row) != len(header):
                    raise ValueError(f"CSV row {reader.line_num} does not match the column count")
                yield dict(zip(header, row))
        except csv.Error as exc:
            raise ValueError(f"Invalid CSV near line {reader.line_num}") from exc
    else:
        rows = (json.loads(text, object_pairs_hook=_object) if fmt == "JSON" else
                (json.loads(line, object_pairs_hook=_object) for line in StringIO(text) if line.strip()))
        for row in rows:
            if not isinstance(row, dict) or not row:
                raise ValueError("Expected one object per log row")
            if "event" in row and "schema" in row:
                raise ValueError("Use Replay to open a raw traffic file")
            yield row


def _number(key, value):
    if key in _IGNORE or value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, str) and value in ("True", "False"):
        return int(value == "True")
    try:
        n = int(value, 16) if key.startswith(_HEX) and isinstance(value, str) else float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    # Keep the plot's arithmetic finite even for an unrelated, malformed file.
    return n if abs(n) <= 1e30 else None


def _timestamp(record):
    try:
        stamp = datetime.fromisoformat(record.get("observed_utc"))
        return stamp.timestamp() * 1000 if stamp.tzinfo is not None else None
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def review_log(text: str, field: str | None = None) -> dict:
    """Calculate statistics on all rows, returning a bounded time or row series."""
    if not isinstance(text, str) or not (text := text.removeprefix("\ufeff").strip()):
        raise ValueError("Choose a CSV, JSON or JSONL log with readings")
    if field is not None and (not isinstance(field, str) or not field):
        raise ValueError("Choose a column name")
    fmt = {"[": "JSON", "{": "JSONL"}.get(text[0], "CSV")
    fields = []
    measures = set()
    series = []
    for record in _rows(text, fmt):
        if len(series) >= 500_000:
            raise ValueError("Choose a log with at most 500,000 rows")
        if not fields:
            fields = list(record)
            fields_set = set(fields)
            if len(fields) > 4096 or any(not k.strip() or len(k) > 256 for k in fields):
                raise ValueError("Expected a telemetry export with named columns")
        elif record.keys() != fields_set:
            raise ValueError(f"Log row {len(series) + 1} does not match the first row")
        for k in record.keys() - measures:
            if _number(k, record[k]) is not None:
                measures.add(k)
        if field is None:
            field = next((k for k in ("telemetry.board_temperature_c", "current_heat_level",
                                      "telemetry.thermocouple_points", "Temp C", "TC Points", *fields)
                          if k in measures), None)
        series.append((_timestamp(record), _number(field, record.get(field)) if field else None))
    if not series or not measures:
        raise ValueError("No numeric readings to plot in this log")
    if field not in measures:
        raise ValueError(f"No numeric readings for {field!r}")
    values = [value for _, value in series if value is not None]
    rows = len(series)
    indices = ([i * (rows - 1) // (POINT_LIMIT - 1) for i in range(POINT_LIMIT)]
               if rows > POINT_LIMIT else range(rows))
    points = [{"index": i + 1, "time": series[i][0], "value": series[i][1]} for i in indices]
    return {
        "format": fmt, "rows": rows, "fields": fields, "field": field,
        "measures": [k for k in fields if k in measures],
        "sampled": rows > POINT_LIMIT, "points": points,
        "summary": {"minimum": min(values), "maximum": max(values), "average": fmean(values),
                    "count": len(values)},
    }
