# Changelog

This log tracks changes to OpenMaxFire. Preserved vendor
artifacts keep their original versions and are indexed separately in
[`preservation/MANIFEST.md`](preservation/MANIFEST.md).

## Unreleased

### 0.16.5 bench work, 18 December 2026

- Open, preserve, compare and rebuild complete PIC images offline in the
  shared API, desktop, browser and CLI. Startup is disconnected. Only
  PICkit integration requires IPE, superseding the 0.16.3 startup rule.
- Separate programmer operations from J3 traffic. Preserve the full
  backup, plan, program evidence and independent verification.
- Distinguish stock, OMF-BL v1.0, the H1 variant and v1.1. The name
  OMF-CFW v1.0 remains reserved for the [planned application](wiki/Custom-firmware.md).
- Record four full matches, an incomplete settings migration and a verified
  external restore on a spare. Show EEPROM layout mismatches. See the
  [handoff](docs/app/bench-handoff-20261218.md) before continuing.

### 0.16.5 local service preview

- Add a session-only 5.0 V PICkit 3 option for a removed PIC16F877A in an
  isolated socket. The desktop, web app and CLI default to external power.
  The same power selection applies to every read, write and verification.
- Report missing target VDD separately from USB failures. Preserve the
  original IPECMD diagnostics and never retry with power enabled.
- Log the power selection. Block J3 updates in a powered socket session.

### 0.16.4 local service preview

- Start Microchip's Linux IPECMD launcher in its installation directory
  so it can find `../etc/mplab_ipe.conf`. Keep HEX files in private
  temporary folders and pass their full paths to the script.
- Failed PICkit 3 calls now show IPECMD's message alongside its exit code.
  The desktop offers a selectable report when the tool printed diagnostics.
  Activity logs keep the operation and exit code without copying tool output.
  The app still requires a verified read and never retries a failed write.

### 0.16.3 local service preview

- OpenMaxFire now requires Microchip MPLAB X IPE 6.20 at startup, including
  for J3 and simulation. The launcher check runs before any device connection.
- The setup prompt and `service setup-pickit --directory-path` remember a
  valid installation for the current user. Help, version and setup commands
  remain available if IPE is missing.

### 0.16.2 local service preview

- The PICkit 3 adapter now declares Microchip MPLAB X IPE 6.20 as an
  external dependency. Desktop, web and CLI setup offer the official
  installer and a local recheck. Missing software leaves the current
  session intact. J3 monitoring and simulation work without IPE.

### 0.16.1 local service preview

- Fixed the Tkinter dropdown crash on Debian. Open menus now pause discovery
  without interrupting desktop timers or losing the active dialog.
- Added automatic detection of Microchip MPLAB X IPE 6.20 in its standard
  installation folder. The desktop can select a launcher for this session
  and checks the path before connecting. PICkit 3 hardware remains untested.

### 0.16.0 local service preview

- OMF-BL v1.1 identifies itself separately from v1.0 and returns all 8,192
  program words over J3. The app checks two backup reads, a fresh comparison
  before writing and a full program read after commit.
- The CLI, desktop and web app offer firmware only, bootloader only, combined
  image and full backup restore. Only J5 can change a bootloader.
- J3 settings migration can use an in-session application backup. Full PICkit
  backups remain required for J5, stock J3 and OMF-BL v1.0 J3.
- Added private activity logs and per-update records. [Bench guide](docs/app/service.md)
  and [emulator checks](firmware/openmaxfire/verification.json). Hardware untested.

### 0.15.0 local service preview

- Added [Service](docs/app/service.md) to the desktop, browser, shell and CLI.
  Every write in Service requires a fresh, verified full backup.
- Added stock-only J3 and OMF1 J3 application transfers, optional custom
  applications on OMF1 and experimental PICkit 3 integration for main J5.
- Added migration previews for all pairs of 04, 05 and 07, plus restoration
  from a matching target settings backup. The app simulator can apply the
  migration and demonstrate patch v1 recovery.
- Restricted unverified controllers to backup and firmware service.
  Physical programming with this build remains untested.


- Added an optional read-only application patch check in Diagnostics and
  `check-patch` in the CLI and shell. Existing identity and access checks stay in place.
- Added [emulator-only recovery guard prototypes](firmware/openmaxfire/patch/README.md)
  for 2.02, 2.06, 2.70 and 2.71. Physical recovery by command remains disabled.

- Added a [MaxFire owner and service Wiki](wiki/Home.md) with a two-way
  connector directory, troubleshooting, format comparisons and software guides.
- Corrected the panel cable to main J7. Main J2 runs to auxiliary J3.
  The [bench notes](wiki/Bench-results.md) separate the latest J5 and J3
  report from the earlier recorded sessions.

- The stock J3 `bench-flash` command now performs one verified zero-write
  rehearsal in its own session. The old 100-run prerequisite is removed.
  Older logs supplied via `--qualification` are checked as additional
  evidence. Missing, changed or failed evidence stops the operation.
- `loader-rehearsal` remains available for optional repeatability tests.
- Add a separate [destructive J3 test](docs/guides/disposable-spare-write-test.md)
  for a labeled spare running a known stock or OMF1 loader. It writes a
  fixed idle program with no rehearsal. Includes an offline emulator test
  and a separate whole-chip comparison.

## 0.14.0 development snapshot

### Windows compatibility

- Use a high-resolution monotonic clock for polls, samples and control
  verification. Readings tied with the start of a poll still fail verification.
- Preserve original file bytes when Git checks out the archive on Windows
  with automatic line-ending conversion enabled.

