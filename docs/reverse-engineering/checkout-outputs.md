# BixCheck Checkout output tests

This static review follows the [factory report numbers](../bixcheck/checkout-tests.md).
It covers the [preserved BixCheck builds](../../reverse-engineering/bixcheck/README.md)
[5.0.21](../../reverse-engineering/bixcheck/5.0.21/checkout-core.asm),
[5.5.00](../../reverse-engineering/bixcheck/5.5.00/checkout-core.asm) and
[5.5.01](../../reverse-engineering/bixcheck/5.5.01/checkout-core.asm).
Addresses are hexadecimal Windows virtual addresses unless marked PIC. For
the outer dialog and iterative reader omitted from the focused excerpts,
use `objdump -d -C -Mintel` on the matching hash-verified package member.
No hardware tests were performed. A vendor checkbox cannot establish
physical motion, airflow or a safe stop.

## Interactive tests 9, 10 and 15–24

The dialog dispatches by report number minus four. The action, read and
analysis jump tables are at `403087`, `403282` and `403357` in all three
builds. The normal path in `Bixby110Checkout` (5.5.x `4072B8–4074D8`,
5.0.21 action calls `40732D` and `407372`) does the following.

1. Wait 10 ms, suppress telemetry with `CW0200`, wait 10 ms, write the
   bit-reversed row number to CW04 as an LED progress marker, wait 10 ms
   and present the prompt.
2. Call the action helper **twice**, each time followed by a 10 ms wait
   and a response collection. There is a further 10 ms wait between the
   first collection and second action. The repeat is unconditional.
3. Wait for operator input. **No** unchecks the row and advances. **Yes**
   checks the row, calls the read helper, waits 10 ms, collects a response
   and runs the analyzer (`407445–4074CB`). No fixed operator deadline
   appears in this path.

| Test | Action per call | Evidence after Yes | Action or analyzer address |
| --- | --- | --- | --- |
| 9 LEDs on | `CW04FF` | Operator sees all lit | `4030EC` |
| 10 LEDs off | `CW0400` | Operator sees all dark. Analyzer then writes **`CW04FF`** | `403256`, `403622–403646` |
| 15 Plate motor running | `CW0500` | Reads CR03 but applies no predicate. Operator confirms motion | `403246`, `4032BF`, `4033A0` |
| 16 Plate motor stopped | No output action | CR02 bit 0 and CR03 bit 1 must both be clear | `4032E4`, `403722–40375C`, `40382B` |
| 17 Plates in burn position | No output action | Operator confirms position | Interactive default branch |
| 18 Air pump on | `CW0600` | CR03 bit 2 set preserves Yes. Mismatch clears it | `40308E`, `40355C` |
| 19 Air pump off | `CW0700` | CR03 bit 2 clear preserves Yes. Mismatch clears it | `403232`, `40367A` |
| 20–23 Convection fan | `CW0819`, `CW0832`, `CW084B`, `CW0864` | Operator confirms each setting | `403219`, `403200`, `4031E7`, `4031CE` |
| 24 Convection fan off | `CW0800` | Operator confirms off | `4031BA` |

The convection values encode 25, 50, 75 and 100 for C08 greater than 3.
For C08 at most 3 the sender uses bytes 01 through 04. The dialog stores
C08 at offset `9A8` (5.0.21 `406A38–406A49`, 5.5.x `406AC8–406AD9`).
CR03 bit 2 reflects a software pump flag. It cannot verify pump operation.

### Plate cycle

The PIC CW05 routine drives RB5 (CR03 bit 1) and clears it on the return
path. The dialog has no separate plate stop write. The [bounded emulator
pass](emulator-deep-pass.md) could not establish completion time. Preserve
the separate stopped and position checks. See the [register map](../protocol/register-map.md)
and [read dependencies](../../reverse-engineering/firmware/emulation/deep/cr-handler-dependencies.csv).

