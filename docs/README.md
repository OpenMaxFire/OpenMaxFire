# Documentation index

This directory contains interpreted OpenMaxFire documentation. Original vendor
files remain under `preservation/original/`; raw live evidence remains under
`research/live/`; generated disassemblies and tables remain under
`reverse-engineering/`.

## Start here

| Document | Purpose |
| --- | --- |
| [Research status](STATUS.md) | Established facts, evidence levels, unresolved questions, and current safety boundary |
| [Project roadmap](ROADMAP.md) | Preservation, software, minimal/combined service hardware, and paused full-controller work |
| [Research log](RESEARCH_LOG.md) | Chronological record of findings and implementation milestones |
| [Minimal J3 service/loader cable](../hardware/openmaxfire-j3-service-cable/README.md) | Selected first prototype: ADuM1201 UART isolation plus optocoupler MCLR reset |
| [Combined service-adapter package](../hardware/openmaxfire-service-adapter/README.md) | Larger protected J3 plus direct J5/PICkit option |
| [Full-controller hardware checkpoint](../hardware/openmaxfire-controller/CURRENT_STATUS.md) | Rev A scope, corrected routing metrics, export safeguards, and remaining fabrication gates |
| [Safety policy](../SAFETY.md) | Non-negotiable electrical, combustion, actuator, and firmware boundaries |
| [Guarded J3 flashing](guides/safe-j3-firmware-flashing.md) | Offline authenticated planning, all-physical-loader lock, historical evidence, and future qualification gates |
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
| Current API milestone | [v0.8 loader fidelity and PIC preservation](api/v0.8-offline-preservation.md) |
| Prior API milestone | [v0.7 audit and loader laboratory](api/v0.7-audit-loader-lab.md) |
| Fault-state API | [Fault model](api/fault-model.md) |
| Cross-platform CLI | [Service-tool guide](cli/cross-platform-service-tool.md) |
| Low-level CLI layer | [Low-level service layer](cli/low-level-service-layer.md) |

The API, CLI, future GUI, and future Home Assistant integration are separate
layers. Controller semantics and safety rules belong in the API.

## Protocol and live controller

| Topic | Entry point |
| --- | --- |
| J3 working specification | [J3 protocol](protocol/j3-protocol.md) |
| Quick register reference | [Serial command cheat sheet](protocol/serial-command-cheat-sheet.md) |
| Controller writes | [Controller write map](protocol/controller-writes.md) |
| Telemetry | [Telemetry fields](protocol/telemetry-fields.md) |
| Faults and flashing indicators | [Fault protocol](protocol/faults.md) |
| Firmware 2.02 live session | [Live format-04 report](reverse-engineering/live-fw202-format04.md) |
| September 9 isolated-cable bench | [UART, RTS reset diagnosis, EEPROM backups, and simulation-only flash results](../research/live/2026-09-09-isolated-cable/README.md) |
| Guided physical validation | [Live-validation session](research/live-validation-session.md) |

## Static analysis and hardware

| Topic | Entry point |
| --- | --- |
| Minimal J3 service cable | [Active first-prototype package](../hardware/openmaxfire-j3-service-cable/README.md) |
| Combined J3/J5 service adapter | [Protected UART/PICkit option](../hardware/openmaxfire-service-adapter/README.md) |
| Full OpenMaxFire controller | [Current Rev A checkpoint](../hardware/openmaxfire-controller/CURRENT_STATUS.md) and [hardware source guide](../hardware/openmaxfire-controller/README.md) |
| BixCheck generations | [BixCheck comparison](reverse-engineering/bixcheck-comparison.md) |
| BixCheck workflows | [Runtime workflows](reverse-engineering/bixcheck-runtime-workflows.md) |
| Firmware generations | [Firmware comparison](reverse-engineering/firmware-comparison.md) |
| Firmware loader | [Downloader protocol](reverse-engineering/bixcheck-downloader-protocol.md) |
| J3 flashing procedure | [Guarded firmware flashing](guides/safe-j3-firmware-flashing.md) |
| J3 flasher release gate | [Qualification plan](guides/j3-flasher-qualification.md) |
| Original-chip preservation | [PICkit 3 read-only guide](guides/pickit3-firmware-preservation.md) |
| PIC emulation | [Exhaustive emulator pass](reverse-engineering/emulator-deep-pass.md) |
| Operating states | [Operating-state machine](reverse-engineering/operating-state-machine.md) |
| Bare controller | [Bare-controller photographs](hardware/bare-controller-photographs.md) |
| Historical J3 cable | [Bioburner forum photograph](hardware/historical-j3-cable-photograph.md) |
| Deterministic loader entry | [Loader-entry fixture requirements](hardware/j3-loader-entry-fixture.md) |
| Permanent interface | [Candidate hardware](hardware/permanent-controller-candidate.md) and [daughterboard design](hardware/daughterboard-preliminary-design.md) |
| Owner manual | [Model 115 manual analysis](manuals/maxfire-owner-manual-2020866-rev-a.md) |

Machine-readable register evidence is indexed separately under
[`protocol/`](../protocol/README.md).
