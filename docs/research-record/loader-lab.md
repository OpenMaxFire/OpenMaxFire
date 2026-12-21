# What the bootloader and custom firmware simulations proved

[Chip layout](#what-fits-on-the-chip) · [Interrupted updates](#recovery-when-an-update-stops) · [Startup discrepancy](#v11-readback-and-the-startup-discrepancy) · [Panel lamps](#panel-indications) · [Application patches](#what-changed-in-the-running-application) · [Evidence index](#where-to-check-each-result)

For the MaxFire 110/115, three independent results matter after a firmware change.

1. **Program storage** — Did every expected program word reach the chip?
2. **Startup** — Did control reach the application and did the application keep running?
3. **Settings** — Did all 256 EEPROM bytes match the intended configuration after restart?

A recovered application can answer identification with the wrong settings. In the
[two-build handoff study](../../research/bootloader/stress/other/handoff-results.json),
all 14 simulated programs recovered exactly. Twelve deliberately retained the
wrong settings format. All 14 kept the original EEPROM. A loader that preserves
settings cannot translate them on its own.

These are **offline experiments** on PIC16F877A code. No bench trial is included
in the counts. The public [prototype](../../firmware/openmaxfire/README.md)
covers v1.0. The later records describe development builds. See the
[bench comparison](https://github.com/OpenMaxFire/OpenMaxFire/pull/10) for the
separate physical observations and [safety guidance](../../SAFETY.md) before
interpreting a result as evidence for service.

## Why seven histories represent four versions

The two starting images are a preserved 2.02 controller read and the 2.06
factory programmer image. A sparse update leaves some old instructions behind.
Replaying those updates yields another five reference layouts. Each is a
specific history of the program area, independent of the settings on the chip.

| Application | Expected settings format | Histories | Application entry, PIC words | Erased application words by history¹ |
| --- | --- | ---: | --- | --- |
| 2.02 | 04 | 1 | `1800` | 6 |
| 2.06 | 05 | 2 | `1800` | 6 / 76 |
| 2.70 | 07 | 2 | `1800` | 6 / 56 |
| 2.71 | 07 | 2 | `1825` | 6 / 15 |

¹ The 2.02-derived history comes first. Only six positions were blank in
every reference. Reordering sparse updates produced 18 distinct modeled
layouts. Only seven matched the trusted references. This distinction explains
the difference between a **16-pair** version matrix and a **49-pair**
program-history matrix. Both include reinstallations.

## What fits on the chip

The physical program contains 8,192 words, each 14 bits wide. The logical
application contains 7,808 words. Its first four instructions move to the
reserved region because the physical reset vector points to the loader.
Counting the relocated instructions twice would overstate the available space.

| PIC word addresses, hexadecimal | Length | Purpose |
| --- | ---: | --- |
| `0000–0003` | 4 | Physical reset stub |
| `0004–1E7F` | 7,804 | Application body, including its interrupt vector |
| `1E80–1E83` | 4 | OMF application validity record |
| `1E84–1E87` | 4 | Relocated application startup |
| `1E88–1FFF` | 376 | Maximum resident code area |

The last three ranges share a **384-word reservation**. The v1.0 build used
376 executable words. An independent stress-study variant used 375. V1.1
fit program readback in 374, leaving two. The v1.1 startup experiment used
all 376. An intermediate size study (`study.lst`) reported 358 assembled
words including the four reset words, or 354 resident words. That figure
describes a trial before the final panel implementation. **V1.2 has zero
spare resident words.**

V1.2 combined the CRC comparison with the existing scan, reused working
memory during invalidation and shared code between checks. Aligned four-word
writes simplify address handling. The complete address remains available
for readback. The design kept per-request checks, row comparisons, a final
whole-application CRC and a separate check on every startup. A CRC detects
accidental corruption. It cannot establish authorship, compatibility or safe
operation. There is no second image for automatic rollback.

## Recovery when an update stops

A complete OMF update uses 1,952 four-word data rows. Clearing the validity
record first and committing it last brings the total to 1,954 modeled row
writes. A complete resend starts at the beginning. Reading a failed image,
identifying its loader and completing a recovery are distinct tests.

### V1.0 and the separate 375-word experiment

The [archived stress study](../../research/bootloader/README.md) crossed
seven source histories with seven targets on **each** build. Its
[98 matrix rows](../../research/bootloader/stress/Update-matrix.csv) include
191,296 simulated restarts after accepted rows and 1,176 complete resends
at selected checkpoints. Every resend matched all program words and reached
entry twice. The shorter one-source sweeps overlap this experiment.

| Test | Result and interpretation |
| --- | --- |
| [Initial installation](../../research/bootloader/stress/install/README.md) | All 14 intact installations retained application and EEPROM. Erasing the resident removed the J3 response. Eight damaged residents gave the expected replies but missed entry on restart. |
| [Link faults](../../research/bootloader/stress/other/link-results.json) | Per build, 1,214 packet mutations over seven phases, 1,953 duplicates and a chain of 64 interruptions. Recovery after the chain succeeded. Repeated identification held a valid image in the loader until silence. |
| [Write faults](../../research/bootloader/stress/other/write-results.json) | Per build, 50 of 54 transient injections disarmed the transfer. Four already matched the intended words. Four consecutive persistent failures still allowed recovery replies. A resend succeeded only after removing the fault. A lost final reply left the target installed in the test. |
| [Damage after installation](../../research/bootloader/stress/other/damage-results.json) | Each build faced 560 torn markers and 84 partial-data cases across the seven histories, plus stale records and bit changes. Damaged images waited for recovery. |
| [Wrong program](../../research/bootloader/stress/custom/README.md) | Both residents accepted a deliberately looping program with a correct CRC. Recovery required a separate reset and a full known-good transfer. |

These fault injections locate failure boundaries. They cannot estimate a
field failure rate or the outcome of a voltage collapse during a flash pulse.

### Measured in the v1.0 model

The [cycle-counted 2.06 case](../../research/bootloader/audit/timing-results.txt)
distinguishes the initial scan from the update window. On a valid image at
a nominal 10 MHz, UART enable came **0.851 s** after reset. Handoff followed
at **2.528 s**. Only the intervening **1.678 s** was the idle serial window.
This model excludes power supply decay, oscillator startup and USB delays.

In a [separate 2.71 comparison](../../research/bootloader/audit/adc-results.txt)
the application, synthetic format 07 settings and entry point `1825`
were identical. No serial probe ran. All values below are hexadecimal.
The last column records the first access to the shared branch byte.

| Modeled handoff | First `2C` read at `02F6` | First ADCON0 write at `02FF` | ADCON0 at end of trace | RAM `70` at `18A5` |
| --- | --- | --- | --- | --- |
| Stock | 00 | 81 | 81 | 00 |
| OMF v1.0 | 49 | C9 | E9 | FF |
| Same OMF state with only `2C` cleared | 00 | 81 | 81 | FF |

All three began with the same `81` write at `0223`. Clearing one byte restored
the observed sequence of analog selections but left the branch difference.
This comparison used 100,000 model steps after entry with accelerated
delays. It establishes a difference in register writes, without measuring
a physical sensor or assuming that real power-on RAM starts at zero.

### V1.1 readback and the startup discrepancy

The focused C interpreter and host adapter trial covered 2.02 → 2.06 and
the reverse. In each direction two backup reads matched without writing,
1,952 data rows transferred, all 8,192 words matched and application entry
was reached. A busy read was refused. After interruption at two data rows,
a recovery read matched the partial image and a fresh resend succeeded.

The 16,384-byte stream contains program memory, including the resident.
It excludes settings, configuration and user IDs. Two agreeing reads help
detect inconsistent reception. They cannot establish original ownership
or detect an identical error in both copies.

A startup probe turned out to change what the model observed. With the
stock model's zero-initialized RAM, the first differing analog channel
selection on 2.06 occurred at instruction `0328`. V1.1 left a checksum byte
in RAM `2C`. A loader greeting overwrote it. A separate branch still saw
the previous idle address in `70` or `71`.

| Comparison across four firmware versions | Analog selection matched stock | Early branch matched stock |
| --- | ---: | ---: |
| V1.1, no probe | 0/4 | 0/4 |
| V1.1, greeting before launch | 4/4 | 0/4 |
| Model clone clearing only `2C` | 4/4 | 0/4 |
| Startup candidate clearing all three, seven scenarios | 28/28 | 28/28 |

The 44 traces include four stock references. The seven candidate scenarios
were ordinary reset, greeting, dirty RAM, a partial greeting, an unknown
request, a full readback and a complete reinstall. The candidate retained
the v1.1 greeting. The reply alone could not distinguish those builds.
The carry flag still differed from stock. This was a comparison of two
early behaviors, with no claim that every later instruction ran identically.

**Why 2.02 sometimes carries an asterisk.** The unassisted startup trace
reached only one early state dispatch. Some later application tests seeded
the Off state at that first dispatch because the emulator lacked the
required CCP1 event. The substitution occurs after the loader hands over.
It does not participate in checking the program, but those application
results cannot establish unassisted cold startup.

### V1.2 verification

The C interpreter checked the assembled instructions and complete program.
The Python model separately observed startup, display strobes and inherited
timer state. A focused suite completed all 34 cases with the extended
emulator checks enabled.

| Test | Recorded result | Scope |
| --- | ---: | --- |
| Complete history transfers | 49/49 | Every source and destination, including same-image updates |
| Reset after an acknowledged data row | 13,664 | One 2.02 source × seven targets × 1,952 rows, before commit |
| Instruction boundaries during the first row | 2,583 | A single 2.02 → 2.71 transition |
| Damaged packets and illegal or out-of-order addresses | 128 and 393 | Single-bit changes of the first data frame and separate invalid address trials |
| Damaged boot and wrong whole-image checksum | 63 and 7 | Nine damage cases per layout, plus one failed commit and successful restart per layout |
| Full pre-update program reads | 14 | Two each, no write during backup |
| Active transfer and recovery reads | 7 each | Busy reads refused. Interrupted memory, resend and final reads compared for each layout. |
| Startup comparisons | 28/28 | Four applications × seven scenarios for the selected analog and branch observations |

In a separate warm-entry comparison, an inherited CCP1 timer setting could
keep resetting Timer1. On 2.71 the v1.1 control saw 78 compares and had
still not handed off at four million instructions. V1.2 cleared that state,
recorded zero compares on all four applications, and reached the expected
entry point in each case. This explains a model failure during a warm
branch. It does not establish the cause of physical reconnection failures.

**A corrected test boundary.** An early warm-reversion run reported
“loader accessed EEPROM.” The trace still included normal application reads
from before entry. The revised check first verifies unchanged settings and
no unexpected application writes, then starts the loader event record at
the reset vector. The repeated case restored the original application and
compared all 8,192 words. This correction did not add EEPROM handling to
the loader.

### Panel indications

| During a known v1.2 loader session | Expected heat-level lamps in the model |
| --- | --- |
| Valid image waiting to start | All dark |
| Invalid image waiting for an update | All on, then all off, about 0.42 seconds each at nominal 10 MHz |
| Receiving verified rows | Odd and even lamps alternate as the next address crosses each 32-word boundary |
| Inactivity after invalidation | Returns to the all-lamp waiting pattern |
| Successful handoff | Lamps cleared, then application control |

The test traced actual modeled pin transitions. It used four initial
input patterns, checked 66 consecutive verified rows across an address
wrap and observed the stall and valid-start cases. Identification and
arming alone did not advance the display. There were no secondary latch
pulses in these traces and the shared pins returned to inputs. Repeated
polls can delay the idle pattern. The clock estimate, physical lamp order
and operation with a connected panel remain unverified. A pattern cannot
confirm a completed write.

## What changed in the running application

The patch revision belongs to the application. It is separate from the
resident version and the factory firmware number. The tests progressed
from a recovery experiment on all seven histories to a single combined
development option for **2.71 on OMF-BL v1.2**.

| Revision | Name in the records | Main question | Scope |
| --- | --- | --- | --- |
| 1 | v1.0, A1 | Can the application identify the patch and reject an unsafe entry request? | Seven histories, instrumented emulator |
| 2 | v1.1, A2 | Does a different receiver preserve command behavior while guarding recovery? | Seven histories for receiver comparisons, six post-install migration cases |
| 3 | v1.1 RX, A3 | Can the receiver run without the recovery experiment? | Both 2.71 histories, ordinary reset |
| 4 | RX + ID, A4 | Can a running program recognize its loader? | Two 2.71 histories with four resident types, source experiment |
| 5 | v1.2, A5 | Can the receiver, loader hint and guarded entry coexist? | Both 2.71 histories with OMF-BL v1.2 |

### Revision 1 and the difference between Off and cold

An early 2.70 run exposed a timing issue. A Timer2 event could change the
state during the command check. The revised guard took a consistent snapshot.
The separate instrument discarded stale observations if it saw a non-idle
state. The model examined sensor freshness, fan feedback, pending starts,
outputs, alarm state and serial activity. A separate virtual instrument
required four consecutive observations with an independent cold reference.
Four observations establish no real cooldown duration.

**There is no physical cold reference for this entry path.** The instrument
supplies a condition the real PIC cannot present. With that condition
absent, even an idle, apparently cool application must refuse. A warm branch
retains peripheral state, unlike a hardware reset. No test here qualifies
software entry on a physical stove.

The initial patch changed 90 words on 2.02 and 88 on each later layout.
Each of the seven comparisons recorded the following outcomes.

- Of 256 controller reads, 254 matched stock and two carried the new marker.
  All 256 EEPROM reads matched. Unsupported register reads took 6–73 extra
  steps on 2.02 and 6–8 on later versions.
- The model matched 24 completed controls and stopped two more at 50,000
  instructions on both versions. The forced telemetry comparisons covered 22 matching slots on
  2.02, 30 on 2.06 and 2.70, and 31 on 2.71.
- Each layout recorded 759 native refusals, 25 virtual instrument refusals
  and 65 interrupt-boundary refusals. Malformed or truncated requests covered
  270 cases across 30 ring positions on 2.02 and 261 across 29 positions
  per later layout.
- From the same qualifying **virtual** state, one branch let the entry window
  expire and confirmed the patched identity. The other branch restored the
  original application, retained OMF-BL and compared all 8,192 words.

The separate C loader exercise ran 49 patched-to-patched transfers,
seven stock-to-patched and seven patched-to-stock. All 56 interruption
trials recovered after a full resend. Seven wrong checksums and seven
post-commit bit flips were caught. These are application replacements
under the resident loader.

### Revision 2 and the receiver

An arriving character could interrupt the stock application while it
selected a byte from its receive queue. The candidate briefly deferred
the receive interrupt, rechecked the count, removed the byte and restored
the prior interrupt state. It discarded partial commands after a flush
or overflow. A valid digit replaced by a different valid digit can still
look like an ordinary command.

The single-arrival PIC sweep covered **70,787 candidate cases**. The 2.02
layout contributed 10,409. Each of the six later histories contributed
10,063. The seven stock controls separately reproduced a substitution on
each history. The sweep varied wrapping, queue occupancy, flush, overflow,
interrupt masks, error flags and timeout boundaries. It did not test a
continuous physical stream.

Across all seven histories the application comparison checked 3,584
addressed reads, 28 EEPROM write/read pairs, 168 completed controls and
204 forced telemetry slots. Fourteen bounded traces for CW05 and CW0A
checked signal order. In the later two versions the stock CW0A path needed
58 more instructions to catch up with six candidate transitions. Completion
of those two routines remains unproven.

The six post-install migration cases included 2.02 → 2.70 on both histories
and one each of 2.02 → 2.06, 2.71 → 2.06, 2.06 → 2.71 and 2.02 → 2.71.
One 2.70 run deliberately lost a reply. The 312 modeled writes matched
the plans. All six restarts matched the entire target EEPROM. The transport
delivered whole requests, so this test isolates settings behavior from
character timing. No 2.02 target was used in this set.

### Revisions 3 and 4 separate communication from identity

Revision 3 retained the stock entry path. It changed 161 application words
on each known 2.71 history. Both completed the 04 → 07 and 05 → 07
examples after modeled restart, including one lost response per 05 case.
The receiver had no software recovery handler.

Revision 4 added a read-only loader hint. The application sampled the low
bytes of four fixed words twice. It could not select an arbitrary address.
Each 2.71 history correctly identified stock and OMF-BL v1.0, v1.1 and v1.2
in the model. The query preserved storage, EEPROM access context and the
running session. All 1,056 interrupt trials passed across 33 reader instructions,
four positions and eight combinations. All 32 busy cases declined access and
32 altered samples lost recognition. **Changing a word outside the sample
left all eight hints unchanged.** The four-byte sample cannot verify the
whole resident or establish permission to update.

### Revision 5 combines the three functions

Compacting status handlers made room for the fixed reader while retaining
the guard. Both 2.71 histories differed from stock at 316 of 7,808 logical
words. A change count against a previously patched image uses a different
baseline. Each history matched all 792 status combinations, 512 addressed
read expectations, four write/read comparisons, 24 completed controls and
31 telemetry slots. Two extra control traces remained bounded. On the
factory-derived history the **candidate** needed 58 additional steps to
match six remaining transitions. The direction of that offset differs from
the earlier receiver test.

Across both histories, 256 interrupt trials passed. Eight altered samples
and eight busy states were rejected. In one deliberately selected timing
phase all 42 intact commands replied correctly. Four incomplete commands
stayed silent and the next four intact reads succeeded. Both histories
repeated the native, instrument and timing vetoes and 261 parser cases
per history. Instrumented entry and return to the application succeeded.

| Synthetic source → target | Copied / defaulted fields | Missing response per history | Field writes + checksum writes per history | After modeled restart |
| --- | --- | --- | --- | --- |
| 2.02/04 → 2.71/07 | 58 / 24 | None | 74 + 2 | 256/256 bytes matched on both histories |
| 2.06/05 → 2.71/07 | 70 / 12 | One AR04 reply | 9 + 2 | 256/256 bytes matched on both histories |

Field counts describe the destination schema. Write counts describe changed
bytes in these particular synthetic examples. The host performed the
conversion after the application started. Matching bytes leave calibration,
real power-loss behavior and physical J3 migration reliability open.

## Where to check each result

The [public audit and stress evidence](../../research/bootloader/README.md)
contains original manifests, test methods and limitations. The following
names locate later reports in the corresponding private development
records. They are an index for maintainers, not files required by users.

| Question | Development record |
| --- | --- |
| V1.1 backup and startup | `firmware/openmaxfire/verification.json`, `startup-candidate/README.md`, `offline-validation-0.16.6.md` |
| V1.2 display, transfer and timers | `firmware/openmaxfire/v1.2/verification.json`, `verify_omf_bl12.py`, `omf_sweep.py`, `regressions.txt` |
| Original application guard | `OpenMaxFire-Patch-v1-Results.md`, `OpenMaxFire-Patch-v1-Verification.json`. The latter matches the retained `patch/verification.json` byte for byte. |
| Receiver and migrations | `offline-validation-0.16.8.md`, `rxq.json`, `verify_receiver_application.py`, `verify_receiver_migration.py`, `rx-check.json` |
| Running identification and combined build | `patch/loader-id-verification.json`, `patch/cfw12-verification.json`, Preview 10 and 11 offline reports |

These rows refer to separate builds and often overlap. A count of model
events, instruction boundaries or settings bytes is never a count of
independent installations.
