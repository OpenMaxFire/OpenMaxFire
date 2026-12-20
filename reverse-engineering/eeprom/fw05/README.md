# Firmware 2.06 · format 05

[Follow-up on all 11 exceptions and their code references](../references/README.md)

**68 of 71 named fuel settings changed a calculated result.** Three BixCheck 5.0.21 labels did not have a corresponding consumer in the tested control paths. All three remain covered by the settings checksum. None should be treated as free space.

| BixCheck field | What the application did |
| --- | --- |
| A5A / A8A · startup time, rows 26 and 61 | Both timing paths selected **A5B / A8B**, the adjacent igniter-time setting. With that neighbor held at 100, varying the startup byte across 0–255 never changed the early timing result. An additional set of branches varied the baseline, mode and adjacent field. The adjacent field affected the timing calculation while the startup field still was not read. |
| A9A · thermostat heat level, row 70 | At 1C2E with the override clear, RAM 4C bit 3 forces internal level 0, meaning panel level 1. With the bit clear the prior request passes through. Ash override selects A93 instead. Four paths × 256 raw values gave zero A9A reads. This cannot explain the archived FF value or rule out all other paths. |

The arithmetic did not use these three bytes in the examined branches. Their values can still affect checksum acceptance at startup. A conversion should preserve the source backup, treat BixCheck visibility and firmware use separately, and avoid copying a thermostat number into a different layout solely on the strength of a label.

## Reproduce

Use a full OpenMaxFire source tree with the 2.06 PICkit image, PIC emulator, schema and BixCheck metadata. Set the path to this directory. The scripts write results beside themselves. Nothing is transmitted to a device.

```sh
audit=/path/to/fw05
export PYTHONPATH=src:tests:.
python3 -B "$audit/trace206.py"
python3 -B "$audit/check.py"
```

The source digest is in summary.json. The test uses the stock program and synthetic EEPROM and RAM. It enters short routines with the appropriate bank, program page and configuration-valid bit, bypassing the rest of startup. This isolates a single field from checksum effects. No simulated outputs are physical operating recommendations.

- **fields.csv** joins the configuration schema, editor rows, direct read instructions, entry and exclusive stop PCs and aggregate evidence. An entry and stop can lie on different pages of a nested call. All program counters are hexadecimal PIC word addresses. RAM addresses and EEPROM labels are hexadecimal. Inputs, output counts and values are decimal.
- **response.json** contains 256 modeled results per field indexed by raw input 0–255. These are calculated integers, not EEPROM dumps. A separate invalid-configuration control for each field tested the fallback with the data-valid bit clear.
- **branches.csv** records additional selector, timing, thermostat and threshold controls. Repeated conditions are deliberate. Counts are test coverage, not independent measurements.
- **selectors.csv** lists 22 direct CALL edges into the seven selected lookup and scaling helpers, plus the convection dispatch. Each candidate low-11-bit CALL to these helper entries in the application was compared to the list and the resolved edge was observed in the PIC replay. This check does not establish every possible indirect jump, reachability from reset or all user-visible states.

## Reader map

The application region below 1E80 contains 11 direct BSF 0C,0 instruction sites. Decoder context distinguishes data access from similarly encoded instructions on other pages or banks. The checker asserts that the site list matches this image. In the emulator the event records the next PC. The CSV gives the triggering instruction one word earlier.

| PC | Purpose and caller evidence |
| --- | --- |
| 040C | Banked fuel reader 03FF. Called at 0458 for percentages, 0B3C for ash increments and 1441 for inverse feed timing. |
| 070C | Checksum loop through A02–A9A. Validation use does not count as a setting effect. |
| 072C, 073C, 074C | Stored checksum bytes at A00 and A01 and layout check at A02. |
| 07A9 | Capped percentage at 0798. The ash target uses 07C2. The three timing callers are 1D36, 1D9E and 1DFD. |
| 0C54, 0C62 | Two neighboring convection breakpoints at 0C41. |
| 123E, 125D | Serial write readback and ordinary serial access. Generic access does not count as a setting effect. |
| 160A | Ash heat selection at 15F7, from 1C39, 1C43 and 1CED. |

For these control lookups RAM 51 bit 2 set selects fuel A. Clear adds 30h for fuel B. RAM A0 bit 0 indicates a valid configuration. Clearing it suppressed all targeted reads across the 71 fallback trials. The selector for the eight level tables uses the low three bits of RAM 4C.

## Calculations checked against the emulator

These are **internal results at named routine boundaries**. Later trim, state overrides, scheduling and actual motor behavior are separate. The independently coded integer recurrences in check.py matched every primary sample. Values outside the editor's range were used for offline boundary tests only.

| Setting | Observed calculation |
| --- | --- |
| Fan levels | The level table at 00BA yields 60, 75, 90, 105, 120, 135, 150, 165. Multiply by 24, then use the percentage routine. Startup bases are 100 and 112 before the factor of 24. Ash uses the fan base selected by the ash heat override. |
| Feed levels | Before trim, min(65535, floor(100 × base / max(1, raw))). The eight base intervals are 7200, 5760, 4800, 4114, 3600, 3200, 2880 and 2618. Zero gives the same divisor as 1. Startup bases are 1440, 2880, 3840 and 4320. Ash bases are 3600, 3200 and 3600. |
| Additional feed path | At 156B, when RAM 4F masked with 43h equals 43h, this routine selects **level 2 feed at A49 / A79 with base 7200**. Other tested branches used the startup feed byte. This branch is easy to miss in a table-only audit. |
| Ash increment | The raw setting adds to RAM 39–3A modulo 65536 before the threshold comparison. In the invalid-configuration branch the level table supplies 16. |
| Igniter time | At 1A3B, the base is 720 counts plus 540 if RAM 2D bit 2 is clear. The 150B calculation uses 2880 + 45 × max(0, 10 − RAM 59) with that same optional 540. This second path adds a caller offset after scaling, set to zero in the alternate probes. |
| Ash time | Cap the raw value at 100. The 176F calculation applies the fixed-point function twice, FP(base, FP(capped, 164)). Verified interval bases are 360, 720, 1200 and 1320. |
| Ash target | 160 × min(100, raw). An invalid configuration supplied 16000 for this helper. |
| Ash heat | Zero keeps the current low three bits of RAM 4C. Values 1–8 return the zero-based index. Higher bytes or an invalid configuration returned internal 3, corresponding to panel level 4. |
| Convection breakpoints | Lower L = min(130, lower byte), upper H = max(L + 40, upper byte). With RAM 51 bit 3 clear and input T at RAM 57 at least 20, use 25 below L, 100 above H and 25 + floor(75 × (T − L) / (H − L)) between them. Below 20 a different state and level branch applies. Fallback breakpoints are 90 and 170. |

The 0451 percentage routine is approximate. It halves the integer base until at most 2047, computes FP(reduced base, raw), halves the intermediate until at most 1597, computes FP(intermediate, 164), and restores the saved shifts. FP is the eight-step halving and remainder operation at 0416. Its byte remainder wraps and increments the shifted operand only above 128. For example the level-1 fan base 1440 yields 1441 at a raw 100. A generic percentage formula loses these differences. See fp and percentage in check.py for the executable definitions.

The primary probes intentionally hold context fixed. They do not test all combinations of fields or physical response. Differences outside the exercised paths remain possible.
