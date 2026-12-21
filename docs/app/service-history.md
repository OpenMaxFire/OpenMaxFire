# Reading the private Service records

This is a historical guide to MaxFire 110/115 **development builds**.
The [public 0.14.0 app](README.md) supports read-only live sessions. Its
commands, menus and qualification status differ from the later test
builds. No installer, update image or permission to operate an appliance
is included here. MaxFire 120 and UBB use different hardware.

## Why similar screens describe different evidence

| User question | What to look for in a saved record |
| --- | --- |
| Did the controller connect? | Port open, matched application identity and an active session are separate events. A finished connection task may report no session. |
| What application and loader are present? | A version reply identifies an application profile. The patch marker and running loader hint are separate. Confirm the complete program against the [image map](../preservation/image-identity.md). |
| Is the settings layout wrong? | **Expected** comes from application identity. **Stored** comes from the controller. Preview 12 reads the layout twice on connection. Conflicting or missing replies leave it unknown. Only the complete settings check can evaluate the stored checksum. |
| Did a backup complete? | Check the manifest, recorded provenance, requested regions and separate result. Canceling an optional copy can leave the automatic original intact. A settings JSON contains no executable program. |
| Was the target programmed? | Keep the original, intended result, dispatch record and later observation separately. Building a file, saving it or opening it in the programmer creates no transfer evidence. |
| Can a failed check be repeated? | Acknowledged transfers may be eligible for a new read-only verification within the same session. After reopening, comparing settings with the saved backup is a separate observation. Neither action sends the update again. |
| Did a settings repair succeed? | Compare all 256 bytes and the independent program regions. A valid matching layout may yield no write. A new checksum cannot validate unknown calibration. A logical settings correction through J5 can rewrite the full device. |
| Can the previous state be restored? | Look for a validated full backup from the same controller. An archive reference, loader extract or serial settings file cannot substitute for it. Unknown programs remain preservation-only. |

For the actual preservation limits, see [stock and OMF backups](../preservation/archive-review.md#can-a-stock-j3-reader-preserve-the-unmodified-program)
and [the recovery decisions](../preservation/qualification.md#backup-and-recovery-decisions).

## Development milestones

| Build family | Change relevant when comparing reports |
| --- | --- |
| 0.16.5–0.16.7 | J5-backed Service, OMF program export, separate running-application settings checks and host checksum calculation after the stale-checksum failure. |
| 0.16.8 stock series | Complete stock application plans include host-prepared settings sent through the resident. Later revisions distinguish invalid checksums, conflicting replies, source restarts and final comparison failures. |
| 0.16.9 | Format 05 physical crossings completed. A lost acknowledgement on one reinstall remains a failed attempt. |
| 0.17.0 Pass Two | Stock settings-only FTDI input, J5 comparison and recovery, and OMF-BL v1.2 program transfer were evaluated separately. The host phase after custom-loader updates still had settings failures. |
| 0.18.0 previews 1–2 | Guided workflows separate connection, file selection, review and progress. The early programmer read could leave reset held. |
| Preview 3 | Explicit reset release on normal external reads and another comparison after verified programming. An uncertain release can leave the board silent. |
| Previews 4–5 | Separate patch checks and a guided wait. Rechecking an existing application session avoids releasing a working port merely because Connect was selected again. |
| Preview 6 | The guided entry sequence distinguishes buffered input, a displayed power cue and the loader window. A later failed application scan can follow an acknowledged transfer. |
| Preview 7 | Separate missing, invalid, incompatible and healthy settings. Added a read-only follow-up for acknowledged operations. |
| Previews 8–9 | J5 image review and settings recovery, receiver-only RX application, adapter selection and return to J3. A matching loader and a matching application are separate decisions. |
| Preview 10 | The recovered [offline study](../research-record/preview-history.md#preview-10--the-missing-identification-experiment) tested a fixed loader sample in a 2.71 receiver prototype across eight application and loader combinations. No new install option or physical result. |
| Preview 11 | Combined OMF-CFW v1.2 on 2.71 paired with OMF-BL v1.2. Two [recorded J5 comparisons](preview-bench-20261220.md) matched every location. Both automatic reconnections failed. |
| Preview 12 | Continued desktop and local browser work. The table below covers offline validation only. |

The original bench review lacked Preview 10. The separate development archive retained its source-only experiment, validation report and passing index. The [test inventory](../research-record/test-records.md) covers Previews 7–12. The [Preview 12 comparison](../research-record/preview-12.md) adds the application screens and packaged rerun counts. The [serial investigation](../preservation/serial-evidence.md)
describes the timing controls and the difference between a recoverable
read interruption and an uncertain write.

## Preview 12 package comparison

The portable ZIP passed its member CRC check. Comparing the embedded
application with Preview 11 found 26 changed members, 25 in the app
directory and one version file. The service catalog, custom image module,
OMF-BL and OMF-CFW verification reports were byte-identical. This
comparison does not authenticate a publisher or extend the Preview 11
hardware results to the new host.

| Area | Evidence in the supplied offline report |
| --- | --- |
| Monitor | Both interfaces exercised synthetic recording, playback and a missed status. Controls become unavailable when status is stale. Repeating a status request never repeats a command. |
| Fuel editor | Per interface, 58 editable values on 2.02, 70 on 2.06 and 82 on each 07 release. The [71st 2.06 entry](../preservation/settings-map.md#format-05-thermostat-interpretation) remains read-only and participates in the checksum. |
| Diagnostics | Fourteen indeterminate 2.02 Checkout results stay indeterminate. Simulated inputs cannot validate a sensor or an appliance output. |
| Settings | Sixteen ordered version pairs, mismatch, bad checksum, invalid file, unchanged source and restoration from an earlier same-controller backup. |
| Stock route | Catalog and recognized Downloader inputs, settings backup, review, cancellation, bounded reads and verification following a missed response. No stock full program export over J3. |
| J5 and recovery | Mock programmer and independent files for firmware, loader, combined and full restore choices. File handoff rechecks the current source and planned memory. Reference images remain blocked for full restoration. |
| Combined application | The private preset can keep a matching v1.2 resident. Changing the resident requires J5. The modeled software entry still depends on a simulated cold reference. |

The supplied Linux report lists 1,810 distinct passing cases across 198
modules. Packaged checks overlap those cases. This count is a report from
the build, independent of the public checkout tests. Native Windows and
macOS behavior, cable timing, cold acceptance and a successful custom J3
cross-format host migration remain outside that result. The private
package is not a published release.
