# Stock MaxFire bootloader and OMF-BL v1.0

**Preservation and emulator work only.** Neither the stock extract nor the
OMF-BL v1.0 HEX is a complete chip image. Programming one by itself would
discard essential parts of the controller. The
[service safety policy](../../SAFETY.md) and
[hardware qualification plan](../guides/j3-flasher-qualification.md) apply.

> **Stove modifications are at your own risk.** To the extent permitted by law,
> OpenMaxFire is not responsible or liable for malfunctions, a bricked controller,
> stove damage, fire, injury or property damage caused by tampering or
> modifications. [Safety guidance](../../SAFETY.md).
>
> **Unsupported firmware?** Some Bixby releases are missing from the archive. Email
> [contact@openmaxfire.com](mailto:contact@openmaxfire.com) or
> [open a GitHub issue](https://github.com/OpenMaxFire/OpenMaxFire/issues/new?template=preservation_lead.yml)
> to [request support](../../SUPPORT.md#report-unsupported-firmware).

Later [physical results](../preservation/qualification.md) and
[serial failure analysis](../preservation/serial-evidence.md) distinguish
stock transfers from custom loader updates. The
[application and loader history](../preservation/custom-firmware.md)
includes later private builds.

## What was recovered

The [extraction tool](../../tools/extract_stock_bootloader.py) checks the
preservation hashes of the original 2.02 PICkit read, the factory 2.06 archive
and the full PICkit member inside it. It compares every byte of both ranges,
rejects missing addresses and verifies an Intel HEX round trip. The original
384 words and four reset instructions agree exactly. These version numbers
identify the applications. Bixby's loader version remains unknown.

| PIC word range | Contents |
| --- | --- |
| `0000–0003` | Physical reset stub. Separate eight-byte file. |
| `0004–1E7F` | Application body. Outside the stock extract. |
| `1E80–1E83` | Start of the reserved range. OpenMaxFire uses this row for the application validity record. |
| `1E84–1E87` | Relocated application startup. These four words can change with an update. |
| `1E88–1FFF` | Resident program area. Includes eight stored erased words at the end of the stock image. |

The [stock archive directory](../../reverse-engineering/firmware/stock-bootloader/)
contains the two binary ranges, an Intel HEX representation of the upper range,
the [source manifest](../../reverse-engineering/firmware/stock-bootloader/manifest.json)
and [file hashes](../../reverse-engineering/firmware/stock-bootloader/SHA256SUMS).
Intel HEX uses byte addresses `3D00–3FFF` for the upper range. The binary uses
two little-endian bytes per 14-bit word. The stock J3 transfer instead sends
the high byte first. EEPROM, configuration and IDs are outside these files.
See the [preserved archive listing](https://archive.org/details/bixby-maxfire-110-115-stock-bootloader).
Original rights remain with their owners.

## Verify the extraction offline

From the project root with the package installed or `src` on the Python path,
run the following commands. The extraction tool recreates missing derived files
and refuses to replace files with different bytes. The tests compare the extract
to both sources, run a simulated identify and exit using only the two extracted
ranges, then stop at application entry.

```sh
export PYTHONPATH=src:.
python -m tools.extract_stock_bootloader
python -m unittest tests.test_stock_bootloader tests.test_pic14_flash -v
python research/bootloader/verify_evidence.py
```

## Why the software reset is unreliable

BixCheck calls `AttemptStoveReset()`. That call establishes what the PC tries
to do. Original 2.02 has no corresponding keyed handler. On the three later
applications the keyed path clears the interrupt enables and branches to
itself. Decoding the low 11 bits of a PIC GOTO requires the selected page.
The adjacent clear of PCLATH and jump to zero are unreachable on this path.

| Application | Handler entry | Terminal GOTO | Following unreachable pair |
| --- | --- | --- | --- |
| 2.02 | Absent | — | — |
| 2.06 | `110B` | `1137` | `1138–1139` |
| 2.70 | `1205` | `122C` | `122D–122E` |
| 2.71 | `11DF` | `1206` | `1207–1208` |

[The evidence check](../../research/bootloader/verify_evidence.py) starts
the PIC interpreter at each later handler with its parameter in RAM. It
executes the stock words, accelerates delay loops and verifies 1,024 successive
visits to the terminal branch with both interrupt enables clear. It sends no
serial commands. The normal dispatcher sweep continues to use the harmless
argument. Older generated annotations describing the intended reset are
historical. No hardware watchdog or external reset is inferred from the loop.
Keep the request out of live tools.

## What happens during a failed transfer

The [stock protocol analysis](bixcheck-downloader-protocol.md) separates frame
acceptance from completed programming. In an offline replay of the old
byte-swapped transfer, a retry counter reloaded while advancing through the row.
The emulator repeated the failed write beyond two attempts and reproduced
the saved pre-recovery program and EEPROM exactly. This can explain the
[archived silence after acceptance](physical-flash-session-forensics.md).
The physical logs cannot directly reveal the PIC's program counter.

Five corrected stock transfers matched the expected program in simulation.
At an interruption after 1,024 logical words in a 2.02 to 2.06 transfer,
the stock loader entered the application with 932 changed words. The
[OMF-BL v1.0 prototype](../../firmware/openmaxfire/README.md) stayed in recovery
at the same cut. Its independent `OMF1` protocol cannot replace a stock loader
over J3. Initial installation and loader repair remain external-programmer
work. [Audit and stress evidence](../../research/bootloader/README.md)
covers both the advantage and the remaining failure modes.
