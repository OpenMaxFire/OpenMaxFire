# What the BixCheck fuel editor actually uses

[Follow-up on all 11 exceptions and their code references](../references/README.md)

**The 2.06 Fuel B thermostat has a name in the table and no control in the normal Fuel Monitor.** BixCheck 5.0.21 has 71 adjustment records. Its two Fuel Monitor panels create 35 settings each, covering indices 0 through 69. Record 70 names A9A as “Thermostat heat level.” No label, edit widget or field button for that record was created in the replay. Neither bank initializer selected it. The calculator and grouped report reader also stop before that record.

This distinction matters for conversions. A9A participates in the format 05 checksum. The evidence does not give a thermostat interpretation to its stored value. Preserve the byte on unrelated edits. A9A does have a control in the two format 07 builds. Its later behavior cannot establish what the older application did.

## Coverage

| Firmware | Format | BixCheck | Table entries | Fuel Monitor settings | Initialized | Grouped input | Monitor export |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2.02 | 04 | No match in the three releases | — | — | — | — | — |
| 2.06 | 05 | 5.0.21 | 71 | 70 | 70 | 70 | Unconfirmed |
| 2.70 | 07 | 5.5.00 | 82 | 82 | 82 | 70 | 82 |
| 2.71 | 07 | 5.5.01 | 82 | 82 | 82 | 70 | 82 |

[The field comparison](comparison.csv) covers all 293 firmware and fuel setting combinations. The 58 unpaired 2.02 entries have no BixCheck evidence. Their schema limits describe byte storage.

- **Table records.** All 473 extracted data records, including non-EEPROM controls, matched the preserved executable data. The 235 adjustment records matched the schema addresses, scalar labels, level numbers, byte types and bit masks. In each build the only other A-space records describe checksum, format, serial, production date, model and 13 spare bytes at A23–A2F. There is no user adjustment in those six header records. Absence from these tables cannot establish that a byte is unused by the firmware.
- **Bounds.** Every 5.0.21 adjustment record has numeric minimum and maximum slots of zero, even though the calculator produces nonzero values. This table supplies no useful numeric limits. The 2.06 schema's ranges are application choices. Both 5.5 releases match the schema for all 78 numeric settings per release. The remaining four use checkboxes. None of these input limits establishes suitable real-world calibration.
- **Initialization.** The isolated bank initializers selected every form setting in index order and requested the format tag once per bank. The two 5.5 releases also have a full EEPROM zero pass earlier in the separate Format workflow. The archived phase study in `docs/reverse-engineering/individualization.md` covers that step. The present form test stops at local widget and register callbacks and cannot prove persistence.
- **Reports.** The grouped reader omits both thermostat levels, all six lean-burn settings and four flags on 5.5. Its “Ash Dump Adjustments” input lands on startup time and igniter time. The two Monitor writers use a different layout with signed raw numbers for lean fan and feed. A field report cannot replace a complete EEPROM backup. See `docs/reverse-engineering/configuration-reports.md`.

## Understanding the comparison

Each table index is zero-based. `form_control` describes the primary control. In 5.5 each checkbox also has an associated edit widget and Send button, so counting widgets would overstate the setting count. `schema_edit` describes only the in-memory schema. It grants no physical write permission. Empty cells represent unavailable or inapplicable evidence.

`preset_115` gives the recovered calculator output with model 115, low altitude, high-output fan, regular wheel, corn in A and rich wood in B. The executable table's initial value slot is zero throughout. Actual calculated values depend on the selection. All 720 combinations of build, bank and selector inputs matched the saved x86 reference. This includes synthetic wheel choices that may be unreachable through QuickCal.

| BixCheck | Fuel choice 2 | Lean threshold | Lean fan | Lean feed |
| --- | --- | ---: | ---: | ---: |
| 5.0.21 | 2% ash Biomass | — | — | — |
| 5.5.00 | 2% ash Biomass | 25% | −10% | 20% |
| 5.5.01 | Wheat | 35% | 0% | 20% |

Use the destination firmware version to choose defaults when entering format 07. A move between existing 07 images should preserve existing settings. The two builds share the field layout and differ in calculator output.

`recode_changes` counts raw values within displayed bounds that would change under a forced decode and re-encode. The threshold changes for 28 of 129 such bytes. Fan and feed each change for 18 of 79. For example, raw threshold 4 displays as 3%, and re-encoding 3% produces 3. Passing the decoded value back unchanged to the editor preserved the raw byte in every case. The checks covered all 256 possible bytes for each of 293 field instances. Separately, writing each boolean both ways preserved every bit outside its mask. Bits 0 and 1 at A6E and A9E represent ratio/ash trim mode and disabled automatic restart respectively. Bits 2–7 have no control in these adjustment tables.

## Reproduce

From the repository root, set `audit` to the directory containing this file. The comparison requires Python 3.11 or newer and the original vendor packages in the preservation tree.

```sh
export PYTHONPATH=src:tests:.
python3 -B "$audit/compare.py"
python3 -B -m unittest test_vendor_calculator test_calibration test_individualization test_configuration_report
```

Use `--write` with `compare.py` only to regenerate the CSV. The ordinary check compares the generated rows with the checked-in output. It uses the archived calculator digest in `tests/fixtures/vendor-calculator.json`, the three `data-elements.csv` files, and the ZIP inventory in `tools/analyze_bixcheck.py`. It checks report membership using synthetic settings. The independent scripts below require Unicorn 2.1.4.

```sh
python3 -B "$audit/check_forms.py"
python3 -B -m tools.verify_calculator
```

[The form check](check_forms.py) verifies each executable hash and emulates both adjacent calls to the original Fuel Monitor builder. It records label pointers relative to the adjustment table at data offset 0x4CE0 with 88-byte records. Synthetic dialog handles identify the created controls. It then runs each bank initializer with those same handles and maps simulated button events back to their labels. Widget, timing and register calls terminate locally. No application is launched and no serial connection is opened.

| Build | Dialog fragment, end exclusive | Fuel Monitor builder | Bank initializer | Start indices |
| --- | --- | --- | --- | --- |
| 5.0.21 | 4163C9–416438 | 4151F0 | 4136E0 | 0, 35 |
| 5.5.00 | 41831D–41838C | 416EB0 | 4152C0 | 0, 41 |
| 5.5.01 | 41863D–4186AC | 4171D0 | 4155D0 | 0, 41 |

These are Windows executable virtual addresses in hexadecimal. In 5.0.21 the two calls are at 4163FD and 416433. The second loop at 4154DB–4155A2 spans offsets 24 through 34 after three eight-level groups. This bounds the normal editor. Other tools, service paths and PIC firmware behavior require their own evidence.
