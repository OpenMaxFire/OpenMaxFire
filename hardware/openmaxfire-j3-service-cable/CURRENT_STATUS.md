# Minimal J3 service/loader cable checkpoint

Snapshot: 2026-09-10

Status: **P0 assembled; 4.95 V target supply and isolated 2.06 application
communication confirmed; first manual-reset zero-write rehearsal is next**

## What is physically built

The prototype is now a one-module J3-only cable:

- genuine FTDI `TTL-232R-5V-WE` on the host side;
- purchased purple ADuM1201-class breakout;
- four populated controller J3 conductors; and
- heat-shrunk, disconnected FTDI green RTS# and brown CTS# conductors.

There is no diode, optocoupler, J5 lead, PICkit connection, automatic reset, or
shared host/target ground in the active P0 configuration.

## As-built map

| Domain | Red | Yellow | Orange | Black |
| --- | --- | --- | --- | --- |
| FTDI/host -> module side 1 | `VDD1` | `VOA` / FTDI RX | `VIB` / FTDI TX | `GND1` |
| Module side 2 -> controller | `VDD2` -> J3-3 | `VIA` -> J3-2 | `VOB` -> J3-1 | `GND2` -> J3-4 |

The owner measured J3-3 at **4.95 VDC relative to J3-4** before connection.
That supported the cautious communication test on the same cold bench
controller. It does not prove available current, output behavior
during target power loss, or installed-appliance safety.

## Application communication result

With J5-1 absent and FTDI green/brown disconnected, the assembled cable passed
application-level communication at 9,600 8N1:

- exact identity remained 2.06 / format 05 / build 21;
- ten monitor cycles completed 150 CR reads with zero timeouts; and
- two complete EEPROM backups were byte-identical and checksum-valid, with raw
  SHA-256 `5416b4acecd2e4b0f7dbc3d2bc76e6c4a846d96e55e7e404c94e7f0614d27ff2`.

The complete byte evidence and limits are preserved in the
[2026-09-09 isolated-cable report](../../research/live/2026-09-09-isolated-cable/README.md).
This proves application UART operation for the exact P0/controller pairing; it
does not prove loader entry, partial-power safety, or a physical firmware write.

## Rejected reset experiment

The FTDI green RTS# wire was temporarily connected through a diode to
J5-1/MCLR. The controller reset when the port opened, closed, or changed state,
and the connection introduced more instability rather than deterministic
entry. The experiment is closed:

- remove the diode/J5 lead;
- keep green and brown physically disconnected and insulated;
- do not attempt to fix the behavior with an RTS polarity or driver setting;
- retain manual target reset for P0.

An isolated, physically armed optocoupler MCLR circuit remains a possible later
revision, not a component of this prototype.

## Software now prepared

The repository contains a fixture-specific manual-reset workflow:

- one serial handle is opened with DTR and RTS configured inactive and retained
  from preflight through handoff;
- `loader-rehearsal` can transmit only `EA`, and then `ED` after `EB`;
- every cycle records a durable byte audit, passive application return, three
  stable identities, and two identical full EEPROM reads;
- `bench-flash` validates one fresh rehearsal in the same session without
  requiring separate qualification runs. Any optional prior evidence
  supplied via `--qualification` must also pass validation.
- `bench-flash` authenticates the exact firmware,
  preserves the recovery image, and creates `RECOVERY_REQUIRED.txt` before the
  first possible `E3`; and
- generic flashing and physical recovery remain disabled.

The full workflow has been exercised in the exact in-process session simulator
for both the preserved 476-block 2.02-to-2.06 path and the current 481-block
2.06-to-2.70 path, including the 19,200-baud post-flash handoff and verification.
The September P0 evidence confirms physical application reads and backups.
It contains no physical loader transaction or firmware write.

## Test a disposable spare

For a [destructive J3 write test](../../docs/guides/disposable-spare-write-test.md)
on an isolated, load-free spare, use the separate diagnostic. It writes an
idle program after a matching loader reply and requires no rehearsal.

## Next stock firmware update sequence

1. Reconfirm the exact 2.06/format-05/build-21 identity and checksum-valid
   EEPROM baseline with green/brown and every J5 lead absent.
2. Complete the electrical checks and prove independent PICkit recovery
   on the expendable target before invoking `bench-flash`.
3. Verify one fresh rehearsal against the authenticated 2.70 Downloader
   image inside `bench-flash`. Its rehearsal log must show only `EA` probes
   and a final `ED` from the host, with no `E3`. Check passive application
   return, identity and EEPROM.
4. Use standalone `loader-rehearsal` only if additional diagnostic or
   reliability measurements are useful.

Stop immediately on a malformed identity, timeout after previously stable
communication, unexpected reset, unexpected byte, rail movement, heat, smell,
or any nonzero `E3` count in a rehearsal artifact.

## Still open

- exact ADuM IC suffix and breakout source/schematic;
- independent continuity check of the finished harness;
- measured current drawn from J3-3;
- host-only and target-only reverse-power measurements;
- UART idle/high/low margins and power-transition waveforms;
- archived physical manual-reset `EA/EB -> ED/E4` evidence and
- independent PICkit whole-chip readback after the first successful J3 write.

The controlling wiring is in [ELECTRICAL_DESIGN.md](docs/ELECTRICAL_DESIGN.md),
and the exact live procedure is in
[manual-reset-j3-flashing.md](../../docs/guides/manual-reset-j3-flashing.md).
