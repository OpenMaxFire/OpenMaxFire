# Original OpenMaxFire priorities

> Historical plan through the offline API milestone. Earlier unchecked items
> may have been completed later. See the [review history](README.md) for the
> evidence and the [current roadmap](../ROADMAP.md) for remaining work.

**First milestone — a Python program can produce a complete diagnostic report from recorded stove traffic.** The same public library should support a live J3 session, the command line and, later, the desktop application. Keep serial protocol details, firmware differences, safety checks and result verification in the library.

This proposed order uses [OpenMaxFire 0.11.0 candidate](https://github.com/OpenMaxFire/OpenMaxFire/tree/790f559) as its baseline. Work through the offline items now. Record missing physical evidence as a separate task so it doesn't stall the rest of the library.

## 1. Map BixCheck features to the public API

**Scope for 2.x.** Use BixCheck 5.0.21, 5.5.00 and 5.5.01 for feature comparisons. Keep [6.1.00](https://archive.org/details/bixby-maxfire-120-ubb-firmware-3.01-bixcheck-6.1.00) as a separate 3.01 preservation item. Its controller and EEPROM requests received no replies from any of the four emulated 2.x images. The 45-test Checkout target stays unchanged.

- [ ] Expand the [BixCheck feature inventory](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/docs/bixcheck/feature-parity.md) into a checklist for each supported firmware and data format. Start with 2.06/05, the last confirmed physical setup. Cover 2.02/04, 2.70/07 and 2.71/07 separately.
- [ ] For each feature, record the vendor version, public Python call, expected result, known limitations, automated test and supporting capture. Distinguish implementation, offline testing and physical verification.
- [ ] Keep the existing session, discovery and register APIs. Check that a caller can discover capabilities, distinguish stale data from a lost connection and get a clear refusal for unsupported identities.

**First regression case.** [Checkout test 40](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/docs/bixcheck/checkout-tests.md#L115-L124) checks that the exhaust fan is off. [The current code](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/checkout.py#L220) accepts readings up to 3 across profiles. BixCheck 5.0.21 allows 0–3 and 5.5.x requires zero. Test readings 0, 1, 3 and 4 against both rules and document which rule applies before reporting a pass.

## 2. Finish monitoring, fault diagnosis and logging

- [ ] Prioritize operating state, actual versus requested heat level, thermostat demand, doors, drawer, fuel selection and alarm history. These are needed to verify control.
- [ ] Complete temperature, fan, feed, igniter, trim, ash, timer, blocked-flue and lean-burn readings where supported. Keep raw values, units, timestamps and freshness. Mark unknown meanings explicitly.
- [ ] Support selectable fields, pause and resume, CSV and JSON export, and capture replay. Test interrupted traffic, flashing indicators and stale readings.
- [ ] Demonstrate an end-to-end Python example using the archived 2.02 and 2.06 sessions. Show identity, state changes, alarms and missing evidence without inventing readings.

## 3. Complete all 45 factory Checkout diagnostics

**Offline results at local commit 8a36738.** The API now reports all 45 tests. Synthetic input produced 45 passes on each of 2.06, 2.70 and 2.71. On 2.02, 31 passed and 14 remain indeterminate. The corresponding BixCheck version is missing. See `docs/api/checkout.md` and `examples/replay_checkout.py` in the working tree.

| Group | Tests | Offline evidence |
| --- | --- | --- |
| 17 read-only checks | 1–8, 11–14, 16, 33–34, 36–37 | Replayed 2.02 and 2.06 backups, the earlier 2.06 checksum failure and eight 2.06 switch checks. Tested stale, missing and conflicting readings. |
| 10 manual observations | 17, 25–32, 35 | Operator notes, thermometer conversion and trim limits. Six 2.02 trim rules await a matching host. |
| 18 output tests | 9–10, 15, 18–24, 38–45 | Simulated 12 actions with cleanup on paired profiles. Scored 15 and 41–45 from supplied observations alone. Eight automatic rules remain unpaired on 2.02. |

- [x] Generate a report with controller identity, operator, timing, calibration backup reference, observations, diagnostic hints and a result for every test. Distinguish pass, fail, indeterminate and not run.
- [ ] Obtain a matching reference for 2.02 before scoring tests 26–31 and 38–45.
- [ ] Verify each input and output on hardware. Keep physical actuator tests disabled until operation, independent stop and recovery are proven.

## 4. Verify normal stove control

**Offline results at local commit 7f9b9ff.** See `docs/api/control.md`, `examples/simulate_control.py` and `examples/replay_control.py`. High-level physical execution stays disabled.

- [x] Exercise ON, OFF, UP, DOWN and target selection on the four 2.x profiles. Verify each press independently, with no automatic resend. All 256 simulated starting and target level pairs pass.
- [x] Verify all 16 button and firmware combinations through emulated serial dispatch and all 64 selection calculations. An immediate second button can replace the first pending button in the emulator.
- [x] Replay the recorded 2.02 startup silence and 2.06 OFF attempts. Separate continued Prefill, shutdown in Cooldown and confirmed Off. Retain uncertainty when fresh evidence is missing.
- [x] Test interlocks, no-ops, timeouts, cancellation, delayed effects, disconnects and interrupted multi-step requests.
- [ ] Collect supervised physical evidence per profile for state changes, level selection, thermostat and ramp timing, ignored requests and reliable shutdown. Keep factory Checkout separate from normal control.

## 5. Complete settings, backups and calibration

**Offline results at local commit d41e541.** See `docs/api/configuration.md`, `examples/replay_configuration.py` and `examples/simulate_configuration.py`. All 607 tests passed on Linux with Python 3.12 and 3.13. Physical settings writes stay disabled.

- [x] Map both fuel banks. Firmware 2.02 has 58 settings, 2.06 has 71 including one read-only field, and 2.70 and 2.71 each have 82.
- [x] Compare both fuel calculators with 5.0.21, 5.5.00 and 5.5.01. All 28,080 displayed values matched across 720 cases, including synthetic inputs. Keep identity and Format as separate previews.
- [x] Validate edits, compare reports and export full JSON backups. Check exact source pairing, both byte representations, protected fields, original encodings and uncovered bytes. A partial text report cannot restore EEPROM.
- [x] Simulate cancellation, disconnect, interrupted recovery, full readback and exact restore. Reproduce the 2.06 checksum repair and compare all ten recorded captures.
- [x] Exercise every editable field through original PIC code in emulation. The 2.02 checks use read batches from a snapshot. The three later programs complete a continuous edit and restore.
- [ ] Resolve the unmatched 2.02 calculator and editor limits, continuous 2.02 emulation, the 2.06 Fuel B thermostat byte and temperature display units. Verify physical writes, persistence and interrupted recovery on recoverable hardware before enabling them.

## 6. Verify the library before building the interface

**Offline application gate passed at local commit e38ac54.** Use the archived readings, owner observations and verified simulator results as the development baseline. The desktop app can proceed while the stove is unavailable. Keep recorded, simulated and live evidence visibly separate. See `docs/api/verification.md`.

- [x] Exercise the installed wheel on Linux with Python 3.11, 3.12 and 3.13. Each passed 530 non-flashing tests and 20 runs of the public examples. All 246 inventoried public entry points were reached.
- [x] Replay all 79 original serial logs, verify 11 complete EEPROM transfers, exercise the real serial driver with virtual ports and test disconnection, stale replies and conflicting inputs.
- [x] Expose controller features by session type, link status, diagnostics, selectable log fields, a raw audit and replay summaries. The app can use the library without constructing requests.
- [ ] Obtain native Windows and macOS results from the configured CI matrix.
- [ ] After installation, verify actual serial timing and read-only data, then supervised normal control, individual outputs, stop and recovery and configuration persistence. Keep unverified physical actions disabled. No flashing work is included.

## 7. Build the cross-platform BixCheck replacement

Build the monitor, fault history, logs, Checkout reports, normal controls and calibration screens on the same Python library. Show only capabilities supported by the connected controller. Keep the future standalone controller, Home Assistant and firmware flashing outside this milestone. Preserve the isolated J3 cable research for later.

[API baseline](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/docs/api/README.md) · [Physical evidence](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/docs/STATUS.md) · [Configuration reference](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/docs/bixcheck/configuration.md)
