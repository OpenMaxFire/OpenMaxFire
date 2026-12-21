# What survives a settings conversion?

**A reverse conversion can put every named field back in the right place and still leave a different backup.** In the Model 115 software study, 40 of 64 round-trip examples came back different. A separate test restored the original backup after each of the 16 version pairs. All 16 restored images matched the original 256 bytes.

These results concern the four archived MaxFire 110/115 applications. Automatic template comparisons used Model 115 examples. None of the offline checks establish calibration, combustion behavior or persistence on a physical board.

[Look up a field or address][map] · [Check a conversion pair][fields] · [Compare routes][routes] · [Read the original configuration guide](../api/configuration.md)

## Why the totals differ

A named entry is one setting in one fuel bank in one firmware version. Editable entries are those the OpenMaxFire editor can change in the tested model. An operating effect means a measured change to a local branch, register or calculation. The four applications share many setting names.

| Firmware | Format | Named | Editable | Measured effect | Bytes holding named settings | Bytes beyond the checksum |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2.02 | 04 | 58 | 58 | 58 | 58 | 150 |
| 2.06 | 05 | 71 | 70 | 68 | 71 | 101 |
| 2.70 | 07 | 82 | 82 | 78 | 80 | 0 |
| 2.71 | 07 | 82 | 82 | 78 | 80 | 0 |
| **Total** | | **293** | **292** | **282** | **289** | **251** |

The four address maps cover 1,024 positions. The other 484 positions comprise 128 identity bytes, 52 explicit spares, 292 unassigned bytes inside a checksum span, four layout tags and eight stored checksum bytes. An unknown byte is worth preserving. No test establishes that it is free to repurpose.

### The eleven exceptions

- **Six startup percentages.** Both banks in 2.06, 2.70 and 2.71 retain A5A and A8A. The traced timing logic uses the separate igniter entries at A5B and A8B. On downgrade to 2.02, the preserved startup percentages move to A4C and A69 and affect timing again. Tests deliberately gave the two settings different values to detect accidental substitutions. Review startup calibration even if the conversion says “copied.”
- **One Fuel B thermostat entry.** The 2.06 table names A9A. BixCheck 5.0.21 creates 70 numeric controls and skips that entry. The traced thermostat request uses level 1 unless ash handling takes precedence. A9A still contributes to the checksum. Keep its original value on a 05 reinstall. A 05 ↔ 07 conversion drops the old meaning and initializes the destination separately.
- **Four restart flags.** The two 07 applications read A6E and A9E, but toggling bit 1 did not affect either traced restart decision. Bit 0 on those same bytes did change the trim decision. Preserve both flags and the other six bits. **Do not rely on “Disable automatic restart” to prevent a restart.**

The [reader inventory][readers] tracks computed addresses, banks, call paths and both sides of conditional branches. It found 4, 11, 7 and 7 EEPROM read instructions in version order, including service and integrity checks. The operating address pairs agreed with the emulator. This finding assumes normal control flow and intact program and RAM state. It cannot rule out behavior in an unexamined firmware.

## How the measurements fit together

These are different experiments. Their counts overlap and should never be summed as independent appliance tests.

| Question | Saved evidence | Finding |
| --- | --- | --- |
| Does the editor preserve its source and encode the planned result? | Settings field sweep, repeated in the 0.17.0 Pass One workspace | 66,150 allowed inputs and 4,080 extra shared-flag cases. Of 70,230 accepted plans, 67,906 changed data and 2,324 were unchanged. All 3,080 invalid cases were rejected. |
| Does each named field affect local execution? | [Firmware sweeps][audit] | The primary sweeps varied each of 293 entries through all 256 byte values, including values outside the editor range. Separate controls covered 2.02 convection, trim and timing, 2,112 branch probes on 2.06 and 420 branch and timing controls per 07 application. |
| Does a cell read return the expected value? | [Cell and bit checks][cells] | All 1,024 isolated reads matched. Among 8,192 single-bit flips at a fixed layout, 6,120 bits entered the checksum calculation, 64 stored the result and 2,008 lay beyond it. |
| Does a reply establish that a change persisted? | [Storage experiments][storage] | In nine modeled failed writes per version, 2.02 echoed the requested value each time. The later applications returned the old stored value each time. Independent readback matters. |
| Does a setting edit automatically update the checksum? | [Storage experiments][storage] | Across 1,024 isolated edits the prior status still appeared valid at reply time. Recalculation already disagreed in 773 cases. A separate save updated the checksum. All 96 counter and validation controls left EEPROM untouched. |

