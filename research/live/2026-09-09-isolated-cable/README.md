# Isolated-cable communication and RTS reset investigation

Bench date: **2026-09-09, America/New_York (UTC-04:00)**. Captures cross midnight
UTC and therefore also contain September 10 timestamps. Documentation was
completed after the owner left and reported that the stove was no longer
connected. No new hardware access was attempted during documentation.

This is a historical session record. The later manual-reset P0 rehearsal and
qualification-gated writer do not change what was or was not transmitted here.

## Outcome and final state

- With the owner-reported isolator installed and **J5-1 disconnected**, J3
  communication succeeded at 9,600 8N1. Identity was consistently firmware
  **2.06 / format 05 / build 21**. Ten monitor cycles completed 150 CR reads
  with zero timeouts.
- With the **green FTDI RTS# / plain-diode branch connected to main-board
  J5-1**, the owner observed restarts during deliberate tests and also during
  ordinary serial/USB activity. Removing only that reset connection stopped
  the reported unwanted resets and restored successful identification.
- Two new complete 256-byte EEPROM backups are identical, checksum-valid, and
  match the August 30 repaired format-05 baseline.
- Software now requests RTS and DTR **inactive before opening** a serial
  handle. A subsequent live identity read succeeded with J5-1 disconnected.
  This does not demonstrate that the attached reset circuit is fixed or that
  USB/driver glitches have been eliminated.
- **No physical loader rehearsal or firmware flash took place.** The existing
  rehearsal command exited at the software lock before opening the port.
  The subsequently added rehearsal/full-transfer runner passed **in-process
  simulation only**. The hardware flasher remains disabled.
- Last live state: firmware 2.06/05/21, J5-1 disconnected, serial port closed.
  The owner later reported the stove disconnected; there is no current remote
  hardware access or fresh final operating-state measurement.

## Equipment, wiring, and evidence limits

| Item | Established for this session | Not established |
| --- | --- | --- |
| Controller | Existing `9067-0604` / PIC16F877A setup; exact J3 identity 2.06/05/21 | New whole-chip readback, independent chip provenance, or newly proven PICkit recovery |
| USB adapter | FTDI `TTL-232R-5V-WE`, VID:PID `0403:6001`, serial `ABBAUPPN`; `/dev/ttyUSB0` and the corresponding `/dev/serial/by-id/` link | Actual RTS high/low voltages, startup waveform, or isolation performance |
| UART | Successful application requests/responses with the reported isolator present | Exact isolator model/suffix, placement, schematic, supply domains, channel margins, insulation, and partial-power behavior |
| Reset branch | Owner reported a **plain diode** on green RTS# to main-board **J5-1 / MCLR**, PIC physical pin 1; the square PCB pad identifies J5 pin 1 | Diode part/orientation, complete reference/ground routing, MCLR current, waveform, or release threshold |
| Appliance condition | Owner explicitly reported the igniters unplugged | Instrumented temperatures or independent confirmation that every hazardous actuator load was disconnected |

The actual diode experiment is **not** the repository's proposed
ADuM1201-plus-VOL618A optocoupler reset circuit. Successful UART communication
does not establish which side of the isolator contains RTS or whether the
diode branch crosses the isolation barrier. Do not copy the optocoupler
candidate's wiring assumptions onto this experiment.

J5 here is the small five-contact **main-controller** connector near the PIC
and red indicator LED, not the auxiliary igniter-board connector with the
same designator. The [existing continuity map](../../../docs/hardware/j5-continuity-evidence.md)
records main-board J5-1=MCLR/VPP, J5-2=VDD, J5-3=VSS, J5-4=PGD, and
J5-5=PGC; this session did not add a new full continuity or ICSP validation.

J3 mapping remains J3-1=stove RX, J3-2=stove TX, J3-4=target ground. The earlier
September 7 owner confirmation of **J3-3 as stove-supplied +5 V**, with an
approximately 100-ohm traced path to PIC VDD, is voltage-identification context;
available current and permitted loading remain unqualified. No voltage was
measured remotely during this session. Neither UART success nor an adapter
model containing `5V` is an independent voltage measurement. Do not join the
target rail to adapter VCC.

The August 30 compatibility record identifies the 2.06 installation as a
separately externally programmed PIC. This session did not independently
authenticate that chip with a programmer or establish a repeatable spare-chip
restore process. J3 identity and EEPROM are not whole-program-memory readback.

## Timeline

