# Thermostat and address coverage

[Follow-up on all 11 exceptions and their code references](../references/README.md)

The thermostat selection behaves differently in the two layouts even when the label and address match. This test isolates the dispatch decision, including a positive control in each later application. All EEPROM and RAM inputs are synthetic. Program references use PIC instruction word addresses.

## Format 05

The [producer table](selectors.csv) starts at each 2.06 address calculation. The replay covers 17 entry points on each fuel. All 256 possible inputs to each of three masked level selectors converge on the eight entries of that table. Each of the other 14 producers runs once per fuel. These 1,564 traces reach 68 distinct settings. The second convection point follows the first. No producer in this set selects A5A, A8A or A9A.

The archived 2.06 PICkit image has eleven direct application instructions encoded as `BSF 0C,0` before the resident. The bank and surrounding code distinguish their roles. The [test](thermostat.py) checks this list and candidate CALL operands against the image. CALL operands alone carry only 11 address bits. The [page-resolved trace](../fw05/selectors.csv) and executed program counters provide the caller evidence.

| Read instruction | Purpose |
| --- | --- |
| 040C | Shared fuel adjustment reader |
| 070C | Sum and rotate loop through A9A |
| 072C, 073C, 074C | Stored checksum and format |
| 07A9 | Ash timing and target |
| 0C54, 0C62 | Convection endpoints |
| 123E, 125D | Service write readback and service read |
| 160A | Ash heat level |

The thermostat test starts at 1C2E with a valid configuration. It varies fuel, current level, request, ash override and all 256 values of A9A. The requested index in RAM 5D is 7 minus the current index. The ash adjustment is fixed at 6. The 16,384 cases break down as follows.

| Cases | Result |
| ---: | --- |
| 4,096 | No override and no thermostat request. Keep the selected index. |
| 4,096 | Thermostat request without override. Clear RAM 7C at 1C4A, corresponding to panel level 1. |
| 8,192 | Ash priority. Read A63 or A93. Enter the ash branch immediately at the matching level or change the target to that level. |

A9A participates in validation. The control fragments isolate field use by holding the validity bit fixed. No firmware path here explains the original choice of FF. The test cannot exclude alternate entry points, indirect accesses, modified code or unobserved machine states.

## Format 07 positive controls

The comparison starts at 1C5A on 2.70 and 1C7F on 2.71. It uses two banks, eight current levels, both thermostat states and all 256 values of the selected thermostat byte, with ash override clear. Each build ran 8,192 trials. In 4,096 cases the request was clear and the selection passed through. In 4,094 the selected byte produced a candidate index of `max(0, value − 1)` before the next comparison. The two cases with a zero setting at the lowest level set RAM 50 bit 5 and took a separate exit. The other raw values include deliberate out-of-domain inputs. An intermediate index is not a valid operating range.

[Target counts and input hashes](thermostat.json) · [Firmware-specific controls](../fw07/README.md) · [BixCheck editor](../bixcheck/README.md)

## Address and bit checks

The [cell sweep](cells.py) starts each service read from its own copy of a settled emulator state, using the project's 2.02 first-dispatch fixture. It checks the addressed reply, value, actual single EEPROM read event and unchanged memory. Each of 1,024 locations passed. A separate host calculation flips each of 8,192 bits one at a time with the original checksum span held fixed. The result distinguishes 6,120 input bits, 64 stored checksum bits and 2,008 outside the span. This establishes checksum participation in these cases. It assigns no new control meaning to unnamed bits.

Reproduce [cell results](cells.json) and thermostat results from the repository root. Both scripts write their results beside the script.

```sh
export PYTHONPATH=src:tests:.
python3 -B reverse-engineering/eeprom/core/cells.py
python3 -B reverse-engineering/eeprom/core/thermostat.py
```
