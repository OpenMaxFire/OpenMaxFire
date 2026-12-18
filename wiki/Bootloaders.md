# Why change the bootloader?

**Recovery after an interrupted update** is the main reason to consider OpenMaxFire's OMF1 prototype. In simulation the stock loader could start a half-written program. OMF1 stayed available for another transfer. For routine monitoring and controls, the stock loader can stay in place.

This comparison covers MaxFire 110/115 controllers with the PIC16F877A. A complete J3 update and restart have yet to be verified on hardware for either path.

> **Modifications are at your own risk.** To the extent permitted by law, OpenMaxFire is not responsible or liable for stove damage, a bricked controller, malfunctions, fire, injury or property damage caused by tampering or modifications. [Read the safety guidance](../SAFETY.md).

| Question | [Stock Bixby loader](Stock-loader.md) | [OpenMaxFire v1](OMF1.md) |
| --- | --- | --- |
| Which computer software speaks its protocol? | BixCheck Downloader and the separate OpenMaxFire stock bench tool | OpenMaxFire's experimental OMF1 tools |
| Who writes the chip? | The PIC, in blocks of up to 16 words | The PIC, in ordered rows of four words |
| What does the PIC check? | Block checksum and local readback | Request checksum, row readback and the full application at completion and reset |
| If power fails mid-update? | It can start an incomplete application. | With an intact loader and invalid application, it waits for a complete resend. |
| Can it restore the previous version automatically? | No | No |

## Which job needs a programmer?

**Installing or repairing the loader** reaches the code that makes serial recovery possible. This is external programmer work, such as a PICkit using the board's J5 programming connection. **Updating the application** uses J3 and depends on a working loader already present on the PIC. Neither J3 protocol installs OMF1 over the stock loader.

The owner recalls entering the loader over J3 about once with stock and twice with OMF1 in a recent session. Those are separate from the older captured sessions. Entry shows that the loader answered. It leaves writing, independent readback and restart unconfirmed. See [bench results](Bench-results.md) and [J3 and J5](J3-and-J5.md).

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
