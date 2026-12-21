# OpenMaxFire testing and simulation record

**The stock application update worked across all four versions on one
MaxFire 115 spare. A correct program can still have the wrong settings.**
The evidence below separates those questions from reconnection, startup
and safe operation. The archived firmware family covers the MaxFire 110
and 115. The physical series used one detached 115 controller.

[Short guide for owners](../../wiki/Test-results.md) · [What the public app does](../app/README.md) · [Physical results by version](../preservation/qualification.md) · [Research limits](review-boundaries.md)

## Find an answer

| Question | Start here | What to compare |
| --- | --- | --- |
| Does the simulator generate random values? | [Heat, controls and Checkout](controls-lab.md) | Display curves, simulated registers, recorded traffic and executed PIC instructions |
| Can a 2.02 file restore a whole controller? | [Stock J3 experiments](stock-lab.md) | Reconstructed application, factory data, the added-reader experiment and the six unseeded startup cases |
| Why does the computer say settings are unverified? | [Serial and checksum investigation](serial-lab.md) | Source scan, acknowledgement, independent read, saved checksum and cold acceptance |
| Will a downgrade lose my tuning? | [EEPROM field and conversion studies](settings-lab.md) | All 293 entries, eleven exceptional entries, multi-step routes and exact restoration |
| Does the loader survive an interruption? | [Loader and application experiments](loader-lab.md) | Original, experimental and private residents, startup timing, readback, lamps and five application revisions |
| When did a PICkit stop being a prerequisite for stock J3 tests? | [Service builds 0.15–0.17](service-builds.md) | J5 comparison, original backup, independent rescue and FTDI-only input |
| What happened between the early desktop and combined firmware? | [Previews 1–11](preview-history.md) | Connection problems, recovery, confirmation and the omitted Preview 10 study |
| How closely do desktop and browser agree? | [Preview 12](preview-12.md) | Screens, stored format, loader choices, backups, conversion and package verification |
| Can I trace a test back to its record? | [How to read the test lists](test-records.md) | [Run summaries](test-runs.csv), [failed cases](failed-checks.csv), [six test inventories](preview-tests.csv) and [file digests](source-register.csv) |

## Read the result in context

| Evidence | What passed | What is still open |
| --- | --- | --- |
| Stock J3 with an external backup | 17 complete transfers in 18 attempts covered all 16 ordered pairs, including the four reinstalls. | Transfer success on a single spare does not establish first-try reliability. |
| Stock J3 with settings as the only Service backup input | The final 2.70 ↔ 2.06 trials completed in both directions. Each recovered a missed read. Separate preview observations cover two other directions. | The remaining pairs do not inherit the external-backup result. The independent external checks still used a programmer. |
| Programmer and recovery | All 16 J5 operations in the 36-operation series and nine J5 operations in Pass Two passed their respective checks. | The samples include intentional restores and same-image tests. They cannot establish recovery under every physical fault. |
| OMF-BL v1.2 with the running application's settings step | Four program matches in four 2.06 → 2.70 trials. | Zero of those four completed the host settings step. This series predates the combined 2.71 application. |
| Combined OMF-CFW v1.2 and OMF-BL v1.2 | Two Preview 11 programmed targets matched all 8,453 locations. | Neither automatic reconnect succeeded. No complete cold acceptance record for either attempt. |
| Preview 12 host | 1,810 distinct passing names across 198 modules, including the 99 cases repeated against the package. | Offline Linux evidence. No new controller qualification, native Windows or macOS verification, or installed appliance trial. |

The [bench matrix](../preservation/qualification.md) and
[preview report](../app/preview-bench-20261220.md) include overlapping
events. Do not add their totals. For example, the 36-operation series
includes seven of the stock transfers counted in the first row. The [earlier
live records](../../research/live/) and [physical flash history](../../flash-sessions/README.md)
remain available with their original dates.

## Scope of the public record

The public software checkpoint is **0.14.0**. Later builds in this directory
are private research records. This documentation adds no installer,
application code, firmware package, controller backup or capture. For
firmware files, see the [preservation index](../preservation/README.md).
For a specific device, a complete backup and a settings-only file are
[different records](../../wiki/Backups-and-restore.md).

Controller changes can cause unsafe operation. Follow the
[safety guidance](../../SAFETY.md) and [release terms](../../RELEASE_TERMS.md).
For a version outside the four preserved profiles, record the model and
version without publishing device data. [Report an unsupported version](../../wiki/Contribute.md#report-unsupported-firmware).
