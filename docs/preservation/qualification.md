# What the firmware trials establish

The complete four-by-four **stock** matrix has physical evidence on one
MaxFire 115 spare using a fresh J5 backup as a condition of the tested
workflow. Later private builds also completed selected stock transfers
using only J3 as input to Service. These are different claims. J3 cannot
make an original full-chip backup of an untouched stock controller.

This page indexes the earlier reports by the question they answer. It
also incorporates the December 17 and 18 records and later preview
observations. Dates refer to the bench's local day. No operation in this
index qualifies an installed appliance. See [safety](../../SAFETY.md).

## Read each result by stage

| Stage | Evidence | Insufficient on its own |
| --- | --- | --- |
| Source | Identified controller, captured contents and checked backup provenance | Selected menu option, filename or device revision |
| Transfer | Confirmed entry, actual data sent, ordered replies and exit or commit | Preview or successful identification |
| Storage | New read compared with the independently retained target, including settings and preserved regions | Exit code, acknowledgement, device version or checksum alone |
| Persistence | Another independent read after a normal power cycle | Programmer reset or a second decode of the same file |
| Cold acceptance | Normal start without identification probes or programmer activity during startup, application identity before and after one complete scan, expected layout, checksum and settings status | Telemetry, an LED or a successful programmer read |
| Recovery | A separate operation which resolves a known failed state and passes independent checks | A loader response, a proposed repair or a later clean session |

For an unloaded board, peripheral warnings and invalid-settings indications
are different observations. A successful read with automatic recovery is
reported separately from an uninterrupted first scan. A fresh session
does not erase the preceding failure. The matrix uses the stricter cold
checks recorded in the original trials.

## Early checkpoints

- **December 17.** A stock 2.02 spare answered identification and exit.
  All 584 outgoing requests were identification or exit. No program block
  was transmitted. A separate OMF1 H1 and 2.06 trial produced six matching
  identities across two starts and two complete settings reads on the
  first start. The second start had no loader request. No J3 write occurred.
  Separate earlier reports of a mains-powered board do not qualify the
  fixture or establish isolation.
- **December 18, private 0.16.5.** Three J5 exports and a fourth pre-write
  read matched without intervening supply cycles. The independent read
  identified the H1 derivative on the spare. Replacing it with OMF-BL
  v1.1 changed 277 resident words and preserved the logical 2.06
  application, settings, configuration and IDs. The setup used IPE 6.20,
  PIC16Fxxx device pack 1.6.156 and PICkit 3 Midrange 01.56.09.
  The programmer detected target voltage. The record supplies no measured
  voltage or current to settle the earlier board-load hypothesis.
- The v1.1 2.06 reinstall sent 1,952 rows and passed program and J5
  comparisons. Initial application verification timed out. A subsequent
  programmer release and later checks worked, leaving autonomous handoff
  on that attempt unresolved. A separate 2.06 → 2.70 transfer changed
  11 data bytes and both checksum bytes through the running application.
  All regions matched. The 2.70 → 2.71 transfer preserved all settings.
  Its application read timed out twice and later returned a wrong address.
  A separate bounded diagnostic eventually matched all bytes. These were
  **stock applications on v1.1**, distinct from the stock-loader matrix.

## Stock J3 with a full J5 prerequisite

The letters identify the physical series. Each cell has at least one
completed program transfer, independent J5 verification before and after
cycling, and separate cold acceptance. A diagonal cell represents a
recorded full transfer, even when the target values were unchanged.

| From ↓ / to → | 2.02 | 2.06 | 2.70 | 2.71 |
| --- | --- | --- | --- | --- |
| 2.02 | B | C | A | B |
| 2.06 | C | C after failure | C | C |
| 2.70 | A | C | B | B |
| 2.71 | B | C | B | B |

