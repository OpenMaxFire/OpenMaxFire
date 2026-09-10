# Minimal J3 manual-reset cable validation plan

Status: active P0 bench plan; isolated 2.06 application communication passed,
but no physical loader cycle has been attempted

Snapshot: 2026-09-10

Passing a stage permits only the next stage. It does not approve installed
stove use or production release.

## Global conditions

- Use a cold, expendable `9067-0604` controller/PIC16F877A bench target.
- Physically disconnect both igniters and every hazardous actuator/heating
  load.
- Keep the PICkit disconnected throughout J3 operation.
- Keep FTDI green RTS# and brown CTS# disconnected and separately insulated.
- Remove the rejected diode/J5-1 lead completely.
- Use the exact authenticated factory image and preserved recovery image.
- Stop on any unexpected voltage, current, heat, smell, reset, UART byte, or
  target state.

## Stage 0 — as-built identity and continuity

- [x] Record the breakout labels on both domains.
- [x] Wire FTDI red/yellow/orange/black to `VDD1/VOA/VIB/GND1`.
- [x] Wire target red/yellow/orange/black to `VDD2/VIA/VOB/GND2`.
- [x] Assign target connector colors as J3-3/J3-2/J3-1/J3-4 respectively.
- [x] Park FTDI green and brown.
- [ ] Record the complete ADuM IC top marking and seller/listing.
- [ ] Perform and record a final unpowered point-to-point continuity test.
- [ ] Confirm no host-to-target ground continuity.
- [ ] Check every adjacent connector contact for an unintended short.

**Gate:** the finished harness matches
[ELECTRICAL_DESIGN.md](ELECTRICAL_DESIGN.md) with no J5 connection.

## Stage 1 — target supply

- [x] Measure J3-3 relative to J3-4 before connection: **4.95 VDC**.
- [ ] Repeat the voltage with the ADuM target side connected.
- [ ] Measure target-side module current.
- [ ] Record J3-3 voltage during controller boot, idle, manual reset/power-off,
  and loader entry.
- [ ] Establish a reviewed upper current limit before any deliberate load test.

**Gate:** J3-3 remains in the approved 4.75-5.25 V window under the exact module
load with no rail disturbance.

## Stage 2 — application communication

No reset and no loader byte are used.

1. Keep target power on and stable.
2. Connect J3, then USB.
3. List ports without opening them.
4. Open once at 9,600 8N1 and run the exact read-only identity command.
5. Require the known `fw206-format05` identity on the current 2.06 target.
6. Repeat identity reads and save a complete A00-AFF EEPROM backup.
7. Confirm no unexplained reset on USB insertion, port open, port close, or
   process exit.

- [x] First complete identity passes: 2.06 / format 05 / build 21.
- [x] Repeated identities are identical across the preserved session phases.
- [x] Two complete EEPROM reads are identical and checksum-valid.
- [ ] 100 ordinary `CR00` exchanges pass without malformed data or timeout.
- [x] Normal opens/closes produced no reported target reset after the
  green/brown/J5 reset branch was removed.

**Gate:** stable read-only application communication with no reset anomaly.
The completed evidence is indexed in the
[2026-09-09 isolated-cable report](../../../research/live/2026-09-09-isolated-cable/README.md);
the remaining 100-`CR00` item is intentionally still open.

## Stage 3 — one zero-write manual-reset rehearsal

The `loader-rehearsal` executor is structurally unable to send `E3`.

1. Run exactly one cycle into a new session directory.
2. Allow preflight to complete while the application is running.
3. When prompted, manually hold reset or switch target power off.
4. Type the exact arm phrase, then immediately release reset or restore power.
5. Require `EA/EB` followed by `ED/E4`.
6. Require passive `T` or `DW` telemetry before any application request.
7. Require three unchanged identities and two EEPROM reads equal to preflight.

- [ ] `result.json` reports success and no programming.
- [ ] Loader audit TX events contain only one or more `EA` values and one final
  `ED`.
- [ ] `flash_write_commands_sent` is zero.
- [ ] Application readiness reports zero host transmissions.
- [ ] Identity and EEPROM are unchanged.
- [ ] No unexpected reset, rail movement, or UART anomaly occurred.

