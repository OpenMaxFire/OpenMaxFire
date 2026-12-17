# Recording telemetry

Use `TelemetryRecorder.available_fields()` to build a field picker. The
catalog includes optional, profile-specific and raw columns. Selection
does not guarantee that a controller supplies a value. For a recorded
session, `replay_capture(path).to_dict()` exports the final view, alarm
history, frame counts, malformed lines and any incomplete trailing bytes.

`TelemetryRecorder` writes selected fields from each `StoveSnapshot` to a text stream you supply. This example uses the in-memory simulator and saves two rows.

```python
from openmaxfire import ControllerSession, TelemetryRecorder

fields = TelemetryRecorder.DEFAULT_FIELDS + (
    "telemetry_bytes.T00",
    "sample_age_seconds.T00",
)
with ControllerSession.simulated("fw271-format07") as stove:
    with open("telemetry.csv", "x", encoding="utf-8", newline="") as stream:
        with TelemetryRecorder(stream, fields=fields) as log:
            log.record(stove.poll_snapshot())
            log.pause()
            log.record(stove.poll_snapshot())  # Poll continues, row skipped.
            log.resume()
            log.record(stove.poll_snapshot())
```

## Selecting fields

The defaults include observation time, profile, firmware, data format, freshness, operating phase, heat levels, measurements and alarm information. Passing `fields` selects exactly those columns in order. Use a nonempty list or tuple of unique names from `StoveSnapshot.to_dict()`. The recorder checks field names and format before writing. A valid address can be absent from a snapshot.

| Selection | Recorded value |
| --- | --- |
| `operating_state.phase`, `telemetry.board_temperature_c` | One decoded field |
| `alarms`, `flue_log_fields` | A whole section |
| `controller_registers.CR08`, `telemetry_bytes.T00`, `diagnostic_bytes.DW06` | Raw byte as two uppercase hex digits |
| `status_payloads.M`, `status_payloads.I` | Status text |
| `sample_age_seconds.T00`, `sample_monotonic_ns.CR08` | Per-source age or monotonic timestamp |
| `telemetry_sweeps.T00` | Sweep identifier |

Use uppercase, two-digit hex addresses. Raw bytes can outlive their decoded readings. Check `stale_fields` or the source's age before treating a value as current. A fresh snapshot can contain older samples.

## Output and lifetime

- `format="csv"` is the default. The first row contains column names. Missing values produce empty cells. Objects and arrays use compact JSON inside each cell.
- `format="json"` writes an array. Use a context manager or call `close()` to finish it, even if no samples were recorded.
- `format="jsonl"` writes one object per line. Both JSON formats preserve dotted names as keys and use `null` for missing values.

`record(snapshot)` flushes each written row and returns `True`. While `log.paused` is true it returns `False` and skips the row. Resuming only affects future calls. Closing the recorder leaves the stream open.

For protocol replay, keep the original serial capture. Selected rows omit the frame sequence that `replay_capture()` needs.
