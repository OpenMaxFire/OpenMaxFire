# OMF-BL and OMF-CFW history

**OMF-BL is the resident bootloader. OMF-CFW is a modified application.**
They have independent version numbers. A board can run an unchanged Bixby
application on OMF-BL. A response giving application version 2.71 does
not identify either the application patch or the resident.

[What was actually programmed](../app/preview-bench-20261220.md) ·
[Public prototype](../../firmware/openmaxfire/README.md) ·
[Memory map and identity](image-identity.md)

## Division of work

| Component | Responsibility | Evidence to retain |
| --- | --- | --- |
| Computer running OpenMaxFire | Recognize the source, back it up, choose a compatible destination, translate settings, calculate and verify the expected checksum, keep the transaction record | Original, reviewed plan, complete expected image, verification and failure stage |
| Bixby stock resident | Accept application data and host-prepared settings blocks before exit | Separate entry, block and exit results. It cannot return the complete program. |
| OMF-BL | Validate, receive, store and start a logical application. Later versions can export program memory. | Loader identity, integrity record, complete program comparison and boot outcome |
| Running stock or custom application | Expose application identity, settings and telemetry according to its protocol | Matched replies, complete settings, expected and stored layout, checksum and observed status |

**Settings migration stays on the host. OMF-BL will not implement it.**
For an OMF J3 update the application transfer preserves EEPROM. A host
that needs a different layout must reconcile settings separately after
startup or use an eligible external workflow. A correct application
transfer can therefore coexist with unusable settings. During J5
programming the host can prepare both regions in one image.

## Bootloader generations

| Resident | Distinguishing evidence | Important limits |
| --- | --- | --- |
| Stock | Compare the physical reset, fixed header and resident against the [preserved loader](../../reverse-engineering/firmware/stock-bootloader/manifest.json). The entry row belongs to the application. | A loader greeting cannot identify the program, history or board. |
| OMF1 v1.0 | Initial tagged validity record, ordered rows and application checksum. Idle version byte 49 hex. | No full J3 program export. Historical hardware results and simulator sweeps are separate. |
| H1 and startup experiments | Retained as separate candidate fingerprints. The v1.1 startup experiment shared its predecessor's greeting. | Never infer exact startup code from the greeting alone. Keep complete original exports. |
| OMF-BL v1.1 | Idle version byte 4A hex. Added program export. Its 374 executable words leave two erased words in the reservation. | A complete J3 export still excludes settings, user IDs and configuration. |
| OMF-BL v1.2 | Idle version byte 4B hex. Uses all 376 executable words, adds startup cleanup and panel indications. | The two four-word transaction rows complete the 384-word reservation. No rollback bank. |

The public checkout's [v1.0 stress study](../../research/bootloader/README.md)
covers two experimental builds and 98 source/target combinations. Its
191,296 modeled row-boundary interruptions and 1,176 full resends must
not be attributed to a later build. The private v1.2 results below use
one build. Neither series establishes a physical power-loss survival rate.

### Program integrity and recovery

The physical reset stub stays at 0000–0003. The application owns the
interrupt vector at 0004. OMF-BL places a tagged validity record at
1E80–1E83 and the application's four startup words at 1E84–1E87. The
resident occupies the final 376-word area. A bootloader-only change
can change metadata while leaving the *logical* application identical.
Never substitute a partial assembly output for a complete device image.

The loader checks the logical application at startup. A valid image gets
a finite recovery window. An invalid one remains in recovery if the
resident and reset path work. The first accepted data row invalidates
the prior marker before the application changes. The receiver requires
the next logical address and checks each four-word row against memory.
The commit checks the complete application and writes the validity record
last. The application CRC covers the relocated words first, then the
ordinary body, little-endian. It detects corruption without proving
authorship or calibrating settings.

There are 1,952 four-word application rows. A fresh complete resend from
the beginning requires an independently established eligible state.
The loader cannot restore a prior copy of the program or replace itself.
If reset or the resident is damaged, a J3 response or a settings journal
cannot provide external recovery. See [recovery evidence](qualification.md).

For v1.1 and v1.2, two matching reads can establish an 8,192-word program
backup. Preserve the raw **physical** program and compare the logical
application and loader exports separately. Pair it with a complete
settings capture from the same controller. A later full programmer export
can independently check those regions and supply the remaining device
information. Reading while a loader transaction is active is a separate
failure condition.

### Why a loader probe can change the result

The startup investigation used the same stock application behind
different residents. With the modeled RAM initialization, a loader
checksum byte left at RAM 2C affected the application's first analog
selection. A normal identification packet could overwrite that byte and
hide the difference. RAM 70 or 71 also changed an early branch. On 2.06
the first differing ADC selection appeared at program word 0328 even
though the identity queries worked.

| Application | First modeled read of RAM 2C | Branch using shared state | Byte |
| --- | --- | --- | --- |
| 2.02 | 0369 | 1886 | 70 |
| 2.06 | 031F | 1887 | 71 |
| 2.70 | 02F6 | 1880 | 70 |
| 2.71 | 02F6 | 18A5 | 70 |

V1.2 clears all three bytes before handoff. A separate warm-entry issue
involved a retained CCP1 compare resetting Timer1. In the modeled 2.71
control v1.1 saw 78 compares and had not handed off after four million
instructions. Clearing CCP1CON on entry in v1.2 produced zero such
compares and reached application entry. This result describes a model,
with no physical RAM initialization or peripheral timing guarantee.
A normal cold test must allow startup without either a loader query or
programmer activity.

