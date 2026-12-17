# Auxiliary telemetry and the flue monitor

All three BixCheck releases label 16 flue-monitor bytes. **BixCheck 5.5.01
also builds three log columns from incoming D data.** These explain its
extra TFD, TFE and TFF table entries without requiring those T frames on
the wire. Firmware 2.02 uses a different layout and is outside this mapping.

This review used preserved executables as data, PIC disassembly, offline
emulation and an existing 2.06 recording. It did not run a stove. The
[vendor manual, page 15](../../preservation/original/manuals/1394047.pdf)
explains why exhaustion of fuel or a lean fire can resemble a blocked flue.
None of the bytes establishes the cause of a warning or a safe condition.

## BixCheck labels and firmware sources

In each [vendor executable](../../preservation/original/vendor-packages),
`Bixby115FlueMonitorDescriptions` starts at offset `35C0` in the PE
`.data` section. All 36 records of size `58` hex are identical across
releases. Their concatenated SHA-256 is
`28fd70d907e6cfe6ebd3c098dfe3545428e22aa4779841722c3aabf2773752b8`.
The first 16 records label D bytes, the next 16 provide history addresses,
and the last four supply headings. This table is separate from the usual
`Bixby110TelemetryData` export.

The following references use hexadecimal executable virtual addresses
and PIC program words. The links point to the corresponding listings.

