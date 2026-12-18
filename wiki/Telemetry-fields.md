# Telemetry fields by firmware

**Check the [firmware identity](Serial-protocol.md) first.** On 2.02, `T08` shows panel lights and `T13` is part of a feed timer. On 2.06, 2.70 and 2.71, the same two slots report igniter state and alarms. All slot numbers and masks below are hexadecimal.

## Heat and operating state

| Reading | 2.02 · 04 | 2.06 · 05 and 2.70–2.71 · 07 |
| --- | --- | --- |
| [Operating state](Operating-states.md) | `T0C` | `T09` |
| Current heat | State bits 0–2 during operation. `T0A` repeats those bits. | State bits 0–2 during operation |
| Selected heat | `T0B` | `T14`, also carries other flags |
| Panel lights | `T08` | `T07` periodically, `T20` on changes |
| Door, drawer, fuel selector | `CR02` | `CR02` |
| Thermostat contacts | `CR06` bit 2, fallback `T0C` bit 3 | `CR06` bit 2 |

Ignore bit 7 when reading state. The high digit then gives the phase. `1x` means Cooldown, `2x` Off, `3x` startup, `4x` operating, `5x` ramping and `6x` ash dump. Within `4x`, bit 3 marks thermostat operation. The contact input is separate. See [switch masks](Serial-protocol.md).

Calculate a level with `(byte & 7) + 1`. For example, on 2.06, `T0943` and `T1405` mean running at **4**, selected **6**. On 2.02, `T0c43` and `T0b05` give the same result. Outside `4x`, leave current heat unknown. A selection can remain visible through cooldown.

## Temperatures, fans and feed

A dash means this mapping supplies no established equivalent. “Raw” means retain the count without assigning a physical unit. The two-byte fields list the high byte first.

| Reading | 2.02 · 04 | 2.06, 2.70, 2.71 · 05/07 | Units or calculation |
| --- | --- | --- | --- |
| Control board temperature | T01 | T00 | Signed °C. `15` hex is 21 °C. |
| Thermocouple | T02 | T01 | Uncalibrated points |
| Fan and feed knobs | T03, T04 | T02, T03 | Raw on 04. Later trim % = `raw × 60 / 255 − 30` |
| Exhaust feedback | T06 | T04 | Count. Later display rpm = `count × 24` |
| Exhaust target | — | T18 | Same rpm calculation |
| Exhaust phase | — | T05 | `8 − raw × 0.0264` to one decimal. Physical unit unresolved. |
| Convection fan command | T07 | T06 | Percent commanded. Actual speed can differ. |
| Ash accumulated | T0D + T0E | T0A + T0B | Unsigned count |
| Ash target | — | T0C + T0D | Unsigned count |
| Feed on | T10 + T11 | T0E + T0F | Raw on 04. Later seconds = ticks / 120 |
| Feed off | T12 + T13 | T10 + T11 | Raw on 04. Later seconds = ticks / 120 |
| Feed cycle table | — | T1A + T1B | Ticks / 120 seconds |
| Feed cycle calibration | — | T1C + T1D | Ticks / 120 seconds |
| Fire door timer | — | T16 | Seconds = ticks / 3 |
| Ash drawer timer | — | T17 | Seconds = ticks × 16 / 3 |
| Blocked flue drop limit | — | T19 | Thermocouple points |
| Lean burn drop limit | — | T1E, **2.71 only** | Thermocouple points |

On a confirmed profile, fresh `CR04` and `CR05` can replace missing or expired board temperature and exhaust feedback. The rpm conversion reproduces the vendor display and awaits tachometer verification. Firmware 2.02 handles feed timing differently, including halving a count. Keep its raw words.

**Worked example.** The [cooldown recording](Signals.md) contains `T0e05`, `DW0f20`, `T0f14`. The T bytes form `0x0514`, or 1,300 ticks. That is 10.83 seconds of feed-on time in the controller’s data. The intervening [DW update](Flue-monitor.md) belongs to a separate table. The interval alone cannot prove the feeder was running.

**Time to ash dump** is a calculated estimate on 05/07. It uses a coherent set of ash and feed values, the operating phase and the active fuel bank’s ash increment from the matching saved settings. During ash dump the display reads *Imminent*. A BixCheck display of `00:30` and a log value of `00.50` both represent 30 minutes. Format 04 lacks a comparable target.

## Igniters, alarms and flashing lights

| Field | Meaning |
| --- | --- |
| 2.02 `T09` | Raw igniter status. Initialization can produce `07` without an igniter test. |
| Later `T08` | Mask with `07`. BixCheck labels 0 both failed, 1 right failed, 2 left failed, 7 both good, 3–6 error. |
| Later `T15` | Igniter current reading in raw units |
| Later `T12` | Raw I²C status. Bits 7 and 6 share sources with the flue warning and detection flags. |
| Later `T13` | Alarm byte. Mask `08` indicates a door warning. Mask `10` has several causes. Use `CR02` for current switch positions. |

**2.02 only.** `T08` can alternate between a light pattern and `00`. OpenMaxFire keeps each bit for eight seconds of observed `T08` time by default. A dark blink or a silent connection cannot establish that a fault cleared.

| Mask | Lights | Factory indication |
| --- | --- | --- |
| `01`, `02`, `04` | 1, 2, 3 respectively | Power interrupted, operating temperature missed, overheating |
| `06` | 2 + 3 | Empty hopper or possible blocked flue |
| `08`, `10` | 4, 5 respectively | Firebox door open, ash drawer open |
| `20`, `40`, `80` | 6, 7, 8 respectively | Exhaust fan, fire pot mechanism, feeder wheel |
| `41`, `42`, `43` | 7 + 1, 7 + 2, 7 + 1 + 2 | Left, right or both igniters failed |
| `47` | 7 + 1 + 2 + 3 | Internal or possible igniter electrical fault |

The recorded 2.02 controller confirmed `08`, `10` and `80`. The other serial masks follow the factory light chart and bit positions. Match the whole pattern and check whether it flashes. Startup lights can resemble faults. See [fault lights](Fault-lights.md) for troubleshooting.

## Timing and missing readings

- One pass spans `T00–T15` on 2.02, `T00–T1D` on 2.06 and 2.70, and `T00–T1E` on 2.71. On 2.02 the producer assigns no new value at `T00`, `T05`, `T0F` or `T15`. Keep `T14` raw.
- The 2.06 cooldown recording had a median of about 257 ms between consecutive slots. There is no guaranteed refresh period. The API combines consecutive slots in order. A missing slot, repeated slot, timeout or gap of at least one second breaks the sequence.
- Individual readings expire after 10 seconds by default. A fresh reply elsewhere can keep the connection active. Check `sample_age_seconds` and `stale_fields` in the [Python API](Python-API.md).

## Sources

- [Later slot map and sender evidence](../docs/protocol/telemetry-fields.md) and [2.02 source map](../docs/reverse-engineering/format04-telemetry.md)
- [Display conversions](../docs/reverse-engineering/telemetry-conversions.md) and [ash calculation](../docs/reverse-engineering/ash-estimate.md)
- [Fault masks and recorded patterns](../docs/protocol/faults.md) and [alarm history](../docs/api/fault-model.md)
- [Sample timing and freshness](../docs/api/telemetry.md)

---

[All guides](Home.md)  /  **Signals and diagnostics**  /  Previous • [Read a recording](Signals.md)  /  Next • [Serial messages](Serial-protocol.md)
