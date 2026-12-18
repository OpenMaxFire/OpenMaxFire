# What do these terms mean?

## At the stove

| Term | Plain meaning |
| --- | --- |
| Ash dump / burn drive | A mechanism that moves ash out of the burn area. A limit switch tells the controller about its position. |
| Convection fan | Moves warmed air into the room. The exhaust fan moves combustion gases toward the vent. |
| Feedback | Evidence that something happened, such as pulses from a turning fan. A command alone cannot supply it. |
| J number | A connector label on one circuit board. A different board can reuse the same number for something else. |
| PCB | Printed circuit board. Use the full board number and revision when looking up a plug. |
| Thermocouple | The exhaust temperature sensor. A raw reading in firmware units is not necessarily a temperature in degrees. |
| Trim | A fine adjustment such as the feed or exhaust control. It is distinct from the selected heat level. |

## In the software

| Term | Plain meaning |
| --- | --- |
| Application firmware | The program on the stove’s chip that manages daily operation. |
| Bootloader | A small program that runs first and can accept updates. The [OpenMaxFire Bootloader (OMF-BL v1.0)](OMF1.md) is an experimental replacement that waits for a new copy if the update was interrupted. |
| Checksum / CRC | Calculations that help detect changed data. A match alone cannot identify the correct stove or settings. |
| EEPROM | Memory that retains the settings and identity after power is removed. The format determines what each byte means. |
| Flash | Program memory. As a verb, to write a program into that memory. |
| HEX file | A text file that records bytes and addresses. Different files can contain different parts of the chip. |
| ICSP / PICkit | In-circuit serial programming and a family of external PIC programmers. A different interface from normal stove communication. |
| [OMF-CFW v1.0](Custom-firmware.md) | Planned OpenMaxFire custom firmware for running the stove. No release is available. |
| Profile | The known combination of firmware, build and layout used to interpret a controller. |
| Register | A numbered place where the service software can ask for a value or send an instruction. |
| Telemetry | Readings the controller sends over time, such as a fan speed or operating state. |
| UART / baud | A serial communication interface and its signaling speed. Both ends have to agree. |

[Find a plug](Connector-directory.md) · [Read the first messages](Serial-protocol.md) · [See the memory map](Memory-and-startup.md)

---

[All guides](Home.md)  /  **Research and records**  /  Previous • [Help fill gaps](Contribute.md)  /  [Back to the index](Home.md#browse-the-guides)
