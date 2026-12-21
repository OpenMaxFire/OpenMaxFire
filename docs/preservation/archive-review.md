# Archive reconciliation, 20 December 2026

The [preservation manifest](../../preservation/MANIFEST.md) identifies
originals. The [image comparison method](image-identity.md) explains how
to compare the underlying PIC contents independently of filenames, text
encoding and record order. This supplement reconciles later local copies,
reconstructed updates, simulation studies and design records with the
public archive. It does not add a new original.

## How many original 2.02 reads survive?

**One authenticated, pre-write, full-device capture.** An early analysis
described three named reads as identical. The chronology in the
[original recovery report](../reverse-engineering/firmware-2.02-recovery.md)
and [preservation record](../../preservation/PROVENANCE.md#original-controller-firmware-202-line)
supersedes that count. The August emergency restoration changed what a
subsequent reading could prove.

- Two numbered local exports and three copies under the archived PICkit
  name were available in this review. All five have the exact file digest
  in the public manifest. One of the latter copies was identified as a
  programming **input**. There is no separate provenance for three
  independent full reads before the first write.
- Three matching earlier [J3 settings reads](../../research/live/2026-08-22-fw202-format04/README.md)
  support the identity of the archived image independently. Each covers
  256 EEPROM bytes. They cannot establish three complete program reads.
- The stock reset and fixed resident agree with factory 2.06. The
  applications differ at 7,478 logical words. Preserve the original
  controller image, later copies and recreated spares as separate classes.

## Three files labeled as failed 2.06 reads

All three have different file digests. Each passed Intel HEX record
checks and supplied exactly 8,453 writable locations. This review decoded
each independently and compared it with the complete factory PICkit
image extracted from the [2.06 package](../reverse-engineering/firmware-2.06.md).
The local factory comparison file itself matched that reference.

| Group | Files | Differences from factory 2.06 | What can be concluded |
| --- | ---: | --- | --- |
| Two first-read labels, including the one marked dead | 2 | None at any of 8,453 locations | An apparently failed board can leave a file with factory contents. No programming defect can be assigned from these two files alone. |
| Third-read label | 1 | Four program words at 0004–0007, 25 differing bits in total | One application row differs, beginning at the interrupt vector. Reset, relocated start, resident, IDs, configuration and all 256 settings bytes agree. |

All addresses here are word addresses. The third file's four differences
are neither erased words nor a simple byte reversal of the factory row.
This is a different signature from the [August 2.02 startup damage](serial-evidence.md#the-august-failures-and-what-changed)
at 1E84–1E86. The files do not establish the board, time order, physical
symptom or tool action that caused the differences. Keep each original
unchanged. None is promoted to an independent factory source.

## The reconstructed 2.02 Downloader

No original Bixby 2.02 Downloader distribution or paired BixCheck release
has been authenticated. The separately assembled preservation kit contains
a reconstruction. The complete programmer original and the reconstructed
update carry different information.

- The standalone update and the packaged member were byte-identical.
  All 11 entries in the reconstruction package's checksum list matched.
- An independent decode of 976 data records plus EOF yielded contiguous
  logical addresses 0000–1E7F. All 7,808 words matched the original after
  mapping the four relocated words back to the beginning. No resident,
  settings, IDs or configuration accompanied the update.
- The preserved offline tests report both file-reader paths in BixCheck
  5.0.21, 5.5.00 and 5.5.01 accepting every address/value pair. Their
  488-block streams matched the vendor model. This establishes parser
  compatibility for the reconstruction.
- With four starting applications, the vendor model reproduced all
  8,192 program words of stock 2.02 and retained every starting EEPROM
  byte. This leaves a layout mismatch when starting with format 05 or 07.
  The OpenMaxFire model split out the entry, giving 489 program blocks.
  In the three crossing fixtures it also supplied six settings blocks,
  giving 495 total and format 04. The number of settings blocks varies
  with the input settings.

A physical Service transfer targeting the same logical application
cannot by itself authenticate this particular external HEX or establish
that BixCheck loaded it on a controller. The file cannot provision a
blank PIC. See [settings compatibility](settings-map.md).

## Can a stock J3 reader preserve the unmodified program?

**The in-memory experiment could read its own installed image. Installing
it changed the evidence first.** The original stock loader has no confirmed
full program export. The reader study tested two application modifications
only inside a PIC model. The reader was excluded from the portable build.

| Application | Erased logical positions with 2.02 history | With factory 2.06 history |
| --- | ---: | ---: |
| 2.02 | 6 | No corresponding reference |
| 2.06 | 6 | 76 |
| 2.70 | 6 | 56 |
| 2.71 | 6 | 15 |

Only six erased positions were common to the seven layouts. An omitted
address in a sparse update can already contain code. Changing the order
of sparse updates produced 18 modeled layouts. Seven matched trusted
references and eleven were rejected. These counts describe only the
selected inputs. Other controllers may contain different variants.

The common experiment occupied 32 positions and redirected one more,
replacing 31 nonblank words. An alternative tested with two histories
used 38 assumed blanks and one occupied position. The nine trials
produced 18 complete 8,192-word streams, one at handoff and one after
modeled restart per trial. They matched the **modified** programs.
Reconstruction of the original required a unique matching reference
for the missing words. All nine modeled restorations matched, with
unchanged synthetic settings. A successful reconstruction depends on
knowing the original and cannot authenticate an unknown original.

Keep the distinctions between [J3 settings, program export and complete
external backup](image-identity.md#what-to-preserve). An owner seeking
original-firmware preservation still needs a complete capture before
the first change.

## Hardware design records and physical evidence

The [public hardware index](../../hardware/README.md) and September
engineering folders describe several distinct designs. A later routing
study does not advance the qualification status of any of them.

| Design record | Preserved checkpoint | Scope |
| --- | --- | --- |
| [Minimal P0 cable](../../hardware/openmaxfire-j3-service-cable/README.md) | External FTDI and target-powered ADuM1201. The [September 9 log](../../research/live/2026-09-09-isolated-cable/README.md) records a 4.95 V reference and read-only 2.06 application communication. | One measured fixture. No general current budget, programmer test or physical loader transfer follows from that observation. |
| [Combined external-PICkit concept](../../hardware/openmaxfire-service-adapter/CURRENT_STATUS.md) | The public Rev A reference preserves interface and power requirements. Separate layout experiments remain design studies. | A design-input checkpoint has no first-article measurements. |
| Integrated Rev B experiment | Separate RP2040 proposal, isolated power and a diagnostics core. Its routing snapshot reports 107 nets, 930 trace sections, 237 vias and zero open links. | The draft leaves the J3 reference unloaded. Modeled connectivity provides no proof of insulation, electrical performance or programmer operation. |
| [Full replacement controller](../../hardware/openmaxfire-controller/CURRENT_STATUS.md) | Separate paused controller design. An earlier routing snapshot predates corrections to the source. | No production controller qualification. |

The Rev B diagnostics study recorded 18 native C cases and seven host
codec tests. Heartbeat, partial-frame expiry and settling intervals
were design inputs of 500, 100 and 25 ms respectively. Target-operation
outputs stayed disabled. There was no qualified RP2040 runtime. Return
paths, USB behavior, isolation, loads, footprints, manufacturing review
and first-article measurements remain open. No fabrication files or
private implementation are distributed here.

The [December bench evidence](qualification.md) used separate serial
and programmer interfaces. It does not qualify an integrated adapter.
The [main-board J5 evidence](../hardware/j5-continuity-evidence.md)
is board-specific. Connector names alone do not identify interchangeable
headers. Earlier mains-powered reports, a USB device listing and switch
state do not establish isolation or the board's supply voltage.