| Pair | D update in BixCheck | History controls | PIC periodic producer through DW call |
| --- | --- | --- | --- |
| 5.0.21 / 2.06 | [410B0F](../../reverse-engineering/bixcheck/5.0.21/telemetry-core.asm#L1299) | [41508C–4151DE](../../reverse-engineering/bixcheck/5.0.21/monitor-core.asm) | [0CF2–0E54](../../reverse-engineering/firmware/2.06/disassembly/Bixby_02060021_PICkit_portable_disassembly.asm) |
| 5.5.00 / 2.70 | [4126A9](../../reverse-engineering/bixcheck/5.5.00/telemetry-core.asm#L1534) | [416D4C–416E9E](../../reverse-engineering/bixcheck/5.5.00/monitor-core.asm) | [0DBD–0F46](../../reverse-engineering/firmware/2.70/disassembly/Bixby_0270_070206_portable_disassembly.asm) |
| 5.5.01 / 2.71 | [41275D](../../reverse-engineering/bixcheck/5.5.01/telemetry-core.asm#L1534) | [41706C–4171BE](../../reverse-engineering/bixcheck/5.5.01/monitor-core.asm#L165) | [0DA6–0F11](../../reverse-engineering/firmware/2.71/disassembly/Bixby_0271_080315_portable_disassembly.asm) |

Each received `DW` line supplies one byte. The table gives periodic RAM
sources unless marked as events, where the numbers identify individual
DW calls. A dot before a digit denotes a bit in the RAM byte.

| DW | Vendor field | 2.06 | 2.70 | 2.71 |
| --- | --- | --- | --- | --- |
| 00 | Warning | A0.7 | 7E.7 | 7E.7 |
| 01 | Detected | A0.6 | 7E.6 | 7E.6 |
| 02 | Shutdown | 30.6 | 30.6 | 30.6 |
| 03 | Warning count | 6D | Constant zero | Constant zero |
| 04 | Overtemp pullback | 50.0 | 50.0 | 50.0 |
| 05 | History index | 62 | 62 | 62 |
| 06 | History maximum | 6B | 6B | 6B |
| 07 | Sample timer | 61 | 61 | Event at 0BA3 from 6E, see log below |
| 08 | Adjustment start | 6C | 6C | 6C |
| 09 | Adjustment end | Event at 16AF | Event at 16E9 | Event at 1733 |
| 0A | Adjustment | Event at 1768 | Event at 17A2 | Event at 17EC |
| 0B | Ramp start | Event at 1C64 | Event at 1CA3 | Event at 1CC8 |
| 0C | Reset countdown | 6E | 6D | 6D |
| 0D | Current level | Unseen | Unseen | Unseen |
| 0E | Target level | Unseen | Unseen | Unseen |
| 0F | Lowtemp timer | 60 | 60 | 60 |

The [decoder](../../src/openmaxfire/flue.py) preserves each vendor label
with a `_raw` suffix. Missing and expired values remain `None`. A zero
in DW03 on 2.70 or 2.71 gives no warning-count information. DW07 on 2.71
has the older display label but the log uses its new meaning. The guide
lists ranges up to 1023 for history maximum and ramp start. The observed
encoding supports one byte each and supplies no proven scale factor.
No producer was identified for DW0D or DW0E. Do not fill those gaps from
other channels. T12 bits 7 and 6 share the sources of DW00 and DW01,
but are sampled separately.

## Three additional 5.5.01 log columns

The [log header](../../reverse-engineering/bixcheck/5.5.01/logging-core.asm)
at `4115F6–41162D` starts at `440BE9` and walks records 31–33 of the
[telemetry table](../../reverse-engineering/bixcheck/5.5.01/data-elements.csv).
The [formatter](../../reverse-engineering/bixcheck/5.5.01/telemetry-core.asm#L2102)
writes unsigned decimal values into the last three cells of the 32-cell
log loop at `4132D5–41331B`. The D buffer starts at object offset `1568`.

| Table entry | Log value | Read instruction | Log cell offset |
| --- | --- | --- | --- |
| TFD Low temp count | DW07 | 41319D reads 156F | 1421 |
| TFE Sample maximum | DW06 | 413207 reads 156E | 1431 |
| TFF Recent sample | Last DW18–DW1F received | 413271 reads 1F6F | 1441 |

The [D handler](../../reverse-engineering/bixcheck/5.5.01/telemetry-core.asm#L1553)
updates offset `1F6F` at `4127E6` only for addresses 18–1F. Arrival order
matters, including repeated writes to the same address. The API retains
the address for inspection and omits an expired sample. A separate PIC
path at `0333–033B` also emits DW1C from RAM 58, so the value alone cannot
identify a thermocouple reading.

On 2.71, the flue calculation at `0B4A–0BA3` accumulates contributions
of `10` hex or `01` in RAM 6E and emits DW07. Treat Low temp count as a
raw byte. Older versions send RAM 61 there. Format 07 alone cannot
distinguish 2.70 from 2.71.

## Why history stays raw

The dialog assigns DW10–17 to **History - warning** and DW18–1F to
**History - no warning**. The event paths at `0A06`, `0AA4` and `0B08`
respectively add the history index to one of these two base addresses.
On 2.71 some DW10–17 updates also carry intermediate counts or zero
(`0B89`, `0B94`).

The periodic paths in 2.06 at `0E27–0E54` and 2.70 at `0F1A–0F46`
add the slot number again. For T slots 10–17 the resulting DW address
is `slot + 0x10 + ((slot - 0x10 + RAM[0x62]) & 7)`, plus eight if
warning and shutdown are both clear. These addresses fall outside the
dialog history range. With index zero and both flags clear, they run
from 28 to 36 in steps of two. Firmware 2.71 skips periodic DW on those
slots at `0F00–0F0A`. See the [emulator matrix](../../reverse-engineering/firmware/emulation/deep/telemetry-slot-matrix.csv).

## Display events and alarm flags

T07 samples display RAM 48 periodically. A separate routine sends T20
when the display changes and RAM C2 is nonzero. T13 reads alarm RAM 4F.
The display can blink or show the heat level, so an LED change alone
cannot establish an alarm transition.

| Evidence | 2.06 | 2.70 | 2.71 |
| --- | --- | --- | --- |
| Change check and T20 send | 0862–0872 | 07DA–07E9 | 07DA–07E9 |
| Door and drawer timer branches | 0C19–0C3C | 0C88–0CAB | 0CDA–0CFD |
| Separate path setting T13 bits 2 and 4 | 1C20–1C2D | 1C4C–1C59 | 1C71–1C7E |

T13 bit 3 is a fire-door warning. The firmware sets it on RD1 high
or when the door timer reaches 180 decimal. Its state can outlast
the physical input. The drawer branch sets bit 4 at 225 decimal ticks.
Another branch sets bits 2 and 4 together when the thermocouple byte
exceeds `FD` and the low-temperature timer exceeds `38` hex. Bit 4 alone
cannot identify an open drawer. Keep physical inputs separate.

## Reproduction and verification limits

The [2.06 recording](../../research/live/2026-08-30-fw206-compatibility/live-qualification/input-matrix-traffic.jsonl)
contains 51 observations of each periodic DW field, including DW08
fixed at `16`, DW0C ranging from `00` to `18`, DW0F ranging from `21` to
`51` and the even DW28–36 group. The 51 T13 values were `02` (43)
and `0A` (8). The 390 T20 events included `12` (16), which never
appeared in T13.

Run `PYTHONPATH=src python -B -m unittest tests.test_flue -v` from the
repository root. The [tests](../../tests/test_flue.py) check the original
executables and run the PIC producers with synthetic RAM, including the
2.71 path from `0AEE` through the DW07 send. These tests establish byte
selection. Live timing, 2.70 and 2.71 event traffic, and a side-by-side
comparison with a real 5.5.01 log remain unverified.
