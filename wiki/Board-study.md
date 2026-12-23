# Inside the Bixby MaxFire 115 controller

**Look for PCB Part Number 9067-0604.** This map follows the original main board in stove 5215. The part number is along the lower edge in this view. The transformer is at the left and the long J7 panel connector is at the right.

[Find a plug](Main-board.md) · [What each chip does](../docs/hardware/9067-0604/components.md) · [Signal paths](../docs/hardware/9067-0604/signals.md) · [Research log](../docs/hardware/9067-0604/record.md)

![Main board 9067-0604. U3 is the large socket at the top. U21 is between J17 and J18 at the bottom.](../docs/hardware/9067-0604/board-map.svg)

Gold outlines show approximate positions for two sites still missing in KiCad. X1 is fitted. J16 was empty on the photographed board. The [original photograph](Main-board.md) is turned a quarter turn from this map.

> This is a parts locator. The schematic and electrical checks are incomplete. The board carries mains voltage. Let the stove shut down and cool, unplug it and leave power circuits to a qualified technician. Do not use the map to wire or build a controller.

## What am I looking at?

| Part | What it does |
| --- | --- |
| U3 and X1 | The PIC microcontroller runs the stove. The crystal marked 10.000 sets its clock. |
| U2 | A separate memory chip. U3 stores the settings that OpenMaxFire reads. U2's contents remain unknown. |
| U6, U7 and U19 | Logic chips that hold output states or select inputs. Individual connections are still being traced. |
| U8–U17 and Q1–Q10 | The row of small drivers and the larger switches on the metal rail. U12 is marked MOC3023. The adjacent white drivers carry a different identification. |
| U21 | A two-channel amplifier near the sensor connections. Its two paths are under investigation. |

## Which details are easy to miss?

- **J1 exists.** A close-up shows a small two-pin header beside J2. Its purpose is unknown.
- **J17 and J18 are separate.** The Flame Sensor label refers to J18, the exhaust thermocouple. J17 has a possible path into the amplifier. No hopper level input has been established.
- **MH1 has an earth symbol.** Its visible metal ring and copper need separate review. The current drawing treats it like the other mounting holes.
- **The fuse by J4 is labeled F3.** The drawing calls it F1. The [sources disagree about the rating](Auxiliary-board.md#why-the-fuse-ratings-differ-across-references).

[Follow the reconstruction](../docs/hardware/9067-0604/README.md) for the current placements, pin records, supporting evidence and work still open.

---

[All guides](Home.md)  /  **Hardware**  /  [Main board](Main-board.md)  /  [Auxiliary board](Auxiliary-board.md)
