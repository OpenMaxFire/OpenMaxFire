# Guarded J3 firmware flashing

**Bench prototype only.** `bench-flash` verifies one fresh rehearsal
in the same session before programming. Production J3 programming remains
unqualified.

> **Stove modifications are at your own risk.** To the extent permitted by law,
> OpenMaxFire is not responsible or liable for malfunctions, a bricked controller,
> stove damage, fire, injury or property damage caused by tampering or
> modifications. [Safety guidance](../../SAFETY.md).
>
> [Report unsupported firmware by email or GitHub issue](../../SUPPORT.md#report-unsupported-firmware).

For an isolated bench test of the write operation itself, use the
[disposable spare diagnostic](disposable-spare-write-test.md). Its fixed
test program disables normal startup. It requires no rehearsal.

This page records why OpenMaxFire treats J3 firmware work as a recovery-critical
operation and how the current paths are separated. The exact operator commands
are in [manual-reset J3 flashing](manual-reset-j3-flashing.md).

## Historical failure that controls the design

The first physical `E3` attempt on 2026-08-29 exposed a host/simulator word-byte
order defect. The resident loader accepted the order-insensitive checksum and
returned `E7`, but PICkit readback showed three byte-swapped relocated
reset-vector words. BixCheck assembly and the strict simulator establish the
correct high-byte-first wire encoding. The preserved physical logs contain
no confirmed transfer of the corrected first block.

The original 2.02 controller was externally restored and later returned its
normal J3 identity/EEPROM, but no saved post-restore whole-chip readback exists.
That event is observed recovery, not a repeatably qualified process.

Later bare-FTDI attempts also exposed nondeterministic loader entry, probable
partial-power behavior, and an application-handoff overrun risk. Those sessions
remain forensic evidence, but the bare-FTDI manual-AC/BREAK workflow is retired.

The 2026-09-10 direct FTDI green RTS#-through-diode connection to J5-1/MCLR is
also rejected. It reset the target on serial port open, close, and state
changes. Changing RTS polarity in software does not remove driver/enumeration
transitions.

## Current physical prototype

P0 is a J3-only cable:

- FTDI TX/RX pass through a target-powered ADuM1201 breakout;
- ADuM side 1 uses FTDI red/black;
- ADuM side 2 uses J3-3/J3-4, measured at 4.95 VDC;
- J3 data remains orange to pin 1 and yellow to pin 2;
- host and target grounds remain separated;
- green RTS# and brown CTS# are disconnected and insulated;
- there is no J5 or PICkit connection; and
- target reset is manual while one exclusive port handle remains open.

This design removes the known direct UART cross-power path and the observed RTS
reset path. It does not prove source-current capacity, asymmetric-power output
behavior, mains-safety insulation, or worst-case logic margin. Those remain
measured gates.

With J5 absent, P0 has completed stable 2.06/format-05/build-21 identity,
ten monitor cycles, and two byte-identical checksum-valid EEPROM backups. That
[September record](../../research/live/2026-09-09-isolated-cable/README.md)
covers application communication only.

## The unavoidable firmware boundary

PIC16F877A has one application program-memory space, not two switchable banks.
A J3 update is in-place, so interruption can leave the application incomplete.

The recoverable boundary is narrower:

- Downloader images cannot replace the resident loader at
  `0x1E80-0x1FFF`;
- application reset words `0x0000-0x0003` are relocated to protected
  `0x1E84-0x1E87`;
- the exact authenticated image and EEPROM backup are copied into every write
  session;
- `RECOVERY_REQUIRED.txt` exists before the first possible `E3` and remains
  until target identity and unchanged EEPROM are verified; and
- external PICkit recovery is required if the physical J3 session does not
  reach complete post-flash verification.

J3 cannot independently dump all program memory. Loader `E4` is the PIC's local
readback result for a submitted block, not an independent whole-chip
verification. A PICkit read after the first prototype write is mandatory.

## Separated software paths

| Path | Physical bytes | Purpose |
| --- | --- | --- |
| `flash --plan-only` | none | authenticate image/transition and print the frame plan |
| Generic loader API | simulator only | fault-inject framing, retries, recovery states |
| `loader-rehearsal` | `EA` probes, then `ED` only | optional standalone entry and return test |
| `bench-flash` | authenticated `EA/E3/ED` sequence | gated expendable-target prototype write |
| Physical J3 recovery | disabled | use external programmer |

Generic raw/register calls reject loader markers and `CW0FC4`. There is no flag
that turns the generic physical path on.

## Zero-write gate

Both `loader-rehearsal` and the mandatory rehearsal inside `bench-flash`
follow this sequence.

1. Authenticate the exact next sequential Downloader image.
2. Read application identity three times.
3. Read all EEPROM twice and require checksum and data-format consistency.
4. Retain one serial handle and change it to the fixed 9,600 loader baud.
5. Wait for manual target reset or power cycling.
6. Send bounded complete `EA` probes and require exactly `EB`.
7. Send `ED` and require exactly `E4`.
8. Wait without transmitting for unsolicited `T` or `DW` telemetry.
9. Repeat three identity checks and two full EEPROM reads.
10. Record hashes of the byte audit and cycle evidence.

The rehearsal code cannot call the program-block writer. Its evidence
checks reject every loader transmission other than `EA` and `ED`.

For an optional standalone test, `loader-rehearsal` defaults to one cycle.
Use additional cycles to study reliability. The bench writer checks its
own fresh cycle even if you also provide a previous `--qualification`
file. When supplied, the file must have clean supporting logs and hashes
that match the cable, controller, EEPROM and target image. A successful
rehearsal cannot demonstrate programming or recovery.

## Prototype write gate

Before `bench-flash` can emit `E3`, all of these must pass:

- cold expendable target, igniters and actuator loads disconnected;
- exact isolated J3 wiring and fresh J3-3 voltage in 4.75-5.25 V;
- FTDI VCC confined to the host side;
- green/brown physically parked and host/target grounds isolated;
- PICkit disconnected during J3 use but its recovery proven on the spare;
- stable host and target power plus calibration plan;
- exact legal one-generation upgrade and authenticated wire-frame SHA-256;
- one verified zero-write rehearsal in the current session;
- validation of any optional prior evidence supplied with `--qualification`;
- active host sleep inhibitor;
- exact version/hash consent, target-held confirmation, and final E3 release
  phrase;
- durable rescue image, journal, audit, PROGRAMMING state, and recovery marker.

The current planned physical transition is 2.06/format 05 to 2.70/format 07
using 481 authenticated blocks at the fixed 9,600-baud loader rate. The
simulator test covers the post-loader change to the 19,200-baud 2.70
application.

Per block, the host requires `E7` then `E4`. Retry policy is outcome-specific:

- `E8`: at most two identical retries;
- timeout before `E7`: at most two identical row replays;
- timeout after `E7`: at most one identical replay;
- first `E5`: one identical retry;
- second `E5` anywhere: abort;
- unexpected response or transport error: no blind retry.

After any `E3` may have left the host, cancellation is deferred to a recoverable
boundary and failure retains the recovery marker. If no loader `EB` arrives and
no `E3` intent exists, the session ends safely without claiming programming.

## Application handoff

Firmware 2.02 can enable its USART receiver before the receive interrupt is
ready. Sending a four-byte `CR00` too early can overrun its two-byte FIFO and
block further reception. After final `ED/E4`, the current workflow sends
nothing until it receives valid periodic `T` or `DW` telemetry.

After a write, the handle changes to the target application baud, identity is
read three times, and EEPROM twice. A version transition leaves existing
EEPROM in place and therefore requires the vendor model/Individualize/Fuel A/
Fuel B/Format calibration procedure for the target release before reconnecting
loads.

## Offline plan example

```bash
maxfirectl flash \
  reverse-engineering/firmware/2.70/extracted/Bixby_0270_070206.hex \
  --plan-only \
  --current-profile fw206-format05
```

This opens no serial port. Unknown, modified, renamed, PICkit, same-version,
downgrade, skipped-generation, and firmware 2.73 images are blocked.

## Recovery rule

If a session contains `RECOVERY_REQUIRED.txt`:

- do not operate the stove or reconnect loads;
- preserve the whole directory;
- do not improvise another J3 attempt;
- disconnect J3 before attaching the PICkit; and
- perform the conservative external-programmer restore and independent
  whole-chip readback.

The rescue copy is for exact identification and recovery evidence. Physical J3
replay remains disabled in this revision.

## Production release remains closed

The manual-reset writer is an expendable-target research tool. Rehearsals
and successful individual updates cannot establish consumer readiness.
Multiple specimens, forced interruptions, multiple hosts and adapter
chipsets, numeric electrical limits and independent whole-chip comparisons
remain in the
[project-wide qualification plan](j3-flasher-qualification.md).

Accordingly, `live_flashing_supported()` remains false.
