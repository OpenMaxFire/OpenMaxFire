# Monitor, telemetry and alarm audit

> Historical findings at `790f559`. See the [later fixes and verification](../README.md) before interpreting a gap as current.

**Resolve the difference between the current and selected heat level before enabling physical level control.** All three vendor programs update two separate displays. The Python library currently infers both from a single byte in the operating state. The observed discrepancy is in the display logic. The physical meaning of each byte under changing demand still needs confirmation.

Scope is OpenMaxFire commit `790f559`. The companion `Telemetry-fields.csv` maps every telemetry table entry to Python, release by release. “Mapped” means the API exposes the principal value or vendor interpretation. It makes no claim of calibration or physical validation. “Partial” includes a missing derived value or an issue with multi-byte samples. “Mismatch” means the API can return something different from the recovered display rule. “Unconfirmed source” means the vendor labels a field but the known periodic stream does not supply it.

## Coverage by release

| Vendor program | Matching profile | Table entries | Periodic T data fields | Physical bytes per periodic sweep | Remaining entries |
| --- | --- | ---: | ---: | ---: | --- |
| 5.0.21 | 2.06, format 05 | 30 | 24 | 30 | 5 C and 1 V |
| 5.5.00 | 2.70, format 07 | 30 | 24 | 30 | 5 C and 1 V |
| 5.5.01 | 2.71, format 07 | 34 | 25 | 31 | 5 C, 1 V, 3 T entries without a known periodic source |

The first two telemetry tables match on labels, addresses, field types, units and display modes. The last release renames T19 from Drop limit to BF drop limit, adds T1E for the lean-burn drop limit, moves the time-to-ash estimate from V1B to V1C and adds TFD, TFE and TFF. Six 16-bit fields consume two T slots each. The C and V table keys include display and calculated values. They are not six extra serial reads. The retained 2.02 firmware supplies 22 different periodic slots and needs its own decoder.

The review compared all 94 telemetry labels, address units and addresses with the original executables in `preservation/original/vendor-packages`. It also checked the preserved telemetry assembly bytes against those executables and examined selected branches. No Windows program ran. The index references below are zero-based. Paths for vendor assembly start at `reverse-engineering/bixcheck/<version>/`. Python filenames are under `src/openmaxfire/`.

## 1. Current and target heat levels

The vendor guide `preservation/original/manuals/1394047.pdf`, pp. 14–15, distinguishes the current operating level from the front-panel target. In each `data-elements.csv`, row 9 of the telemetry table is Current heat level and row 10 is Target heat level. Row 11 is T09 State control and row 19 is T14 Flag status.

| Version | Branches in telemetry-core.asm | Current field, row 9 | Target field, row 10 |
| --- | --- | --- | --- |
| 5.0.21 | 751–760 | 1986–2008 | 2030–2052 |
| 5.5.00 | 875–886 | 2241–2263 | 2300–2339 |
| 5.5.01 | 881–892 | 1745–1770 | 1807–1846 |

The vendor address fields are 88 bytes apart. In 5.5.01 the address of row 0's slot number is `0x440169`. The dispatch compares against `0x440531` (row 11) and `0x4407F1` (row 19). The T09 route computes the low three bits plus one and updates edit handle `+0x170`. The T14 route does the same to `+0x174`. The edit handle array starts at `+0x14C` and uses four bytes per entry, placing those at rows 9 and 10. See the setup at lines 3440 and 3476. The older programs use base `+0x144` with destinations `+0x168` and `+0x16C`. Their input table addresses are reported by the check script.

**Reproduced offline.** With synthetic inputs `T0943` and `T1406` all three Python profiles report current 4, target 4 and flag mode 7. The vendor display paths yield current 4 and target 7. In `models.py:304–313,355–356`, the API uses T09 for both levels during operation and for target during ramping. It already computes the other number separately as `telemetry.flag_mode`. `control.py:139` and `services.py:419–424` use the target for planning or verification. The existing test in `tests/test_models.py:12–52` expects a target when T14 is missing.

**Next evidence.** Compare both bytes with front-panel observations during a stable level, a requested level change, ramping and thermostat setback. Check data age and what should be unknown outside operating states. Until confirmed, keep display-derived values distinct from evidence of a successful command. Do not apply the later mapping to 2.02.

## 2. What the physical records establish

Replay of `research/live/2026-08-30-fw206-compatibility/live-qualification/checksum-valid-cooldown-traffic.jsonl` yielded 10,595 parsed incoming frames, zero malformed lines and zero trailing bytes. All T00–T1D slots appeared, totaling 4,757 T frames. T09 produced 145 cooldown and 14 Off samples. All 158 T14 samples were 0x80. **This capture never tests a running stove with different current and requested levels.** The view ends correctly in Off.

The same capture contains **3,012 auxiliary DW frames across 19 addresses**. The parser accepts these. `monitor.py:136–140` increments the addressed frame count and saves only C reads. Neither snapshot presents the DW values. They remain recoverable in original traffic logs. The 5.5.01 update dispatch explicitly handles D separately at `telemetry-core.asm:757–758,1534–1545`. Preserve a D map with timestamps and provenance before assigning meanings. Do not treat D as extra bytes of an adjacent T field.

The separate physical file `initial-identification/cooldown-monitor-traffic.jsonl` in that same directory includes 496 T20 samples of 0x02 and 494 of 0x00. The earlier session report correlates these with flashing light 2. The API preserves T20 in `telemetry_bytes` but exposes only T07 in `display_led_raw`. T13 stays a separate raw alarm byte. The records establish signals on one 2.06 setup. They do not prove the meaning of every alarm or validate formats on 2.70 and 2.71.

