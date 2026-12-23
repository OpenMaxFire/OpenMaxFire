# Main controller connector map

**The large board behind the trim knobs runs the stove.** This is the **9067-0604** from Model 115 serial 5215. Find the part number along the lower right edge. The long black chip at left is U3, a 40-pin PIC16F877A-I/P. The silver component beside it reads 10.000.

[Start from a part](Connector-directory.md) · [Component map and tracing progress](Board-study.md) · [Smaller board](Auxiliary-board.md) · [Installed view](../preservation/original/photos/serial-5215-installed-controller/1000000399.jpg) · [Other angle](../preservation/original/photos/serial-5215-bare-controller/component-side-alternate.jpg) · [Back of board](../preservation/original/photos/serial-5215-bare-controller/solder-side-full.jpg)

> Use the component side shown below. The back view reverses the layout. The board carries 120 V. Let shutdown finish, let the stove cool and unplug it before access. Power connections here are for identification only.

![9067-0604 component side. J7 is across the top, J3 at upper left, J11 at upper right, J5 and J8 beside the red light and the transformer at bottom left.](../preservation/original/photos/serial-5215-bare-controller/component-side-full.jpg)

## Find it in the picture

| Photo area | In picture order |
| --- | --- |
| Top edge and upper left | Long white **J7**, black **J3** below it at the left edge |
| Above the silver oscillator | Small white **J10**, then exposed **J9** just below |
| Left edge beside the big chip | Black **J2** |
| Across the middle | White **J5**, red light, white **J8**. **J6** sits below |
| Upper right | Large **J11**, tiny **J18** to its right |
| Right edge going down | **J17**, empty **J16** outline, **J15**, **J14**, **J13**, **J12** |
| Bottom left | **J4** beside the glass fuse |

## Look up a number

The **Positions** column counts visible housing cavities or board pads. Some cavities are empty. A drawing can show fewer wires than the housing holds. **Manual** means Model 115 Figure 37. The last column is a comparison with the separate 9067-0404 drawing. A shared name does not establish identical wiring.

| Main | Positions on 0604 | Function and evidence | 0404 drawing |
| --- | ---: | --- | --- |
| J1 | 2 | Small black header beside J2, identified in the [later photo review](../docs/hardware/9067-0604/connectors.md). Purpose unknown | Unassigned |
| J2 | 16 | Ribbon to auxiliary J3, manual | Communication cable |
| [J3](J3-and-J5.md) | 4 | Serial service port, confirmed by [photo](../preservation/original/photos/serial-5215-installed-controller/1000000394.jpg) and live traffic | Computer port |
| J4 | 3 | Power from auxiliary J4, manual | 120 V input |
| [J5](J3-and-J5.md) | 5 | PIC programming header, based on continuity checks and bench notes | Function unlabeled |
| [J6](Panel-and-harnesses.md) | 2 | External thermostat, manual and board marking | Thermostat |
| [J7](Panel-and-harnesses.md) | 14 | Front panel buttons and lights, manual and [installed ribbon](../preservation/original/photos/serial-5215-installed-controller/1000000396.jpg) | Control panel |
| [J8](Panel-and-harnesses.md) | 4 | Exhaust and feed trim knobs, manual | Both trims shown |
| J9 | 3 | Exposed contacts below J10. Function on this board unconfirmed, absent from Figure 37 | Feeder wheel sensor |
| J10 | 3 | Exhaust fan speed sensor in manual. Individual contacts unconfirmed | Exhaust fan sensor |
| [J11](Panel-and-harnesses.md) | 15 | Fuel, ash drawer, fire door and burner limit switches, manual and [installed harness](../preservation/original/photos/serial-5215-installed-controller/1000000399.jpg) | Four switch pairs |
| J12 | 6 | Convection fan and capacitor circuit, manual. Lowest housing partly covers the label | Convection fan |
| J13 | 2 | Exhaust fan motor, manual and board marking | Exhaust fan |
| J14 | 3 | Air compressor, manual. Board reads **SAC** | Air compressor |
| J15 | 12 | Feeder motor, burner motor and hopper temperature switch, manual. Board reads **HV I/O** | Feeder wheel, burn drive and hopper snap |
| J16 | 2 pads | [Unpopulated footprint](../preservation/original/photos/serial-5215-bare-controller/component-side-alternate.jpg), purpose unknown | Unassigned |
| J17 | 2 | [Small header above J16](../preservation/original/photos/serial-5215-installed-controller/1000000397.jpg), [possible path to U21](../docs/hardware/9067-0604/signals.md), purpose unknown | Unassigned |
| J18 | 2 | Exhaust temperature thermocouple, manual. Board reads **Flame Sensor** | Thermocouple |

## What can be confused?

- **Fan power and feedback.** A spinning exhaust fan tells you the motor can turn. It cannot tell you whether speed pulses reach the controller. For a fan warning see [fault lights](Fault-lights.md) and [signal readings](Signals.md).
- **J9 and J10.** The [installed photo](../preservation/original/photos/serial-5215-installed-controller/1000000399.jpg) shows a plug at J10 and exposed contacts at J9. The manual draws two speed-sensor wires. Neither the wire count nor physical proximity proves the destinations on the 0604. A documented end-to-end trace would settle them.
- **J11 and J15.** The burner limit switch belongs to the switch harness at J11. The hopper temperature safety switch belongs to the power harness at J15. Do not bridge either switch.
- **An empty location.** J16 lacks a fitted housing even in the [bare photo](../preservation/original/photos/serial-5215-bare-controller/component-side-full.jpg). An empty footprint alone is no evidence of a missing cable.

For the conflicting fuse ratings, see [the auxiliary board comparison](Auxiliary-board.md).

## Sources

[Controller identity](../docs/hardware/stove-5215.md) · [Bare-board photo record](../docs/hardware/bare-controller-photographs.md) · [Installed photos](../docs/hardware/installed-controller-photographs.md) · [Model 115 manual, Figure 37, printed p. 31](../preservation/original/manuals/7346103.pdf#page=33) · [Related 9067-0404 drawing](../preservation/original/diagrams/maxfire-mother-board-pinout.jpg) · [J3 evidence](../docs/hardware/j3-interface.md) · [J5 tracing](../docs/hardware/j5-continuity-evidence.md)

---

[All guides](Home.md)  /  **Hardware**  /  Previous • [What plugs in where?](Connector-directory.md)  /  Next • [Auxiliary board](Auxiliary-board.md)
