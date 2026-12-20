# Which EEPROM settings does the stock application use?

**Seven entries are unused as operating inputs. Four more are stored in bytes the firmware reads, but flipping the restart bit cannot change the two restart decisions.** All eleven still participate in integrity checks and can be read over the service interface. These conclusions apply to the recovered stock applications under the execution assumptions below.

[All 11 entries](../exceptions.csv) · [All 293 named entries](../settings.csv) · [Per-address use](../addresses.csv) · [Read instructions and callers](reads.csv) · [Inputs and coverage](coverage.json)

## Results by setting

| Firmware | Location | BixCheck label | What the stock application does |
| --- | --- | --- | --- |
| 2.06, 2.70, 2.71 | A5A / A8A | Startup time, Fuel A / B | **Unused for control.** No operational selector can produce these offsets in the reconstructed graph. Both timing paths select A5B / A8B, the igniter-time fields. Six entries. |
| 2.06 | A9A | Thermostat heat level, Fuel B | **Unused for control.** Last input to the format 05 checksum. The thermostat path selects level 1 unless ash handling takes precedence. One entry. |
| 2.70, 2.71 | A6E / A9E, bit 1 | Disable automatic restart, Fuel A / B | **Read but ineffective for the restart decision.** The shared byte has four callers per application. Two test bit 0 for trim. Two test whether the byte is zero and then apply a mask that always leaves zero. Four entries. |

Do not erase, normalize or repurpose these locations. Changing even one of the seven unused control bytes without updating the checksum can make the controller reject its settings. A service tool can also display a value the controller never consults during operation.

### Why a text search gives the wrong answer

A5A means EEPROM offset 5A. The same number can be a temperature constant, a RAM register or part of an unrelated operation. On 2.06, the literal 5A at program word 0C77 supplies a fallback value of 90. It does not select a stored setting. Conversely, Fuel B addresses can be calculated without ever appearing as literals.

The software changes across versions. In 2.02, **A5A is an active Fuel B feed adjustment**. The startup-time fields there are A4C and A69, and both affect timing. On 2.70 and 2.71, A9A actually supplies a thermostat value. The address alone never identifies the setting.

### What happened to startup time?

The later applications choose base 5B at these program addresses, then use it as written for Fuel A or add 30 hex for Fuel B.

| Version | First path | Second path | EEPROM read |
| --- | --- | --- | --- |
| 2.06 | 1547 | 1A50 | 040C |
| 2.70 | 1604 | 1A64 | 03DD |
| 2.71 | 15DD | 1A89 | 03DD |

The stove and editor tell different parts of the story. The later [BixCheck calculators](bixcheck/README.md) produce separate values for the two fields. For example, the lean wood preset gives startup 100 and igniter 75. The archived 2.06 programmer image happens to have equal pairs in each bank. The emulator varied each independently. Only the igniter field changed those later timing calculations. See [format 05](../fw05/README.md) and [format 07](../fw07/README.md) for the arithmetic.

### What is FF at A9A?

The [format 05 boundary study](format05/README.md) shows that the loop stops after offset 9A regardless of the value there. A9A is also the first byte of the archived image's final run of FF values. Each of the 256 values at A9A produced a different checksum in the test. The same sweep at A9B produced one result. The 19 startup controls included successful simulated starts with A9A equal to 0, 1, 8 and 255 when the checksum was correct.

This resolves how 2.06 uses the byte. The vendor's reason for naming it in the table remains unknown. Keep it on a same-layout restore. Do not turn FF into a thermostat level when moving to 07. A byte-level finding cannot validate a physical calibration.

### Why the restart checkbox cannot establish restart behavior

In the two candidate checks the code first converts the entire options byte to 1 if it was zero or 0 otherwise. The next instruction masks that result with 2. Both possible values give 0. The intermediate path can take a different number of instruction cycles, but the choice of destination stays the same. See [the paired bit tests and register traces](format07/README.md). The four caller sites are listed below. A6E and A9E select the same code with different fuel banks.

| Application | Trim callers | Restart callers | Mask instructions |
| --- | --- | --- | --- |
| 2.70 | 0669, 0930 | 1B66, 1C3D | 1B6F, 1C46 |
| 2.71 | 0669, 0930 | 1B8B, 1C62 | 1B94, 1C6B |

**Do not rely on this checkbox to prevent a restart.** The result describes the recovered code. Sensor inputs, power transitions and physical stove behavior have not been qualified. Bit 0 is an active trim control. Bits 2–7 have no assigned editor fields. Preserve the original byte, including those bits.

## Coverage across four releases and three layouts

