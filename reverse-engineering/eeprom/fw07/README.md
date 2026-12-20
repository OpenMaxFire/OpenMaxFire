# Format 07 in 2.70 and 2.71

[Follow-up on all 11 exceptions and their code references](../references/README.md)

**78 of 82 named settings per version changed a measured local result.** Two startup-time fields were never selected in the tested timing paths. Two auto-restart flags reside in bytes the application reads, but neither flag changed the tested decisions. All four are inside the checksum region. Preserve them.

## Four exceptions in each version

| BixCheck 5.5 field | Result in both applications |
| --- | --- |
| Startup time, A5A / A8A | The two timing callers selected A5B / A8B, labeled *Igniter time*. Varying each startup byte from 0 through 255 with its neighboring igniter field held constant left the calculated interval unchanged. Varying the igniter field changed the interval. Additional checks varied both fields, a timing input and a mode bit. |
| Disable auto restart, A6E / A9E bit 1 | The options byte was fetched. At both apparent restart decisions the code converts the entire byte to 1 if zero or 0 otherwise, then masks the result with 2. Both 0 and 1 have bit 1 clear. The branch result stayed constant across 256 options bytes, both banks and both versions. |
| Ratio / ash trim mode, A6E / A9E bit 0 | Positive control on the same bytes. All 256 options values followed the bit 0 prediction at both trim branches. The other seven bits did not change those decisions. |

The two restart paths enter at 1B5C and 1C2F in 2.70, and 1B81 and 1C54 in 2.71. The masks occur at 1B6F / 1C46 and 1B94 / 1C6B respectively. These observations do not establish whether a physical stove will restart. Other conditions and code paths may influence that outcome.

The timing calls to 0422 occur at 1608 and 1A69 in 2.70, and 15E1 and 1A8E in 2.71. A literal 5A elsewhere in the program is insufficient to establish an EEPROM read. The traces establish the selected addresses in these paths only.

## Same format, different threshold

Routine 09D1 supplies a value that is shifted left in one byte, multiplied by the raw lean threshold at A6B or A9B, then shifted back. On 2.70 the shift is three places, so input 32 wraps to zero. On 2.71 the shift is two places and input 32 becomes 128. The two builds also differ in how the upstream value is derived.

In one synthetic example, both images selected the third heat level, with RAM 4C equal to 42 hex, ash accumulator zero, RAM 6B equal to 50 decimal, ash target 100, options zero and threshold byte 32 (25% in BixCheck). The runs entered at 0EB5 / 0ED1 with the respective selector in RAM A0.

| Calculation | 2.70 | 2.71 |
| --- | ---: | ---: |
| Input from 09D1 | 32 | 32 |
| Byte after left shift | 0 | 128 |
| Final threshold in RAM A1 | 0 | 8 |
| Sample 45 compared with 50 minus threshold | 45 < 50 | 45 ≥ 42 |
| Branch toward counter increment | Taken | Skipped |

The last two rows use a second fragment at 0B39 / 0B68, carrying the measured threshold into its comparison. The script checks seven samples per fuel and version. This is a controlled comparison between fragments. It does not establish how often these inputs coincide on a working stove. Keep the same-layout byte preservation rule. The results give no basis for an automatic calibration adjustment.

## Calculations and conditions

Instruction and RAM addresses are hexadecimal. Raw settings and counts below are decimal. Add 30 hex to each A-bank address for B.

| Addresses | Operation checked |
| --- | --- |
| A40–A47, A58, A60 | Level, startup and ash fan adjustments. Level baseline is 24 × (60 + 15 × zero-based level). Startup index 0 uses 24 × 100. Ash index 0 uses 24 × 60. Routine 0422 applies approximate percent scaling. Subsequent trim can change the output. |
| A48–A4F, A59, A61 | Level, startup and ash feed timing with lean correction clear. The measured term is the smaller of 65535 and floor(100 × baseline / max(1, byte)). Zero and one select the same divisor. The eight baselines are 7200, 5760, 4800, 4114, 3600, 3200, 2880 and 2618. Startup and ash index 0 use 1440 and 3600. |
| A50–A57 | The selected byte is added to the 16-bit ash accumulator at RAM 39–3A. The checks include carry from the low byte. |
| A5B | Both timing paths call 0422. Their tested bases were 2880 + 45 × max(10 − RAM 59, 0) and 720. Both add 540 when RAM 2D bit 2 is clear. These are internal counts. |
| A62, A64 | The time and target inputs are separately capped at 100 by 08CA. Three time callers and one target caller were traced. |
| A63 | Zero keeps the current level index. Values 1–8 become 0–7. Higher bytes fall back to index 3. |
| A68, A69 | The lower convection point is capped at 130. The upper point is raised if needed to at least the adjusted lower point plus 40. The fallback pair with configuration disabled is 90 and 170. |
| A6A | With RAM 4C bit 3 set and a nonzero pending target, the candidate is max(byte − 1, 0) in RAM 76 before comparison. There is a separate zero test. The trace at 0EB0 on 2.70 also fetches the field for reporting. Do not infer the behavior of 2.06 from this result. |
| A6B–A6D | Lean threshold, fan and feed. The fan factor applies with RAM 50 bit 4 set. Feed correction is selected when RAM 6E exceeds 2 and RAM 4C masked with 70 hex equals 40 hex. For fan and feed a timing term of 128 produces the raw factor as the local output. |

The fixed-point multiplier at 03E7 uses successive halves and an 8-bit rounding accumulator. Routine 0422 normalizes its input, applies that multiplier with the supplied byte, normalizes again, multiplies by 164 and restores the shifts. Setting 100 applied to 1440 gives 1441. The separate Python formulas in [trace07.py](trace07.py) check the integer results. No count or synthetic boundary here is an operating recommendation.

## Reproduction and scope

Run from a complete OpenMaxFire repository with both extracted firmware images and Python 3.11 or newer. Set the path below to this directory.

```sh
audit=/path/to/fw07
PYTHONPATH=src:. python3 -B "$audit/trace07.py" --output "$audit"
PYTHONPATH=src:. python3 -B "$audit/controls07.py"
```

[fields.csv](fields.csv) gives one row per field per version. The `observed` column concerns a read of the storage byte. The `changed` column concerns the selected result. For shared flag bytes a mask identifies the specific bit. [trials.json](trials.json) records image hashes, call sites, distinct result counts, example outputs and threshold cases. Branch destinations there are decimal program counters. Multiple paths per field explain why runs exceed the number of unique settings times 256.

| Stock firmware | Main fragment runs | Fuel EEPROM reads | Direct call sites exercised | Extra controls |
| --- | ---: | ---: | ---: | ---: |
| 2.70 | 26,176 | 27,296 | 17 / 17 | 420 |
| 2.71 | 25,664 | 26,784 | 16 / 16 | 420 |

Each fragment starts with synthetic RAM, a fresh emulator state and valid-configuration status unless testing an alternate branch. All 256 possible values of each storage byte were varied. This includes invalid field values for boundary tests. A run checks the exact address sequence and values. RAM 51 bit 2 selects A when set. When clear, the 03D0 helper adds 30 hex for B. The EEPROM read instruction is at 03DD. The emulator event records the next instruction address, 03DE.

The direct-call denominator counts every encoded CALL with the low target bits of 03D0. The replays additionally verify the resulting read at 03DD. This coverage excludes generic service reads and the checksum loop. Computed jumps, other caller states, concurrent interrupts, sensors, combustion and valid operating limits remain outside the tests.