| Phase | Action and result | Evidence |
| --- | --- | --- |
| Repository preparation | Verified GitHub CLI/repository access; fast-forwarded local `main` from `ffedac1` to `b2f579a`; retained pre-existing tracked and untracked work through the sync | Git history and local retained stash; no hardware qualification implied |
| Initial UART, J5-1 absent | Read exact identity, then monitored ten cycles. Captured 332 parsed frames: 222 addressed and 110 telemetry; zero timeouts | `initial-identify-traffic.jsonl`, `initial-monitor-traffic.jsonl`, `initial-monitor-snapshots.jsonl` |
| First deliberate reset | Preset RTS/DTR inactive, opened the port, listened for two seconds, requested RTS assertion for 100 ms, released it, listened for 15 seconds, then closed. Before the pulse only `00 0A` arrived; afterward no bytes arrived | `reset-01-summary.json`, `reset-01-traffic.jsonl` |
| Read after first reset | Opened with RTS requested inactive, listened, transmitted exactly one `CR00`, and received no reply | `reset-01-released-cr00-traffic.jsonl` |
| Second deliberate reset | Repeated the bounded pulse after explicit owner authorization; again `00 0A` before, zero bytes after | `reset-02-summary.json`, `reset-02-traffic.jsonl` |
| Owner timing test | Created and ran the separately described manual timing script. Owner reported an immediate restart at launch, then lights sweeping 1-8 around each checkpoint | Owner observations and `manual-rts-reset-historical.py.txt`; not an instrumented edge trace |
| Unwanted-reset diagnosis | Owner reported normal `identify` caused a restart/timeout, then that merely connecting USB restarted it. Owner disconnected J5-1 and reported no reset | Owner observations; subsequent successful J3 identify |
| J5-1 absent again | Read exact 2.06/05/21 identity successfully | `j5-disconnected-identify-traffic.jsonl` |
| Flash preparation | Read identity plus all A00-AFF twice: 524 recorded outbound read requests, identical data and valid checksum | `eeprom-01.json`, `eeprom-02.json`, corresponding traffic logs |
| Requested physical rehearsal | Ran the existing `flash ... --rehearsal-only` invocation for the documented 2.06-to-2.70 plan; exit code 4, before serial access | Terminal result described below; no physical loader transcript was generated |
| Software changes/tests | Changed serial control-line startup defaults; added explicit software-only rehearsal/full-transfer runner and regression tests | Source/tests listed below; two saved offline result files |
| Final live check | After the transport change, sent only the six identity CR reads and again received 2.06/05/21 | `post-transport-fix-identify.jsonl` |
| End of bench work | Owner left and reported the stove no longer connected | Owner report; subsequent work was offline documentation/testing only |

The initial monitor ran from approximately `23:43:43Z` to `23:44:01Z` on
September 9. It reported **Cooldown** (`T09=10`), closed firebox/ash drawer,
wood-fuel selection, and a closed thermostat input. The final snapshot had
T13=`00`; that is a raw alarm-mode byte, not an independent appliance-safety
assessment. The displayed igniter decode is likewise not proof of connected
igniters; the owner reported them physically unplugged.

## Reset timing: what was actually proved

FTDI green is **RTS#**, active-low: in pySerial, `rts=True` requests physical
assertion/LOW; `rts=False` requests release. These are software requests, not
measured pin states.

| Trial | Approximate pulse-start UTC, September 10 | Requested interval | Software-measured interval | UART after release |
| --- | --- | ---: | ---: | --- |
| 1 | `00:11:28.137` | 100 ms | 100.381472 ms | Zero bytes during the following 15-second capture |
| 2 | `00:15:47.164` | 100 ms | 100.423753 ms | Zero bytes during the following 15-second capture |

The owner reported a ramp-down/ramp-up after the first trial and a visible
flash/restart after the second. This shows that the connected branch can
disturb/reset the controller, but **does not isolate the restart to the
deliberate pulse**: opening and closing the port were also potential reset
events, and neither trial recovered application telemetry before closing.
The pulse scripts therefore did not proceed with automatic identity reads;
the single later `CR00` check was a separate recorded attempt.

The manually run script printed:

```text
  0.0s  OPENING PORT - RTS requested inactive
  5.0s  PULSE START - requesting RTS LOW
  5.1s  PULSE RELEASED - keeping port open for 15 seconds
 20.1s  PORT CLOSED
```

The owner first reported a restart immediately on pressing Enter, before the
five-second pulse, and then lights sweeping 1-8 around every checkpoint.
Those qualitative observations are retained as such; they are not four
independently timed reset measurements. The original source is retained only
as a `.txt` evidence artifact, **not a qualified reset or flashing procedure**.
It would open the named port and toggle RTS if renamed and executed; do not do
that.

