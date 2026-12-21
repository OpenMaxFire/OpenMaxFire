# Can I enter recovery while the stove software is running?

**There is no verified software command for this on the MaxFire 110/115.** OMF-BL v1.0 runs at reset. Once the application starts, it owns the serial port. The loader cannot listen in the background.

> **Modifications are at your own risk.** To the extent permitted by law, OpenMaxFire is not responsible or liable for stove damage, a bricked controller, malfunctions, fire, injury or property damage caused by tampering or modifications. [Read the safety guidance](../SAFETY.md).

## Which changes exist?

| Work | Status | What it does |
| --- | --- | --- |
| [OMF-BL v1.0](OMF1.md) | Assembly and partial HEX in the repository | Checks the application at reset. Uses 376 instructions, four validity words and four relocated startup words. All 384 positions are occupied. |
| Smaller test build | Temporary emulator experiment | Uses 375 instructions, leaving one spare word. Clears three shared RAM bytes before handoff and changes the identification reply to distinguish recovery. The OMF-BL v1.0 tools expect the original reply. |
| Off-and-cool request | Modeled in a later private application | The v1.2 application needs an independent cold reference available only in the instrumented simulator. Physical software entry remains unavailable. |

Both early builds keep the four physical reset instructions separate. The [later OMF-BL v1.2 study](../docs/preservation/custom-firmware.md#panel-indications-and-simulator-boundaries) models panel patterns. The detached fixture had no panel to confirm them.

## Doesn't BixCheck already request a reset?

The computer has a reset routine. The recovered applications behave differently from what that routine expects.

| Application | What the stock code did in the emulator |
| --- | --- |
| 2.02 | No matching reset handler exists. |
| 2.06, 2.70, 2.71 | The handler disabled interrupts and looped. It never reached the nearby jump to reset. |

An **Off** indication is insufficient for a future patch. In a recorded 2.06 shutdown the controller reported Off while fan feedback was still present. The raw temperature readings have no validated cold threshold. Interrupting cooldown can leave the stove without the fan control it needs.

## Is there room in the application?

That needs a separate check for each image. For example, the 2.71 update supplies 7,755 of 7,808 words. Of the 53 omitted addresses, **47 still contain programmed words** in the reconstructed 2.02 upgrade history and **38** in the factory 2.06 history. A gap in a file is no guarantee of spare space on the PIC. No patch location has been verified.

See [firmware versions](Firmware.md) and [what happens at reset](Memory-and-startup.md).

## Sources

- [Stock handler traces for all four versions](../docs/reverse-engineering/bootloader.md)
- [OMF-BL v1.0 limits and fan rundown](../firmware/openmaxfire/README.md)
- [Smaller experimental build](../research/bootloader/audit/README.md)
- [2.71 address coverage](../docs/reverse-engineering/firmware-2.71.md) and [reconstruction of both update histories](../tools/omf_images.py)

---

[All guides](Home.md)  /  **Bootloaders**  /  Previous • [Custom firmware](Custom-firmware.md)  /  [Back to the index](Home.md#browse-the-guides)