### Panel indications and simulator boundaries

At a nominal 10 MHz the v1.2 model predicts dark heat-level lamps while
a valid image waits to launch. For an invalid image all lamps blink
together at about 0.42 seconds per half-cycle. During a transfer odd
and even groups alternate when verified progress crosses each 32-word
boundary. Identification and rejected rows do not advance the display.
Polling can defer the idle indication. The model recorded no secondary
latch pulses and released the shared pins before handoff. The detached
bench had no panel to verify visible order, timing or behavior. A lamp
pattern is insufficient evidence of successful programming.

The v1.2 verification record reports 49 transitions across seven stock
program histories, 13,664 row-boundary checks, 2,583 first-row instruction
boundaries, 128 single-bit packet faults, 393 address or order checks
and 63 corrupted-boot checks. Each category counts different events.
The readback controls include seven busy-transfer refusals and seven
interrupted dump, resend and post-commit comparisons. These are PIC
model results. See [Pass Two](https://github.com/OpenMaxFire/OpenMaxFire/pull/9)
for physical loader installation, program export and four J3 firmware
transfers.

## Application patch history

The private Preview 11 reader distinguishes the following **application**
markers. Numeric patch revisions are independent of release names and
bootloader version bytes. Marker recognition and install eligibility are
different decisions.

| Patch revision | Meaning in the records | Scope |
| --- | --- | --- |
| 1 | Early application patch and guarded recovery experiment | Historical recognition. Modeled cold reference. |
| 2 | v1.1 receiver candidate with the experimental recovery path | Laboratory evidence. The older loader study used this branch. |
| 3 | v1.1 RX, receiver correction only | Preview 8 physical J5 install. Requires normal power-cycle entry. |
| 4 | RX with a loader identification hint | Recognized by the marker reader. No separate physical install credited. |
| 5 | OMF-CFW v1.2, 2.71 application with receiver, loader hint and guarded recovery logic | Preview 11 paired with OMF-BL v1.2. Both saved J5 results matched. |

Preview 11 offers the combined v1.2 option for two known 2.71 histories.
Installation of a different resident requires the external route. With
the verified v1.2 resident already in place, the preview can offer an
application replacement over J3. Stock J3 rejects custom firmware.
Keep legacy images and their original tooling privately. The portable
catalog can recognize older fingerprints while omitting the old payloads
needed to reproduce them. A recognized older image is not a promise that
the current build can install or restore it.

### Identifying a running controller

1. Separate the running application version from its expected layout.
   The preview reads the stored format byte twice. Inconsistent or
   missing replies leave that value unknown. A format byte alone cannot
   validate a settings image.
2. The marker reader examines CRF0 and CRF1. A missing or invalid marker
   leaves patch identity unconfirmed. The stock version string alone
   cannot distinguish the modified 2.71 application.
3. Marker revisions 4 and 5 can report a loader hint using two matching
   four-byte samples from CRFC–CRFF. Missing, conflicting or unrecognized
   samples leave the loader unknown. An application report cannot
   authorize a write. Confirm the physical resident separately.
4. Preserve the logical application digest independently of the marker.
   An application, a loader and an EEPROM layout may all be recognized
   yet form an incompatible combination.

### Receiver correction and warm entry

The receiver candidate masks only the receive interrupt while selecting
and removing a queued character. It rechecks the count inside that
interval and restores the prior interrupt state, including a previously
disabled receiver interrupt. A flush or overflow cancels the partial
request. The [serial investigation](serial-evidence.md) explains why
this addresses a reproducible model failure without proving the cause
of every physical timeout.

**Software-triggered recovery remains unavailable on physical hardware.**
The guard requires an independent observation of a cold, idle system.
The test instrument supplies a final condition unavailable on the
PIC16F877A. A reported Off state, an absence of connected loads or a
recognized marker cannot substitute for that observation. Entry in the
instrumented model is a warm branch with inherited hardware state.
The physical route still uses a normal reset or power cycle under the
applicable fixture requirements. No release of the veto is implied.

### Combined v1.2 model results

The Preview 11 verification report covers two 2.71 histories. Each differs
from its stock reference at 316 of 7,808 logical words. This count compares
**stock with the combined application**. The 157 changed body words in
the first physical install compare **RX with the combined application**.

- Per history, 792 compacted status cases matched. The model also compared
  512 addressed reads, four EEPROM write/readbacks, 24 controls, two
  bounded display routines and 31 telemetry slots. One display trace
  needed 58 more instruction steps to reproduce six remaining transitions.
- Across both histories, 256 interrupt trials passed. Eight altered
  signatures and eight busy-memory observations were rejected. All 42
  intact timing cases replied correctly. Four incomplete commands stayed
  silent and the four following complete reads succeeded.
- Both 04 → 07 and 05 → 07 migrations reached the expected 256 bytes
  after modeled restart on both histories. Each 05 case included a lost
  reply. These do not count as physical J3 migrations.
- Each history exercised 759 native vetoes, 25 instrument vetoes, 65
  interrupt-boundary vetoes and 261 malformed or incomplete commands.
  Only the qualified simulated cold state reached the warm recovery path.

The private package reported 1,775 distinct tests in 195 modules.
Its 80 focused packaged checks overlap that total. The source, generated
firmware, build packages, per-controller evidence and raw traces remain
outside this documentation change.