The decisive comparison was J5-1 removal: the owner reported that the unwanted
resets stopped, and a fresh identify immediately worked. This localizes the
problem to the RTS/diode/reset branch. It does not identify the exact analog
cause. Holding reset, insufficient release voltage, driver transitions, or
power/reference interactions remain possibilities requiring measurement.

## Software diagnosis and changes

Before this change, `SerialTransport` constructed `serial.Serial` with the
port already specified. Installed pySerial defaulted RTS and DTR to `True`,
so ordinary CLI connections requested asserted control lines. The old traffic
metadata correctly records `rts: true` / `dtr: true`; those original captures
have **not** been rewritten to match the new behavior.

With the diode branch attached, asserted RTS# is a plausible explanation for
reset being held while `identify` waits for `CR00`. The owner-reported command
failed with `no matching CR00 response before serial timeout after 0 frame(s)`.
Port-open defaults alone do not explain every USB plug-in effect.
[pySerial documents automatic OS/driver RTS/DTR activation and possible
open-time glitches](https://pyserial.readthedocs.io/en/latest/pyserial_api.html#serial.Serial.open),
even when different values are preset.

The host also had ModemManager running and the FTDI device was marked
`ID_MM_CANDIDATE=1`. No modem was listed, and privileged service logs were not
available to this session. **No evidence established that ModemManager opened
or reset this device.** No service or udev configuration was changed.

Changes retained in this checkpoint:

- [src/openmaxfire/transport.py](../../../src/openmaxfire/transport.py):
  construct with `port=None`, request RTS/DTR inactive, assign the port, then
  explicitly open it. Close a partially opened handle on setup failure while
  preserving the original exception. Keep framing/flow control unchanged.
- [src/openmaxfire/cli.py](../../../src/openmaxfire/cli.py): log the new
  requested control-line states and explicitly distinguish them from measured
  pin states. The physical-flashing lock was not changed.
- `manual-rts-reset-historical.py.txt`: byte-preserved source of the
  owner-requested 5-second / 100-ms / 15-second timing experiment. It was moved
  out of `tools/` and stored as text after the direct RTS/diode design was
  permanently rejected; it is not an active utility.
- [tools/offline_flash_test.py](../../../tools/offline_flash_test.py): add
  an executable **simulation-only** runner. Default mode runs a zero-write
  rehearsal, then a complete authenticated transfer and whole-image model
  verification. `--rehearsal-only` cannot reach the full-transfer executor.
  There is no serial-port argument; optional JSON output refuses overwrite.
- Regression tests cover inactive settings before open, setup-failure cleanup,
  truthful traffic metadata, serial-free simulation, failed-rehearsal blocking,
  physical-port argument rejection, invalid/same-version input rejection, and
  report overwrite refusal. Existing physical-loader safety-lock tests remain.

The post-change live identity capture proves that ordinary J3 communication
still worked with **J5-1 disconnected**. It does **not** prove the new defaults
make the connected diode branch reliable or safe on USB insertion/removal.

## EEPROM preservation

Both new backups contain 256 bytes and report:

| Field | Value |
| --- | --- |
| Firmware / data format / build | 2.06 / 05 / 21 |
| Model string | `Bixby Model 115` |
| Stored serial string | `Unknown` |
| Production-date string | `08282026` |
| Stored / calculated checksum | `576B` / `576B`, matching |
| First / second completion UTC | `2026-09-10T00:48:03.548976Z` / `00:48:37.086850Z` |

Raw 256-byte SHA-256 for both reads:

```text
5416b4acecd2e4b0f7dbc3d2bc76e6c4a846d96e55e7e404c94e7f0614d27ff2
```

This equals the [August 30 checksum-repaired baseline](../2026-08-30-fw206-compatibility/checksum-repair/README.md).
JSON file hashes differ because their capture timestamps differ; compare
decoded `raw_hex`, not complete JSON files, for EEPROM equality. No EEPROM
checksum repair or calibration write was performed in the September 9 session.

## Flash request versus flash result

The existing physical rehearsal invocation returned exit code **4**:

```text
Refusing physical loader traffic: the manual AC/BREAK rehearsal, programming,
and recovery workflows are retired. Only flash --plan-only is available;
future zero-write or write execution requires a separately implemented
fixture-specific path on safely powered spare hardware.
```

This was a rejected invocation, **not a hardware test that passed or failed
loader entry**. No port was opened by that command. Subsequent changes did not
remove the CLI/public-executor locks or enable `CW0FC4` through generic I/O.
The requested live rehearsal/full flash remained **unimplemented and unrun**.

The documented 2.06-to-2.70 plan was authenticated offline:

- File: `Bixby_0270_070206.hex`.
- File SHA-256: `c6decc8173cadd13f59743df416d783c6de22e55cc9636f5f79dd22dec3e7bca`.
- Wire-plan SHA-256: `b8a80f01b099cd7371ebda7b103babc315ebef3e01fb4b1b2d5245786117b381`.
- 481 blocks; loader 9,600 baud, target application 19,200 baud.
- Format migration 05-to-07 and subsequent vendor calibration/Format required
  for any future real update. None was performed here.

Both saved offline reports succeeded. The rehearsal model exchanged exactly
`EA/EB`, `ED/E4`, with zero `E3` frames; the full-transfer model accepted 481
blocks and the separate whole-image model verification passed. The synthetic
loader starts **already in loader mode**. It does not test hardware entry,
real power/erase/write timing, recovery, or safety with connected loads.
Synthetic interlock values in that tool are test premises, not physical owner
confirmations. These reports must not be represented as a stove firmware update.

Across the nine retained physical traffic logs there are **693 recorded
outbound requests**, all ASCII `CRxx` or `ARxx` reads. The deliberate RTS
operations are recorded as control-line events, not serial payload. No `CW`,
loader `EA`/`ED`, program `E3`, or erase payload was sent by these recorded
physical sessions. Owner-run commands outside those logs are represented only
by the observations above.

The last software verification during bench work was:

```text
Ran 323 tests
OK (skipped=13)
```

## Preserved evidence and offline reproduction

All 16 captured files are copied byte-for-byte from the ignored
`live-validation/` working directory. The exact retired reset script is a
seventeenth preserved artifact. [ORIGINS.json](ORIGINS.json) maps the original
relative paths to these names, and [SHA256SUMS](SHA256SUMS) authenticates all
17. Original working copies and historical flash/recovery evidence were left
unchanged.

| Group | Files |
| --- | --- |
| Initial UART | `initial-identify-traffic.jsonl`, `initial-monitor-traffic.jsonl`, `initial-monitor-snapshots.jsonl` |
| First reset and follow-up read | `reset-01-summary.json`, `reset-01-traffic.jsonl`, `reset-01-released-cr00-traffic.jsonl` |
| Second reset | `reset-02-summary.json`, `reset-02-traffic.jsonl` |
| Reset lead disconnected | `j5-disconnected-identify-traffic.jsonl` |
| EEPROM backup | `eeprom-01.json`, `eeprom-02.json`, `eeprom-01-traffic.jsonl`, `eeprom-02-traffic.jsonl` |
| Offline tests only | `offline-full-flash-test.json`, `offline-rehearsal-test.json` |
| Post-change UART | `post-transport-fix-identify.jsonl` |

From this evidence directory, verify the copies without hardware:

```bash
sha256sum --check SHA256SUMS
```

From the repository root, rerun the software tests without hardware:

```bash
.venv/bin/python -m unittest discover -s tests -q
.venv/bin/python tools/offline_flash_test.py \
  reverse-engineering/firmware/2.70/extracted/Bixby_0270_070206.hex \
  --current-profile fw206-format05
```

Add `--rehearsal-only` for the zero-program-block **simulation** alone. Do not
use an existing evidence filename as an output target.

## Next bench session

1. Keep the reset branch disarmed/disconnected for ordinary monitoring. Do not
   assume the new software defaults suppress USB/driver transitions.
2. Preserve the exact isolator and diode markings, wiring, supply domains, and
   ground/reference paths; establish whether the reset branch crosses the
   isolation barrier. The documented optocoupler circuit remains a different
   candidate, not an already built/qualified implementation.
3. On safely powered, unloaded spare hardware, characterize VDD/MCLR/TX/RX and
   both partial-power directions with appropriately isolated/rated instruments.
   Establish reset-low/release thresholds and default release on USB loss,
   process exit, open/close, and fixture power loss, including a physical arm
   mechanism. Correct electrical faults before loader testing.
4. Establish repeatable whole-chip PICkit recovery on the actual spare target;
   existing J3 EEPROM backups do not substitute for this.
5. Follow the [fixture-entry requirements](../../../docs/hardware/j3-loader-entry-fixture.md)
   and [qualification plan](../../../docs/guides/j3-flasher-qualification.md)
   before adding a reviewed hardware executor. Keep no-write qualification
   separate from `E3` programming; do not revive the retired manual-AC/BREAK
   procedure or treat a requested reset as a measured loader-entry event.

No connected stove, qualified reset fixture, spare recovery proof, or completed
physical firmware update should be inferred from this checkpoint.
