# What plugs in where?

**Find the board first, then the J number.** On the large board J5 is the programming header. On the small board J5 serves a **120 V igniter**. A plug that fits can still be on the wrong circuit.

[Look up a part](#look-up-a-part) · [Main board J1–J18](Main-board.md) · [Auxiliary board J1–J7](Auxiliary-board.md) · [Panel and harnesses](Panel-and-harnesses.md) · [J3 and J5](J3-and-J5.md)

> Let the stove finish shutdown and cool, then unplug it before any access. Off leaves power inside. Keep the stove unplugged if a lead is loose or unidentified. Have a qualified technician check power circuits and damaged wiring. Refit covers before operation.

## Which board am I looking at?

![Inside Model 115 serial 5215. The main board is behind two knobs at left. The smaller upright board sits beside the black ribbed hose.](../preservation/original/photos/serial-5215-installed-controller/1000000400.jpg)

| What you see in the photo | Where to look |
| --- | --- |
| Large board behind the Exhaust Fan and Feed Rate knobs, with a wide ribbon rising from the top | [Main controller](Main-board.md) · [Installed close-up](../preservation/original/photos/serial-5215-installed-controller/1000000399.jpg) |
| Small upright board to its right, beside the black hose | [Auxiliary power and igniter board](Auxiliary-board.md) · [Close-up](../preservation/original/photos/serial-5215-installed-controller/1000000398.jpg) |
| Two knobs on a metal plate at left | Trim controls on **main J8** |
| Four buttons and eight lights on top of the stove, outside this view | [Control panel](Panel-and-harnesses.md) on **main J7** · [Front view](../preservation/original/photos/front-control-panel.jpg) |

These photos show a **Model 115, serial 5215, main board 9067-0604**. The smaller board’s revision is unreadable. The related drawing shows a different main board, **9067-0404**. [Check your model and board](Identify-your-stove.md) before comparing. A number on one board gives no pin order for another.

## Look up a part

Start with the part at the far end of the cable. The board pages give the pictured location, size and evidence behind each match. The table follows Model 115 manual Figure 37 unless marked otherwise.

| Part or cable | Board and connector | What it does |
| --- | --- | --- |
| Air compressor | [Main J14](Main-board.md) | Compressor power |
| Ash drawer or ash bin door | [Main J11](Panel-and-harnesses.md) | Drawer switch |
| Ash plate or burn drive | [Main J15](Main-board.md) · [Main J11](Panel-and-harnesses.md) | Motor on J15, limit switch on J11 |
| Computer or BixCheck cable | [Main J3](J3-and-J5.md) | Serial data, confirmed on 5215 |
| Convection fan or room blower | [Main J12](Main-board.md) | Fan and capacitor circuit |
| Exhaust fan | [Main J13](Main-board.md) · [Main J10](Panel-and-harnesses.md) | Motor on J13, speed feedback on J10 in the manual |
| Exhaust temperature or flame sensor | [Main J18](Main-board.md) | Exhaust thermocouple |
| Feed rate and exhaust fan knobs | [Main J8](Panel-and-harnesses.md) | Two trim controls |
| Feeder wheel | [Main J15](Main-board.md) · [Main J9](Main-board.md) | Motor on J15. J9 is the wheel sensor **on the 0404 drawing only** |
| Fire door | [Main J11](Panel-and-harnesses.md) | Door switch |
| Front panel ribbon | [Main J7](Panel-and-harnesses.md) | Buttons and lights |
| Fuel selector | [Main J11](Panel-and-harnesses.md) | Fuel A or B |
| Hopper snap switch | [Main J15](Main-board.md) | Hopper temperature safety circuit |
| Igniters | [Auxiliary J5 and J7](Auxiliary-board.md) | Two 120 V outputs |
| Power cord receptacle | [Auxiliary J6](Auxiliary-board.md) | Mains input |
| Power between boards | [Auxiliary J4](Auxiliary-board.md) to [main J4](Main-board.md) | Mains supply to main board |
| Programmer or PICkit | [Main J5](J3-and-J5.md) | Five-contact PIC programming header, traced on 5215 |
| Ribbon between boards | [Main J2](Panel-and-harnesses.md) to [auxiliary J3](Auxiliary-board.md) | Board communication |
| Thermostat | [Main J6](Panel-and-harnesses.md) | External thermostat contact |

**Still unsure?** Record the model, full board number, printed J label and where the cable goes. A wide photo of the whole board and a close-up showing the connector key and neighboring labels help resolve a mismatch. Leave unidentified contacts alone. Wire color and matching shells alone cannot settle it.

For a symptom, start with [flashing lights](Fault-lights.md) or [troubleshooting](Troubleshooting.md).

## Sources

[Model 115 manual, Figure 37, printed p. 31, PDF p. 33](../preservation/original/manuals/7346103.pdf#page=33) · [Installed photos](../docs/hardware/installed-controller-photographs.md) · [Bare board](../docs/hardware/bare-controller-photographs.md) · [9067-0404 drawing](../preservation/original/diagrams/maxfire-mother-board-pinout.jpg) · [Safety](../SAFETY.md)

---

[All guides](Home.md)  /  **Hardware**  /  Next • [Main board](Main-board.md)
