# Which MaxFire do I have?

**Use the appliance label for the stove and its serial number.** Bixby’s Model 115 manual puts the serial number on the left side of the hopper. Check with the stove off and cold. If the label only says MaxFire, use the original model paperwork or ask a dealer to identify it. A firmware number alone cannot distinguish a 110 from a 115.

## Why two serial numbers can both be right

| Record | What it identifies | Example from the project stove |
| --- | --- | --- |
| [Appliance nameplate](../preservation/original/photos/nameplate-serial-5215.png) | The heater itself | Serial **5215**, year **2005**. The owner identifies it as a 115. |
| [Board marking](../preservation/original/photos/serial-5215-bare-controller/component-side-full.jpg) | The installed controller design | **9067-0604** with a **PIC16F877A** processor |
| Controller memory | Information stored on the chip when read | Serial **2060** with firmware **2.02** in the original recording |

Keep both serials in your notes. The difference alone cannot tell us whether a board was changed or the stored information was reprogrammed.

## Choose the right family

- **110 or 115 with PIC16F877A** — OpenMaxFire recognizes [firmware](Firmware.md) 2.02, 2.06, 2.70 and 2.71. The older 9067-0404 diagram is useful for comparison. Check the [actual board revision](Main-board.md) before relying on a connector label.
- **120 or UBB** — The [archived 3.01 package](Archive.md) with BixCheck 6.1.00 covers a different controller, assembly 2051936 with PIC18F4620. Its files are incompatible with the 110/115 controller.

If the board label is hidden, use an existing service photo or have a technician record it. Leave the covers in place during operation.

## Sources

[Model 115 manual, printed p. 29](../preservation/original/manuals/7346103.pdf#page=31) · [Stove 5215 records](../docs/hardware/stove-5215.md) · [Board comparison](../docs/hardware/maxfire-motherboard-pinout.md) · [Controller families and 3.01 release notes](../docs/preservation/README.md)

---

[All guides](Home.md)  /  **The MaxFire**  /  Next • [Parts and airflow](Inside-the-stove.md)
