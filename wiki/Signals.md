# Read the stove’s signals

**Read the operating state and selected heat together.** A MaxFire can be running at level 4 with level 6 selected. It can also report a selection while Off, when there is no current heat level to show.

## One recording, three views

**Replay · MaxFire 110/115 controller family · 2.06, format 05.** On August 30, 2026, a controller cooled down after a start with no fuel and disconnected igniters. The table uses readings from the beginning and end of the recording. The panel and [BixCheck](BixCheck.md) columns reconstruct what those readings mean. There was no simultaneous video or BixCheck screen capture.

| Evidence | During cooldown | At the end |
| --- | --- | --- |
| Recorded state and selection | `T09=10`, `T14=80` | `T09=20`, `T14=80` |
| Panel display byte | `T07=00`, no LEDs indicated | `T07=00`, no LEDs indicated |
| BixCheck 5.0.21 display logic | Cooldown, current 1, target 1 | Off, current 1, target 1 |
| OpenMaxFire | Cooldown, current unknown, selected 1 | Off, current unknown, selected 1 |
| Exhaust speed feedback | `T04=55`, displayed as 2,040 rpm | `T04=00`, 0 rpm |

BixCheck calculates the current number from the low three state bits even outside normal operation. OpenMaxFire reports a running level only during operation. The fan reading fell to zero about 14 seconds after the first Off sample. A gap in the recording hides the exact transition time.

## Replay it yourself

With [OpenMaxFire](OpenMaxFire.md) installed, run this from the repository root. Replay reads a file and opens no serial port.

```sh
python -m openmaxfire replay research/live/2026-08-30-fw206-compatibility/live-qualification/checksum-valid-cooldown-traffic.jsonl
```

The [Python API](Python-API.md) gives the same final reading on the recording’s clock.

```python
from pathlib import Path
from openmaxfire import replay_capture

folder = Path("research/live/2026-08-30-fw206-compatibility/live-qualification")
recording = replay_capture(folder / "checksum-valid-cooldown-traffic.jsonl")
view = recording.typed_snapshot()
print(view.firmware_version, view.operating_state.label,
      view.current_heat_level, view.target_heat_level)
# 2.06 Off None 1
```

`None` means no usable value. Check `view.stale_fields` when an expected reading is absent. The API keeps raw history even when the current reading expires.

## Find a signal

| Question | Start here |
| --- | --- |
| What does a line like `CR0202` mean? | [Serial protocol and identity](Serial-protocol.md) |
| Which byte reports heat, fans, temperature or fuel delivery? | [Telemetry fields by firmware](Telemetry-fields.md) |
| Is a light flashing, or is that a heat level? | [Fault lights](Fault-lights.md) and [operating states](Operating-states.md) |
| What does a `DW` line mean? | [Flue monitor and history](Flue-monitor.md) |
| Did a button request take effect? | [Commands and confirmation](Commands.md) |
| Which checks can I evaluate from a recording? | [Checkout](Checkout.md) and [logging](Logging.md) |

## Sources

- [2.06 session conditions and timing](../research/live/2026-08-30-fw206-compatibility/live-qualification/README.md)
- [Original serial traffic, about 17 MB](../research/live/2026-08-30-fw206-compatibility/live-qualification/checksum-valid-cooldown-traffic.jsonl)
- [Recovered BixCheck display calculations](../docs/protocol/telemetry-fields.md)
- [Replay, level selection and sample age](../docs/api/telemetry.md)

---

[All guides](Home.md)  /  **Signals and diagnostics**  /  Next • [Telemetry fields](Telemetry-fields.md)
