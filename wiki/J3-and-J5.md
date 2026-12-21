# Is this J3 or J5?

**On the 9067-0604 main board, the black four-contact socket at the upper left is J3 for serial communication. The white five-contact header beside the red light is J5 for PIC programming.** A programmer is unnecessary for ordinary monitoring.

> **The smaller [auxiliary board](Auxiliary-board.md) repeats both numbers.** Its J3 carries the ribbon between boards. Its J5 serves a **120 V igniter**. Never attach a computer cable or programmer there. Let shutdown finish, cool and unplug before access.

> **Modifications are at your own risk.** To the extent permitted by law, OpenMaxFire is not responsible or liable for stove damage, a bricked controller, malfunctions, fire, injury or property damage caused by tampering or modifications. [Read the safety guidance](../SAFETY.md).

| What you want to identify | Where to look |
| --- | --- |
| BixCheck or OpenMaxFire service connection | [Main J3 close-up](../preservation/original/photos/serial-5215-installed-controller/1000000394.jpg), behind the trim knobs |
| PICkit connection | [Main board, component side](../preservation/original/photos/serial-5215-bare-controller/component-side-full.jpg), below the long U3 chip and left of the red light. The four-position socket on the other side of that light is J8. |
| Two matching labels on the wrong board | [Auxiliary J3 and J5](../preservation/original/photos/serial-5215-installed-controller/1000000398.jpg), near the ribbed hose |

![Installed main J3 at the edge of the 9067-0604 controller with all four contacts visible.](../preservation/original/photos/serial-5215-installed-controller/1000000394.jpg)

## What has actually worked?

- **Main J3.** The computer and stove exchanged data at 9,600 baud on 2.02. The [isolated cable](Project-hardware.md) also read identity, monitoring data and settings from 2.06. A [bootloader](Bootloaders.md) reply confirms entry. A [December study](Bench-results.md) verified three stock J3 transfers with independent J5 readback and restart on one unloaded spare.
- **Main J5.** Earlier records document continuity checks. An undated bench report describes a successful **read, write and verification** with a PICkit 3 on one board. No programmer logs or independent repeat are available for that session. The **unused gray lead** has no confirmed function. Do not assign it a contact by color.

See [bench results](Bench-results.md) for the saved captures and the limits of the later report.

## Contact reference for the photographed board

Both headers use a **square PCB pad for contact 1**. A [solder-side view](../preservation/original/photos/serial-5215-bare-controller/solder-side-full.jpg) is mirrored. Never infer numbering from left or right on a cable photo. These are board signal names for serial 5215 only. They give no supply or programming procedure.

### Main J3 · serial

| Contact | Function from the stove’s perspective | Evidence |
| --- | --- | --- |
| 1 | RX, data into stove | Traced toward PIC pin 26, RC7. Live traffic |
| 2 | TX, data from stove | Traced toward PIC pin 25, RC6. Live traffic |
| 3 | Controller supply through approximately 100 Ω | One measurement showed 4.95 V relative to contact 4. Available current unknown |
| 4 | Signal ground | Traced reference for the serial interface |

A PC RS-232 port uses different electrical levels. Do not connect it directly, attach adapter VCC to J3 or use J3 to power the controller.

### Main J5 · in-circuit serial programming

| Contact | Function | Owner-traced PIC16F877A pins |
| --- | --- | --- |
| 1 | MCLR / VPP, reset and programming voltage | 1 |
| 2 | VDD, controller supply reference | 11 and 32 |
| 3 | VSS, controller ground | 12 and 31 |
| 4 | PGD, programming data | 40, RB7 |
| 5 | PGC, programming clock | 39, RB6 |

There is no sixth contact on this J5. The trace record does not establish a safe way to power an assembled stove from a programmer. If the part number, contact count or orientation differs, stop and obtain matching photos of the board marking and both sides of the connector.

## Sources

[Main board photo record](../docs/hardware/bare-controller-photographs.md) · [J3 evidence](../docs/hardware/j3-interface.md) · [Isolated serial test](../research/live/2026-09-09-isolated-cable/README.md) · [J5 continuity record](../docs/hardware/j5-continuity-evidence.md) · [J5 safety and evidence limits](../docs/guides/j5-service-safety.md) · [Model 115 manual, Figure 37](../preservation/original/manuals/7346103.pdf#page=33)

---

[All guides](Home.md)  /  **Hardware**  /  Previous • [Ribbons and switches](Panel-and-harnesses.md)  /  [Back to the index](Home.md#browse-the-guides)
