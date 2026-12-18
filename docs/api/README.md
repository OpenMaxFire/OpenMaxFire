# Python API architecture and completion roadmap

Start with the [non-flashing API verification guide](verification.md).
It covers public entry points, connection state, simulator permissions,
read-only reports and replay for the [0.14.0 application](../app/README.md).
The terminal, browser and native Tk clients share a
[workspace](../../src/openmaxfire/app/workspace.py). It owns the controller
session, serializes requests and restricts physical connections to register
reads. Changes to heat, settings and Checkout outputs run in the simulator.
The application's command and window behavior belongs in the application
guide.

> **Stove modifications are at your own risk.** To the extent permitted by law,
> OpenMaxFire is not responsible or liable for malfunctions, a bricked controller,
> stove damage, fire, injury or property damage caused by tampering or
> modifications. [Safety guidance](../../SAFETY.md).
>
> **Unsupported firmware?** Some Bixby releases are missing from the archive. Email
> [contact@openmaxfire.com](mailto:contact@openmaxfire.com) or
> [open a GitHub issue](https://github.com/OpenMaxFire/OpenMaxFire/issues/new?template=preservation_lead.yml)
> to [request support](../../SUPPORT.md#report-unsupported-firmware).

The source guides below include historical milestones. Use the capability
matrix and the [research status](../STATUS.md) for present limitations.

This document tracks the reusable Python API required to reproduce BixCheck's
machine-facing behavior. It deliberately excludes command-line syntax, GUI
screens, Home Assistant entities, packaging, and other presentation concerns.
Those are separate consumers of the API.

See [Reading stove telemetry](telemetry.md) for the current API, recorded
examples and validation limits. [Recording telemetry](telemetry-logging.md)
covers field selection, pause and resume, and CSV, JSON and JSONL export.

## Boundary

`src/openmaxfire/` is the authoritative implementation of controller behavior.
Every client must call this package instead of duplicating register addresses,
serial framing, safety rules, or firmware-loader logic.

| Layer | Responsibility | Must not contain |
| --- | --- | --- |
| Protocol | Frames, checksums, byte encodings, parsed response types | Serial-port or interface policy |
| Transport | Bounded byte I/O, timing, port discovery, traffic recording | Stove register meanings |
| Register client | A/C/D reads and writes, response matching, transactions | BixCheck screen concepts |
| Controller profile | Firmware/data-format capabilities, register and telemetry semantics | CLI flags or GUI widgets |
| Service APIs | Monitor, control, configuration, Checkout, and firmware workflows | Printing, prompts, or Home Assistant entities |
| Client applications | CLI, GUI, Home Assistant, research tools | Independent protocol implementations |

The dependency direction is one-way: clients may depend on the API; the API
must never depend on a CLI, GUI, or Home Assistant integration.

Human confirmation belongs to the calling application. Machine-enforceable
rules still belong in the API: compatibility checks, ranges, interlocks,
timeouts, cleanup, verification, and refusal of unsupported operations.

## Definition of API parity

The API reaches BixCheck parity when a Python caller can perform every Monitor,
configuration, Checkout, debug, and Downloader operation without constructing
raw controller bytes or knowing firmware-specific addresses. Each call must
return structured data and a definite outcome; transmission alone is never
reported as controller acceptance or physical success.

Low-level register access remains available for research. The former arbitrary
byte transmitter is narrowed to one complete A/C/D request so it cannot become
a fragmented loader-entry path.

## Current capability matrix

| API area | Status | Present foundation | Remaining API work |
| --- | --- | --- | --- |
| Serial transport | Foundation complete | Cross-platform port listing, bounded I/O, read-only probing, legacy JSONL capture, and API-native exact-byte `AuditTrail` sessions/spans | Live-validate automatic detection on additional host/controller combinations |
| Protocol framing | Foundation complete | Strict A/C/D requests, addressed replies, telemetry/status parsing | Extend only when new valid frame families are established |
| Register access | Foundation complete | Generic A/C/D read/write, exact response matching, optional fresh readback | Resolve D-space semantics and classify controller writes |
| Raw exchange | Safety-narrowed foundation | Exact complete A/C/D request with uninterpreted response; arbitrary/fragmented TX and loader markers blocked | Add a structured frame family only after its grammar is established |
| Transactions | Foundation complete | Validated ordered read/write/delay plans, authorization, fail-fast readback, and transport-level audit evidence | Add cleanup only to domain workflows that require it; do not guess generic rollback semantics |
| Identification | Offline foundation complete | Read-only port/baud probing, exact profile selection, capability negotiation, explicit no-response and unsupported results | Live-validate automatic detection on additional controllers |
| Compatibility | Foundation complete | Shared exact-identity decisions, structured support metadata, contact-guided unknown/2.73 refusal, and state-changing CLI preflight | Add profiles only from authenticated firmware and bounded physical evidence |
| Session facade | Foundation complete | Owned connection, identity/profile/capabilities, typed polling/iteration, configuration images, and backup documents | Add async subscriptions only when a client requires them |
| EEPROM backup | Read path complete | Lossless A00-AFF read, identity metadata, checksum diagnostics, and shared import/validation model | Additional live fixtures from other formats/controllers |
| Monitor | Offline telemetry and replay tested | Separate heat levels, per-field freshness, coherent words, raw diagnostics, alarm history, flue fields, ash estimate and selectable logging | Verify running levels, thermostat setback, sensor units, alarms, M/I payloads and 2.70/2.71 traffic |
| Normal control | Low-level commands and 2.02 Off/Prefill state readback live-validated; high-level physical execution blocked | Typed plans plus authorization, idempotence, rate/door/drawer/profile/stale interlocks, simulated state transitions, exact audit spans, interruption receipts, preserved physical traffic, and retry-until-safe validation cleanup | Live-qualify format-04 level changes and bound startup UART recovery before enabling the high-level physical executor |
| [Configuration](configuration.md) | Offline edits, restore and recovery verified | Formats 04, 05 and 07, fuel calculators and report comparisons on three 5.x builds, exclusive backups, complete readback and separate identity and Format previews | Resolve unpaired 2.02 calculator, 2.06 thermostat value and physical timing, persistence and recovery |
| [Checkout](checkout.md) | Offline workflows covered | 45-row reports, separate operator evidence, signed thermometer, measured trims, paired igniters, timed fan and feed decisions, simulated cleanup and cancellation | Obtain the missing 2.02 host and validate each output and stop independently |
| Firmware images | Sole pre-write 2.02 read preserved; offline validation toolkit complete | Intel HEX/PIC14 parsing, separate complete-image checks for composition, five-image hash-pinned corpus, delivery-layout classification, compatibility/migration reports, E3 block construction, and read-export/clone section hashes with CP/CPD fail-closed checks; later reads cannot retroactively become independent pre-write captures after the original's emergency restore | Add a complete post-program readback and spare-clone proof; add calibration-preservation policy for any future physical programming |
| Firmware loader | Generic physical path hard-disabled; experimental P0 manual-reset path implemented, with application UART proven but loader entry still untested | Exact file/wire allowlist; historical physical evidence; fixed 9,600-baud loader; exact-simulator executors; target-powered ADuM1201/manual-reset wrapper; one-handle preflight; one fresh zero-write rehearsal with raw traffic verification in each `bench-flash` session; durable pre-`E3` recovery marker; post-write identity/EEPROM verification | Demonstrate the [bench workflow](../guides/manual-reset-j3-flashing.md) on a recoverable spare for 2.06 to 2.70, then verify the whole chip independently with PICkit before any broader qualification |
| Error/result model | Foundation complete | Stable exceptions plus typed detection, control, Checkout, transaction, configuration, firmware, audit, and loader results; interrupted simulator workflows fail indeterminate/failed | Use the common taxonomy in future physically validated executors |
| Simulation | Broad offline workflow complete | Register and isolated loader transports, writes-disabled default, command/read register separation, telemetry/state transitions, checksum behavior, retries, corruption, disconnects, and cleanup faults | Add only evidence-backed timing/peripheral behavior |

The library now supports the four simulated 2.x profiles end to end for
non-flashing workflows. Physical control, output tests and persistence still
require separate evidence. Use the [verification guide](verification.md)
to reproduce the offline checks.

**Firmware boundaries.** The loader row covers the stock protocol. The
[OpenMaxFire prototype](../../firmware/openmaxfire/README.md) uses its own
emulator-only protocol and has no application flashing command.
Parsing a file or obtaining matching normalized hashes alone cannot establish
that an external programmer read every part of the device. Check explicit
coverage and independent read provenance before relying on a backup. A
settings backup from the application contains EEPROM data only.

## Required service APIs

### Discovery and capabilities

- Enumerate candidate serial ports without opening them.
- Probe supported baud rates using read-only identity requests.
- Return controller firmware, data format, pairing status, and evidence level.
- Select a matching controller profile or return an explicit unsupported result.
- Expose capabilities so callers never infer support from a version string.

### Monitoring

- Decode all stable controller and telemetry fields into typed snapshots.
- Preserve raw values alongside decoded values and their evidence/provenance.
- Represent state, heat level, alarms, temperatures, fans, feed, door/drawer,
  thermostat, ash, flue, lean-burn, timers, and freshness.
- Retain flashing indicators across their dark phase without treating stale
  serial traffic as proof that a fault cleared.
- Support polling, unsolicited-frame ingestion, subscriptions, and offline replay
  through the same state model.
- Never fabricate a semantic value for an unknown firmware/data-format field.

### Normal control

The [normal control API](control.md) covers all five actions in simulation,
per-button observations and replay of the archived 2.02 and 2.06 incidents.
Physical execution remains blocked.

- Provide OFF, ON, UP, DOWN, and explicit target-level operations.
- Determine whether a requested operation is already satisfied.
- Enforce profile support, controller-state prerequisites, rate limits, and
  lockouts before transmission.
- Observe the resulting controller state and distinguish `sent`, `accepted`,
  `verified`, `rejected`, `timed_out`, and `indeterminate` outcomes.
- Define bounded recovery behavior after partial or ambiguous operations.

### Configuration and calibration

See the [settings guide](configuration.md) for public calls, backup
integrity checks, simulator execution and firmware evidence.

- Decode and encode every BixCheck field using a data-format-specific schema.
- Validate types, ranges, cross-field constraints, and controller compatibility.
- Produce a no-I/O diff and an ordered write plan.
- Take a mandatory pre-write backup before applying changes.
- Verify each data edit, ask firmware to recompute its checksum and compare the full result.
- Restore from a compatible backup without silently changing identity fields.
- Isolate full formatting and controller individualization as expert operations.

### Factory Checkout

See [the Checkout guide](checkout.md) for public calls, replay examples,
report semantics and the remaining physical checks.

- Represent all 45 documented tests as data, not interface-specific code.
- Separate passive input tests from state-changing actuator tests.
- Encode prerequisites, expected observations, time limits, and abort criteria.
- Guarantee actuator-off cleanup on success, failure, cancellation, or exception.
- Preserve the pre-test calibration and return a structured, durable report.

### Firmware servicing

- Parse and validate both recovered firmware delivery layouts.
- Identify the controller and loader, then reject incompatible images before programming.
- Keep stock loader entry separate from the register client. Hardware
  experiments belong to the [P0 qualification plan](../guides/j3-flasher-qualification.md).
- Model proven block programming, acknowledgements, retry limits, and progress.
  There is no host-side erase exchange; the PIC erases and writes each four-word
  Flash row inside its self-programming routine.
- Recover or provide a deterministic recovery result after interrupted transfer.
- Distinguish the PIC's per-block readback from a host-side whole-image
  verification, reset cleanly, and report post-flash calibration/restoration
  requirements.
- Keep PIC ICSP program-memory preservation separate from the J3 service API;
  no J3 program-memory dump command is currently known.

## Cross-cutting contracts

Every state-changing service API must:

1. Require explicit programmatic authorization from its caller.
2. Check the detected controller profile and current state first.
3. Apply bounded timeouts and retry limits.
4. Preserve exact traffic suitable for diagnosis.
5. Return a structured result with evidence for its conclusion.
6. Run mandatory cleanup where the operation can leave an actuator energized.
7. Fail closed when state, compatibility, or outcome is unknown.

The API does not print, prompt, render controls, choose Home Assistant entities,
or decide how an operator acknowledgement is displayed. Those responsibilities
belong to their respective client projects.

## Implemented v0.5 foundation

Version 0.5 implements the no-hardware portions of every service domain:

1. Read-only detection and exact profiles for 2.02/04, 2.06/05, 2.70/07,
   and 2.71/07.
2. A shared typed snapshot model with profile-driven conservative decoding.
3. Idempotence-aware normal-control plans whose transmission remains blocked.
4. Format-05/07 configuration schemas, edits, diffs, restore plans, firmware
   checksum persistence through `CW0100`, and full A00-AFF verification plans.
5. A machine-readable catalog and planner for all 45 Checkout tests.
6. Strict Intel HEX/PIC14 images, compatibility reports, and reconstructed E3
   loader blocks, without a live loader executor.
7. An API-compatible simulator/fault backend and a public error taxonomy.

See [v0.5 API reference and evidence boundary](v0.5-foundations.md) for the
public objects, examples, and precise execution limits.

## Implemented v0.6 service layer

Version 0.6 composes the v0.5 domains into presentation-neutral workflows:

1. `ControllerSession` owns one connection, exact identity/profile, accumulated
   monitor state, typed polling/iteration, and read-only configuration access.
2. `ReadOnlyCheckoutRunner` automates every currently machine-evaluable
   non-writing Checkout test and never fabricates manual or actuator success.
3. Configuration apply verifies its source is still current, records a backup
   hash, runs only with explicit authorization on the simulator, persists the
   firmware checksum, and compares every A00-AFF byte afterward.
4. Normal control adds authorization, idempotence, rate limiting, input
   interlocks, simulated state transitions, and fresh resulting-state checks.
5. The simulated Checkout executor guarantees cleanup in `finally`, including
   when its observation provider fails.

See [v0.6 unified sessions and safe workflows](v0.6-services.md).

## Implemented v0.7 audit and loader laboratory

Version 0.7 fills the largest remaining offline/API gaps:

1. `AuditTrail` records exact TX/RX chunks in memory and optionally flushes each
   event to JSONL. Stable checkpoints produce byte-counted, SHA-256 audit spans
   that are attached to control, configuration, Checkout, and loader results.
2. A typed loader planner and retry-bounded state machine implement only the
   statically established `EA`/`EB`, `E3`/`E7`/`E4`, and `ED`/`E4` exchanges.
3. The loader executor accepts only `SimulatedLoaderTransport`; it has no port
   constructor and no `CW0FC4` entry, erase, reset, or live-write path.
4. The loader simulator validates block length/checksum/address, reconstructs
   programmed PIC14 words, and injects identify/block/completion failures,
   disconnects, and silent corruption.
5. `FIRMWARE_CORPUS` authenticates the preserved images by path, size,
   SHA-256, version, variant, program-word count, and configuration word.
6. Control and configuration workflows now return structured interrupted
   results with their exact audit evidence rather than allowing an ambiguous
   post-write transport failure to masquerade as success.

See [v0.7 audit, firmware corpus, and loader laboratory](v0.7-audit-loader-lab.md).

## Post-v0.8 live-evidence additions

The live firmware-2.02 control/fault session adds evidence-backed API
improvements without weakening the physical-write gates:

1. `AlarmState` separates format-04 `T08` flashing indicators from later
   BixCheck `T13` raw alarm status.
2. `MonitorState` retains format-04 indicator bits across the lamp's dark phase
   using observed telemetry time, with a configurable eight-second default.
3. All factory-documented light combinations have stable machine codes and
   evidence labels. Lights 1, 4, 5, and 8 are live-confirmed; other bit
   positions remain explicitly inferred. Light 1's physical position is live,
   while its named fault meaning remains factory-documented.
4. Exact physical OFF/ON/UP/DOWN and feeder-wheel-fault captures are preserved
   as replay fixtures.
5. Exact recovered 2.02 code identifies T0C as the state-family byte; bounded
   live evidence confirms Off and Prefill. T09/T15 remain raw non-state data.
6. A post-ON UART-silent interval can discard cleanup OFF requests.
   The API expires individual state and selection samples. The validation
   harness retries OFF until two distinct post-command T09/T0C samples prove Off
   or Cooldown.

See the [fault-state API contract](fault-model.md).

## Remaining implementation order

1. Live-validate format-04 UP/DOWN level changes and characterize the post-ON
   UART-silent interval before the high-level executor operates physically.
2. Validate the simulator-proven configuration workflow first on recoverable
   hardware before allowing physical apply/restore.
3. Live-validate each Checkout actuator/cleanup pair before physical execution.
4. Preserve the sole pre-write 2.02 read, prove a spare clone and external
   recovery with complete readback, then validate physical
   loader timing and interruption recovery on sacrificial hardware before
   considering broader physical access.
5. Fill remaining telemetry/configuration semantics only as new evidence lands.

Physical validation remains an evidence gate for declaring an API operation
supported, but CLI design, GUI design, and Home Assistant entity design are not
part of this roadmap.

## Implemented v0.8 offline preservation milestone

Version 0.8 completes the currently evidence-backed loader simulator details,
corrects format-04 T09 interpretation from the preserved live control traffic,
and adds PIC16F877A dump/clone comparison. The comparison requires
separate completeness checks. See
[v0.8 offline loader fidelity and firmware preservation](v0.8-offline-preservation.md).

## Implemented v0.10 derived-image milestone

Version 0.10 adds deterministic complete-PICkit image composition for five
post-J3/pre-calibration predictions. The known factory 2.06 Downloader/PICkit
pair is an exact mapped-memory golden check, and every derived image reaches
the expected identity in the PIC14 emulator. The images remain unqualified for
physical recovery until expendable-target whole-chip readback comparison.

## Implemented v0.11 hardening milestone

Version 0.11 unifies exact controller compatibility, explicitly blocks 2.73,
prevents unknown monitor identities from data-format fallback, fixes simulated
command-register aliasing, removes the unreachable physical-flashing CLI, and
adds package/repository/CI integrity gates. See
[v0.11 compatibility and repository hardening](v0.11-repository-hardening.md).
