# Configuration and calibration audit

> Historical findings at `790f559`. See the [later fixes and verification](../README.md) before interpreting a gap as current.

[OpenMaxFire 790f559](https://github.com/OpenMaxFire/OpenMaxFire/tree/790f559) • Python 0.11.0 candidate • Static and offline evidence

**Every adjustment record in the three archived BixCheck versions maps to a named Python field.** The main gaps are calculating settings, interpreting a few values correctly, importing vendor reports and verifying physical changes. The [field inventory](Configuration-fields.csv) lists the exact mappings and exceptions. A successful edit in memory does not establish safe settings for a real appliance.

## Version comparison

| BixCheck | Paired firmware / format | Typed adjustments | EEPROM locations | Version-specific evidence |
| --- | --- | ---: | ---: | --- |
| 5.0.21 | 2.06 / 05 | 71 of 71 | 71 | Fuel A has 35 fields and B has 36. Only B has a thermostat level. The EXE leaves adjustment bounds at zero. Checksum ends at A9A. |
| 5.5.00 | 2.70 / 07 | 82 of 82 | 80 | Adds the A thermostat level, six lean-burn fields and four flags sharing two bytes. Numeric field bounds are explicit. Checksum ends at AFF. |
| 5.5.01 | 2.71 / 07 | 82 of 82 | 80 | Same field definitions as 5.5.00. The third option for both fuels changes from 2% ash Biomass to Wheat. The calculator data changes with it. |

The older 2.02/04 controller is outside these three vendor pairings. Python reads the whole image and calculates its checksum through A69. Its format-04 schema names five identity or reserved fields and **zero** fuel adjustments. Reconstruct those independently before offering edits.

## Five findings to resolve before physical editing

1. **The real 2.06 baseline contains a value the editor will reject.** A9A, labeled Fuel B thermostat heat level, contains `FF` (255) in the factory 2.06 PICkit image and both [September backups](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/research/live/2026-09-09-isolated-cable/eeprom-01.json#L182). Their checksums pass. Editing the field back to its decoded value raises a range error because Python accepts 0–8. A raw restore plan can carry 255. Determine whether 255 is unused, a sentinel or another legacy state. Preserve the byte on unrelated edits. Do not silently substitute a heat level.
2. **The manual and metadata disagree about units and limits.** The [BixCheck guide](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/preservation/original/manuals/1394047.pdf), p. 9, gives ash-dump target as 0–100%. Python accepts 101 and the 5.5 tables allow up to 255. The guide gives fan thermocouple points as 0–510 °C, while Python returns unscaled bytes. Verify display conversion and per-version range policy before assigning engineering units or tightening every profile.
3. **Display conversion can change untouched bytes.** All allowed display inputs round-trip in Python, but several raw values represent the same displayed value. At A6B, raw 4 displays as 3%, which encodes to raw 3. Exhaustive scans found 28 such threshold bytes and 18 each for the fan and feed offsets within accepted display ranges for bank A. Keep the original bytes and encode just the explicitly changed fields. Shared flags need per-bit descriptions in diffs because the present diff lists both fields at that address.
4. **A valid checksum cannot establish that a backup belongs to this controller.** The backup writer saves identity, mapping and raw hex. The image importer gives raw hex precedence even when the map conflicts. The restore planner protects A02–A2F by default, then checks checksum and data format. Its input image has no originating firmware or build. Add a separate restore preflight for conflicting representations, source identity, reserved bytes, unsupported fields and cross-profile compatibility. In particular, 2.70 and 2.71 share format 07.
5. **Durable backup and recovery remain unproven.** The simulator compares a fresh image, hashes it, executes authorized changes and checks the full result. That hash alone cannot restore data after interruption. Test durable pre-write backup, cancellation, mismatches, interrupted operations and recovery. A checksum-only repair on 2.06 is the one demonstrated exception. The ordinary planner requires a valid starting image and cannot reproduce that repair workflow.

## Workflow coverage

| Vendor task | Python support today | Remaining proof or work |
| --- | --- | --- |
| Readback, software identity, serial number, production date, model, stored and computed checksums | `ControllerSession.read_configuration_image()`, `configuration_backup_document()`, `ConfigurationImage.decoded()`, `validate()`. Archived physical reads on 04 and 05. | Obtain independent format-07 captures. Validate units, identity padding, and handling of non-text reserved bytes. Preserve original bytes for comparison. |
| Recalculate checksum | Host calculation for 04, 05 and 07. Controller persistence included after simulated edits. A physical 05 checksum repair survived a cold boot. | Separate host preview from controller repair. Test the dedicated recovery case and persistence on each supported format. |
| Edit individual calibration values | Typed edits, range checks, shared-bit merge, named byte diffs and plans. The low-level register client exists. The high-level physical configuration executor is blocked. | Reconcile limits above, validate relationships between fields, serialize conflicting operations and verify real persistence and interruption handling on recoverable hardware. |
| Save, compare and restore | Lossless OpenMaxFire JSON backup, byte-level comparison and simulated restore. | Validate source and field constraints before restoration. Recheck byte equality and identity after any physical write and subsequent reboot. |
| Individualize and format | Identity fields are protected by default. Low-level image editing permits explicit identity changes. No complete model-driven initialization or formatting workflow. | Recover template defaults, date/serial conventions, model selection, conflict handling and post-format checks. Keep this an expert workflow. |
| Calculate Fuel A and B | Adjustment storage, conversion and editing exist. The two preset calculators are missing. | Implement independent offline previews for model, altitude, fuel, fan curve and feed wheel. Compare against vendor-generated examples before enabling use. |
| QuickCal | All three executables contain setup functions. A matching API workflow is missing. | Trace selection and button handlers. Identify which actions change data and which only preview it. |
| BixCheck configuration reports | OpenMaxFire JSON serves its own backup format. Vendor text report parsing and export are missing. | All three builds contain `LoadReport`. A distinct control-window `GenerateReport(char*)` symbol first appears in 5.5.00. Verify how 5.0.21 saves before claiming export parity. Recover example files and test load without applying settings. Factory Checkout reports are separate. |

### Why the calculator needs version-specific examples

Each executable contains 352 extracted adjustment bytes for feed wheel, fan curve, fuel type and altitude. All match between 5.0.21 and 5.5.00. For 5.5.01, exactly 24 differ at fuel-type indices 48–71. The tuning routines include integer arithmetic, branch-dependent adjustments and clamping. A single format-07 preset table would lose the distinction. Test both fuel banks with the third selection, then cover every allowed model, altitude, fan and wheel combination against independent vendor output. The 5.5.01 selection tables imply up to 120 combinations per bank before applicability rules. Treat these as test inputs only.

## Verification performed

- Rechecked SHA-256 for all three original EXEs inside their ZIPs. Compared each extracted data record and 352 coefficient bytes per build against the archived EXE at recorded offsets. The CSV covers 235 adjustment rows, 27 individualization rows and 57 selector rows. The 5.0.21 zero bounds are unpopulated metadata.
- Independently exercised 17,435 accepted input values on 05 and 17,898 on each 07 pairing. Across 53,231 iterations, display round trips, checksum regeneration and changed-byte scope passed. An additional 4,096 cases confirmed shared flags preserve all neighboring bits. The two format-07 profiles reuse one Python schema. These counts measure internal consistency, not vendor validation.
- Simulated one fan-field edit and a full return to the starting backup on each matched profile. All three passed. Checked nine named EEPROM capture files under `research/live`. One format-04 and five format-05 files passed checksums. Three historical pre-repair format-05 files correctly failed. These are repeated observations from one controller. No new physical testing or execution of vendor applications took place.
- Reproduce with [Configuration-checks.py](Configuration-checks.py) from the repository root using `PYTHONPATH=src:. python -B /path/to/Configuration-checks.py` on Linux or macOS. The script performs checks in memory and describes this specific baseline.

## Evidence index

Paths and line numbers refer to commit `790f559`.

- [BixCheck tables and assembly](https://github.com/OpenMaxFire/OpenMaxFire/tree/790f559/reverse-engineering/bixcheck) — each version's `data-elements.csv`, `combustion-adjustments.csv`, `write-ui-core.asm`, `logging-core.asm`. See 5.5.01 tuning lines 225–565, `comparison/function-changes.csv` lines 71–86 and 220–235, and [guide pp. 7–12](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/preservation/original/manuals/1394047.pdf).
- [Field schema and edit/restore logic](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/configuration.py) lines 35–108, 130–271, 337–440, 472–547. [Conversions and checksums](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/protocol.py#L384-L485).
- [Simulator service](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/services.py#L258-L325), [read methods](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/session.py#L292-L314), [backup builder](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/backup.py), [configuration tests](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/tests/test_configuration.py), [workflow tests](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/tests/test_services.py#L55-L94).
- [2.06 factory image](https://github.com/OpenMaxFire/OpenMaxFire/tree/790f559/reverse-engineering/firmware/2.06/extracted) and [checksum repair captures](https://github.com/OpenMaxFire/OpenMaxFire/tree/790f559/research/live/2026-08-30-fw206-compatibility/checksum-repair).
