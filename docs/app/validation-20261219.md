# OpenMaxFire bench results, December 19, 2026

**The 2.02 → 2.70 program transfer passed. The settings migration failed.**
The spare ran 2.70 after the J3 transfer. An independent J5 read confirmed
every program word and all 254 settings bytes from A02 through AFF.
The two checksum bytes still held `77BA` from 2.02. The new settings
required `F8E7`. Preserve this specimen for diagnosis. Its settings are
invalid for recovery or appliance use.

These results concern a **0.16.6 bench build with OMF-BL v1.1** on one
detached board. The factory bootloader and the OMF-BL v1.0 prototype in
this checkout have separate qualification histories. The results do
not change the [released app's capabilities](README.md) or the
[project's safety guidance](../../SAFETY.md).

## What the board showed

The operator reported isolated low-voltage DC, no mains at the board and
no appliance loads on a MaxFire 115, PCB 9067-0604. The test used a spare
PIC16F877A, revision 8. The original 2.02 chip stayed in the archive.
Serial sessions used isolated FTDI on J3. Independent reads used PICkit 3
on J5 with programmer power disabled. The sessions ran sequentially.
IPE was 6.20 with Midrange 01.56.09. The run did not measure supply
voltage, current, isolation, reset level or power transitions.

1. **Starting image.** The first 2.71 start was silent. Communication
   returned after explicit programmer reset release. A subsequent cold
   start with no loader probe returned 2.71 / 07 / 00 and all 256 expected
   EEPROM bytes, checksum `FD87`. The cause of the silence remains open.
2. **Baseline.** Fresh backups preceded the changes. J5 staged the spare's
   saved 2.02 / 04 / 00 image. J3 verified identity and all settings at
   9,600 baud, checksum `77BA`. The migration paired the factory 2.70
   application (logical CRC-32 `9DDFE25C`) with the spare's saved format
   07 profile.
3. **Transfer.** All 1,952 rows received acknowledgements. J3 read back
   the planned program. The application answered as 2.70 / 07 / 02 at
   19,200 baud, 31.673 seconds after the first application probe, without
   an intervening host reset. It still held the old format 04 settings.
   CR08 describes the expected format. A02 records the stored format.
4. **Settings.** The full source scan succeeded. Each of 55 field changes
   passed its immediate read, with A02 last. The host logged one `CW0100`
   checksum request, followed by six matching identity replies. Request
   397 returned `AR0077` in 22.844 ms. The expected value was `AR00F8`.
   The ordinary mismatch check stopped the session. There was no retry,
   restore or subsequent cold start of this 2.70 image.

| Independent J5 comparison | Result |
| --- | --- |
| Program including reset, relocated startup, validity record and resident loader | 8,192 of 8,192 words matched |
| User IDs and configuration | All four IDs and the configuration word matched |
| EEPROM A02–AFF | 254 of 254 bytes matched, including format 07 |
| EEPROM A00–A01 | Stored `77 BA`, calculated `F8 E7` |
| Total | 8,451 of 8,453 writable addresses matched |

Only J5 established the second stale checksum byte. No calibration,
sensor, load or appliance operation was tested.

## How this differed from December 18

The [December 18 preview report](https://github.com/OpenMaxFire/OpenMaxFire/blob/63e09ba9968127608708f703141c3530d999980d/docs/app/validation-20261218.md)
records five OMF-BL v1.1 program transfers and four complete image matches.
A separate J5 restore of the spare's 2.06 backup matched all 8,453 addresses.

The earlier 2.02 → 2.70 run stopped at a different point. The source
read at AR04 received no matching reply amid 128 telemetry frames over
12.175 seconds. The host sent no settings writes or checksum request.
J5 found 57 EEPROM differences. On December 19 AR04 succeeded on the first pass.
Recovery from a missing reply therefore remains untested on the board.

## What the host timing tells us

The first interval starts at the last delimiter of the AR02 response.
All offsets marked `+` start at the host's `CW0100` log entry. The last
column comes from the programmer. Both 2.70 runs used 19,200 baud. The
2.06 target used 9,600 baud. The host logged requests before sending
them and replies when read. Those times cannot establish when individual
bytes arrived at the PIC.

| Migration | Fields changed | AR02 to CW | Next request | First AR00 result | J5 checksum |
| --- | ---: | ---: | --- | --- | --- |
| 2.06 → 2.70, passed | 11 | 30.214 µs | AR00 +255.754 ms | `F8` +271.892 ms | `F8E7` |
| 2.71 → 2.06, passed | 11 | 66.588 µs | AR00 +255.766 ms | `70` +271.586 ms | `7068` |
| 2.02 → 2.70, failed | 55 | 43.431 µs | CR00 +255.790 ms | `77` +543.597 ms | `77BA` |

All three runs logged one checksum request and no echo. Both 2.70 runs
shared the last 23 outgoing commands through that request. The failed run's
pre-command interval fell between the two successes. Checking identity
first gave it more time before AR00. These records do not support a longer
host delay as a fix. The two 2.70 readbacks were identical outside
A00 and A01, ruling out a stale serial reply as the sole explanation.

## Did the checksum handler run?

**The strongest explanation is that the handler never completed.** The
evidence cannot distinguish delivery loss, a parsing problem or another
internal execution path. The host received `T1200` at +385.772 ms between
the CR0B and CR0C replies. Under normal reply ordering this samples status
after the checksum request. Both successes showed `T120F` later, at about
+4.402 s and +2.030 s. The observation times differ.

The offline PIC model used the 2.70 program and the recorded command
prefix. The handler checks the stored checksum and then the format.
With format 07, the format check sets bit 3 even if both stores fail.

| Evidence at the equivalent response boundary | Stored checksum | Low four bits of T12 |
| --- | --- | --- |
| Physical run, J5 and J3 observations | `77BA` | `0` |
| Model, normal completion | `F8E7` | `F` |
| Model, completed check with neither store persisting | `77BA` | `8` |
| Model, both bytes reverted after the check | `77BA` | `F` |
| Model, handler skipped | `77BA` | `0` |

The model also reproduced the observed combination with a receive gap.
A periodic check or another status change can alter T12 independently.
**T12 cannot establish handler entry or confirm a write.**

Across 346 parser simulations and 16 persistence controls, adding a pause
before the request fixed none of 42 internal-gap cases. Extending the
parser wait helped some gaps and could not recover missing bytes.
Emulator steps do not establish a hardware timeout.

## Host checks evaluated offline

The supervised bench host used the extracted 0.16.6 runtime with one
additional stop on contradictory replies. That stop did not trigger.
Two proposed changes were evaluated separately and together.

- Stop if a later parsed response contradicts an address already verified
  in the same read pass, including the closing identity check.
- Flag an invalid checksum when opening, refreshing or archiving an image.
  Clear outdated success messages and keep evidence export available.

Both the original and proposed hosts stopped at request 397 when
replaying 3,599 events. All 16 new regression tests passed and 22 earlier
scenario reports stayed unchanged. The matching 0.16.6 source suite was
unavailable. An older 0.16.5 compatibility run had three existing retry
assertion failures and one expected stop on contradictory data.
These proposals remain under review. This report changes no software.

## Smallest next observation

First compare the two recorded 2.70 endings using the same host and
adapter with a simulated peer and independent timestamps, leaving the
controller disconnected. A missing byte or gap at the adapter would
narrow the search. A clean replay would leave the original event open.

If a separately qualified bench trial later reproduces the failure, the
useful evidence is a synchronized passive capture of both UART directions
at the PIC from the final AR02 exchange through the first target read and
the next T12. Compare byte start times and framing with the host log.
Clean input would shift attention to receive handling and dispatch.
Only independent evidence of execution could establish handler completion.

The follow-up used existing records and emulation only. The failed spare,
original firmware and backups were preserved. Raw serial traces, device
images and local review patches are outside this public report.
