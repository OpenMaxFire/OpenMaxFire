# Roadmap

## Current priorities

- [x] Deliver the [desktop, local browser and command-line app](app/README.md)
  on the [non-flashing API baseline](api/verification.md). Preserve
  [BixCheck comparisons and verification records](reviews/README.md).
- [x] Preserve the [original bootloader](preservation/README.md#maxfire-110115-stock-bootloader).
- [x] Rebuild the [384-word OMF-BL v1.0 prototype](../firmware/openmaxfire/README.md)
  and compare both builds in [offline interruption tests](../research/bootloader/README.md).
- [x] Verify all 16 ordered [stock J3 pairs](preservation/qualification.md#stock-j3-with-a-full-j5-prerequisite)
  on one unloaded spare using the J5-backed workflow. Later [Pass Two trials](app/pass-two-20261220.md)
  completed the two directions between 2.06 and 2.70 without a J5 file supplied
  to Service. Independent J5 checks and recovery remained available.
- [ ] Repeat acceptance on independent fixtures. Investigate intermittent
  application reads and missing loader acknowledgements separately. Preserve
  the stock 2.06 reference and verify target calibration on each setup.
  Track [custom transfers and recovery](app/qualification-matrix-20261219.md)
  separately.
- [ ] Resolve the earlier [OMF-BL v1.1 settings checksum failure](app/validation-20261219.md).
  The replay reproduced the stored result when the checksum handler was
  skipped. A hardware capture still needs to distinguish delivery from
  execution. Keep program and settings verification separate.
- [ ] Resolve shared startup memory and version the recovery response.
  Recheck all handoffs and serial error paths after integrating any change.
- [ ] Reject incomplete or duplicated programmer reads before accepting a
  backup. Require a compatible settings and calibration plan **before** an update.
- [ ] Develop a separate offline update and recovery workflow. Distinguish
  the installed loader explicitly, verify the target image and show incomplete,
  verified, restarted and settings-required outcomes independently.
  Keep unknown application controls disabled. Evaluate custom images separately.
- [ ] Qualify first installation, complete readback, restoration and interrupted
  updates on isolated, load-free spare hardware. Keep the original chip intact.
  Retain the independent stock-loader track and manual recovery.

The [private custom firmware history](preservation/custom-firmware.md)
now includes OMF-CFW v1.2 on 2.71. Its [two matching programmer checks](app/preview-bench-20261220.md)
leave cold acceptance open. There is no public application firmware
release. The host handles settings migration independently of OMF-BL.

The numbered phases below track the longer project history. The software
milestone does not close any physical qualification gate.

This file tracks project-wide research, preservation, validation, packaging,
and hardware work. The reusable Python implementation has its own
[API architecture and completion roadmap](api/README.md). CLI, desktop, browser and
planned Home Assistant work are separate clients of that API and must not duplicate
protocol or controller logic.

## Phase 0 - preservation foundation

- [x] Preserve recovered vendor ZIP packages and standalone BixCheck 5.5.01 executable.
- [x] Preserve the BixCheck 5.x manual and release notes.
- [x] Preserve and analyze the MaxFire Model 115 owner manual, document 2020866 Rev. A.
- [x] Extract and checksum all 2.06, 2.70, and 2.71 firmware delivery images.
- [x] Preserve the earlier 2.71 analysis bundle and independent gpdasm disassembly.
- [x] Add a dependency-free Intel HEX parser/PIC14 disassembler and deterministic analysis for all images.
- [x] Map cross-version protocol anchors, constant CR responses, UART changes, and the 2.06 bootloader/EEPROM delta.
- [x] Deep-analyze all three BixCheck EXEs and export symbols, call graphs,
  configuration/telemetry/Checkout tables, focused assembly, and semantic diffs.
- [x] Build a read-only virtual serial lab and experimental PIC execution harness.
- [x] Execute all real CR handlers across all four application generations with
  handler-level RAM/SFR traces, watchpoints, and response artifacts.
- [x] Model synthetic GPIO/ADC inputs and map door, drawer, thermostat, and both
  potentiometers offline.
- [x] Recover both RD3 input-multiplexer banks and map the panel buttons,
  burn-drive limit switch, and fuel selector (`1`=Fuel A/corn, `0`=Fuel B/wood).
- [x] Trace J10 exhaust-sensor pulses through RA4/T0CKI/TMR0 to CR05 and J9
  feeder-wheel transitions through RD0 and the interval counter to CR02.4/CR07.
- [x] Preserve the online 9067-0404 MaxFire motherboard diagram and compare
  it with the controller in stove 5215. Photos corroborate the reported
  9067-0604 part number.
- [x] Preserve the installed component-side, J3, harness, auxiliary-board, and
  stove-interior photograph set for serial 5215.
- [x] Preserve the bare 9067-0604 component/solder-side, J3/PIC, oscillator,
  routing, and working-cable photograph set.
- [x] Model PIC internal data EEPROM and verify AR00-ARFF across all four
  generations with checksum-valid format-04/05/07 fixtures.
- [x] Map every real C-write dispatcher/handler—CW00-CW0E in 2.02 and
  CW00-CW0F later—and execute safe synthetic probes in disposable clones
  without taking the CW0FC4 loader branch.
- [x] Trace every periodic telemetry producer through the real UART sender,
  resolve physical one-byte framing, adjacent-slot words, auxiliary D lines,
  and core BixCheck display conversions.
- [x] Reconstruct the cross-version T09 state-family dispatcher, 2.71
  structural transitions, and exact BixCheck state labels.
- [x] Recover BixCheck's configuration-write lifecycle, selected-field data
  logging, report files, QuickCal/debug construction, and flue/fuel monitors.
- [x] Record hashes, sizes, provenance, and the relationship between original and derived files.
- [x] Preserve the prior OpenMaxFire v0.1 snapshot.
- [x] Publish the three recovered factory firmware/service-software packages
  and the archived 2.02 read from stove 5215 to Archive.org after reviewing
  redistribution and privacy.
- [x] Add a fail-closed PIC16F877A read-export/clone comparator covering
  program memory, EEPROM, User IDs, configuration, Device ID, CP/CPD, and
  section-level SHA-256 manifests.
- [x] Preserve the first complete original-controller firmware 2.02 PICkit
  export, validate its structure/protection state, tie it to serial 5215 by an
  exact live-EEPROM match, and generate deterministic analysis artifacts.
- [x] Record that the preserved 2.02 export is the sole pre-write original
  capture; the original was subsequently restored externally, so independent
  pre-write reads cannot be recreated retroactively.
- [x] Generate complete derived PICkit predictions for factory-2.06 and
  serial-5215 lineages by applying the reconstructed loader overlay/remap rules.
- [ ] Compare each derived image against a complete physical PICkit read taken
  immediately after the matching J3 update and before calibration.

## Phase 1 - electrical and read-only bench validation

- [ ] Photograph both ends of the received cable and record all labels/part numbers.
- [x] Photograph the component side and J3 area of the installed 9067-0604 board
  and compare visible connector placement with the preserved 9067-0404 diagram.
- [x] Photograph the unobstructed full part-number silkscreen and solder side of
  the installed board, then trace J3 without assuming the 9067-0404 routing.
- [x] Identify J3 ground/TX/RX without assuming standard RS-232, trace pin 3
  through approximately 100 ohms to PIC VDD, and measure 4.95 VDC from J3-3
  to J3-4 on the current bench controller.
- [ ] Measure idle voltage and polarity through a protected interface.
- [x] Physically confirm the controller oscillator's `10.000` MHz marking.
- [ ] Capture BixCheck startup traffic if the Windows application can run.
- [x] Test only `CR00`; reject 19,200 and establish 9,600 for live firmware
  2.02/data format 04.
- [x] Record exact request bytes, response bytes, timing, lowercase hex, and LF
  termination.
- [x] Poll CR00-CR0E with the stove safely off.
- [x] Repeat polling while operating the fire door, ash drawer, thermostat,
  fuel switch, trim pots, and OFF/UP/DOWN panel buttons; intentionally exclude
  physical ON.
- [x] Add an audited guided validation harness for repeatable identity, snapshot,
  EEPROM-integrity, input, trim, and separately gated remote-control sessions.
- [ ] Correlate CR05 and CR07 with passive J10/J9 observations; do not run
  factory actuator tests through the unfinished interface.
- [ ] Identify the physical function of CR02.1 by cold/off correlation.

## Phase 2 - read-only cross-platform monitor

- [x] Decode addressed/telemetry response framing statically and in emulation.
- [x] Add platform-neutral serial-port discovery for Windows, Linux, and macOS.
- [x] Add timeout-bounded addressed-response matching that skips interleaved telemetry.
- [x] Add the read-only controller identity sequence, exact JSONL traffic
  recording, and a lossless A00-AFF JSON backup artifact with checksum checks.
- [x] Add Windows/Linux/macOS CI coverage while keeping the POSIX PTY endpoint
  outside the portable core.
- [x] Match addressed replies until transport timeout and resynchronize after a
  bounded partial opening line; live regression covers more than 16 interleaved
  telemetry frames.
- [x] Implement latest-value monitoring state and stale-data detection with
  explicit age/freshness fields.
- [x] Map BixCheck T-stream indexes, physical slots, producer sources, widths,
  and core numeric conversions to the vendor telemetry fields.
- [x] Reconstruct the 5.5.01 TFD–TFF log columns from DW samples.
- [x] Separate heat state and selection on four firmware images, expire
  individual samples and require matching byte sequences for word values.
- [x] Recover the 16 vendor flue labels and the later ash countdown formula.
- [ ] Verify remaining flag meanings, sensor calibration, flue history and M/I payloads.
- [x] Expose profile-aware alarm state, including temporal format-04 flashing
  indicators and later-format raw BixCheck alarm status.
- [x] Prove format-04 T09 is non-discriminating, trace exact 2.02 state RAM
  0x4C to T0C, reject T15 as a state source, and live-confirm T0C Off/Prefill.
- [ ] Compare running and selected heat during ramp and thermostat setback,
  temperatures, fans, timers, ash estimates and alarms with physical observations.
- [x] Add decoded JSONL snapshot logging and offline replay against preserved
  live serial-capture fixtures, including format-04 door/drawer/thermostat A/B cases.
- [x] Add [selectable CSV, JSON and JSONL logging](api/telemetry-logging.md),
  pause and resume, alarm history and [recorded examples](api/telemetry.md).
- [x] Validate three identical complete format-04 A00-AFF backups with matching
  stored/calculated checksum against serial 5215.
- [ ] Publish checksummed standalone Windows, Linux, and macOS packages.

## Phase 3 - verified normal control

- [x] Add offline-tested generic A/C/D writes, optional fresh-readback
  verification, exact complete-request exchange, and fail-fast JSON register
  transactions; later disable arbitrary/fragmented raw transmission.
- [x] Prevent possible write echoes from satisfying readback matching; require
  an actual addressed `R` response.
- [x] Isolate known loader traffic from generic raw/transaction commands.
- [x] Validate OFF, ON, UP, and DOWN individually on firmware 2.02 with exact
  traffic preservation and operator-observed physical response.
- [x] Verify each simulated button separately, stop on disagreement and
  distinguish shutdown acceptance from two fully Off samples. See
  [normal control](api/control.md) and the [replay](reverse-engineering/control-replay.md).
- [ ] Confirm state, timing, interlocks and recovery after every command
  under supervision for each physical profile.
- [x] Demonstrate that one OFF can be ignored during the post-ON UART-silent
  interval; make the validation harness retry OFF until two distinct state
  samples timestamped after OFF prove Off or Cooldown.
- [x] Add offline idempotent OFF/ON/UP/DOWN/set-level planning with profile and
  stale-state checks; live rate limits, lockouts, and recovery remain pending.
- [x] Execute and verify complete control workflows against the public simulator
  with authorization, rate limiting, and door/drawer interlocks; physical use
  remains blocked.
- [x] Never infer success from transmission alone; require machine or explicit
  operator observation and report missing verification as indeterminate/fail.
- [ ] Expose only the everyday safe subset to Home Assistant.

## Phase 4 - BixCheck configuration parity

- [x] Decode identification, checksum, data-format, serial-number, production-date, and model addresses statically.
- [x] Implement offline-tested read-only AR00-AFF readback and durable backups.
- [x] Replay all ten 2.02 and 2.06 EEPROM captures, including the checksum
  repair and its cold-boot readback.
- [x] Map both fuel banks on 04, 05 and 07. Preserve the [05
  thermostat byte](preservation/settings-map.md#format-05-thermostat-interpretation)
  as a checksum input. Keep its meaning distinct from 07 during conversion.
- [x] Check both fuel calculators against the three BixCheck 5.x builds.
  Compare grouped and Monitor reports separately from lossless backups.
- [x] Save and verify a pre-write backup, test full readback and recover
  interrupted edits in simulation. Exercise every editable setting in
  the [PIC emulator](../tools/verify_configuration.py).
- [x] Keep QuickCal, identity and Format previews separate. See the
  [settings guide](api/configuration.md) for evidence and API examples.
- [ ] Locate a matching 2.02 editor, resolve the 2.06 Fuel B thermostat
  value and verify continuous 2.02 readback under the peripheral model.
- [ ] Verify timing, full restoration, persistence and interruption recovery
  on recoverable hardware before enabling physical settings changes.
  Formatting and individualization remain separate research workflows.

## Phase 5 - service and factory Checkout parity

- [x] Represent all 45 reachable documented tests as a machine-readable API catalog.
- [x] Keep actuator tests separate from normal-operation APIs.
- [x] Require explicit API authorization for simulated actuator workflows;
  operator confirmation remains a client responsibility.
- [x] Add structured Checkout result/report models with configuration-backup identity.
- [x] Add a bounded read-only runner for every machine-evaluable passive test
  and a simulator-only actuator executor with unconditional cleanup.
- [x] Replay configuration evidence, collect operator judgments and score
  version-specific timed observations in [45-row reports](api/checkout.md).
- [ ] Verify isolated physical observations, output behavior, timing and
  cleanup before enabling any real actuator test.
- [ ] Add raw/debug communication tools for research.

## Phase 6 - firmware servicing

The [December qualification record](preservation/qualification.md) tracks
private bench work independently of the public implementation checklist.
Remaining gaps include original stock preservation through a serial-only
connection, independent verification after ambiguous replies, cold
acceptance of the combined custom application and measured panel behavior.
See the [preview follow-up](app/preview-bench-20261220.md#what-remains-open).

- [x] Decode Downloader/PICkit identify and program-block framing; confirm
  reset-time `EA`/`EB` in emulation.
- [ ] Resolve erase/program acknowledgement semantics and validate recovery on
  sacrificial bench hardware.
- [x] Distinguish Downloader and PICkit firmware layouts and preserve their exact word-level delta.
- [x] Implement strict Intel HEX/PIC14 images, metadata, target/data-format
  compatibility checks, and reconstructed E3 program-block planning.
- [x] Add an isolated simulator-only identify/program/complete state machine,
  bounded acknowledgement retries, progress receipts, exact audit spans,
  disconnect/corruption injection, and final simulated-memory comparison.
- [x] Add classified E8/E5 responses, four-word partial-row preservation, two
  internal row attempts, protected-range skipping, reset-vector relocation,
  BixCheck's exact 30-accepted/31st-unread retry edge, one-shot completion, and
  simulated application handoff/reconnect.
- [x] Implement authenticated planning, a historical zero-E3 physical research
  rehearsal now retired, and a complete simulator-only rehearsal/write/recovery
  state machine: exact file and wire-frame allowlist and rescue bundle, fixed
  9,600-baud loader, rapid
  reset-window probing, repeated identity/EEPROM preflight, outcome-specific
  retries, durable state, phase-matched delayed replies, target identity, and
  EEPROM comparison. Keep generic physical loader traffic hard-locked.
- [x] Add separate target-powered ADuM1201/manual-reset prototype executors: a
  structurally zero-write rehearsal and a full writer that verifies one
  fresh in-session rehearsal, durable recovery state, and exact physical
  interlocks. Do not revive bare-FTDI/BREAK or direct RTS/diode reset.
- [x] Document a PICkit 3 original-chip read procedure with a hard code-
  protection stop and offline repeated-read/clone authentication commands.
- [x] Read and preserve one complete firmware 2.02 program-memory, EEPROM,
  configuration, and User-ID export.
- [x] Preserve and hash the sole pre-write 2.02 export; record that later reads
  can verify restored state but cannot independently authenticate the former
  factory state.
- [ ] Program only a spare chip, verify it, read it back, authenticate it
  against the original, and prove controlled board recovery.
- [ ] Resolve physical loader entry timing, row programming/readback behavior,
  interrupted-transfer recovery, application reconnect, and post-flash
  calibration guidance on sacrificial hardware.
- [ ] Execute and publish the complete multi-controller, multi-host, multi-
  adapter forced-interruption matrix in the
  [J3 flasher qualification plan](guides/j3-flasher-qualification.md).
- [ ] Do not flash a production controller until recovery has been proven on spare hardware.

## Phase 7 - minimal J3 service/loader cable (bench prototype)

- [x] Keep this as a distinct minimum product rather than reducing or replacing
  either larger hardware design.
- [x] Select the external FTDI plus ADuM1201 isolated TX/RX architecture for P0.
- [x] Document exact channel direction, FTDI/target colors, J3 mapping,
  J3-3 target power, parked control wires, manual reset, partial-power limits,
  and staged qualification.
- [ ] Photograph and trace the received ADuM1201 breakout, including exact IC
  suffix, module pinout, decoupling, and isolation layout.
- [x] Measure J3-3 at 4.95 VDC relative to J3-4 before connection.
- [x] Build the one-module P0 cable; remove every J5 lead and physically park
  FTDI RTS#/CTS# after the diode reset experiment caused open/close resets.
- [ ] Repeat J3-3 voltage under module load and measure target-side current.
- [ ] Prove numeric host-only/target-only back-power and ramp limits; abandon the
  minimum circuit for the buffered adapter if these fail.
- [x] Prove ordinary J3 identity/EEPROM traffic and safe behavior during USB
  insertion and serial-port open/close with green/brown disconnected: exact
  2.06/05/21 identity, ten monitor cycles, and two matching checksum-valid
  backups are preserved in the September 9 evidence set.
- [x] Exercise [disposable spare writes](guides/disposable-spare-write-test.md)
  on both stock loaders and OMF-BL v1.0 in the instruction emulator.
- [ ] Capture an independently verified physical write using the minimal P0 cable alone.
- [ ] Inspect one manual-reset `EA/EB -> ED/E4` session before extended cycling.
- [ ] Study entry reliability across repeated cycles as an independent
  hardware study. The bench writer needs no previous sessions.
- [ ] After electrical review, capture and review a bare-chip schematic and tiny
  two-layer PCB using a frozen orderable ADuM1201 suffix; consider an isolated
  armed optocoupler reset only as a separately qualified later variant.

See the [minimal J3 cable package](../hardware/openmaxfire-j3-service-cable/README.md).

## Phase 8 - combined J3/J5 portable adapter (preserved next option)

- [x] Define the protected isolated-J3 and direct external-PICkit architecture,
  mode separation, harnesses, preliminary BOM, and validation plan.
- [ ] Promote this option if the minimal ADuM1201 cable fails partial-power
  qualification or direct main-board J5 ICSP service is required.
- [ ] Repeat the J5 pin map, identify exact mating connectors, and complete
  target-power/current measurements.
- [ ] Capture and independently review the schematic, exact parts, and
  footprints before any PCB layout.
- [ ] Build and qualify read-only UART, reset, and PICkit modes on expendable
  hardware before considering recovery/write behavior.

See the [combined service-adapter package](../hardware/openmaxfire-service-adapter/README.md).

## Phase 9 - full replacement controller (paused reference track)

- [x] Document the candidate Olimex ESP32-POE-ISO-IND and later four-layer
  ESP32-S3 controller architectures.
- [x] Implement the four-layer Rev A source with native USB, FTDI service,
  isolated target interface, watchdog/latch, thermostat fail-back, protected
  power, test points, and powered-off-isolating expansion I/O.
- [x] Add the checked Specctra/KiCad handoff and isolation keepout.
- [x] Preserve the corrected source and BOM as an engineering reference.
- [ ] Resume only after one service-hardware option qualifies the shared J3/J5
  electrical boundary and the project explicitly reopens this track.
- [ ] Complete corrected routing, native KiCad checks, footprint/polarity review,
  enclosure/harness artifacts, and current-limited first-article validation.
- [ ] Preserve factory controls and fail back to the physical thermostat whenever
  the permanent controller is booting, failed, unpowered, or stale.

See the [full-controller checkpoint](../hardware/openmaxfire-controller/CURRENT_STATUS.md),
[candidate permanent-controller hardware](hardware/permanent-controller-candidate.md),
and [preliminary daughterboard design](hardware/daughterboard-preliminary-design.md).
