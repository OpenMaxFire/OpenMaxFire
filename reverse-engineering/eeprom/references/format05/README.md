# Firmware 2.06 · why the last checksum byte matters

**A9A is a fixed final checksum input.** The archived programmer image explicitly contains all 256 data bytes. A99 is its last byte other than FF. A9A through AFF form one continuous 102-byte FF tail. The corresponding unused location in the other fuel bank, A6A, also contains FF. The Downloader file supplies no independent EEPROM sample.

The fixed bound at 0703, together with the 070C read, covers A02 through A9A inclusive. Even with FF deliberately placed earlier in the block, all addresses through A9A remained part of the sum. For each byte in the table, a PIC replay resumed at the loop test before that byte, with the same state for each of the 256 trials. Each result matched the host calculation.

| Byte varied | Distinct PIC checksum results |
| --- | ---: |
| A5A | 256 |
| A8A | 256 |
| A9A | 256 |
| A9B | 1 |

Thus FF does not terminate this scan. There is no demonstrated requirement for A9A to equal FF. The factory pattern is consistent with uninitialized or placeholder data. The original author's intention is unknown. Keep A9A intact on unrelated edits.

## Reset controls

Nineteen synthetic cold starts ran 250,000 emulator steps apiece. Each reached 95 dispatches. The fifteen checksum-correct cases included A9A values 0, 1, 8 and 255. All fifteen accepted the data, as did a change to A9B with no checksum update. With stale checksum bytes, the A5A, A8A and A9A changes each cleared the validity bit after two passes. No startup control read any of those three addresses outside the checksum loop. The only other data reads were A00–A02 and, on valid runs, A98 and A99.

These are reset and idle cases, without simulated combustion. An absent field read at idle does not prove anything about later state handlers. The accompanying static review and targeted application probes address those separately.

## Independent code review

The review below assumes normal application entry, uncorrupted CPU state, compiler-generated bank and page selections and valid table indices. It excludes the separate bootloader and hardware faults. All PCs are PIC program word addresses in the 2.06 programmer image.

- **Indirect EEPROM access.** Entry at 1801–1802 masks STATUS with 1F, clearing IRP. The interrupt vector clears IRP and restores the saved STATUS at 0038. There is no direct IRP set in the application. With IRP clear, FSR/INDF addresses only the lower 256 bytes of register memory. It cannot access EEDATA, EEADR or EECON1 in banks 2 and 3. The ten indirect store instructions correspond to the receive queue (00D7), the delay counter (05F5) or the RAM 63–6A samples (028A, 09CE, 0A31, 0A67, 16E9, 172A, 1754, 1BB0). The ring index at C1 is initialized at 1876 and wrapped at 00D9–00DD. RAM 62 is initialized at 027A and wrapped at 0B2D–0B31. This argument assumes those indices remain in their normal ranges.
- **Data register.** All eleven application MOVF 0C,W instructions are two words after the eleven identified direct reads. The three MOVWF 0C sites at 1040, 105F and 1220 select bank 2, loading EEDATA for storage. No additional consumption of the preceding EEPROM data byte surfaced.
- **Computed dispatch.** All 13 direct writes to PCL are indexed additions. Eleven are in the page-zero constant tables before 00BE. The two at 1296 and 12AA enter branch tables guarded at 102A and 114D, accepting 16 and 15 command indices respectively. Their entries go to command handlers, not into the middle of fuel-address calculations.
- **Page aliases.** The separate alias table enumerates 100 distinct direct branch sites with low 11-bit operands matching nine selected reader or wrapper windows, excluding branches internal to each window. Overlapping windows produce 109 comparisons. Under the manually reviewed page assumptions, 24 enter their candidate window, each at its start. These are the 23 previously exercised call or jump edges plus the ash-increment jump at 0BA3. For example, the apparent jumps to 03FF from 0B83 and its neighbors remain in 0BFF. The apparent 0402 calls at 0F31, 0F4C, 12C6 and 1882 select 0C02. The seven sites at 1790–17A7 have no incoming path in the application graph. For example, 1793 would select 1798 on its own page. There is no evidence that it reaches the ash helper at 0798. The other 93 sites agree with the [page-aware walk](../README.md). The scripts check the counts and targets against the archived code. Their page classification is a manual cross-check, not a proof over every machine state.
- **Literal lookalikes.** The two 9A literals at 0386 and 03AC feed the serial peripheral through 02FE. At 0BCB, 8A supplies the low part of 028A in RAM 44–45. The 5A at 0C77 means a lower convection fallback of 90. The 5A at 0F25 initializes a counter and 1A86 adds 90 to a timer. None of those data literals sets EEADR.
- **Masked selector.** In addition to the common address producer list, 1578 selects the second feed adjustment A49/A79 when RAM 4F masked with 43 equals 43. This is another route to an already counted field. It does not select a timing setting. The actual timing sites 1547 and 1A50 both select A5B/A8B. The programmer image has matching startup and igniter values in each bank, so comparing only the original numbers would conceal this distinction.

No additional control consumer for A5A, A8A or A9A was found. Retain them as checksum-covered fields with no demonstrated control use in this revision. Their presence in an editor table, an FF tail or a later firmware does not establish their 2.06 runtime semantics.

## Reproduction

From the full OpenMaxFire source root with Python 3.11 or newer and assertions enabled, run the following commands. Results are written beside the scripts. No hardware or live capture is required.

```sh
audit=reverse-engineering/eeprom/references/format05
export PYTHONPATH=src:tests:.
python3 -B "$audit/review05.py"
python3 -B "$audit/boundary05.py"
```
