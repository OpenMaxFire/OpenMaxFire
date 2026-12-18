# OpenMaxFire • Logging, reports and operator workflows

> Historical findings at `790f559`. See the [later fixes and verification](../README.md) before interpreting a gap as current.

**Review baseline** &nbsp; [OpenMaxFire at 790f559](https://github.com/OpenMaxFire/OpenMaxFire/tree/790f559ac69a4141ee83ef8b9a28e220e04ef336) · Python library 0.11.0 candidate · offline review

**First priority.** Make recorded data trustworthy before building the desktop application. The current API captures serial traffic and replays it into a final snapshot. It can silently read the wrong kind of log as an empty session, and a new high byte can combine with a previous sample’s low byte. Both cases are reproducible offline.

## Evidence and scope

The review covered the 26-page BixCheck How-To Guide, the three original executable members inside the preserved ZIPs, the extracted symbols, call graphs, data tables and assembly, and the Python sources. Each executable’s SHA-256 matched the archive index. Static analysis of the Windows executables involved no program execution or hardware access.

- **Guide** refers to [BixCheck How-To Guide, 2023480 Rev. A](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559ac69a4141ee83ef8b9a28e220e04ef336/preservation/original/manuals/1394047.pdf), May 8, 2007. Its examples use 5.0.21. Later releases require independent checks.
- **Build references** use `reverse-engineering/bixcheck/<version>/` unless otherwise specified. The member names and hashes are in `reverse-engineering/bixcheck/README.md` lines 7–13. References to 5.5.x cover both 5.5.00 and 5.5.01. Numbers following a filename are line numbers. File offsets below are hexadecimal offsets inside the original EXE. VA means the address in its disassembly.
- **Python references** are relative to `src/openmaxfire/`. The full feature target is in `docs/bixcheck/feature-parity.md` lines 9–52 and 69–73. This appendix covers the workflows around those features. Firmware servicing remains deferred.

## What changed across versions

| Evidence | 5.0.21 | 5.5.00 | 5.5.01 |
|---|---|---|---|
| Firmware / data format in About | 2.06 / 05 | 2.70 / 07 | 2.71 / 07 |
| Port selection | 9,600 | 9,600 or 19,200 | 9,600 or 19,200 |
| Telemetry display records | 30 | 30 | 34 |
| Log header candidate indices, zero-based | 0–27 | 0–27 | 0–28 plus separate 31–33 loop |
| Time to ash dump | V1B | V1B | V1C |
| Checkout report export and calibration file loading | Both | Both | Both |
| Separate Monitor report generator | No corresponding symbol or direct caller found | Present | Present |
| Update Wizard label in launcher | Absent | Present | Present |
| Unique ASCII `_HELP_*` symbols counted | 34 | 41 | 41 |

Sources include `docs/reverse-engineering/bixcheck-comparison.md` lines 3–11 and 86–99, each build’s `data-elements.csv` lines 121–150, 132–161 and 132–165 respectively, and the EXE offsets below. Symbol counts describe available help identifiers. They do not prove that every help action is reachable. The original 2.02 / format 04 controller has no matching BixCheck executable in this set.

### Original EXE cross-checks

| String or block | 5.0.21 | 5.5.00 | 5.5.01 |
|---|---|---|---|
| Launcher buttons and intended versions, starting at COM Port | `53A71` | `58332` | `58C52` |
| Logging percentage and warning about missed events | `3CBF0` | `40310` | `40910` |
| Cannot change selection after choosing file | `3E84C` | `42A00` | `43000` |
| `BixLog_%s_%02d.txt` | `3EA35` | `42BCB` | `431CB` |
| Suffix range exhausted, 01–99 | `3EB0C` | `42CA4` | `432A4` |
| Checkout report filename, fields, statuses and totals | `3C530` | `3FB30` | `40130` |
| Help describing Checkout calibration import | `3DE10` | `41D70` | `42370` |
| Monitor report filename token and Run Date | — | `4211F` | `4271F` |
| Telemetry transmission help | `3DB10` | `41A70` | `42070` |
| Retest, Stop test and Debug window strings | `3C754` | `3FD54` | `40354` |

## 1. Capture and replay

**Working foundation.** `transport.py` lines 250–357 provide exact chunk capture with directions, UTC and monotonic timestamps, and optional durable sync. `monitor.py` lines 363–484 produce a separate stream of decoded snapshots. `replay_capture()` at lines 556–647 processes received serial chunks, tolerates split lines and returns counters, trailing bytes and the reconstructed final state. `cli.py` lines 240–269 and 662–684 expose the final replay result. Raw replay is an OpenMaxFire research capability. The Guide describes reviewing decoded log files in a spreadsheet on pages 19–20.

**Two reproduced regressions**

| Input | Current result | Desired behavior |
|---|---|---|
| `research/live/2026-09-09-isolated-cable/initial-monitor-traffic.jsonl` versus its paired `initial-monitor-snapshots.jsonl` | Raw traffic replays as 332 frames, zero malformed lines and no trailing bytes. Passing the file containing ten snapshots to the same function silently returns zero frames. | Validate the schema before processing. Offer a dedicated snapshot reader or return an explicit wrong-format error. Keep valid empty sessions distinguishable. |
| Feed `T0A01`, `T0BFF`, then `T0A02` to `MonitorState.observe()` using separate timestamps | The raw word goes from `01FF` to `02FF` before the second low byte arrives. | Keep the last complete pair with its original age, or mark it incomplete until both bytes arrive within one sweep. Preserve raw events either way. |

The underlying state retains the latest byte independently at `monitor.py` lines 116–164. Pair assembly checks presence at lines 381–397 and in `models.py` lines 23–27. Tests should cover missed, reordered and repeated slots, reconnects, truncated captures, malformed rows and stale fields. Refreshing any unrelated register must never turn an old measurement into newly verified evidence.

**API work.** Add a replay iterator over time-ordered observations and snapshots using recorded timing. Keep the existing final-state convenience call. Never resend recorded TX during replay. Distinguish attempted transmission from completed writes and confirmed outcomes. The decorator records TX before the transport write at `transport.py` lines 342–344. Graphs, playback speed and timeline navigation belong to the client.

## 2. Selected logging

The Guide on pages 16–20 shows field selection, automatic filenames, collision choices, On/Hold/Off and spreadsheet import. The EXE help confirms that the percentage applies to telemetry sweeps. The examples explicitly warn that reducing this percentage can hide events.

| Workflow | Required library behavior | Verification |
|---|---|---|
| Select fields and destination | Default to eligible fields. Freeze the schema when the destination is selected. Preserve column order, labels, units, derived values and selected release. | Test all-fields and sparse selections for each release. Reject changes mid-file or start a new file explicitly. |
| Start, hold, resume, stop | Retain the file and selection while held. Close and flush on stop. Keep file logging independent of controller telemetry mode, live monitoring and raw capture. | Hold across several sweeps, resume without a duplicate header, then cancel or raise a disk error. Confirm no control command is emitted. |
| Sample only complete sweeps | Express the rate as a percentage of eligible sweeps. Distinguish a complete sweep from the polling interval in `session.py` lines 234–287. | Check 100%, 25%, gaps and incomplete pairs. Recover exact rounding and phase before claiming byte-for-byte equivalence. |
| Export selected rows | Preserve local date/time and comma-separated text in compatibility mode. Keep stable field IDs, UTC, units, identity, raw values and availability in a native format. | Verify header/data alignment with dual columns such as counts and RPM. Test unknown values, day rollover and spreadsheet import against Guide pages 19–20. |
| Handle file conflicts | Offer a new unique filename by default. Support explicit overwrite, skip and next unused suffix. Reject exhaustion and protect existing raw captures and backups. | Exercise suffixes 01 and 99, occupied gaps, collisions with a companion report, denied paths and interrupted writes on all three operating systems. |

**Version details.** In `logging-core.asm`, 5.0.21 lines 194–247 and 5.5.00 lines 968–1024 iterate checkbox indices through 27. 5.5.01 lines 987–1041 and 1065–1087 add another ordinary field and a separate loop for three trailing labels. Two UI records, Telemetry Mode and LED No Log, sit outside the ordinary header range. Both 5.5 builds include an indexed append and payload assembly helper, with 28 versus 32 iterations in lines 838–870. A table entry may expand into multiple spreadsheet columns. The 5.5.01 tail fields TFD–TFF lack confirmed periodic producers. Preserve missing values and investigate the actual row writer before promising these columns carry data. See `comparison/function-changes.csv` lines 57–58, 77–78, 86–89 and `docs/protocol/telemetry-fields.md` lines 94–106.

## 3. Files, reports and printing

**Correction to the current documentation.** `docs/reverse-engineering/bixcheck-runtime-workflows.md` lines 76–91 attribute the `Bixby_115` pattern to the control application. The separate Checkout and Monitor paths need distinct names and formats.

| Artifact | Evidence | Library implication |
|---|---|---|
| `BixLog_<serial>_<nn>.txt` | Guide pages 16–20, all three filename strings and logging routines | Selected decoded rows. Preserve the original schema and raw import text for diagnosis. |
| `BixDat_<serial>_<nn>.txt` | Both 5.5 builds search for `BixLog` and replace its six characters with `BixDat`. See `logging-core.asm` lines 30–54, 120–310 and `call-graph.csv` line 461. The full main-dialog disassembly calls this writer at VA `41B273` and `41B593`, respectively, immediately before file creation. | Strong static evidence for a companion Monitor report containing Run Date, identity, checksum, format and settings. Verify a real file pair before finalizing grammar. No matching 5.0.21 generator was found. |
| `Bixby_115_<serial>_<number>.txt` | Guide page 23, EXE Checkout strings, 5.0.21 `call-graph.csv` lines 120–136 and 173, both 5.5 versions lines 116–132 and 169 | Preserve Test Date, operator, identity, both fuel tables, individual test descriptions, failure hints and totals for OK, NG and NT. Preserve an indeterminate API outcome explicitly until a legacy mapping is justified. |
| Native backup and Checkout JSON | `backup.py` lines 24–84, `configuration.py` lines 337–403, `checkout.py` lines 313–357, `services.py` lines 209–216 | The complete 256-byte backup is suitable for byte comparisons. The current Checkout report contains a checksum and backup digest but lacks a complete standalone vendor report. Keep the backup and report linked, with distinct schemas. |

**Load File.** All three builds describe importing calibration from Checkout. The main dialog calls `LoadReport` at 5.0.21 `call-graph.csv` line 438 and both 5.5 builds line 467. The parsers begin in `logging-core.asm` at lines 370, 1144 and 1180 respectively. Their direct paths read text into controls. Loading a legacy report should produce a proposed field-level comparison, never a device write. Check missing fields, duplicates, mismatched identities, format changes, unknown encodings and edits to serial/date fields. A partial text report cannot establish the contents of reserved EEPROM bytes.

**Printing and review.** Checkout constructs a Notepad command after saving. In 5.0.21 the immediate strings at VA `4075DC` and `40760E` precede `WinExec` at `407677`. Both 5.5 builds use `40766C`, `40769E` and `407707`. See also the call-graph entries at lines 219 and 215. Static analysis found no direct standard Windows printer calls in the three executables. Provide printable text or HTML from the API, leaving print preview, printer selection, PDF and graphs to the application. The Guide shows Excel graphing. No original standalone BixLog, BixDat or Checkout text fixture appeared among tracked files.

## 4. Operator, service and help workflows

| Feature and evidence | API work before the desktop client | Later client work |
|---|---|---|
| Launcher, connection and utility panels. Guide pages 3–6, `data-elements.csv` lines 2–9 in all builds | Reuse discovery and the exact identity session in `discovery.py` lines 30–180 and `session.py` lines 48–169. Keep one shared cache. Test a busy port, disconnection and a different controller on reconnect. | Port chooser, retry explanation, open/close Flue, Fuel A, Fuel B and Telemetry views without losing data. |
| Readback, individual edits and conflict prevention. Guide pages 6–8 and 11–12 | Serialize incompatible service jobs at session scope. Expose pending, transmitted, verified, failed and skipped states. Report a busy session or cancellation explicitly. Existing synchronous calls and rate limits alone do not demonstrate safe concurrent use. | Progress, inline errors and disabled conflicting actions. Use text alongside colors. |
| Contextual Help and Sound. Guide pages 5 and 12, 5.0.21 `call-graph.csv` lines 318–321 and 434, both 5.5 builds lines 333–337 and 462 | Provide versioned descriptions, bounds, effects, prerequisites and evidence for each action. Emit optional structured activity and failure events. Keep explicit signal units and data-age warnings. | Help followed by selecting a control, About, optional audible TX/RX feedback and quiet mode. Help selection must never execute its subject. |
| Monitor Debug and Checkout Debug. All builds `data-elements.csv` lines 29–31. 5.0.21 `call-graph.csv` lines 179–181, 398–403 and 442. Both 5.5 builds lines 175–177, 413–418 and 471 | Reuse validated complete requests, receive-only capture, decoded response inspection, timeout and error traces. `client.py` lines 73–101, 189–307 and 410–456 already cover much of this. Preserve the loader restrictions. Trace the four edits and two Monitor buttons before naming their exact behavior. | Separate Data Out, Data In and Status views, Checkout timing and observed-versus-expected details. Do not infer an unrestricted serial console from those labels. |
| QuickCal, fuel and flue utilities. 5.0.21 `call-graph.csv` lines 391–408, both 5.5 builds lines 406–427 | QuickCal has five radio-button and three pushbutton creation sites. The fuel panel changes from four edit and four pushbutton call sites to five of each plus two three-state controls in 5.5.x. Preserve unknown states. Confirm each action from its handler and test its version-specific data mapping. | Expose only mapped choices and display unresolved states. Separate the later Update Wizard from independent calibration calculations. |
| Retest, Stop and operator ID. Guide pages 21–23 and EXE strings above | Preserve attempt history and operator observations. Represent cancellation, cleanup status, unavailable tests and missing operator data. Never declare success from a complete list alone. | Guided prompts, visible stop/retest actions, report preview and explicit unsaved-exit choice. |
| Other launcher utilities. 5.0.21 `call-graph.csv` lines 935–959, both 5.5 builds lines 983–1008 | WinMain contains a direct PocketCalculator call in all three. Its user-facing trigger and relevance to stove diagnostics remain uncertain. No controller API dependency established. | Treat the calculator and historical About links as optional. Leave the firmware update wizard deferred. |

## Acceptance checks

1. Fix the two replay and byte-pair cases first. Run identical captured inputs through the live parser and offline reader with deterministic timestamps and compare results per sweep.
2. Build versioned fixtures from the Guide, tables and disassembly. Mark reconstructed examples as synthetic. Validate formatting and compatibility against real vendor text artifacts when available.
3. Test log state transitions, output collisions, report parsing and import previews without a serial port. Include a test that report loading, help, logging hold and offline replay cannot transmit commands.
4. Use the same library from scripts, the CLI and the future desktop client. Test path handling, local time and cancellation on Windows, Linux and macOS. Separately validate real controller behavior when hardware becomes available.

**Linux test results.** All 81 tests in `test_monitor`, `test_transport`, `test_cli`, `test_backup`, `test_client`, `test_transactions` and `test_discovery` passed on the Linux workspace. The two targeted reproductions above expose gaps beyond those tests. No cross-platform GUI, live service action or original Windows executable was run.
