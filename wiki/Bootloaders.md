# Why change the bootloader?

A **bootloader** is the first program to run when the controller powers up. It can accept an update or start the main program that runs the stove. The [OpenMaxFire Bootloader (OMF-BL v1.0)](OMF1.md) adds a way to retry an interrupted update.

[What changed after v1.0?](Development-versions.md) · [Which files preserve the bootloader?](Firmware-files.md)

**Do I need to change mine?** Keep the stock loader for everyday use. You can use OpenMaxFire for monitoring and diagnostics without replacing it. OMF-BL v1.0 is a prototype for MaxFire 110/115 controllers with the PIC16F877A. The [physical trials](../docs/preservation/qualification.md) include completed transfers on each path. The public app has no firmware installer.

> **Modifications are at your own risk.** To the extent permitted by law, OpenMaxFire is not responsible or liable for stove damage, a bricked controller, malfunctions, fire, injury or property damage caused by tampering or modifications. [Read the safety guidance](../SAFETY.md).

## What changes for an owner?

| Question | [Stock Bixby loader](Stock-loader.md) | [OMF-BL v1.0](OMF1.md) |
| --- | --- | --- |
| How long does the computer have to connect on a normal start? | About 0.2 seconds after reset | About 1.68 seconds after checking the program. If the check fails, it keeps waiting. |
| What happened when the same simulated update stopped early? | Tried to start a mix of old and new code. | Waited for the computer to resend the entire program. |
| Can it restore the previous version automatically? | No | No |
| Which computer software works with it? | BixCheck Downloader and the separate OpenMaxFire stock bench tool | Experimental OpenMaxFire bootloader tools |
| Who writes the chip? | The PIC, in blocks of up to 16 words | The PIC, in ordered rows of four words |
| What does the PIC check? | Block checksum and local readback | Request checksum, row readback and the full application at completion and reset |

Both time windows are estimates for a 10 MHz controller. The [side-by-side test](../docs/reverse-engineering/bootloader.md#what-happens-during-a-failed-transfer) interrupted a 2.02 to 2.06 update at the same point. [Try the OMF-BL v1.0 recovery demo](OMF1.md#try-it-without-a-stove) without connecting a stove.

## Which job needs a programmer?

**Installing or repairing the loader** reaches the code that makes serial recovery possible. This is external programmer work, such as a PICkit using the board's J5 programming connection. **Updating the application** uses J3 and depends on a working loader already present on the PIC. Neither J3 protocol installs OMF-BL v1.0 over the stock loader.

An undated report estimated one stock entry and two OMF-BL v1.0 entries. Those observations establish only that the loader replied. The later [bench results](Bench-results.md) include saved readbacks and restart checks. With [OMF-BL v1.1 and v1.2](../docs/preservation/custom-firmware.md), J3 can also export program memory. Settings need a separate read. Configuration and user IDs still require a full external capture.

## Which file do I have?

| File | What it contains |
| --- | --- |
| Complete PICkit image | Program, reset instructions, loader and, in the preserved full reads, EEPROM, configuration and IDs |
| BixCheck Downloader HEX | Selected application addresses. Omitted words can retain data from the previous version. |
| Stock loader extract or OMF-BL v1.0 HEX | Only part of the chip. **Neither is a complete replacement image.** |
| EEPROM backup | Saved settings and identity, without executable code |

Read [memory and startup](Memory-and-startup.md) before comparing files. For settings that survive an update, see [upgrades and migration](Upgrades-and-migration.md). For new code, see [custom applications](Custom-firmware.md) and [proposed patches](Patches-and-recovery.md).

## Sources

- [Stock images and Downloader protocol](../docs/reverse-engineering/bixcheck-downloader-protocol.md)
- [OMF-BL v1.0 design and limits](../firmware/openmaxfire/README.md)
- [Interrupted updates and installation failures](../research/bootloader/README.md)
- [Archived stock J3 sessions](../flash-sessions/README.md)

---

[All guides](Home.md)  /  **Bootloaders**  /  Next • [Stock loader](Stock-loader.md)
