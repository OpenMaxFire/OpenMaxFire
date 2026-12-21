# MaxFire 115 preview bench record, 20 December 2026

The private 0.18.0 previews produced **two independently checked J5
installations of OMF-CFW v1.2**, one earlier receiver-only installation,
one J5 operation with identical before and after contents, and a completed
stock J3 downgrade. Both Preview 11 attempts to reconnect automatically
after programming ended without a serial session.

The packaged offline validation reports describe the software tests
**before** this later bench activity. This page reconciles the two evidence
sets. No controller was connected for the documentation review. Dates use
the local bench day in US Eastern time. The later records fall on 21 December
in UTC. Only the records through 03:56 UTC are counted.

One detached, unloaded Model 115 with a designated spare was reported.
The operator described the isolated low-voltage fixture. Software records
alone cannot establish the supply voltage, wiring or physical continuity of
the chip between sessions. See the [safety policy](../../SAFETY.md).

## How the records were checked

- Matched all listed file digests in 26 non-simulated preview backup
  manifests. Recalculated the layout-specific checksum over each complete
  settings file. These are 26 backup folders, including automatic captures,
  from one reported fixture. Only a subset contain full-chip reads.
- Cross-checked the application activity log against the corresponding
  intent, settings journal, result or unverified receipt. A submitted plan
  and an empty block log do not count as programming.
- For each of four J5 results, checked the saved plan and readback hashes,
  decoded the Intel HEX files separately from the application and compared
  all [8,453 locations](../preservation/image-identity.md#compare-the-correct-address-spaces).
  Reconstructed each logical application from the physical locations and
  checked its catalog recognition. For both Preview 11 targets the resulting
  digest also matched one of the two histories in the independent CFW
  verification report.
- A later matching file can corroborate storage. Only an observed normal
  power cycle followed by the required checks establishes cold acceptance.
  The documentation review performed no new programming, power cycles or
  hardware measurements.

## Stock J3 through the guided workflow

All six guided firmware submissions used settings-only backups. The
earlier [Pass Two comparison](https://github.com/OpenMaxFire/OpenMaxFire/pull/9)
used a separate terminal workflow with additional bench instrumentation.
Keep these counts separate.

| Preview | Direction | What the record establishes |
| --- | --- | --- |
| 3, two submissions | 2.70 → 2.71 | Both underlying receipts record a permission error before source verification. Neither records a transfer. |
| 5, two submissions | 2.70 → 2.71 | Both complete source checks passed. One recovered a missing reply. Both stopped during entry with an I/O error. Both program block logs are empty. |
| 6, one transfer | 2.70 → 2.71 | 489 program blocks acknowledged. All 82 settings retained, no EEPROM blocks. Application verification exhausted its five read recoveries after 39 matched bytes. The Service operation failed. |
| 7, one transfer | 2.71 → 2.02 | 489 program and six EEPROM blocks acknowledged, 35 settings bytes changed. The host retained 58 fields and dropped 24. The running application passed identification, all 256 bytes and checksum. |

**Preview 6 follow-up.** The source scan recovered three reads. The new
application first replied at about nine seconds. An incomplete final scan
cannot verify the settings. A later live connection identified 2.71.
Three subsequent saved settings images independently matched the intended
256 bytes. No intervening J5 program capture was located before the next
change. Application startup and eventual settings agreement are supported.
Complete program storage remains unverified for that transfer.

**Preview 7 follow-up.** The 2.02 handoff listened for about 60 seconds.
The first probe succeeded. The final 268-request check completed without
a retry. The next J3 backup and the first subsequent J5 export matched
the intended settings. The latter also matched all 7,808 intended logical
words. Its physical reset, fixed resident and header, IDs and configuration
matched the earlier stock 2.70 reference. This is a retrospective comparison.
The FTDI receipt itself reports no program readback or cold verification.

The failed entries, failed post-check and completed update are three
different outcomes. A later good read cannot convert an unconfirmed
operation into a clean first attempt.

## Full-image J5 records

The counts below compare each fresh source with its observed target.
Program columns use physical word counts. EEPROM is in bytes.
**All four plans matched all four observed exports at every writable
location.** Configuration, four user IDs, the physical reset stub and
the settings identity region were unchanged in each pair.

| Preview | Source → observed target | Body | Header | Relocated entry | Resident code | EEPROM |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 7 | Stock 2.02 → supplied stock 2.02 image | 0 | 0 | 0 | 0 | 0 |
| 8 | Stock 2.02 → 2.71 RX, OMF-BL v1.2 | 7,563 | 4 | 1 | 375 | 39 |
| 11, first | 2.71 RX → OMF-CFW v1.2 on the same OMF-BL v1.2 | 157 | 4 | 0 | 0 | 0 |
| 11, second | Stock 2.02 → OMF-CFW v1.2 and OMF-BL v1.2 | 7,602 | 4 | 1 | 375 | 81 |

The identical 2.02 operation has a completed Service receipt. Matching
memory alone cannot distinguish a physical rewrite of identical values
from an optimization. It provides no evidence of recovery from a
different state.

The Preview 8 result used **patch revision 3**, the 2.71 receiver-only
variant. It retained 58 fields and initialized 24 entering format 07.
An initial serial connection failed, then 2.71 connected. Later J5
backup contents matched this result. A following preview also identified
OMF-BL v1.2 in loader mode. None of these events demonstrates software
recovery entry.

## Two installs of the same custom application

Both Preview 11 results used **patch revision 5**. See the
[custom firmware and bootloader history](../preservation/custom-firmware.md).
The first operation kept the installed loader code and every settings byte
while updating the application and its four integrity words. Two later J5
backups matched that observed image. A manual connection identified 2.71.
A subsequent settings check timed out. The ordinary connection log did
not independently establish the loader identity.

Before the second install, a restore plan was rejected. The next recorded
source was stock 2.02, confirmed by a later full backup. The intervening
transition from custom 2.71 to stock 2.02 has no matching successful Service
receipt in this activity record. Leave its method and outcome uncredited.
The second recorded install converted 04 to 07, retaining 58 settings and
initializing 24.

Both installs produced the **same logical application** and each had a
valid stored checksum. Their EEPROM images differed at **60 positions**.
A firmware version cannot supply the right settings or a universal checksum.

After each install the reconnect task finished in about 10.5 seconds.
Both results explicitly say `reconnected=false` and retain programmer mode.
A completed task means that the search ended. It does not mean a controller
answered. The second operation has no subsequent cold application acceptance
record in this review. A failed automatic reconnect is insufficient reason
to repeat programming.

## What remains open

1. Establish a separate cold start from the recorded combined image, with
   no loader probe or programmer activity during startup. Check identity,
   application marker, advisory loader report, all settings and checksum.
2. Compare reconnect timing with the first successful manual connection.
   Keep every failed check and distinguish failure to open a port from a
   silent application or a conflicting reply.
3. Preserve a complete before and after record for a return to stock.
   Verify the resident and the application separately. Restoration of a
   retired custom image is not established by reading or identifying it.
4. Hardware support for automatic software recovery entry, panel behavior,
   actual calibration and installed appliance operation remains unproved.

This report adds evidence to the [qualification record](../preservation/qualification.md).
It makes no change to the public app, firmware, distribution or write policy.
