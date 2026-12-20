# OpenMaxFire bench results, December 19, 2026

**Later stock tests.** After preserving these results, the team used the
same spare for a [separate stock loader study](stock-j3-20261219.md).
Three stock transfers passed full readback and cold acceptance. The last
verified state was stock 2.70 with format 07. The mixed state below
belongs to the earlier OMF-BL work.

**Update for 0.16.7.** The later [J3 investigation](#j3-investigation-with-0167)
stopped before any settings write. The earlier 0.16.6 checksum failure
below describes a different run on the same spare. Keep the spare out of
service. At the end of that run it held 2.70 with format 04 settings.
The [receiver follow-up](#j3-receive-buffer-race-in-270-and-271) reproduces
missing and wrong-address replies in both stock application models.

**The 2.02 → 2.70 program transfer passed. The settings migration failed.**
The spare ran 2.70 after the J3 transfer. An independent J5 read confirmed
every program word and all 254 settings bytes from A02 through AFF.
The two checksum bytes still held `77BA` from 2.02. The new settings
required `F8E7`. The preserved failed image is diagnostic evidence.
Its settings are invalid for recovery or appliance use.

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

## J3 investigation with 0.16.7

### What the saved bench records show

The designated spare was restored from its 2.02 backup before the 0.16.7
trial. The 2.70 transfer through OMF-BL v1.1 completed. An independent J5
comparison matched all 8,192 program words. The source settings scan
missed ARA0, restarted once and missed AR2C. It stopped before the first
settings write. All 57 differences from the planned image were in EEPROM.
The old format 04 checksum was still valid for that layout. The host
checksum write, migration to 07 and cold acceptance remain unverified.

J5 exports bracketing the diagnostic scans agreed with the preserved
post-stop image at all 8,453 compared locations. Ten scan attempts span
nine host recordings because two scans shared a session.

| Recorded check | Result |
|---|---|
| Complete scans | 2 of 10 |
| Identity reads | 72 of 72 matched |
| EEPROM reads | 1,178 of 1,186 matched, seven missing, one wrong address |
| Missing replies | Telemetry continued during 5.25 seconds of extra listening |
| Wrong address | AR57 received an AR77 response after 10.547 ms. Its value matched A77 in the independent backup. |

The recording contains no earlier AR77 request in that session. A reordered
scan later missed AR57 and another scan read it correctly. Longer waits
and scheduling relative to telemetry did not reliably prevent the failures.
Host timestamps include buffering and cannot establish which bytes arrived
at the PIC or when.

### What the offline replay established

The offline pass checked the original evidence against its manifests and
reproduced the archived experiments. It opened neither physical interface.
The private inputs included the diagnostic recordings, the stopped
migration, the program readback and the EEPROM reference. Raw captures,
memory dumps, firmware images and local test patches are excluded here.

In the 2.70 model, an interrupt can update the producer position between
two foreground reads of queue state. The consumer then combines the old
count with the new position. At one selected timing it read the last
character twice and answered AR77. At another it read the count itself
as a command character and sent no reply. Both occurred with all four
request bytes delivered intact, without an active telemetry sender.
Four different initial buffer contents gave the same outcomes.

| Selected AR57 start offsets | Correct | AR77 | Silent |
|---|---:|---:|---:|
| Stock 2.70 | 28 | 15 | 8 |
| In-memory count recheck | 51 | 0 | 0 |

These 51 timings deliberately target the failure. They cannot estimate
a bench failure rate. Omitting the third character also produced AR77
in both models. A queue flush during dequeue could still underflow the
count. Separate 2.71 instruction tests reproduced the earlier wrong-address
patterns. A race is a credible explanation, but these records cannot
identify the cause of each physical failure or the earlier checksum issue.

### J3 receive-buffer race in 2.70 and 2.71

**Both stock applications can lose a read or answer for another address
even when the PIC receives all four characters.** The emulator reproduced
the race in both revisions. The bench records cannot establish which
failure mechanism occurred on the physical controller.

The receiver stores characters in a ring with 29 slots numbered 0–28.
The main loop finds the oldest unread byte by subtracting the unread
count from the next write position, wrapping around the ring if needed.
It reads those two values separately. If the receive interrupt stores a
new character between those reads, the main loop can use the old count
with the new position. It can skip a byte, read another twice or, during
wraparound, read slot 29. That location holds the unread count itself.

| Intact request | Selected stock 2.70 emulator result | What the bench recorded |
|---|---|---|
| `AR57` | Reading the last digit twice produced `AR77` with A77's value. Reading the count as a command character produced silence. | Both symptoms in separate scans |
| `ARA0` | `AR00` or silence | Silence during the first migration scan |
| `AR2C` | `ARCC` or silence | Silence after the scan restarted |

The wrong-address replies for ARA0 and AR2C occurred only in these
simulations. In separate controls on both revisions, omitting a single
character could also explain `AR57` → `AR77` and `CR0D` → `CRDD`.
An interrupt reproduced `ARAB` → `AR0B`, while none of the four single
omissions did. The tests do not link this application defect to a loader
transfer failure or prove why the earlier checksum command failed.

#### Emulator correction and regression results

The follow-up went beyond the initial count recheck. It briefly deferred
the serial receive interrupt while the main loop selected and removed
one byte, then restored the previous interrupt state. Other interrupts
remained enabled. A flush, overflow or flagged receive error invalidated
the partial request. The parser checked both hexadecimal digits and used
Timer1 alongside a finite polling limit to bound the wait for more input.

| Selected timing trials across 2.70 and 2.71, layouts 04 and 07 | Correct | Wrong address | Silent |
|---|---:|---:|---:|
| Stock application | 1,121 | 75 | 40 |
| Final emulator correction | 1,236 | 0 | 0 |

The tests varied starting position, interrupt timing, prior traffic and
buffer contents. These deliberately selected trials measure coverage.
They do not estimate how often a board will fail.

- Each stock revision selected the wrong byte in 361 of 9,922 ordinary
  interrupt placements at five queue depths. The corrected model matched
  the reference queue in 92,568 arrival and 138,852 flush cases across
  both revisions, all 29 positions and depths 1–28. The different
  instruction paths and depths give different test counts.
- All 5,404 recovery checks returned the expected next read after invalid
  or discarded input. In 5,784 additional tests a flush arrived with the
  next request already starting. That request succeeded exactly once.
- All 256 EEPROM addresses and six identity registers matched in each
  revision and layout combination. Telemetry matched stock in 122 sender
  slots and remained intact in 320 overlapping read trials.

**A timing limit remains.** The added deadline recovered all 48 selected
4 ms gap cases missed by the first queue guard. At 1.6 ms a truncated
request could still merge with the next one, producing 32 missing and
16 wrong replies in 48 controls. The parser can consume a new request's
first letter as a valid final hexadecimal digit. These simulated gaps
are not host delay recommendations.

The follow-up used synthetic inputs and reconstructed settings. Neither
physical interface was opened. No flashable image was produced. Another
scan of the unchanged spare would leave the characters received at the
PIC and the actual queue position unknown. A useful future comparison
would independently count receive errors, discarded bytes and parser
rejections alongside the host results. That instrumentation remains
unqualified for hardware.

### Host verification tests

The proposed host changes inspect pending and partial replies at settings
boundaries, including before a write, during settling and after the closing
identity. They preserve the stop on contradictions and never repeat a
settings write automatically. Replaying 218 migration reads and 94 reads
from the wrong-address session stopped at the recorded failures with zero
settings writes. Replay preserves byte order only.

| Synthetic check | Outcome |
|---|---|
| 49 split replies | False verifications fell from 12 to zero with the fragment check. Six late matching replies also stopped. |
| 1,274 broader arrival schedules | The follow-up checks reduced false verifications from 52 to two. No further write followed an observed fragment of the injected reply. |
| 1,337 wrong addresses and 2,331 queue cases | Zero false approvals in either sweep |
| 1,365 settings fault cases | Zero unexpected writes |
| Local headless regression suite | 1,083 passed, 67 skipped, zero failures |

In the two remaining false verifications the contradiction arrived only
after both final checks. In ten other schedules one additional write
preceded the first observable byte, then the host stopped. In a separate
control for each of 256 addresses, a delayed matching response paired
with a lost genuine reply could give the same host-visible transcript as
a clean run. The protocol has no transaction identifier. Independent
readback remains essential. These constructed cases overlap other test
coverage and do not show that stale replies occurred on the bench.

This is a documentation update only. The candidate remains local. No
receiver correction has been qualified on the board, and no release,
production lock or recovery requirement changed.