The early configuration replay used ten saved observations of one controller. Both 2.02 images agreed. Across the eight 2.06 observations only the two checksum bytes changed. The predicted repair matched all five later captures, including the cold start. The separate simulated edit, cancellation after one write, reopen and restore tests matched the original image on all four profiles. The 2.02 PIC edit and restore check used snapshots with 32-read batches and a fresh emulator for restore. The other three versions ran continuously. See the [replay example](../../examples/replay_configuration.py) and [field verifier](../../tools/verify_settings_fields.py).

### Why format 05 no longer needs an assumed marker

The archived A9A value led to an early concern that 2.06 required a fixed marker. The [format 05 study][format05] varied A9A through all 256 possible values and obtained 256 distinct PIC sums. Doing the same at A9B gave one sum. Of 19 reset controls, 15 correctly checksummed cases and one change outside the span passed. Three changes inside the span with stale checksums failed.

A separate host experiment varied only A9A in format 05 and recomputed the source checksum. Each format 07 target produced one identical output over all 256 inputs. Format 05 preserved the byte, while format 04 kept it in the unchecked tail. This resolves the conversion rule. The original factory intent and the correct setting for any particular stove remain open.

## Checking the application against the field map

The 0.16.8 file-only study checked two synthetic inputs per ordered pair. All 32 outputs matched an independent prediction. Negative controls rejected 96 identity mismatches, 32 bad target checksums, two zero source checksums, two mixed layouts and two wrong-version 07 comparisons. A difference in the last byte was detected in all 32 comparisons, including the shorter checksum spans.

The later [reference mapper][mapping] tests independently track where each destination bit comes from. The field and route tables used in Pass One match the files from the EEPROM research commit byte for byte. The private application's accounting verifier then checked each source and destination address, value, mask, origin and calculated checksum against the reference.

| Pass One check | Recorded scope |
| --- | --- |
| Full results | 4,128 images and reports, from 16 pairs × 258 inputs. Each pair used both editor endpoints and 256 patterned examples. |
| Individual fields | 1,172 probes, one per named source entry and target version. All 1,259 planned actions were accounted for across the 16 pairs. |
| New values | Of 87 initializations, 36 came from each 5.5 calculator, 12 from the archived 2.06 additions and three from its A9A marker. The remaining actions copied 1,085 entries and recorded 87 losses. |
| Shared bytes | 6,144 flag-pattern checks, including 2,048 extra probes to vary one byte independently. The six spare bits were checked separately from the two flags. |
| Checksum and thermostat | 1,020 individual bit disturbances excluding the layout tag, four rejected zero checksums and 1,024 A9A conversion probes. |

The [Preview 11 independent comparison][map] added 80 comparisons using supplied templates. It tested the saved source plus four variants for each pair. It did not independently validate automatic template selection.

## Direct conversion, detours and exact restoration

The [64-route table][routes] compares direct conversion with one intermediate version. Each final version has 16 combinations of starting and intermediate versions, including repeats. The first three count columns classify routes by the origin of their final bits. The final column counts actual differences across the four synthetic examples per route.

| Final version | Same origins | Named settings can differ | Only other locations can differ | Different images out of 64 |
| --- | ---: | ---: | ---: | ---: |
| 2.02 | 9 | 0 | 7 | 28 |
| 2.06 | 9 | 5 | 2 | 28 |
| 2.70 | 9 | 7 | 0 | 28 |
| 2.71 | 9 | 7 | 0 | 28 |
| **Total** | **36** | **19** | **9** | **112 of 256** |