The address table classifies each byte once, counting an address separately in each firmware. Header comparisons include A00, A01 and A02. A02 also participates in the checksum. The operating column counts bytes, including the four shared options bytes.

| Application | Header | Operating lookup | Checksum and service only | Service only, outside checksum | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2.02 | 3 | 58 | 45 | 150 | 256 |
| 2.06 | 3 | 68 | 84 | 101 | 256 |
| 2.70 | 3 | 78 | 175 | 0 | 256 |
| 2.71 | 3 | 78 | 175 | 0 | 256 |
| Total | 12 | 282 | 479 | 251 | 1,024 |

The 479 positions include 128 identity characters, 52 vendor spare positions, 292 unassigned positions and the seven named entries without an operating lookup. Identity bytes still matter to the host. Neither an unused control nor a gap is evidence of space available for modifications.

The 282 operating bytes hold 286 named entries since four bytes each contain two flags. The emulator measured an operating effect for 282 entries. Four others are the restart bits. Adding the seven without an operating lookup gives 293 named entries. Coverage of the reference map does not establish the original intended purpose of every reserved byte.

## How the reference check works

1. [references.py](references.py) reads the archived PICkit images for 2.02 and 2.06 and extracted Downloader images for 2.70 and 2.71. The analysis starts at the application reset target and the interrupt vector. It scans every mapped word from 0004 through 1E7F for possible access sites. In 2.06 the 7,595 overlapping application words in the Downloader image match the programmer image. Every reached application instruction lies in that overlap.
2. The graph tracks program page, file-register bank and matching call returns. Both arms of skips are included. Indexed program-counter writes expand to the adjacent return or dispatch table. The independent [2.06 branch review](format05/aliases05.csv) covers 100 potential caller sites. All 93 reached sites agree. Seven lie in an unreached interval of the programmer image.
3. The register check examines all direct writes to file 0C. It distinguishes bank 3 EECON1 from EEDATA and unrelated registers. Each read selects data EEPROM, sets RD and consumes EEDATA two instructions later. There are 4, 11, 7 and 7 read instructions respectively. No additional EEDATA load was found. The graph also checks STATUS.IRP initialization and interrupt restoration. Without IRP, indirect file access through INDF cannot reach the bank 2 or 3 EEPROM registers.
4. Each operating lookup is traced backward from EEADR through the caller, register transfers, arithmetic and fuel selection. For example, AND with 07 permits all eight possible level indices. A missing bound produces an unknown byte set. The check fails if an operating selection remains unbounded or an indirect store crosses the selection trace. [reads.csv](reads.csv) groups identical selections and lists the nearest call and contributing literal instructions. An inline label means no outstanding call at the read.
5. Generic [checksum and addressed service reads](../storage/README.md) have separate domains from the controller's fuel lookups. Their bounds come from the checked storage routines and [per-byte replays](../core/README.md). On 2.02, callers distinguish the checksum and header uses of 07E1. The set of operating instruction and address pairs must exactly match the independent emulator traces. There were no additional or missing pairs.

### Boundaries of the conclusion

This is a normal-operation model of the specified stock images. It assumes valid table indices, intact RAM and interrupt context, and structured returns. Indirect writes are assumed to stay within their normal buffers and counters, without aliasing STATUS, PCL or PCLATH. It enumerates both sides of branches even when the combination is impossible. Simulated call histories can therefore exceed physical stack depth. This is a reference inventory, not a hardware stack qualification. The graph excludes malformed execution, residual instructions in gaps left by a prior installation, arbitrary modified firmware and asynchronous corruption of a selector. The checks cover all mapped read instructions, not every possible input sequence.

The [stock loader](../../../docs/reverse-engineering/bootloader.md) is separate. Its data read at 1FA4 verifies a programming operation at a supplied address. It does not interpret named stove options. In the public [OMF-BL v1.0 source](../../../firmware/openmaxfire/bootloader.asm), memory operations select program flash. These observations are limited to those two loaders.

### Reproduce

Use a full checkout with the project's Python dependencies, Python 3.11 or newer and assertions enabled. From the repository root run the following commands. The first checks the saved reader inventory against the actual instructions and emulator results. The second checks the joined tables and evidence hashes.

```sh
export PYTHONPATH=src:tests:.
python3 -B reverse-engineering/eeprom/references/references.py --check
python3 -B reverse-engineering/eeprom/index.py --check
```

Omit `--check` to regenerate outputs. See the [replay guide](../README.md), [2.06 proof cases](format05/README.md) and [separate Windows editor checks](bixcheck/README.md) for the source of each observation. All analyses run offline.