### Service application

- Activate the desktop Overview immediately on connection so fresh readings
  update the controls even when Tk delays the first tab event.
- Open [the desktop, local browser or terminal app](docs/app/README.md)
  using the same simulation, telemetry, settings and Checkout workflows.
  The [portable ZIP](downloads/README.md) includes pySerial and an example
  recording. Desktop mode uses Tk. The app has read-only live access.
- Put heat selection, operating state, power, fuel, thermostat and alarms on
  Overview. Add trend charts, log presets, diagnostics, reports and replay.
  Preview and verify simulated edits, restore and calibration.
- Package the `openmaxfire` entry point alongside the existing `maxfirectl`
  research CLI. Include desktop images and local web assets in the wheel.

### API and verification

- Exercise selected heat 1 through 8, control outcomes, 45 Checkout rows,
  configuration integrity, fuel calculations, interrupted restores and
  four-profile diagnostics. See [verification](docs/api/verification.md).
- Add historical [coverage and feature reviews](docs/reviews/README.md).
  Keep 2.02 limitations explicit. Test the installed package across the
  Python 3.11–3.13 CI matrix.

### Preservation and recovery research

- Preserve the [original MaxFire 110/115 bootloader](docs/preservation/README.md#maxfire-110115-stock-bootloader).
- Add a [PIC16F877A loader prototype](firmware/openmaxfire/README.md),
  two offline interpreters and [fault simulations](research/bootloader/README.md).
  The optimized study is separate. No physical flashing feature is added
  to the service app.

## 0.11 foundation and subsequent API work

### Telemetry

- Separate current heat from the selected level on all four firmware profiles.
  Missing selections remain unknown. Simulated control verifies each step.
- Expire readings independently and keep raw evidence. Combine multi-byte
  measurements only within a continuous sequence. Limit 2.71 fields to
  confirmed identities.
- Add diagnostic bytes, alarm history, display events, documented timer units,
  fractional trim readings, flue fields and a configuration-aware ash estimate.
- Add [recorded examples](docs/api/telemetry.md) and selectable CSV, JSON
  and JSONL export. Reject decoded snapshots as raw replay input.

### Added

- One public compatibility decision for exact controller identities, including
  structured support metadata and contact-guided refusals.
- `UnsupportedFirmwareError` for explicitly known unsupported firmware.
- Repository-wide structural validation for source, manifests, data captures,
  internal documentation links, archive hashes, and privacy-sensitive paths.
- Package-version metadata, `maxfirectl --version`, build verification, support
  guidance, security reporting, contribution templates, and a release checklist.
- A durable index for the raw physical-loader session corpus.
- A fixture-specific `loader-rehearsal` command for the target-powered
  ADuM1201 P0 cable. It keeps one handle through manual reset and cannot send
  an `E3` command.
- The original `bench-flash` prototype initially required 100 zero-write cycle
  records, independent raw-audit revalidation, a fresh rehearsal, exact image
  consent, durable recovery state, and post-write verification.

### Changed

- Identity-aware CLI commands now fail closed before state-changing requests.
- The monitor requires an exact supported profile instead of inferring one from
  a nearby data format, and revokes a supplied profile after an observed
  identity mismatch.
- Simulator command writes are separate from readable register state, matching
  the controller's write-command behavior.
- The CLI flash surface is limited to offline planning; the retired physical
  AC/BREAK and session-replay implementation and its unreachable flags were
  removed. The later P0 commands are separate and cannot be selected through
  `flash` or generic raw traffic.
- Serial ports are constructed with DTR and RTS inactive before open. The P0
  contract still requires FTDI green RTS# and brown CTS# to be physically
  disconnected because drivers can transition modem-control outputs.
- Recorded J3-3 at 4.95 VDC relative to J3-4 and documented the assembled
  host/target ADuM1201 color mapping.
- Rejected the attempted direct FTDI RTS#/diode-to-J5-1 reset branch after it
  caused resets during port open, close, and state changes; P0 reset is manual.
- Repository status, roadmap, preservation, API, and hardware documentation now
  agree that the portable service adapter is active and the full controller is
  paused.
- Workstation-specific paths in raw-session metadata were normalized without
  changing the captured wire bytes.
- Safety-facing byte, timing, retry, and range inputs now reject booleans and
  incompatible numeric types consistently.

### Safety boundary

- Firmware 2.73 is explicitly unsupported because no authenticated image or
  profile is preserved. Every other unknown exact identity also fails closed
  and directs the user to `contact@openmaxfire.com` and the project site.
- No generic or production physical loader, configuration, Checkout-actuator,
  or automatic remote-ON executor was enabled. The named P0 prototype executor
  remains locked behind spare-hardware interlocks and uncompleted qualification.

## 0.10.0 — 2026-09-01

- Prepared the portable J3/J5 service-adapter requirements, electrical design,
  harness, BOM, and qualification package.
- Recorded the full-controller source/routing checkpoint and the physical J5
  continuity evidence boundary.
- Preserved and analyzed the failed J3 update sessions and external-programmer
  recovery evidence.

## 0.8.0 — 2026-08-28

- Completed the evidence-backed simulator-only loader behaviors.
- Added fail-closed PIC16F877A repeated-read and clone authentication.
- Preserved and analyzed the first complete firmware 2.02 original-chip read.
- Corrected format-04 T09 handling using preserved live control traffic.

Earlier milestones are recorded under [`docs/api/`](docs/api/) and in the
[research log](docs/RESEARCH_LOG.md).
