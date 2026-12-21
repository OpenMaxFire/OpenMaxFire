# What changed in OpenMaxFire 0.18 previews 1–11

These private builds targeted the Bixby MaxFire 110/115. They tested how the
app handles a real maintenance problem when the connection, the controller
and the saved files can each tell a different story. See the
[public application guide](../app/README.md) for the features in the public
checkout.

**The most important distinction is between a transfer and a verified result.**
An update can stop before sending anything, fail to confirm delivery, or finish
sending and then lose contact during verification. A successful programming
result can also be followed by a failed reconnect. The saved observations
below show all but the ambiguous delivery case in the guided previews.

## What happened on the spare controller

The [December preview bench review](https://github.com/OpenMaxFire/OpenMaxFire/blob/7acec1b78fb56cb4b835a86fc4db268bbcdf3316/docs/app/preview-bench-20261220.md)
reconciled activity records, 26 backup manifests and four J5 comparisons on
one reported MaxFire 115 fixture. These observations came **after** the
offline checks shipped with the corresponding previews. They have not been
counted a second time as new trials.

| Preview | Physical observation | What it establishes |
| --- | --- | --- |
| 3 and 5 | Two submissions stopped on permission errors, then two stopped on entry I/O errors after the source checks passed. | None of the four recorded a program transfer. A simulated reproduction of the same visible symptom cannot identify the electrical or OS cause. |
| 6 | Stock 2.70 → 2.71 acknowledged 489 program blocks. Both versions use format 07. No EEPROM block was sent. The verification scan matched 39 bytes before exhausting its retry budget. | Later 2.71 identification and three matching settings snapshots support startup and the intended settings. The original check failed. There was no independent full program comparison before the next change. |
| 7 | Stock 2.71 → 2.02 acknowledged 489 program blocks and six EEPROM blocks. The downgrade changed 35 bytes, retained 58 settings and dropped 24. | The running app matched identity, all 256 settings bytes and checksum. A later J5 export also matched all 7,808 logical application words. This comparison was retrospective. |
| 7 and 8 | One J5 result had identical stock 2.02 contents before and after. Another installed the 2.71 receiver-only variant and OMF-BL v1.2. | Matching identical contents cannot demonstrate recovery from damage. The receiver-only installation changed memory and matched its plan. It was patch revision 3. |
| 11 | Two combined installations of patch revision 5 matched all 8,453 J5 locations. Both automatic returns to J3 ended without a session. | Storage matched twice. Both reconnects failed. One later manual connection identified 2.71. The second install lacks a recorded cold acceptance check. |

The two Preview 11 targets had **the same logical application but 60 different
EEPROM bytes**. Each stored checksum was valid. One installation kept the
existing settings and loader code. The other converted 04 to 07 using 58
retained fields and 24 defaults. A valid checksum cannot establish that a
different controller's calibration is suitable. The intervening return to stock
2.02 has no successful Service receipt in the bench record.

## Why the workflow changed

The Pass Three design review reproduced a problem in 0.17.0+pass.5. Both
graphical interfaces could save stock settings, yet the general flash
permission stayed false. The dedicated stock J3 service and terminal preview
could already prepare a 2.02 → 2.71 update without J5. That difference led
to separate choices for updating firmware, preserving settings and recovering
a whole controller. A stock J3 settings backup contains no copy of the program.

The following observations come from the **software tests** unless a physical
report is explicitly identified. The host used Linux, Tk on a virtual display,
local Chromium, virtual serial endpoints, programmer doubles and PIC instruction
models. No appliance behavior follows from a successful simulation.

### Previews 1–2 · Getting to the right task

- Acceptance precedes the main application and device discovery. Checks covered
  decline, a missing acknowledgement, save failure, relaunch, a deleted or
  corrupted record, changed terms and unchanged terms across builds. The bundled
  text matched the release document.
- All 16 ordered stock pairs, including reinstalls, checked target identity,
  256 settings bytes, activity records and refusal of a second confirmation.
  The portable desktop selected 2.71 from the catalog. Chromium used a recognized
  Downloader file. Both started from simulated 2.02.
- Preview 2 separated connection, file choice, review and progress. A failed
  connection kept the selector open. The desktop chooser fit at 840 × 580.
  The web task list was checked at 390 pixels wide. Backing out preserved the
  simulated source.

### Previews 3–5 · One adapter, one session

**After PICkit use.** The owner reported that a manual J5 read with explicit
reset release restored J3 communication on stock 2.70. Preview 3 requested
IPECMD `-OL` for normal externally powered reads. During programming it
kept reset held through the independent comparison, then requested release
and checked the final export again. Intentional holds and socket power had
separate behavior. A failed release left the state unknown.

Two simulated backup-to-J3 transitions found 2.70, format 07, at 19,200 baud.
One virtual startup lasting 32 seconds connected at the 35-second probe.
The schedule allowed three seconds initially, then bounded retries at 10, 35
and 45 seconds from release, plus 90 seconds for 2.02. The later Preview 11
bench failures show why this schedule needs hardware evidence for each route.

**When a source check failed.** A backlog of 180 telemetry frames exceeded
the older 128-frame read budget. Preview 4 handled that backlog and verified
a modeled 2.70 → 2.71 update. It requested fresh marker information up to
three times. Silence, a partial marker or a changed identity could never
confirm an unpatched source. The panel and named fuel edit tests ran on all
four application profiles. A failed backup stopped the edit. A missing panel
reply did not cause a second button press.

**When the USB connection seemed lost.** Preview 4 could discard a good
session on duplicate Connect. Opening Flashing alone did not reproduce a
second open. Preview 5 checked the current identity on the same handle.
Two workspaces contending for a Linux pseudo-terminal observed a busy port,
then successful acquisition after release. Desktop and web recorded zero
additional opens from connection through backup review. A cooperating
application's exclusive lock cannot exclude every other program.

### Preview 6 · A countdown without a power-on cue

One queued byte reproduced a stop before the power-on prompt. The guided
path kept the port closed for the 20-second countdown, then recorded startup
input separately and required 400 ms of quiet within three seconds. More
than 256 bytes or a missing display acknowledgement stopped entry. The
ten-second identification window began only after the cue. Direct loader
identification retained its separate pending-input check.

The full-clock pseudo-terminal run queued eight bytes. The cue was ready at
20.415 seconds. No probe went out during an additional 300 ms display delay.
A modeled reply nine seconds after the cue was accepted. Both interfaces
also finished a simulated update with seven initial bytes. These timings
measure host behavior. They cannot measure board discharge.

### Preview 7 · What “settings invalid” could mean

The original repair planner used one error for an already correct layout,
an unknown layout and a bad checksum. That could incorrectly describe a
healthy 07 image after moving between 2.70 and 2.71.

| Observation | Private app response |
| --- | --- |
| No complete scan | Keep the stored state unknown. Identify the expected format separately. |
| Matching layout and valid checksum | Finish without proposing a repair. |
| Different known layout and valid checksum | Present a settings-only conversion for review. |
| Invalid checksum | Preserve the data and identify recovery from a verified earlier backup for that controller. |
| Acknowledged stock transfer with incomplete verification | **Verify Again** rechecks identity and settings in the same session. After reopening, compare a fresh scan with the saved update folder. Neither comparison resends the transfer. |

The 2.71 trial used an eight-second settling interval. An ordinary settings
backup allowed five retries. The separate follow-up comparison allowed up to
eleven recoveries. Six missing identity replies recovered automatically.
Twelve forced misses exhausted the budget. Both interfaces then verified
by reading again. A contradictory value stopped comparison immediately.
The test established behavior under controlled loss, without identifying
why a particular physical reply went missing.

### Previews 8–9 · Maintenance and recovery

The desktop introduced direct access to stored settings, backup comparison,
conversion and restoration. The programmer model recovered damaged settings
from a valid earlier backup while keeping the program intact. It rejected
a corrupt source and one from another controller. A simulated unfamiliar
2.73 controller allowed preservation and blocked programming.

- Each preview reported **64/64 J3 and 64/64 J5 model cases**. Each set
  comprised 16 ordered pairs across stock and OMF-BL v1.0, v1.1 and v1.2.
  The service model could inspect memory unavailable to a stock serial
  connection. Individual interface tests used representative paths.
- Preview 8 restored 16/16 settings pairs and checked unchanged program
  memory. Desktop changed and restored 292 editable values across the four
  profiles. The format 05 read-only byte at `A9A` contributes to the checksum
  and supplies no verified thermostat calibration for format 07.
- Encoding checks accepted 70,230 plans and rejected 3,080 inputs. Checkout
  returned 166 simulated passes and 14 indeterminate outcomes across 180
  examples. All 14 were on 2.02, rows 26–31 and 38–45. Field encoding and
  simulated feedback cannot establish operating limits.
- Preview 9 separated saving the original, exporting a reviewed file and
  authorizing a write. A changed source or target invalidated the plan.
  Tests delayed programmer reads, checked elapsed time and cleanup, then
  exercised matching, changed and ambiguous adapters. Returning to J3
  performed reads only. The programming receipt stayed available even when
  the six normal tabs could not be restored.

### Preview 10 · The missing identification experiment

The [earlier Service history](https://github.com/OpenMaxFire/OpenMaxFire/blob/7acec1b78fb56cb4b835a86fc4db268bbcdf3316/docs/app/service-history.md)
had no Preview 10 package to inspect. The development archive retained here
fills that gap. The **source-only** 2.71 RX + ID prototype read four fixed
loader words and returned a short signature. It shared space with the earlier
entry experiment and had no software reset. Installing the Preview 10 host
or selecting its ordinary RX preset did not install the prototype.

Both 2.71 histories identified all four modeled loader families, eight matches
in eight combinations. The host asked twice. Missing or conflicting answers
left the hint unknown without losing the running session. Changing controllers
cleared the old hint. Changes outside the sampled words went undetected in
all eight cases. That is why the hint could neither verify a complete loader
nor authorize programming. The retained source rebuild and original portable
ZIP matched byte for byte. The rebuilt identification report matched the
recorded experiment.

### Preview 11 · One custom pairing

The portable app offered **OMF-CFW v1.2 on 2.71 with OMF-BL v1.2**. Earlier
custom versions remained recognizable for inspection. Installing the
resident used J5. Replacing the application over J3 depended on an already
verified compatible resident. The UI distinguished the running application,
its expected format, two matching reads of the stored format byte and an
advisory loader report. Checking the stored checksum still required the
complete settings image.

The model exercised combined installation and return to stock. Both 2.71
histories completed modeled 04 → 07 and 05 → 07 migrations. Each 05 case
omitted one reply and still matched all 256 target bytes after simulated
restart. Physical software entry remained unavailable because the final
guard depended on an independent cold-state input supplied by the test
instrument. See the [loader experiments](loader-lab.md) for the instruction
tests. The successful physical **J5** comparisons do not establish automatic
settings migration after a custom **J3** transfer.

The [Preview 12 review](preview-12.md) continues this history with the desktop and web comparisons.

## Validation ledger

Each row describes one build. Focused selections and full inventories differ
in scope. Packaged reruns overlap source checks. Adding these figures would
count many cases repeatedly.

| Preview | Saved software result | Additional information |
| --- | --- | --- |
| 1 | 1,536 distinct passes | Separate development selections with duplicates removed |
| 2 | 95 interface and launcher checks | Guided navigation, failed connection and portable simulation |
| 3 | 158 service and connection checks, 95 interface and launcher checks | 12 reset tests repeated against the package |
| 4 | 396 focused passes | 30 repeated against the package |
| 5 | 419 focused passes | 40 repeated, plus ten packaged GUI checks |
| 6 | 457 focused passes | 342 controller and service, 96 interface, 19 J3 |
| 7 | 1,601 passes in 174 modules | 47 backend and five desktop checks repeated, plus interface probes |
| 8 | 1,664 passes in 182 modules | 89 repeated |
| 9 | 1,713 passes in 189 modules | 181 repeated |
| 10 | 1,723 passes in 192 modules | Nine optional PIC cases skipped, 56 checks repeated |
| 11 | 1,775 passes in 195 modules | 80 checks in the final packaged run |

**How the records were checked.** All 35 entries in the eleven delivery
manifests matched their SHA-256 values. Both source and portable ZIPs for
each preview passed member CRC checks. Each delivered results document
matched its `docs/app/offline-validation-0.18.0+preview.N.md` copy. For
previews 7–11, comparing passing test names from the saved logs and targeted
reruns with the five packaged source indexes reproduced the listed counts.
These checks establish internal consistency of the retained private records.
They do not authenticate a publisher or constitute a new execution of the
test suite.

**Why reruns matter.** Preview 11 initially failed its launcher check with a
missing validation file. Its instruction test also attempted a retired loader
combination. Both passed in the saved two-test rerun. Six early portable
errors came from checks that expected retired fixtures in the reduced
catalog. The final 80-check package run passed, including the legacy
inspection and installation refusal cases. These were development failures,
separate from the two physical reconnect failures.

The remaining questions require independent evidence of cold startup,
automatic reconnection and custom J3 settings persistence. This Linux
record cannot establish native Windows or macOS behavior, calibration,
combustion or installed-stove safety.
