# How BixCheck treats the 11 exceptions

The eleven entries count each firmware and fuel separately. Ten have editor controls, calculator outputs and initialization events. One has only an adjustment table entry in the paths examined. This is evidence about the Windows software. A Windows label or a report value cannot establish that the stove uses a setting.

| Field and firmware | Instances | Fuel Monitor and bank initialization | Grouped LoadReport input | Monitor export | Factory Checkout export |
| --- | ---: | --- | --- | --- | --- |
| Startup time A5A, A8A on 2.06 | 2 | Numeric controls 26, 61 | First number in Ash Dump Adjustments | Writer unconfirmed | Third number in Startup Adjustments |
| Startup time A5A, A8A on 2.70 and 2.71 | 4 | Numeric controls 26, 67 | First number in Ash Dump Adjustments | Startup time % | Third number in Startup Adjustments |
| Thermostat heat level A9A on 2.06 | 1 | Table index 70, no control or initialization | Omitted | Writer unconfirmed | Omitted |
| Disable auto restart A6E, A9E on 2.70 and 2.71 | 4 | Checkbox indices 40, 81, mask 02 | Omitted | Checked or Unchecked | Omitted |

Indices are zero-based. Within the three releases, 5.0.21 corresponds to 2.06, 5.5.00 to 2.70 and 5.5.01 to 2.71.

## Startup and igniter are separate form values

The editor and 5.5 Monitor exports distinguish startup time at A5A/A8A from igniter time at A5B/A8B. The original calculator also distinguishes them. Its 720 replayed combinations produced three pairs in both banks.

| Fuel choice | Startup time % | Igniter time % |
| --- | ---: | ---: |
| Corn, 5% ash biomass or the third fuel choice | 100 | 100 |
| Wood – Lean | 100 | 75 |
| Wood – Rich | 75 | 75 |

The default Model 115 selection uses corn for A and rich wood for B. Both defaults hide the difference. The lean wood selection exposes it. These are recovered form outputs, not operating recommendations. The original help describes process timing separately from igniter-on time. This supports the meaning of the labels while leaving the missing startup-time control read in the tested PIC paths unexplained.

## Three report formats can tell different stories

- **Grouped LoadReport** fills the two startup and igniter time controls from positions one and two of *Ash Dump Adjustments*. Its *Startup Adjustments* row carries only startup fan and feed. The reader filled exactly 70 numeric controls per executable on valid synthetic input, omitting both 07 flags, the lean settings and thermostat controls.
- **Factory Checkout** puts startup fan, feed, startup time and igniter time together in one four-value row. Its five-value ash row has different meanings. In all three original writers, the two rows labelled Fan Speed Adjustments A and B requested **A68 and A69 both times**. The B row did not request A98 or A99. A Checkout report cannot establish the Fuel B thermocouple settings. The replay traced request addresses with synthetic returns.
- **Monitor export** in both 5.5 builds uses the current checkbox state for the flags. A pending form edit can therefore differ from EEPROM. OpenMaxFire's offline comparison projects those states from a supplied image. Never infer the state of a controller from the checkbox alone.

## Thermostat and restart flags

The 5.0.21 adjustment table names A9A. The isolated editor, initialization, calculator, grouped import and Checkout fuel rows omit it. A9A still affects the format 05 checksum. Both 5.5 programs instead expose A6A and A9A, supply thermostat level 1 in the calculator and include both in Monitor export. This difference gives no 05 conversion rule.

Both 5.5 tables give trim mode mask 01 and disable-auto-restart mask 02 in the same byte per bank. Both calculators clear both checkboxes in every replayed selection. Bits 2–7 have no matching checkbox. The vendor help describes the checked state as suppressing restart attempts. That statement of intent is insufficient to rely on the option. The tested application branches did not change with bit 1.

## Reproduce the checks

Run from the full repository with Python 3.11 or newer and Unicorn 2.1.4. Set `here` to the directory containing this file. The two ordinary report layouts and Monitor reference digests are covered by the repository tests. The additional [report replay](checkout_rows.py) covers the original grouped reader, the fuel section of the Factory Checkout writer and the calculator. No vendor application is launched. Local callbacks supply synthetic settings, widget text and in-memory file contents.

```sh
export PYTHONPATH=src:tests:.
here=reverse-engineering/eeprom/references/bixcheck
python3 -B "$here/checkout_rows.py"
python3 -B reverse-engineering/eeprom/bixcheck/check_forms.py
python3 -B reverse-engineering/eeprom/bixcheck/compare.py
python3 -B -m unittest test_configuration_report test_vendor_calculator
```

For each build the test assigns an address marker to each fuel byte. The writer's stub returns the requested address, allowing the test to compare the output label, actual address and printed number. A separate valid grouped example uses these markers to trace the reader into the original adjustment table. The test never submits a Checkout export as grouped input. The routines below are Windows executable virtual addresses in hexadecimal.

| BixCheck | Checkout fuel loop, end exclusive | Grouped reader | Calculator | Timing help texts | Restart help |
| --- | --- | --- | --- | --- | --- |
| 5.0.21 | 4049C8–404FB4 | 413800 | 412F20 | 43F2B0, 43F370 | No matching text found |
| 5.5.00 | 404A48–405034 | 415440 | 4149C0 | 442C10, 442CD0 | 441F90 |
| 5.5.01 | 404A48–405034 | 415750 | 414C50 | 443C10, 443CD0 | 442F90 |

For table indices and masks see `reverse-engineering/eeprom/bixcheck/comparison.csv`. For the two Monitor writers and grouped-reader layout see `docs/reverse-engineering/configuration-reports.md`. See `docs/reverse-engineering/individualization.md` for the separate Format zero pass.
