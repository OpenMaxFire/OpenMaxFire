# Manual-reset J3 rehearsal and prototype flashing

> [!CAUTION]
> **Stove safety and release of claims.** Connecting to or changing a pellet stove can cause fire, carbon monoxide poisoning, electric shock, serious injury, death, or property damage. Read the [safety guidance](../../SAFETY.md) and [release of claims](../../RELEASE_TERMS.md) before using OpenMaxFire software, firmware, or bootloaders with a stove.

**Bench prototype only.** Each `bench-flash` session runs one fresh
rehearsal that sends no programming commands. A separate `loader-rehearsal`
run and a prior `--qualification` file are optional. After the rehearsal,
the program still needs a second loader entry to write the firmware.

> [Report unsupported firmware by email or GitHub issue](../../SUPPORT.md#report-unsupported-firmware).

For a destructive write test independent of the application, see the
[disposable spare diagnostic](disposable-spare-write-test.md). It leaves the
chip unable to start the stove application and requires no rehearsal.

The archived P0 tests establish application communication. A successful
rehearsal checks entry and return to the application. It cannot prove the
PIC will accept a firmware write or that recovery will work.

This guide is only for the target-powered ADuM1201 P0 cable documented in
[the hardware package](../../hardware/openmaxfire-j3-service-cable/README.md).
It replaces the retired bare-FTDI AC/BREAK workflow and the rejected
RTS#/diode-to-MCLR experiment.

> [!DANGER]
> Use only a cold, expendable bench controller with both igniters and every
> hazardous actuator/heating load physically disconnected. Keep the PICkit
> disconnected during J3 use. Do not run these commands on an operating or
> relied-upon stove. A failed E3 session can leave the application incomplete
> and require external PICkit recovery.

## 1. Cable required by this guide

| FTDI/host side | ADuM | Controller side |
| --- | --- | --- |
| Red | `VDD1` | — |
| Yellow RX | `VOA` | — |
| Orange TX | `VIB` | — |
| Black | `GND1` | — |
| — | `VDD2` | Red -> J3-3 |
| — | `VIA` | Yellow -> J3-2 |
| — | `VOB` | Orange -> J3-1 |
| — | `GND2` | Black -> J3-4 |

Mandatory no-connects:

- FTDI green RTS# disconnected and insulated;
- FTDI brown CTS# disconnected and insulated;
- no diode lead;
- no J5 lead;
- no host-to-target ground connection; and
- no PICkit attached.

The recorded J3-3 measurement for the current test target is 4.95 VDC relative
to J3-4. Measure again before a different controller or test state and pass the
fresh value to the command.

## 2. What the software can and cannot do

`loader-rehearsal`:

- opens one exclusive serial handle with DTR and RTS requested inactive;
- authenticates the exact next firmware image;
- reads identity three times and EEPROM twice;
- saves a recovery image and all preflight evidence;
- waits for a manual reset;
- sends one or more complete `EA` probes;
- after exactly `EB`, sends `ED` and requires `E4`;
- sends no `E3` in any branch;
- waits without transmitting for periodic `T` or `DW` application telemetry;
  and
- rechecks identity three times and EEPROM twice.

`bench-flash` performs these same checks in its own session. It verifies
the recorded exchange and requires a separate programming confirmation.
The program creates a durable recovery marker before the first possible
`E3` write. A failed rehearsal stops the session before any write.

Neither command toggles DTR, RTS, UART BREAK, or `CW0FC4`. Physical green/brown
disconnection is still mandatory because a USB driver can transition modem
control pins outside application control.

## 3. Install and identify the serial port

From the repository root, install the current checkout into a clean Python
environment as described in
[the CLI guide](../cli/cross-platform-service-tool.md), then list ports:

```powershell
maxfirectl ports --json
```

Replace `COM7` below with the exact FTDI port. Do not guess when multiple USB
serial devices are present.

## 4. Reconfirm ordinary communication

Target power remains on. Green/brown and every J5 lead remain absent.

```powershell
maxfirectl --port COM7 --baud 9600 identify --i-understand-unverified-io
```

Require the exact current `fw206-format05` profile: firmware 2.06, format 05,
build 21. Stop if the identity is unknown, unsupported, unstable, or malformed.

Then save a new full EEPROM backup:

```powershell
maxfirectl --port COM7 --baud 9600 backup --output evidence\p0-before.json --i-understand-unverified-io
```

Do not proceed if the backup checksum fails or repeated reads differ.

This application-communication gate passed on September 9: ten monitor cycles
completed 150 CR reads without timeout, and two checksum-valid EEPROM backups
matched byte-for-byte. Repeating it immediately before a loader rehearsal is
still required. See the
[preserved isolated-cable report](../../research/live/2026-09-09-isolated-cable/README.md).

## 5. Optional standalone rehearsal

To check the connection without writing, use `loader-rehearsal`. For a bench
update after the safety and recovery checks, go directly to
[section 8](#8-full-prototype-flash). Both commands use the rehearsal
prompt described below.

Use the exact next sequential Downloader image. For the current 2.06 target,
that is `Bixby_0270_070206.hex`. Create a new session directory for each run.
Replace the example voltage and cable ID with the measured value and actual
cable label. Only confirm conditions you have checked on the bench.

```powershell
maxfirectl --port COM7 --baud 9600 loader-rehearsal reverse-engineering\firmware\2.70\extracted\Bixby_0270_070206.hex `
  --session-dir evidence\p0-rehearsal-001 `
  --cable-id P0-001 `
  --cycles 1 `
  --j3-pin3-voltage 4.95 `
  --confirm-cold-expendable-bench-target `
  --confirm-igniters-unplugged `
  --confirm-actuator-loads-unplugged `
  --confirm-isolated-j3-wiring `
  --confirm-ftdi-vcc-host-side-only `
  --confirm-ftdi-control-wires-disconnected `
  --confirm-host-target-grounds-isolated `
  --confirm-manual-reset-ready `
  --confirm-pickit-disconnected `
  --confirm-pickit-recovery-tested-on-spare `
  --confirm-computer-power-stable `
  --confirm-target-power-stable-during-write `
  --confirm-calibration-plan
```

The preflight runs with the target application powered and communicating.
At the `ARM REHEARSAL 1` prompt:

1. manually switch target power off, or hold it in a separately reviewed
   target-domain reset;
2. leave USB connected and do not close the program;
3. type the exact phrase and press Enter; and
4. immediately restore target power or release reset while the program sends
   bounded `EA` probes.

For the current P0 plan, manual target power cycling is preferred. Do not
reconnect FTDI RTS# to MCLR. If a manual MCLR contact is used, it must connect
only MCLR to target ground and must have no FTDI-side electrical path.

The command stops safely without `E3` if `EB` or final `E4` is absent or if any
unexpected byte is observed.

## 6. Review the standalone rehearsal

Do not proceed merely because the terminal printed “passed.” Review:

| Artifact | Required result |
| --- | --- |
| `result.json` | `programming_performed: false` and `recovery_required: false` |
| `cycles/cycle-001.json` | `successful: true` and zero flash-write commands |
| `cycles/loader-001.jsonl` | TX payloads only `EA` and final `ED`; no `E3` |
| `cycles/application-001.jsonl` | passive telemetry before identity requests |
| `cycles/eeprom-001.json` | same EEPROM bytes/checksum as preflight |
| `qualification.json` | one clean cycle and `qualified_for_e3: true` |

Also confirm physically that no unintended reset, rail movement, heat, smell,
or cable movement occurred.

The qualification flag covers the rehearsal evidence only. The standalone
command never writes firmware. Every `bench-flash` run still requires the
operator’s hardware and recovery checks, image verification and a new
rehearsal.

## 7. Optional repeat testing and prior evidence

To study repeatability, choose `--cycles N` on `loader-rehearsal` and use a
new session directory. Each cycle needs a manual reset. The first failed
cycle stops the run. Keep all files from failed runs for diagnosis.

If you supply `--qualification PATH` to `bench-flash`, point it at the
standalone session's `qualification.json` with its adjacent `cycles/`
directory intact. The program checks every recorded cycle and its raw
loader traffic. It requires a clean exchange with a fresh `EA` probe,
`EB` reply and `ED/E4` handoff. A buffered `EB` cannot establish entry.
The cable ID, controller profile and identity, EEPROM hash and image hash
must match. Invalid or mismatched evidence stops the command. Passing this
option never replaces the fresh in-session check.

## 8. Full prototype flash

For this stock firmware update, verify electrical readiness and prove
external PICkit recovery on the expendable target. The consumer release
qualification plan is separate from this bench procedure.
Use a new session directory. Check every confirmation, the port, cable ID
and fresh voltage measurement against your actual setup.

```powershell
maxfirectl --port COM7 --baud 9600 bench-flash reverse-engineering\firmware\2.70\extracted\Bixby_0270_070206.hex `
  --session-dir evidence\p0-flash-270 `
  --cable-id P0-001 `
  --j3-pin3-voltage 4.95 `
  --confirm-cold-expendable-bench-target `
  --confirm-igniters-unplugged `
  --confirm-actuator-loads-unplugged `
  --confirm-isolated-j3-wiring `
  --confirm-ftdi-vcc-host-side-only `
  --confirm-ftdi-control-wires-disconnected `
  --confirm-host-target-grounds-isolated `
  --confirm-manual-reset-ready `
  --confirm-pickit-disconnected `
  --confirm-pickit-recovery-tested-on-spare `
  --confirm-computer-power-stable `
  --confirm-target-power-stable-during-write `
  --confirm-calibration-plan
```

Read each prompt and enter each confirmation individually.

1. At `ARM REHEARSAL 1`, follow the manual reset procedure in
   [section 5](#5-optional-standalone-rehearsal). The program checks entry,
   exit, passive application return, unchanged identity and unchanged EEPROM.
2. Review the exact image version and hash before confirming programming.
3. At `TARGET HELD <hash>`, hold the target in manual reset or power it off.
   Enter the phrase while it stays held. The program creates the recovery
   marker and byte audit and checks the rehearsal evidence before release.
4. Only at `ARM E3 <hash>` enter the requested phrase and immediately restore
   target power or release reset. The program must identify the loader again.
   Leave power, USB, J3 and the computer undisturbed through verification.

Expected first transition:

- current: 2.06 / format 05 / build 21;
- target: 2.70 / format 07;
- loader baud: 9,600;
- authenticated blocks: 481; and
- target application baud: 19,200.

Every block must receive `E7` then `E4`. Final `ED` must receive `E4`. The
program then waits for passive telemetry, reads the new identity three times,
and proves EEPROM unchanged twice.

## 9. Stop and recovery rules

If `RECOVERY_REQUIRED.txt` exists, assume the application may be incomplete:

- do not operate the stove;
- do not reconnect igniters or actuator loads;
- do not delete or edit the session;
- do not improvise another J3 run;
- disconnect J3 before attaching the PICkit; and
- use the documented external-programmer recovery and independent whole-chip
  readback.

The current prototype software does not perform physical J3 recovery. A loader
success message also does not replace the mandatory independent PICkit readback
before calibration.

After verified 2.70 identity and whole-chip readback, keep loads disconnected
until the vendor 2.70 calibration/Format procedure is complete.