**Gate:** one fully inspected clean cycle. Do not jump directly from this result
to physical flashing.

## Stage 4 — 100 consecutive zero-write cycles

After Stage 3 review, run `loader-rehearsal --cycles 100` with the same labeled
cable and controller. Any failure or unexplained observation resets the
consecutive count.

- [ ] 100/100 cycle JSON artifacts pass.
- [ ] Every referenced loader traffic file matches its SHA-256.
- [ ] Every TX payload is `EA` or `ED` and no `E3` exists.
- [ ] All application identities and EEPROM hashes match the baseline.
- [ ] No DTR/RTS/BREAK or software-reset action appears in metadata.
- [ ] `qualification.json` reports `qualified_for_e3: true`.
- [ ] Representative early, middle, and late VDD/TX/RX traces are reviewed.

**Gate:** the repository-generated qualification corpus is intact and an
independent reviewer accepts the physical observations.

## Stage 5 — external recovery readiness

Before `bench-flash`:

- [ ] Authenticate the exact before-state and recovery image.
- [ ] Perform three fresh PICkit whole-chip reads with power cycle/reconnect and
  compare program, EEPROM, User IDs, configuration, and Device ID.
- [ ] Prove an external restore on the same expendable PIC/controller.
- [ ] Perform three fresh post-restore reads and authenticate them.
- [ ] Boot and identify the restored controller.
- [ ] Keep the PICkit physically disconnected before returning to J3.

**Gate:** a failed or partial J3 write can be recovered independently of J3.

## Stage 6 — first prototype full flash

Use only the next sequential authenticated transition for the current target:

| Current | Image | Expected target | Blocks |
| --- | --- | --- | ---: |
| 2.06 / format 05 | `Bixby_0270_070206.hex` | 2.70 / format 07 | 481 |

The `bench-flash` command must:

- validate the adjacent 100-cycle corpus and match cable ID, controller
  identity, EEPROM hash, and firmware image;
- rerun a fresh zero-write rehearsal;
- preserve the exact image and preflight backup;
- acquire a host sleep inhibitor;
- require exact version/hash consent, target-held confirmation, and final E3
  release phrases;
- fsync `RECOVERY_REQUIRED.txt`, state, journal, and first-E3 intent before
  programming;
- accept each block only after `E7` then `E4`;
- send `ED` and require `E4`;
- remain transmit-silent until passive application telemetry;
- switch to 19,200 baud, read the 2.70 identity three times and EEPROM twice;
  and
- retain the recovery marker on any incomplete verification.

After apparent success:

- [ ] Keep igniters and loads disconnected.
- [ ] Perform a PICkit whole-chip read before calibration.
- [ ] Compare all application words and relocated reset words against the exact
  target image.
- [ ] Prove loader-protected memory, configuration, User IDs, and EEPROM are
  unchanged.
- [ ] Complete the vendor 2.70 calibration/Format procedure.
- [ ] Save a new independent EEPROM backup.

Booting and reporting 2.70 is not independent whole-chip verification.

## Stage 7 — release decision

One successful cable/controller flash is prototype evidence only. The broader
[J3 flasher qualification plan](../../../docs/guides/j3-flasher-qualification.md)
still requires multiple specimens, forced interruptions, multiple hosts and
adapter chipsets, measured electrical limits, and independent readback. Until
that matrix passes:

- `live_flashing_supported()` remains false;
- physical J3 recovery remains disabled;
- the tool is not distributed as a consumer updater; and
- the cable is not approved for permanent or installed-stove use.

## Required record

| Field | Required value |
| --- | --- |
| Operator/date | operator and UTC timestamp |
| Controller | PCB/PIC/serial/current identity |
| Cable | ID, photographs, complete as-built mapping |
| FTDI | model, VID:PID, serial, host OS/driver |
| Supply | J3-3 voltage/current and power order |
| UART | baud, frame count, timeouts, traffic hashes |
| Reset | manual method and observed timing |
| Loader | EA/EB, ED/E4, E3 counts |
| EEPROM | before/after hashes and checksum |
| Recovery | PICkit image/readback/restore evidence |
| Outcome | pass/fail, anomalies, reviewer |
