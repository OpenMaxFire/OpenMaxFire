# Which settings survive a firmware change?

A Model 115 conversion keeps matching fuel settings by meaning. It reads from the original image because the same address can have a different job in another layout. A downgrade can lose a setting even if the old byte is still present. An upgrade can supply a new default even when the address already contains a plausible value.

**Keep the original backup for an exact restore.** These results describe an offline mapping. They establish neither operating calibration nor a hardware transfer.

## Look up an individual setting

[Field map](fields.csv) has one row per action per ordered pair. Filter by `source`, `target` and `field`. A suffix such as `.1` identifies a single bit, counting from zero. A blank source or destination means there is no verified translation on that side. The last column tracks what happens to the old location. A new assignment can write an identical numeric value by coincidence.

Each cell below gives **copied / defaulted / dropped**. The numbers count named fuel controls, including individual flags. The serial number, date, model, format, checksum and spare bytes are separate.

| Source ↓ / destination → | 2.02 (04) | 2.06 (05) | 2.70 (07) | 2.71 (07) |
| --- | --- | --- | --- | --- |
| 2.02 (04) | 58 / 0 / 0 | 58 / 13 / 0 | 58 / 24 / 0 | 58 / 24 / 0 |
| 2.06 (05) | 58 / 0 / 13 | 71 / 0 / 0 | 70 / 12 / 1 | 70 / 12 / 1 |
| 2.70 (07) | 58 / 0 / 24 | 70 / 1 / 12 | 82 / 0 / 0 | 82 / 0 / 0 |
| 2.71 (07) | 58 / 0 / 24 | 70 / 1 / 12 | 82 / 0 / 0 | 82 / 0 / 0 |

### Why 24 settings disappear on 07 → 04

Format 04 has room in its named map for 29 controls per bank. Format 07 has 41. Of the 24 controls without a destination, the conversion reuses six Fuel A addresses for Fuel B controls.

| Address | Former purpose in 07 | New purpose in 04 |
| --- | --- | --- |
| A5B | Igniter timing A | Feed level 7 B |
| A62–A64 | Ash dump timing, heat and target A | Ash increments 6–8 B |
| A68 | Lower convection point A | Ash dump feed B |
| A69 | Upper convection point A | Startup time B |

The other 18 dropped controls occupy 16 bytes above A69. Their bits survive in this conversion, outside the 04 checksum and active field map. Two pairs of flags share bytes. Going back to 07 gives **all 24** new defaults. Remnants cannot establish which settings the owner originally intended. Unassigned bits at A6E and A9E survive when the two flag bits at each location are initialized.

### The exception at A9A

The BixCheck 5.0.21 table names a Fuel B thermostat field. Its [Fuel Monitor and calculator](../bixcheck/README.md) skip that slot. The 2.06 reference contains an unresolved marker. The 5.5 editors use the same name and address for a thermostat level. Crossing 05 ↔ 07 drops the source meaning and initializes the destination separately. The two actions appear as separate rows. A format 05 to 05 copy preserves the original byte. That proves preservation only. All six directed layout changes involving 2.06 need independent review of the thermostat and calibration before physical qualification.

An isolated test varied A9A through all 256 possible byte values in a synthetic 05 image, recomputing its checksum each time. Each 07 destination produced one identical image across its 256 trials. The 05 and 04 destinations each produced 256 distinct images. On 04 only the unchecked tail differed. These 1,024 conversion checks concern the host mapper. They do not test which firmware routine reads A9A.

## Does an intermediate version help?

[Route comparison](routes.csv) compares direct conversion with every possible intermediate release, including repeated releases. In the reference model 36 of 64 paths have identical final bit origins. Nineteen can differ in named settings. Another nine differ only in positions outside the final named settings. This comparison excludes the checksum itself. Changes inside its span can also change A00–A01.

