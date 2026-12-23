# Documentation index

[Start with the MaxFire Wiki](../wiki/Home.md) for a short answer,
[identify a connector](../wiki/Connector-directory.md) or
[look up a fault](../wiki/Fault-lights.md). This index links to engineering
notes, test results and original research records.

> **Stove modifications are at your own risk.** To the extent permitted by law,
> OpenMaxFire is not responsible or liable for malfunctions, a bricked controller,
> stove damage, fire, injury or property damage caused by tampering or
> modifications. [Safety guidance](../SAFETY.md).
>
> **Unsupported firmware?** Some Bixby releases are missing from the archive. Email
> [contact@openmaxfire.com](mailto:contact@openmaxfire.com) or
> [open a GitHub issue](https://github.com/OpenMaxFire/OpenMaxFire/issues/new?template=preservation_lead.yml)
> to [request support](../SUPPORT.md#report-unsupported-firmware).

This directory contains interpreted OpenMaxFire documentation. Original vendor
files remain under `preservation/original/`; raw live evidence remains under
`research/live/`; generated disassemblies and tables remain under
`reverse-engineering/`.

## Testing and simulation

[Start with the results by task](../wiki/Test-results.md) or
[open the complete testing record](research-record/README.md).
The [run index](research-record/test-records.md) separates
failed attempts, skipped tests and earlier releases from the final
[Preview 12 comparison](research-record/preview-12.md).

## Firmware and bench evidence

The [preservation guide](preservation/README.md#firmware-preservation-guide)
connects original images, custom applications and loaders, EEPROM lookup
tables, the physical transfer matrix and the [December 20 preview
results](app/preview-bench-20261220.md). It distinguishes the public app
from subsequent private experiments.

## Start here

- [Use OpenMaxFire](app/README.md) in a native window, local browser or terminal.
- [Meet the OpenMaxFire bootloader (OMF-BL v1.0)](../wiki/OMF1.md) and [try an interrupted update in the emulator](../wiki/OMF1.md#try-it-without-a-stove).
- [Download the portable app](../downloads/README.md) and verify the package.
- [Explore the Python API](api/README.md) or [run the examples](api/verification.md).
- [Read the BixCheck comparisons](reviews/README.md) and [preservation update](preservation/README.md).
- [Compare the stock bootloader with OMF-BL v1.0](reverse-engineering/bootloader.md),
  [inspect the prototype](../firmware/openmaxfire/README.md) or
  [review the simulations](../research/bootloader/README.md).


| Document | Purpose |
| --- | --- |
| [Research status](STATUS.md) | Established facts, evidence levels, unresolved questions, and current safety boundary |
| [Project roadmap](ROADMAP.md) | Preservation, software, minimal/combined service hardware, and paused full-controller work |
| [Research log](RESEARCH_LOG.md) | Chronological record of findings and implementation milestones |
| [Pass Two bench results](app/pass-two-20261220.md) | Stock FTDI upgrade and downgrade, OMF-BL program readback, host settings checks and J5 recovery |
| [December 20 stock qualification](app/stock-qualification-20261220.md) | Format 05 crossings and completion of the 16-pair stock matrix on one spare |
| [December 19–20 programming report](app/programming-20261219.md) | Stock and custom J3 transfers, independent J5 comparisons and recovery |
| [December 19 preliminary qualification](app/qualification-20261219.md) | Read-only checks and previews before programming |
| [December 19 stock loader results](app/stock-j3-20261219.md) | Three J3 transfers, full J5 comparisons, cold starts and intermittent 2.70 settings reads |
| [Earlier December 19 bench results](app/validation-20261219.md) | OMF-BL v1.1 transfer, settings checksum failure and receiver investigation |
| [September isolated-cable evidence](../research/live/2026-09-09-isolated-cable/README.md) | Live 2.06 identity/monitor/EEPROM result, rejected RTS/diode reset branch, raw hashes, and evidence limits |
| [Minimal J3 service/loader cable](../hardware/openmaxfire-j3-service-cable/README.md) | Selected P0 prototype: target-powered ADuM1201 UART isolation, no J5 lead, and manual target reset |
| [Combined service-adapter package](../hardware/openmaxfire-service-adapter/README.md) | Larger protected J3 plus direct J5/PICkit option |
| [Full-controller hardware checkpoint](../hardware/openmaxfire-controller/CURRENT_STATUS.md) | Rev A scope, corrected routing metrics, export safeguards, and remaining fabrication gates |
| [Safety policy](../SAFETY.md) | Non-negotiable electrical, combustion, actuator, and firmware boundaries |
| [Guarded J3 flashing](guides/safe-j3-firmware-flashing.md) | Generic loader lock, named P0 prototype exception, historical evidence, and qualification gates |
| [Disposable spare write test](guides/disposable-spare-write-test.md) | Destructive, fixed idle test for stock or OMF-BL v1.0 and an independent PICkit readback check |
| [P0 manual-reset procedure](guides/manual-reset-j3-flashing.md) | Exact communication, one fresh zero-write rehearsal, prototype flash, evidence, and recovery procedure |
| [J3 flasher qualification](guides/j3-flasher-qualification.md) | Sacrificial-hardware fault matrix and consumer-release gate |
| [Physical flash-session forensics](reverse-engineering/physical-flash-session-forensics.md) | Corpus-wide traffic results, root causes, electrical hypothesis, and next qualification gates |
| [Loader-entry fixture](hardware/j3-loader-entry-fixture.md) | Target-power, UART, MCLR, instrumentation, and acceptance requirements |
| [PICkit emergency recovery](guides/pickit3-emergency-recovery.md) | Evidence-first external-programmer boundary for an already uncertain controller |

## Owner and forum troubleshooting guides

| Document | Purpose |
| --- | --- |
| [Fault-light guide](guides/fault-lights.md) | Plain-language meanings, safe first checks, and verified J9/J10 feedback notes |
| [Common problems and first checks](guides/common-problems.md) | Symptom-based troubleshooting, cleaning and adjustment guidance, and a forum help-request checklist |

## Historical research and recovery leads

| Document | Purpose |
| --- | --- |
| [Forum research leads](research/forum-research-leads.md) | Candidate firmware, possible historical recipients, repair reports, lost community documentation, confidence labels, and required verification |

## Software architecture

| Area | Entry point |
| --- | --- |
| Reusable Python API | [API architecture and roadmap](api/README.md) |
| Compatibility milestone | [v0.11 compatibility and repository hardening](api/v0.11-repository-hardening.md) |
| Offline loader milestone | [v0.8 loader fidelity and PIC preservation](api/v0.8-offline-preservation.md) |
| Fault-state API | [Fault model](api/fault-model.md) |
| Cross-platform CLI | [Service-tool guide](cli/cross-platform-service-tool.md) |
| Low-level CLI layer | [Low-level service layer](cli/low-level-service-layer.md) |
| BixCheck parity target | [Feature-parity target](bixcheck/feature-parity.md) |
| Firmware-service evidence | [Image types, vendor workflow, and current policy](bixcheck/firmware-servicing.md) |
| Virtual serial lab | [PTY-based offline lab](lab/virtual-serial-lab.md) |
| Future heating coordination | [Heating-source orchestration boundary](automation/heating-orchestration.md) |

The CLI, desktop and browser clients share the library. Controller semantics
and safety rules belong in the API. Home Assistant remains a separate future client.

## Protocol and live controller

| Topic | Entry point |
| --- | --- |
| J3 working specification | [J3 protocol](protocol/j3-protocol.md) |
| Quick register reference | [Serial command cheat sheet](protocol/serial-command-cheat-sheet.md) |
| Controller writes | [Controller write map](protocol/controller-writes.md) |
| Telemetry | [Telemetry fields](protocol/telemetry-fields.md) |
| Faults and flashing indicators | [Fault protocol](protocol/faults.md) |
| Firmware 2.02 live session | [Live format-04 report](reverse-engineering/live-fw202-format04.md) |
| Guided physical validation | [Live-validation session](research/live-validation-session.md) |

## EEPROM and firmware differences

| Question | Reference |
| --- | --- |
| What does each fuel setting change? | [Findings by firmware](reverse-engineering/eeprom.md) · [293 setting entries](../reverse-engineering/eeprom/settings.csv) |
| Why did fields disappear on downgrade? | [Conversion rules for 16 pairs](../reverse-engineering/eeprom/conversions/README.md) |
| Does the controller use a BixCheck field? | [Editor evidence](../reverse-engineering/eeprom/bixcheck/README.md) · [11 exceptions](../reverse-engineering/eeprom/exceptions.csv) |
| What is included in the checksum? | [All addresses](../reverse-engineering/eeprom/addresses.csv) · [Storage and verification](../reverse-engineering/eeprom/storage/README.md) |

## Static analysis and hardware

| Topic | Entry point |
| --- | --- |
| Minimal J3 service cable | [Active first-prototype package](../hardware/openmaxfire-j3-service-cable/README.md) |
| Combined J3/J5 service adapter | [Protected UART/PICkit option](../hardware/openmaxfire-service-adapter/README.md) |
| Full OpenMaxFire controller | [Paused Rev A checkpoint](../hardware/openmaxfire-controller/CURRENT_STATUS.md) and [hardware source guide](../hardware/openmaxfire-controller/README.md) |
| BixCheck generations | [BixCheck comparison](reverse-engineering/bixcheck-comparison.md) |
| Version-specific BixCheck analysis | [5.0.21](reverse-engineering/bixcheck-5.0.21.md), [5.5.00](reverse-engineering/bixcheck-5.5.00.md), and [5.5.01](reverse-engineering/bixcheck-5.5.01.md) |
| BixCheck workflows | [Runtime workflows](reverse-engineering/bixcheck-runtime-workflows.md) |
| Firmware generations | [Firmware comparison](reverse-engineering/firmware-comparison.md) |
| Version-specific firmware analysis | [2.02 recovery](reverse-engineering/firmware-2.02-recovery.md), [2.06](reverse-engineering/firmware-2.06.md), [2.70](reverse-engineering/firmware-2.70.md), and [2.71](reverse-engineering/firmware-2.71.md) |
| Firmware loader | [Downloader protocol](reverse-engineering/bixcheck-downloader-protocol.md) |
| J3 flashing procedure | [Guarded firmware flashing](guides/safe-j3-firmware-flashing.md) |
| J3 flasher release gate | [Qualification plan](guides/j3-flasher-qualification.md) |
| Original-chip preservation | [PICkit 3 read-only guide](guides/pickit3-firmware-preservation.md) |
| PIC emulation | [Exhaustive emulator pass](reverse-engineering/emulator-deep-pass.md) |
| PIC emulation introduction | [Experimental PIC16F877A emulation](reverse-engineering/pic-emulation.md) |
| Operating states | [Operating-state machine](reverse-engineering/operating-state-machine.md) |
| Original controller reconstruction | [9067-0604 board map, parts, measurements and next checks](hardware/9067-0604/README.md) |
| Bare controller | [Bare-controller photographs](hardware/bare-controller-photographs.md) |
| Serial-5215 appliance record | [Recovered stove identity and photographs](hardware/stove-5215.md) |
| Controller-board evidence | [Firmware and installed-board notes](hardware/controller-board.md) |
| Main-board J5 continuity | [Physical continuity evidence](hardware/j5-continuity-evidence.md) |
| Historical J3 cable | [Bioburner forum photograph](hardware/historical-j3-cable-photograph.md) |
| Deterministic loader entry | [Loader-entry fixture requirements](hardware/j3-loader-entry-fixture.md) |
| Permanent interface | [Candidate hardware](hardware/permanent-controller-candidate.md) and [daughterboard design](hardware/daughterboard-preliminary-design.md) |
| Owner manual | [Model 115 manual analysis](manuals/maxfire-owner-manual-2020866-rev-a.md) |

Machine-readable register evidence is indexed separately under
[`protocol/`](../protocol/README.md).