| PIC word addresses | CW05 call | Routine | RB5 set | Final clear | Return |
| --- | --- | --- | --- | --- | --- |
| [2.02](../../reverse-engineering/firmware/2.02/disassembly/Bixby_0202_260827_PICkit_portable_disassembly.asm) | 10FD | 0F86 | 0FC8 | 0FE3 | 0FF3 |
| [2.06](../../reverse-engineering/firmware/2.06/disassembly/Bixby_02060021_PICkit_portable_disassembly.asm) | 1090 | 0F17 | 0F60 | 0F82 | 0F92 |
| [2.70](../../reverse-engineering/firmware/2.70/disassembly/Bixby_0270_070206_portable_disassembly.asm) | 1198 | 1018 | 106D | 1093 | 10A3 |
| [2.71](../../reverse-engineering/firmware/2.71/disassembly/Bixby_0271_080315_portable_disassembly.asm) | 116E | 1000 | 1055 | 107F | 108F |

## Automatic exhaust tests 38–40

The sender dispatch at `403862` uses the report number minus 38. The
outer loop runs the following sequence (5.5.x `406E7A–407063`, 5.0.21
action, read and analysis calls `406EE3`, `406FA1` and `406FCE`).

1. Resume telemetry with `CW0300`, wait 10 ms, send `CW0200`, wait three
   times for 10 ms, repeat `CW0200` and wait 10 ms.
2. Send the row action **once**, wait 10 ms, write the bit-reversed row
   number to CW04, wait 10 ms, collect a response and wait 10 ms.
3. Run the result reader, wait 10 ms, collect again and call the analyzer.

| Test | Action | 5.0.21 raw C05 | 5.5.x raw C05 | Sender |
| --- | --- | --- | --- | --- |
| 38 Full | `CW0980` | ≥120 | ≥120 | `4038E6` |
| 39 Half | `CW0940` | 56–72 inclusive | 56–72 inclusive | `403915` |
| 40 Off | `CW0900` | 0–3 | 0 | `40391C` |

**5.0.21** runs 90, 120 and 30 batches respectively, then tests the final
cached C05 (`403EF8`, `403F23`, `403F40`, comparators `403C8B`, `403D8E`,
`403DB5`). Each batch drains up to 20 pending responses, then performs
five repetitions of a 50 ms wait and CR05 request. A trailing loop writes
`CW0200`, waits 10 ms, collects, waits 10 ms and collects again. It repeats
up to four attempts until the second collection returns register number
05 or a stop intervenes (`403950–403B32`). Nominal delays total
270–330 ms per batch.

**5.5.00 and 5.5.01** start each batch with `CW0200`, a 10 ms wait and a
drain. Each of five CR05 requests is followed by a wait, a drain and a
second wait. The respective wait pairs in milliseconds are 50/10, 60/20,
70/30, 80/40 and 90/50 (`403950–403A21`). Each drain repeats until
`CollectResponse` returns zero. Only the final cached C05
contributes to that batch's verdict. The display multiplies it by 24.
The comparator uses the raw byte (`403C5A–403CDD`).

Each row starts unchecked. **51 consecutive passing batches** check the
row. A miss resets the streak. The loop ends after at most **360 batches**
(`403DB6–403EB5`, `40421B–404284`). Nominal waits total 510 ms per
batch, 26.01 s for the earliest pass and 183.6 s at the cap. Response
drains and UI processing add time. These counts give no wall-clock
guarantee. A stop flag can produce a distinct analyzer result of 2
(5.0.21 `403DF4`, 5.5.x `403CDF`).

## Offline interpretation

Require fresh observations for each evaluated batch. A stale cache,
interrupted sequence or missing operator observation leaves evidence
incomplete. Firmware 2.02 has no matching preserved host to settle the
test 40 tolerance. Treat the host version as part of the evidence.
The vendor's subsequent off rows and its telemetry resume `CW0300`
(5.5.x `407678`) give no guarantee of actuator cleanup on an early exit.
Keep simulated cleanup and its verification separate from the vendor
test verdict.
