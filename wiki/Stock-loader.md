# Did the stock loader finish the write?

**An acceptance reply alone leaves the outcome unknown.** On the MaxFire 110/115, the stock loader answers once when a block passes its checksum and again after it writes and reads the block back. Only the second reply confirms that local check.

[Why a matching reply can still leave uncertainty](../docs/research-record/stock-lab.md#what-an-acknowledgement-can-miss) · [Reading update results](Update-results.md)

## Which firmware versions share the same bootloader?

The PICkit reads for **2.02 and factory 2.06** match across the four reset words and the full 384-word reserved region. The numbers refer to the stove applications. Bixby's own loader version is unknown.

Of the 376 words available from `1E88` onward, the stock image contains 368 programmed words followed by eight erased words. The other eight positions in the reservation precede the loader code and include the four relocated application startup words. See [the memory map](Memory-and-startup.md).

## What do the replies mean?

The stock loader listens at **9,600 baud** for about **0.2 seconds** after reset, estimated from the code and a 10 MHz clock. This stays the same when the running 2.70 or 2.71 application uses 19,200 baud.

| Event in a stock J3 log | What it establishes |
| --- | --- |
| Identify `EA` → `EB` | The loader answered. No program data has been sent. |
| Block `E3` → `E7` | The sum of the payload bytes matched. Programming can begin. |
| Next reply `E4` | The PIC wrote and read back that block. |
| `E8` or `E5` | A checksum mismatch or a write/readback failure, respectively. |
| Exit `ED` → `E4` | The loader acknowledged exit and hands control to the application. This can happen with zero blocks. |

## Why did the first bench transfer fail?

The old computer tool reversed the two bytes of each word. Adding the bytes gives the same sum in either order. The archived 2.02 logs contain 12 first-block attempts, three `E7` replies and **no block completion**. An independent PICkit read found three changed startup words. The resident loader and EEPROM were intact.

The corrected byte order worked in five simulated transfers covering upgrades to 2.06, 2.70 and 2.71. Each matched all 8,192 program words and left all 256 EEPROM bytes unchanged. The August physical sessions never tested the corrected frames. Later [stock transfers](../docs/preservation/qualification.md#stock-j3-with-a-full-j5-prerequisite) used the corrected ordering and verified settings separately. The ten recorded exits without a write are separate [bench results](Bench-results.md).

**[OMF-BL v1.0](OMF1.md)** addresses two problems from early testing. It allows more time to connect at startup and supports a fresh transfer after an interruption, even if the main stove program can no longer start.

## What happens if a transfer stops?

Stock has no final check of the whole application. In a simulated 2.02 → 2.06 update interrupted after 1,024 words, the loader jumped into a mixed application with 932 changed words. That observation ends at entry. It says nothing about whether the stove could operate. [OMF-BL v1.0](OMF1.md) stayed in recovery at the same point.

## Sources

- [Stock loader extraction and interruption comparison](../docs/reverse-engineering/bootloader.md)
- [Stock address ranges and erased tail](../reverse-engineering/firmware/stock-bootloader/manifest.json)
- [BixCheck Downloader protocol](../docs/reverse-engineering/bixcheck-downloader-protocol.md)
- [Recorded traffic and independent readback](../docs/reverse-engineering/physical-flash-session-forensics.md)
- [Five corrected transfers in the simulator](../research/bootloader/audit/stock-results.json)

---

[All guides](Home.md)  /  **Bootloaders**  /  Previous • [Compare loaders](Bootloaders.md)  /  Next • [OMF-BL v1.0](OMF1.md)