- **A, [0.16.8+stock.1](https://github.com/OpenMaxFire/OpenMaxFire/pull/5).**
  The sequence 2.02 → 2.70 → 2.02 → 2.70 completed three transfers in two
  directions. Five of eight separate 2.70 scans stopped early.
- **B, [0.16.8+stock.6](https://github.com/OpenMaxFire/OpenMaxFire/pull/6).**
  Seven more distinct pairs passed. A separate decoder checked all 3,423
  program and 14 settings blocks. Five of seven first cold scans passed.
  The 2.70 reinstall needed five cold scan attempts.
- **C, [0.16.9 and 0.16.9+stock.1](https://github.com/OpenMaxFire/OpenMaxFire/pull/8).**
  Seven of eight programming attempts completed, including all six
  directed crossings with 2.06. Four of the seven successful operations
  passed the first cold scan. A separate guard refusal sent no data.

That is **17 completed transfers in 18 programming attempts covering 16
distinct pairs** across these three series. They share a test fixture.
The counts exclude preflight stops, simulations, OMF residents, later
FTDI-only plans and external programmer writes. They cannot estimate
fleet reliability.

The first 2.06 reinstall lost confirmation at the tenth program request.
No later block or exit followed. Two full comparisons found unchanged
storage. An identical source and destination cannot show whether the
unconfirmed block executed. A new reviewed plan succeeded later.
Another session received the switch report too late for its guard and
stopped before programming. Switch reports never measured board voltage.

### Stock J3 without a J5 image supplied to Service

| Evidence | Result | Remaining limits |
| --- | --- | --- |
| [Pass Two](https://github.com/OpenMaxFire/OpenMaxFire/pull/9), 0.17.0+pass.2 | 2.70 ↔ 2.06 both stored correctly. Both immediate application checks failed. | Later successful cold reads do not change the original Service results. |
| Pass Two, 0.17.0+pass.5 | Same two directions passed in full. One automatic read recovery per session. | External checks, reset access and additional bench monitoring remained available. |
| [Preview 6](../app/preview-bench-20261220.md#stock-j3-through-the-guided-workflow) | Stock 2.70 → 2.71 acknowledged, new version identified, settings matched later. | Immediate verification failed. No complete intervening program read located. |
| Preview 7 | Stock 2.71 → 2.02 passed application and settings verification. A later J5 file corroborated the target. | No dedicated cold acceptance sequence recorded for that transfer. |

An isolated FTDI service interface can carry the stock update and
settings backup in these private builds. Full preservation, external
rescue and an independent whole-chip comparison still require J5 or
equivalent qualified external equipment. The remaining pairs have no
equivalent FTDI-only qualification in these records. This distinction
explains why some earlier guides require J5 while later previews offer
a settings-only stock path.

## Custom loader and programmer evidence

The following rows are subsets of the **same 36-operation series** in
[PR #6](https://github.com/OpenMaxFire/OpenMaxFire/pull/6). Its first row
is series B above. Do not add the totals to the stock matrix.

| Route | Dispatched | Program matched | Exact chip and cold acceptance | Service complete |
| --- | ---: | ---: | ---: | ---: |
| Stock J3 | 7 | 7 | 7 | 7 |
| OMF-BL v1.0 J3 | 5 | 5 | 3 | 3 |
| OMF-BL v1.1 J3 | 8 | 8 | 4 | 3 |
| J5 | 16 | 16 | 16 | 16 |
| Total | 36 | 36 | 30 | 29 |

Of eleven layout changes in that series, four completed the full workflow
and five stored the intended settings and passed cold acceptance. One
v1.1 final scan failed despite correct storage. Across 49 acceptance scans
there were 16 timeouts, two invalid frames and one wrong-address reply.
An offline journal review classified 30 exact results, two with the old
settings after a program change, one partial image and three stale sums.

The 16 J5 operations comprised three firmware plans, four bootloader
plans, one complete image and eight full restores. Six recoveries
specifically addressed the mismatched states, two by same-version
settings correction and four by full restoration. Other restores served
a different purpose. They are not additional rescues.

**Pass Two is a separate series.** All 17 operations stored the intended
program. Thirteen matched the whole plan and eleven completed Service.
All nine J5 operations passed. OMF-BL v1.2 transferred and verified the
program in four of four 2.06 → 2.70 attempts. The separate post-startup
host operation completed settings in zero of four attempts. Three stopped
before any settings writes. One verified two data changes, then missed
a reply before checksum commit. Independent J5 reads distinguished these
outcomes. Both a separate settings correction and a journal-based J5
recovery succeeded. OMF-BL itself has no settings migration step.

## Backup and recovery decisions

| Observed condition | Supported conclusion and next evidence |
| --- | --- |
| Valid application and matching layout and checksum | Preserve a complete scan. There may be no repair to perform. A comparison against the original plan can still detect incorrect values. |
| Known application with a valid but different layout | An eligible same-controller conversion can be reviewed independently of firmware replacement. Physical J5 corrections preserved the program and other regions. A standalone stock J3 repair was not physically demonstrated in Pass Two. |
| Correct target data with old checksum | Reconcile the entire target, prior settings and verified prefix first. The Pass Two J5 journal recovery changed only two checksum bytes logically. |
| Unknown changes, invalid settings or interrupted write | Preserve the state before another operation. Do not legitimize arbitrary values with a new sum. A later preview models restoring trusted settings from a matching backup through J5. Earlier hosts required a full restore for some of these cases. |
| Acknowledged update, missed application reply | The newer guided workflow can recheck a verified plan without repeating the command. A later comparison stands separately from the failed original check. |
| Missing program acknowledgement or unexpected readback | Stop. Record the first failure and check a fresh complete image when idle. A full resend is a new operation. |
| Unrecognized program, unknown loader or incompatible backup | Preserve the original and refuse modification. Do not repurpose another controller's file or select the closest supported version. |

A journal retains original and intended settings, source and target
identity, ordered changes, observations, failures and backup references.
The records use ordered digests and separately sealed entries. Missing
records, changed data or unexplained progress invalidate continuation.
A trusted directory and physical target continuity are still necessary.
Reopening a journal grants no authority. A new independent read must
postdate the events it is meant to verify.

An eligible J5 resume needs the complete expected program and an
explainable settings prefix. It writes a complete device image even
when only settings differ logically. A verified earlier full restore
remains distinct from a settings repair. Neither procedure proves that a
failed J3 write succeeded. See [serial diagnosis](serial-evidence.md)
and [application and loader responsibilities](custom-firmware.md).
