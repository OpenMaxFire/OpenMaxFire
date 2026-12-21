# Format 07 option bytes in stock 2.70 and 2.71

**Bit 0 changes the trim calculation and ash target. Bit 1 does not select a different restart path in either application.** Preserve the complete A6E and A9E bytes. Both affect the checksum and can be read back by the service routine. The BixCheck label *Disable auto restart* alone does not establish that automatic restart is disabled.

## Four places where the application requests the options

Addresses below are hexadecimal PIC word addresses. An A prefix on an EEPROM address denotes the service register. RAM 51 bit 2 selects fuel A when set. For fuel B the reader at 03D0 adds 30 hex to the selector, mapping A6E to A9E. The actual read occurs at 03DD.

| Operation | Call in 2.70 | Call in 2.71 | What follows |
| --- | --- | --- | --- |
| Trim | 0669 | 0669 | 066A tests bit 0. Set selects RAM 2E, clear selects 255 minus RAM 2F. The result passes through 06B3 to RAM 3F–40 for comparison against 44–45. |
| Ash target | 0930 | 0930 | 0932 tests bit 0. Clear returns the base target. Set applies a correction using RAM 2F. |
| State decision with RAM 60 above 4 | 1B66 | 1B8B | The mask at 1B6F or 1B94 always produces zero. |
| Second state decision, also requiring RAM 4D at most 1 | 1C3D | 1C62 | The mask at 1C46 or 1C6B always produces zero. |

At both state decisions the PIC first tests the **entire byte** for zero. It loads 1 for zero or 0 otherwise, then applies AND with 2. Neither 0 nor 1 contains the bit selected by that mask. All 256 values therefore reach 18FC on 2.70 or 1921 on 2.71, which sets RAM 4F bit 1. The alternative edge toward 19B8 or 19DD cannot be selected by this expression. Other code can still reach those addresses.

There is a timing difference. Counting from the zero test through the final jump, zero takes 11 PIC instruction cycles and any nonzero byte takes 12. Toggling bit 1 alone changes timing only between 00 and 02. The count excludes interrupts and does not predict a physical timing fault.

## Callers and telemetry

The ten calls to the ash target routine at 0913 fall into four groups. All use the returned 16-bit result in RAM 78–79.

| Use | 2.70 | 2.71 |
| --- | --- | --- |
| Compare one eighth of the target with the ash accumulator | 09F8, 0D8E | 0A06, 16E7 |
| Compare and subtract the target during accumulation | 0C1B, 0C29 | 0C6D, 0C7B |
| Compare and subtract or clear the accumulator in two other paths | 1439, 144A, 1DF2, 1E01 | 1412, 1423, 1E13, 1E22 |
| Send target high and low bytes | 0E4F, 0E60 | 0E35, 0E46 |

In the synthetic test, RAM 2E and 2F were 100 and 160. The trim input was 1000. The ash target percentage was 100, the telemetry accumulator 1700 and the lean threshold 25. Both fuel banks produced the same results. These are internal counts, not operating recommendations.

| Output | Bit 0 clear → set on 2.70 | Bit 0 clear → set on 2.71 |
| --- | --- | --- |
| Trim result | 912 → 925 | 912 → 925 |
| Ash target and combined T0C/T0D | 16000 → 12250 | 16000 → 12250 |
| Derived T19 | 22 → 18 | 35 → 31 |
| Derived lean threshold | T17 changed 4 → 3 | T1E changed 6 → 5 |

The derived slots call 09D1, which calls 0913. T17 on 2.71 reads RAM 5E instead. Across the four affected slots, every paired toggle of bit 0 changed the output in this fixture. Bits 1–7 had no such effect. The remaining 26 or 27 periodic slots were checked at option values 0–3. None requested either option byte or changed its corresponding frame value in this fixture.

## Residual data

The reader copies the byte to EEDATA at 10C, scratch DB and common RAM 78. The trim paths replace the zero flag before using it for another decision. The state paths replace it at the mask. The graph follows both successors of each trim test and the shared state destination until the first direct read or overwrite of each copy.

- Every direct EEDATA read in the graph follows a fresh EEPROM fetch two instructions earlier. DB is overwritten before any subsequent direct read of the old byte.
- RAM 78 is overwritten before reuse after the two trim tests. After the state join one later direct read can occur at 03CB, a rotate inside multiplication. Its callers are 0480 and 0D19 on 2.70 or 0480 and 0D6B on 2.71.
- Sixteen rotations replace the old low word with the product. The old word, shifted left once with incoming carry, lands in D6–D7. The outgoing carry comes from old 79 bit 7. Varying old 78 and both carry inputs left the tested product unchanged. Both scratch bytes are overwritten after return before any read, including indirect reads. The interrupt prologue saves 78 in 24 and STATUS in 21. The only direct reads of those save locations are the restores at 002D and 0037.
- The service AR handler correctly returned every possible byte. The firmware checksum loop reads A02–AFF, including both options. Synthetic changes at either location failed validation with the stale checksum and passed with the recomputed checksum. This concerns data integrity, independent of the restart decision.

## Reproduce and interpret

Run from a full checkout containing the extracted stock HEX files. Set the script directory as appropriate.

```sh
audit=reverse-engineering/eeprom/references/format07
PYTHONPATH=src:. python3 -B "$audit/checks.py" > /tmp/options07.json
diff -u "$audit/results.json" /tmp/options07.json
```

[checks.py](checks.py) uses the project PIC emulator. [flow.py](flow.py) walks decoded instructions from reset and interrupt entry, tracking call returns, RAM bank and code page. [results.json](results.json) records image hashes, the full site lists and register checks. Toggle arrays count changed pairs out of 128 per bit, ordered from bit 0 to bit 7.

Across both builds there were 4,096 direct option runs, 4,096 affected telemetry runs, 424 additional periodic slot checks, 1,024 generic AR handler runs, 32 checksum validations and 1,024 multiply runs. The AR tests start after parsing the address. They do not test serial reliability.

The flag graph includes the three reset instructions before the application entry, which the [address inventory](../README.md) verifies separately. This graph reached 7,645 instruction addresses on 2.70 and 7,718 on 2.71. The remaining 36 and 37 decoded words contain no additional calls, option literals or reads of the tracked copies. The walk explores both skip branches and assumes valid indices into 11 computed jump tables. It models balanced calls, including abstract paths up to nine levels, without hardware stack wrap. Indirect reads use fixed addresses 8C or CE, or arrays based at 63 and A3. The alias assessment assumes nominal indices 0–7 and 0–28 respectively and normal bank selection. It does not prove these bounds under corruption or a receiver race. The model does not interleave interrupts. No physical restart, sensor behavior or combustion outcome was tested.
