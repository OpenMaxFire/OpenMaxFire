# Flue monitor and DW history

A `DW` line carries one auxiliary reading from the stove. For example, `DW0816` means address `08` received `16` hex, or 22 decimal. Keep these bytes separate from [T telemetry](Telemetry-fields.md). A warning alone cannot distinguish a blocked flue from a lean fire or an empty hopper.

This map covers **MaxFire 2.06, 2.70 and 2.71** with their paired [BixCheck](BixCheck.md) 5.x releases. The labels come from the programs and the sources from firmware analysis. A 2.06 recording confirms many periodic values. Keep 2.02 D traffic raw because its layout differs.

## Find a reading

| Address after DW | BixCheck label | Interpretation |
| --- | --- | --- |
| 00, 01, 02 | Warning, detected, shutdown | Separate flags. `T12` bits 7 and 6 sample the first two sources at different times. |
| 03 | Warning count | 2.06 supplies a count. Both 2.7x releases always send zero here. |
| 04 | Overtemperature pullback | Raw flag |
| 05, 06 | History index, maximum | One byte each. The maximum has no proven scale factor. |
| 07 | Sample timer | Timer on 2.06 and 2.70. On 2.71 this is an event reporting the low temperature count. |
| 08, 09, 0A | Adjustment start, end, adjustment | 08 is periodic. 09 and 0A arrive on events. |
| 0B, 0C | Ramp start, reset countdown | Event and periodic value respectively |
| 0D, 0E | Current and target levels | No sender found. Read [heat from T slots](Telemetry-fields.md) instead. |
| 0F | Low temperature timer | Raw timer byte |
| 10–17, 18–1F | History with warning, history without warning | Vendor display groups. Some addresses also carry other data. |

## Why a log has more columns than the wire

BixCheck **5.5.01 with 2.71** calculates three log columns from D data. Searching the wire for literal `TFD`, `TFE` or `TFF` messages will miss them.

| Log column | Source |
| --- | --- |
| TFD · Low temp count | DW07 |
| TFE · Sample maximum | DW06 |
| TFF · Recent sample | The most recently received DW18–DW1F byte, including repeats |

For example, after `DW1f70` followed by `DW186e`, the recent sample is `6e` (110 decimal). Arrival order decides. `DW1C` has another source on 2.71, so a recent sample has no guaranteed temperature unit.

On 2.06 and 2.70 a periodic calculation can produce addresses outside the history groups. A recorded 2.06 session included even addresses `28` through `36` hex. Preserve those addresses. On 2.71 some `10–17` updates carry intermediate counts. Missing or expired values stay unknown.

For an actual warning, use the [fault-light guide](Fault-lights.md). For an offline example, follow the [recorded J3 exchange](Serial-protocol.md) or [replay a log](Logging.md).

## Sources

- [BixCheck labels, firmware branches and history addressing](../docs/reverse-engineering/auxiliary-telemetry.md)
- [2.06 hardware session](../research/live/2026-08-30-fw206-compatibility/live-qualification/README.md)
- [Flue decoder](../src/openmaxfire/flue.py) and [verification tests](../tests/test_flue.py)

---

[All guides](Home.md)  /  **Signals and diagnostics**  /  Previous • [Factory Checkout](Checkout.md)  /  [Back to the index](Home.md#browse-the-guides)
