# Why change the bootloader?

A **bootloader** is the first program to run when the controller powers up. It can accept a software update or start the main program that runs the stove. I built the [OpenMaxFire Bootloader (OMF1)](OMF1.md) to give owners another chance to send an update if the first attempt stops halfway through.

**Do I need to change mine?** Keep the stock loader for everyday use. You can use OpenMaxFire for monitoring and diagnostics without replacing it. OMF1 is a prototype for MaxFire 110/115 controllers with the PIC16F877A. A complete J3 update and restart have yet to be verified on hardware for either path.

> **Modifications are at your own risk.** To the extent permitted by law, OpenMaxFire is not responsible or liable for stove damage, a bricked controller, malfunctions, fire, injury or property damage caused by tampering or modifications. [Read the safety guidance](../SAFETY.md).

## What changes for an owner?

| Question | [Stock Bixby loader](Stock-loader.md) | [OpenMaxFire Bootloader v1](OMF1.md) |
| --- | --- | --- |
| How long does the computer have to connect on a normal start? | About 0.2 seconds after reset | About 1.68 seconds after checking the program. If the check fails, it keeps waiting. |
| What happened when the same simulated update stopped early? | Tried to start a mix of old and new code. | Waited for the computer to resend the entire program. |
| Can it restore the previous version automatically? | No | No |
| Which computer software works with it? | BixCheck Downloader and the separate OpenMaxFire stock bench tool | OpenMaxFire's experimental OMF1 tools |
| Who writes the chip? | The PIC, in blocks of up to 16 words | The PIC, in ordered rows of four words |
| What does the PIC check? | Block checksum and local readback | Request checksum, row readback and the full application at completion and reset |

Both time windows are estimates for a 10 MHz controller. The [side-by-side test](../docs/reverse-engineering/bootloader.md#what-happens-during-a-failed-transfer) interrupted a 2.02 to 2.06 update at the same point. [Try the OMF1 recovery demo](OMF1.md#try-it-without-a-stove) without connecting a stove.

## Which job needs a programmer?

**Installing or repairing the loader** reaches the code that makes serial recovery possible. This is external programmer work, such as a PICkit using the board's J5 programming connection. **Updating the application** uses J3 and depends on a working loader already present on the PIC. Neither J3 protocol installs OMF1 over the stock loader.

In a recent session, I remember getting into the bootloader over J3 about once with stock and twice with OMF1. Those are separate from the older captured sessions. Entry shows that the loader answered. It leaves writing, independent readback and restart unconfirmed. See [bench results](Bench-results.md) and [J3 and J5](J3-and-J5.md).

## Which file do I have?

| File | What it contains |
| --- | --- |
| Complete PICkit image | Program, reset instructions, loader and, in the preserved full reads, EEPROM, configuration and IDs |
| BixCheck Downloader HEX | Selected application addresses. Omitted words can retain data from the previous version. |
| Stock loader extract or OMF1 HEX | Only part of the chip. **Neither is a complete replacement image.** |
| EEPROM backup | Saved settings and identity, without executable code |

Read [memory and startup](Memory-and-startup.md) before comparing files. For settings that survive an update, see [upgrades and migration](Upgrades-and-migration.md). For new code, see [custom applications](Custom-firmware.md) and [proposed patches](Patches-and-recovery.md).

## Sources

- [Stock images and Downloader protocol](../docs/reverse-engineering/bixcheck-downloader-protocol.md)
- [OMF1 design and limits](../firmware/openmaxfire/README.md)
- [Interrupted updates and installation failures](../research/bootloader/README.md)
- [Archived stock J3 sessions](../flash-sessions/README.md)

---

[All guides](Home.md)  /  **Bootloaders**  /  Next • [Stock loader](Stock-loader.md)
