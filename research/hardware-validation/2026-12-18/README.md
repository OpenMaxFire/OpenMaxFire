# MaxFire 115 hardware validation, 18 December 2026

[Handoff](../../../docs/app/bench-handoff-20261218.md) ·
[Procedure and results](../../../docs/app/validation-20261218.md) ·
[Session timeline](sessions.csv) · [Safety](../../../SAFETY.md)

One spare PIC16F877A, revision 8, on a disconnected 9067-0604 main
controller. The owner reported an isolated low-voltage supply, no mains
at the board and no attached loads. This session is separate from the
earlier mains-powered account. No programming equipment was used with
that mains setup during this run.

## Reading the evidence

The session index covers 84 operations across 49 minutes and 20 seconds.
The local session ran from 20:27 to 21:16 Eastern on 18 December. UTC
timestamps fall on 19 December. The index preserves host times, interface,
operation and serial byte counts. The public copy omits device and adapter
identifiers, local paths, private captures and complete chip images.

- 36 ordinary full J5 reads, 14 complete reads with explicit reset release
  and three program-and-verify operations. The installed IPE 6.20 ran from
  its installation directory with programmer power disabled.
- 31 J3 captures include failed probes, passive startup observations,
  complete memory reads, transfers and later application checks.
  The recorder logs host transmission attempts before the OS write and
  received data after the read. These timestamps do not measure wire-level
  timing or prove tool isolation. No recorded J3 and J5 activity overlaps.
- Each complete v1.1 loader session carried 31,312 host bytes and 40,588
  received bytes. Separate probes and application sessions have their own
  rows. A transferred application and a verified controller are separate
  milestones.

## Failure analysis

The 2.02 → 2.70 loader sequence committed the expected program and the
new app reported 2.70 / 07 / 02. A00–A03 returned the old settings,
including the 04 layout. AR04 went unanswered for 12.18 seconds while 128
other frames arrived. The captured application session shows zero writes.
A new J5 read confirmed exactly 2.70 code with the entire previous EEPROM.
The verified full backup restored 2.06 / 05 / 21 with v1.1. No automatic
retry was attempted.

The 2.71 case also lost addressed replies. A complete diagnostic scan
used one repeated read at ARFE. Its bounded read-only behavior informed
the paired 2.71 verification check. That change does not retry migration,
programming or settings writes. The later 2.70 failure motivated a
format-specific recovery warning and an offline regression.

In the successful downgrade a raw read ended in DW03 and the next read
began with 00 and LF. Together they form one unsolicited DW0300 line.
A separate AR6eff reply followed the AR6E request. Only unsolicited
telemetry may span a request boundary in the independent analysis.

No calibration, power-loss testing, cold power-up qualification or
operation with appliance loads was demonstrated. The next evidence
needed is a supervised cold boot and bounded read-only diagnostics.