## 3. Freshness, capture integrity and version differences

The following results come from synthetic input to `MonitorState`, independent of the archived hardware samples.

| Priority | Reproduction and effect | What to implement or verify |
| --- | --- | --- |
| High | A T09 Level 4 sample at time zero remained in a snapshot marked fresh after unrelated traffic 20 seconds later. The default stale interval is ten seconds. | Expose field timestamps in the typed output. Require fresh, post-command evidence for every field used in verification. The existing specific-slot timestamp helper is useful. |
| High | Start with T0A=12 and T0B=FF in hex. When the next high byte 13 arrives, the API immediately forms 13FF. The new low byte 00 later changes the result to 1300. | Publish each word after the matching low byte arrives. Track ordering, missing slots, disconnects and sweep boundaries. Apply this to ash level, ash target and all four feed-time pairs. |
| Medium | T1E=0A appeared as a lean-burn limit of 10 on all three later profiles. Only the 2.71 periodic sender reaches T1E. | Retain unrecognized bytes, but gate typed interpretation on the exact profile. CR08 alone cannot distinguish 2.70 from 2.71. |
| Medium | Raw fan and feed trims 127 and 128 return −1% and 0%. The vendor formula at one decimal gives −0.1% and +0.1%. In a full sweep 240 of 256 inputs differ from the API's integer result. | Preserve signed, fractional percentages and raw counts. Test center, endpoints and both sides of zero. |

Evidence in `monitor.py:116–173,175–210,232–259,381–396`, `models.py:23–30,325–329,338–380`, `profiles.py:240–307` and `session.py:234–263`. The vendor word-update branch in 5.5.01 waits for the low slot at `telemetry-core.asm:1014–1031`. The trim calculation uses floating-point multiply by 60, division by 255, subtraction of 30 and a signed one-decimal display. See 5.0.21 lines 2189–2245, 5.5.00 lines 2356–2420 and 5.5.01 lines 2414–2437 and 2581–2606. This is a display comparison, independent of physical calibration.

## 4. Display events, flue history and remaining diagnostics

**LED routing differs in recovered code.** In 5.0.21 and 5.5.00 the update routine compares the incoming T index with the last table record's address, 0x20, then copies its value to the T07 display slot. See `telemetry-core.asm` lines 659–666 and 1206–1215, or 769–778 and 2556–2565 respectively. In 5.5.01 the analogous comparison uses `0x440CC1`, the address **of row 33's index, 0xFF**, even though LED No Log is row 30. See lines 769–778 and 2652–2661. The normal scan also stops at row 31. Investigate the runtime table and any alternate route before claiming the last version behaves identically. This does not establish a TFF wire event. No periodic producer for TFD, TFE or TFF appears in the preserved 2.71 slot map.

**Flue Monitor is a separate assessment.** All three have `monitor-core.asm:5–258` setup code. The 18 manual entries on p. 15 go beyond a threshold. The current library has raw thermocouple points, operating-state fields, a blocked-flue threshold and a later lean-burn threshold, but no corresponding flue history service. Audit the manual groups individually against retained firmware and captures.

| Manual group | Entries requiring a dedicated mapping or confirmation |
| --- | --- |
| Warning status | Warning, detected, shutdown, warning count, overtemperature pullback |
| Sampling | History index, history maximum, sample timer |
| Ramp compensation | Adjustment start, adjustment end, adjustment, ramp start, reset countdown |
| Operating context | Current level, target level, low-temperature timer |
| History | Normal history and warning history |

The manual describes zero-based levels in this window and one-based values in Telemetry. Avoid mixing them. Identify normal and warning history sources from firmware evidence before decoding D addresses. Expose factory decisions as observations. An alarm pattern alone cannot distinguish an obstruction from fuel exhaustion or lean operation.

**Other gaps.** The API lacks the calculated time to ash dump, including state-dependent display behavior. The vendor routine has an “Imminent” branch for family 6 in 5.5.01 lines 1942–1969. Recover normal and unavailable cases before displaying an estimate. Door and drawer timers already have raw values. Manual conversions are one third and sixteen thirds of a second per tick respectively. Verify counting behavior before deriving elapsed time. Thermocouple points and igniter current readings have no established calibrated unit. Keep T12 and T13 raw as the vendor does. The `M` and `I` status payloads remain available as raw data. Their meanings are unresolved.

**Original 2.02.** `models.py:382–427`, `monitor.py:212–230` and `faults.py` distinguish T0C operating state, T08 flashing lights, separate trim slots and a provisional firebox value. The eight-second indicator window spans dark phases. Positions 1, 4, 5 and 8 have physical correlations with varying strength of evidence for the fault meaning. Other mask meanings still rely on manual inference. There is no equivalent later-profile event history. Preserve unknown combinations and separate observed lights from diagnoses.

## Reproduction and readiness

Run from the repository root with the companion script in the adjacent evidence folder. The script uses the archived files and the Python library only. Its checks tie selected disassembled branches to executable bytes, not to observed Windows UI behavior.

```sh
PYTHONPATH=src python -B ../OpenMaxFire-evidence/Telemetry-checks.py
PYTHONPATH=src:tests python -B -m unittest test_monitor test_models test_faults test_protocol
```

All 45 focused unit tests passed. That number is independent of the 45 factory Checkout procedures. Existing tests cover state and igniter labels, status framing, selected conversions, format-04 fault persistence, unknown profiles and replay. Add regression cases for the differences above. Use the preserved `reverse-engineering/firmware/emulation/deep/telemetry-slot-matrix.csv` to test wire-slot availability, then acquire independent physical evidence for later profiles when hardware becomes available. Keep unverified fields explicit in reports.