| From | Via | To | Difference from converting directly |
| --- | --- | --- | --- |
| 2.02 | 2.06 | 2.70 or 2.71 | Identical final image under these templates whenever both paths succeed. The intermediate step adds no information. |
| 2.02 or 2.06 | 2.70 | 2.71 | Four lean-burn settings differ. Each bank keeps the 2.70 threshold and fan defaults because the second step stays on 07. |
| 2.70 or 2.71 | 2.06 | 2.02 | Same 58 controls. A9A can differ outside the destination checksum span. |
| 2.02 | 2.70 or 2.71 | 2.02 | All 58 controls return. Up to 45 tail addresses can differ despite an identical 04 checksum. |
| 2.70 | 2.02 | 2.70 | Up to 24 controls and 23 other addresses can differ, including A30–A3F. |

The CSV tracks whether each destination bit comes from the same original bit or the same constant. A difference in origin means the results *can* differ. The count is an upper bound on actual changes for one set of inputs. `different_spare_addresses` means final addresses with differing unnamed bits. Their physical purpose may be unknown. The last column gives the number of differing complete images among four synthetic examples.

## Conversion rules and sources

1. Start from a copy of the source. Retain identity and spare bytes A03–A2F. Copy the original encoding of each compatible named field, moving it to the destination address. Updating a single flag preserves the other seven bits.
2. Use an exact target release when initializing new fields. Format 05 uses the archived 2.06 Model 115 extension values and the preserved marker for A9A. The independent reference predicts the other twelve additions from the matching 5.0.21 calculator samples. Format 07 uses 5.5.00 for 2.70 or 5.5.01 for 2.71. New controls use the corn A and rich wood B examples. The stored reference sample for rich wood uses different altitude and wheel selections. Only extension fields independent of those selections are taken from that row. The 2.70 and 2.71 calculators differ on lean-burn threshold and fan defaults. A direct 07 ↔ 07 transfer preserves all 256 bytes.
3. Set the format tag A02. Starting at zero, add each covered byte modulo 65,536 and rotate the 16-bit sum left once after each addition. Include A02 through A69 for 04, A9A for 05 or AFF for 07. Store high byte then low byte in A00–A01. A zero checksum is rejected. A checksum match cannot establish identity, calibration or equality outside the span.
4. Compare all 256 bytes. An automatically mapped target and a separately saved configuration for the same version can both be internally consistent and differ. A same-controller backup is essential for recovering the original settings exactly.

The independent layout, codecs and checksum are in `tools/verify_settings_fields.py`. Compare `src/openmaxfire/configuration.py`, `docs/reverse-engineering/configuration04.md`, `docs/reverse-engineering/calculator-validation.md` and `tests/fixtures/vendor-calculator.json`. The latter contains archived vendor calculator outputs. The comparison does not depend on raw controller captures.

## Reproduce

From the repository root, replace `AUDIT` with the directory containing this page.

```sh
export PYTHONPATH=src:tests:.
python3 -B AUDIT/audit.py --output /tmp/omf-conversions
diff -u AUDIT/fields.csv /tmp/omf-conversions/fields.csv
diff -u AUDIT/routes.csv /tmp/omf-conversions/routes.csv
python3 -B -m tools.verify_settings_fields
```

The public audit uses the field reference, checks it against the public schema and compares an independent per-bit reconstruction to a byte mapper. It generates no device files. Its two boundary fixtures and 256 varied inputs per pair yielded 4,128 complete images. Another 1,172 probes changed one named source control at a time. All 64 two-step routes were checked with four examples each. The checksum checks covered 1,020 single-bit disturbances and four zero checksums. The format tag is set by the chosen layout and is excluded from these single-bit disturbances.

The separate public field editor sweep exercised 292 writable entries across the four version maps. It verified 66,150 legal-domain cases and 4,080 additional flag combinations against the independent codec. All 3,080 invalid edit cases were rejected. These are editor boundaries, which may differ from valid operating ranges.

For the separate private 0.16.8+stock.2 development tree, `--compare-app` also compared the candidate planner's field lists and entire output against the reference. The 4,128 images, 1,172 single-control probes, 1,024 isolated thermostat checks and 256 second steps matched. Its separate file-preview suite rejected 96 wrong-identity comparisons and 32 invalid target checksums. That suite also rejected two zero source checksums, two mixed source layouts and two wrong-version 07 comparisons. The optional private checks require the corresponding development source and cannot be reproduced solely from the public files.

These tests concern settings conversion. They make no claim about combustion, sensor behavior, write success, exact firmware interpretation of every slot or valid tuning ranges for a particular installation.