For a reproducible count, group rows by `target`. Count a row as a named difference when `different_named_fields` is positive. Of the remaining rows, count those with positive `different_bits` as other differences. Sum `differing_fixtures_of_four` independently. Restricting to `source` equal to `target` gives six identical, seven named and three other round-trip routes. These deliberately chosen fixtures give no estimate of the chance of data loss on a stove.

- Going from 2.02 through 2.06 to 2.71 gave the same result as going directly. Going through 2.70 instead can carry different lean-burn defaults into 2.71.
- Returning to 2.02 from 07 can leave up to 45 different tail locations despite all 58 controls returning. Returning to 07 through 2.02 can replace 24 controls with defaults. Six former locations are reused, and 18 controls can linger as inactive bits in 16 bytes.
- A same-layout transfer preserves the original bytes. Even identical 07 data can produce [different lean-burn decisions][format07] between 2.70 and 2.71.

**For an exact return, retain the complete original backup.** The comparison report describes what changed. It cannot reconstruct the missing values or serve as a restore file.

## Evidence and repeatability

The [EEPROM research tree][audit] includes the public scripts, tables and replay instructions. For the private 0.17.0 Pass One run, `eeprom-audit.log` records the reference check with application comparison enabled, `eeprom-fields.log` records the editor sweep and `accounting-final.json` records the detailed report, route and restore checks. The corresponding development modules are `tools.verify_settings_fields` and `tools.verify_settings_accounting`. The public checkout alone lacks the private Service planner.

The Preview 12 passing test index includes `test_migration_accounting`, `test_settings_accounting`, `test_settings_health`, `test_settings_review`, `test_stored` and `test_stored_web`. These cover stale or altered inputs, recovery from a saved backup, incorrect layout versus invalid checksum, and the distinction between file conversion and changing a controller. The earlier full measurement sweeps retain their own build attribution.

[audit]: https://github.com/OpenMaxFire/OpenMaxFire/tree/4a00bab46719b27f1fc3ea4b9c0a20b7718c26a7/reverse-engineering/eeprom
[readers]: https://github.com/OpenMaxFire/OpenMaxFire/blob/4a00bab46719b27f1fc3ea4b9c0a20b7718c26a7/reverse-engineering/eeprom/references/README.md
[format05]: https://github.com/OpenMaxFire/OpenMaxFire/blob/4a00bab46719b27f1fc3ea4b9c0a20b7718c26a7/reverse-engineering/eeprom/references/format05/README.md
[format07]: https://github.com/OpenMaxFire/OpenMaxFire/blob/4a00bab46719b27f1fc3ea4b9c0a20b7718c26a7/reverse-engineering/eeprom/fw07/README.md
[cells]: https://github.com/OpenMaxFire/OpenMaxFire/blob/4a00bab46719b27f1fc3ea4b9c0a20b7718c26a7/reverse-engineering/eeprom/core/README.md
[storage]: https://github.com/OpenMaxFire/OpenMaxFire/blob/4a00bab46719b27f1fc3ea4b9c0a20b7718c26a7/reverse-engineering/eeprom/storage/README.md
[mapping]: https://github.com/OpenMaxFire/OpenMaxFire/blob/4a00bab46719b27f1fc3ea4b9c0a20b7718c26a7/reverse-engineering/eeprom/conversions/README.md
[fields]: https://github.com/OpenMaxFire/OpenMaxFire/blob/4a00bab46719b27f1fc3ea4b9c0a20b7718c26a7/reverse-engineering/eeprom/conversions/fields.csv
[routes]: https://github.com/OpenMaxFire/OpenMaxFire/blob/4a00bab46719b27f1fc3ea4b9c0a20b7718c26a7/reverse-engineering/eeprom/conversions/routes.csv
[map]: https://github.com/OpenMaxFire/OpenMaxFire/blob/7acec1b78fb56cb4b835a86fc4db268bbcdf3316/docs/preservation/settings-map.md
