# Reading stove telemetry

A controller can be running at **level 4** with **level 6 selected**.
In that situation asking for level 6 requires zero button presses.
Before this correction, the planner would suggest two more presses.

## Try a recording

Run this from the repository root with the package installed, or use the
source tree on Linux or macOS.

```sh
PYTHONPATH=src python examples/replay_telemetry.py
```

The [example](../../examples/replay_telemetry.py) follows four recorded
sessions. It prints changes in identity, state, heat and alarm indications.
No port is opened. The original 2.02 validation recording shows selection 1
while Off, then 2 and 1 during Prefill. No sample between ON and UP
establishes the exact instant of the first change.
In 2.06 cooldown, the selection is 1 and the current operating level is
unknown. The controller eventually reports Off.

For a single final reading, use the capture clock. A recording can contain
hours of controller time even if processing takes less than a second.

```python
from pathlib import Path
from openmaxfire import replay_capture

folder = Path("research/live/2026-08-30-fw206-compatibility/live-qualification")
result = replay_capture(folder / "checksum-valid-cooldown-traffic.jsonl")
view = result.typed_snapshot()
print(view.firmware_version, view.operating_state.label)  # 2.06 Off
print(view.current_heat_level, view.target_heat_level)    # None 1
print(view.sample_age_seconds.get("T14"))
print(result.state.alarm_history)
```

`replay_capture(path, on_snapshot=callback)` calls the callback once per
parsed incoming frame. This also supports
[selectable CSV, JSON and JSONL logging](telemetry-logging.md).
A live `ControllerSession` uses the same monitor for `poll_snapshot()`,
`iter_snapshots()` and telemetry received during other register and EEPROM
reads. Use `session.monitor.typed_snapshot()` to inspect cached data without
requesting any traffic.

## Which level to use

| API field | 2.02 / 04 | 2.06 / 05 and 2.70–2.71 / 07 |
| --- | --- | --- |
| `operating_state` | T0C | T09 |
| `current_heat_level` | T0C in operating family 4 | T09 in operating family 4 |
| `target_heat_level` | T0B | T14 |
| `telemetry.bixcheck_current_heat_level` | Unavailable | Literal T09 display calculation, including non-operating phases |
| `telemetry.flag_mode` | Unavailable | Compatibility alias for the T14 selection |

The level formula is `(byte & 7) + 1`. Outside family 4 the current operating
level is unknown. The state decoder still exposes ramp bits separately.
Selection can be known during Off, Prefill or Ramping. A missing or expired
selection yields `None` and blocks a level plan. A selected level alone
cannot establish combustion or attainment of that level.

`thermostat_open` uses fresh CR06 bit 2, with T0C bit 3 as a format-04
fallback. `thermostat_source` identifies the input. `thermostat_demand`
means a closed contact, including a jumper. The state-family thermostat
flag is independent. The actual response to a call depends on the
[controller revision and configuration](../reverse-engineering/operating-state-machine.md).

## Which samples to trust

- `fresh` reports stream activity. A recent addressed response can coexist
  with an expired temperature, door input or heat selection. Use the typed
  value, which becomes `None` at the configured age limit (default 10 seconds).
- `sample_monotonic_ns`, `sample_age_seconds` and `stale_fields` use wire
  names such as `CR02`, `T0B`, `DW07`, `M` and `I`. The latest raw maps remain
  available even when a reading expires. Monotonic times belong to one
  recording or session. They have no calendar meaning.
- Only exact identity or an explicitly identified session supplies a
  firmware profile. CR08 alone can suggest a shared layout. It cannot
  identify 2.71, authorize control or enable its extra readings. A changed
  identity byte clears accumulated samples, including alarm history.
- A word requires consecutive periodic slots in the correct order.
  A missing, repeated or reversed slot, malformed input, receive timeout
  or gap of at least one second starts a new sequence. This conservative
  cutoff is a host assumption. The median interval between consecutive
  2.06 cooldown slots was about 257 ms. Long pauses and buffering can
  suppress legitimate readings. CR, DW and display updates can interleave.
  `same_sweep(*indices)` checks the sequence and freshness of all inputs.
  There is no controller-supplied sequence number.
- Raw traffic and serial-audit JSONL files are replayable. Decoded
  snapshots and selected-column exports omit original frames. Legacy
  captures without monotonic timing retain order with a zero replay clock.
  When `result.last_monotonic_ns is None`, sample ages cannot establish
  elapsed time. Keep the original recording for fault analysis.

## Original 2.02 controller

The [format-04 firmware trace](../reverse-engineering/format04-telemetry.md)
places board temperature at T01, thermocouple points at T02, exhaust
feedback at T06 and commanded convection percentage at T07.
`format04_firebox_related_raw` remains an alias for the T06 counter.
It carries no door position information. T0D/E is the ash accumulator.
`format04_feed_on_raw` and `format04_feed_off_raw` preserve the T10/11
and T12/13 words without assigning the later timing units.

Across all exact profiles, the board temperature and exhaust feedback
use fresh periodic data first. When those expire, CR04 and CR05 can
supply fresh values from the same firmware locations. Check
`telemetry.board_temperature_source` and `telemetry.exhaust_fan_source`.
The API leaves RPM unset on 2.02. On later profiles the historical
`exhaust_phase_microseconds` field preserves the original numeric
conversion for compatibility. Use `bixcheck_exhaust_phase` for the
one-decimal display and the raw count for research. Its physical unit
is unresolved.

## Measurements and remaining evidence

| Reading | What the library can establish | What still needs verification |
| --- | --- | --- |
| Heat | The [firmware sender tests](../../tests/test_telemetry.py) exercise all 64 current/selected combinations per image | Compare the panel, T09 or T0C and T14 or T0B during a real level change, ramp and thermostat setback |
| Temperature, trims and timers | [Display formulas and manual units](../reverse-engineering/telemetry-conversions.md), normalized board temperature and exact legacy display variants | Physical calibration, timer accuracy and exhaust phase units |
| Ash | [Vendor estimate](../reverse-engineering/ash-estimate.md) from a coherent later-format sweep and matching configuration | Compare a BixCheck screen or log and actual timing under load |
| Flue | [Raw D fields and 5.5.01 log columns](../reverse-engineering/auxiliary-telemetry.md), profile-specific limits | History interpretation, DW0D/E producers and live 2.70/2.71 traffic |
| Alarms | [Recent indications](fault-model.md) and raw T13, separate from instantaneous inputs | Ambiguous flags, panel correlations and further naturally occurring captures |
| Other | Raw status payloads, thermocouple points and igniter current counts | General M/I semantics and calibrated sensor units |

The high-level control executor remains restricted to the simulator.
A simulated step now needs a new selection sample showing the expected
one-level change before another step can be attempted. Firmware flashing
and physical control qualification are separate work.
