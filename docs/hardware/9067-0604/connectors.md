# Main controller connectors J1–J18

[Board map](README.md) · [Photographic guide](../../../wiki/Main-board.md) · [Auxiliary board](../../../wiki/Auxiliary-board.md)

This index covers the **9067-0604 main board** in the MaxFire 115. Face the components with J4 at left and J7 at right. The original [Model 115 manual, Figure 37](../../../preservation/original/manuals/7346103.pdf#page=33) is on printed page 31. Its harness functions and the photographed positions answer different questions. A housing can have fewer wires than holes.

> **Identify the board before the connector.** Main J3 is serial service. Auxiliary J3 takes the inter-board ribbon. Main J5 is a five-contact programming header. Auxiliary J5 carries 120 V to an igniter. Leave an unidentified connector disconnected until the circuit has been verified.

## What each position does

| Main | Positions | Role and evidence | KiCad choice |
| --- | ---: | --- | --- |
| J1 | 2 | Black two-pin header near J2, legible in close-up 35. Purpose and normal jumper state open. | 1 × 2 |
| J2 | 16 | Inter-board ribbon to auxiliary J3, Figure 37. | 2 × 8 |
| J3 | 4 | Computer service port. Continuity and live serial traffic support the signal pair. | 1 × 4 |
| J4 | 3 | Power from auxiliary J4, Figure 37. No loose-cable polarity is established here. | 350789-1 |
| J5 | 5 | PIC programming and recovery. See the continuity record below. | 1 × 5 |
| J6 | 2 | External thermostat, verified by legend and Figure 37. | 1 × 2 |
| J7 | 14 | Front-panel buttons and lamps, Figure 37 and installed ribbon. | 1 × 14 |
| J8 | 4 | Exhaust and feed trim knobs, Figure 37. | 1 × 4 |
| J9 | 3 | Exposed positions. The separate 9067-0404 drawing calls J9 a feeder sensor. Figure 37 omits it. The function on 0604 remains open. | 1 × 3 |
| J10 | 3 | Exhaust fan speed feedback in Figure 37. Individual pin destinations remain open. | 1 × 3 |
| J11 | 15 | Fuel selector, ash drawer, fire door and burner limit switches. Marked LV. | 350714-1 |
| J12 | 6 | Circulation or convection fan and capacitor, Figure 37. | 350711-1, right-hand pin 1 |
| J13 | 2 | Exhaust fan motor, board legend and Figure 37. | 350786-1 |
| J14 | 3 | SAC on the board, air compressor in Figure 37. | 350789-1 |
| J15 | 12 | HV I/O. Feeder and burner motors plus the hopper temperature switch. | 350713-1 |
| J16 | 2 pads | Empty housing outline near U20. Treat as possible mains circuitry. Intended load unknown. | Absent |
| J17 | 2 | Fitted header near U21. Owner tracing suggests a path through R99. Intended sensor and range unknown. | 1 × 2 |
| J18 | 2 | Marked Flame Sensor. Figure 37 identifies the exhaust thermocouple. Red is above Yellow in this view. | 1 × 2 |

The **17 modeled connectors have 98 pad positions**. Generic 2.54 mm headers only describe a drilling pattern. Verify latch, housing key, wire exit, clearance and numbering on the mating face. The TE part numbers are CAD choices. On this board the visible triangle at J12 is at the upper right. Turning the board over reverses the apparent order.

## Service contacts on the photographed board

The square pad identifies pin 1. The sides below refer to the [landscape map](board-map.svg). Contact descriptions summarize the [J3 evidence](../j3-interface.md) and [J5 continuity record](../j5-continuity-evidence.md).

| Main contact | Observed destination or function |
| --- | --- |
| J3.1, left | Stove receive path toward U3.26, RC7/RX |
| J3.2 | Stove transmit path toward U3.25, RC6/TX |
| J3.3 | About 100 Ω toward the PIC supply. The later bench record reports 4.95 V relative to J3.4. Available current remains unqualified. Leave adapter VCC disconnected. |
| J3.4, right | Signal common |
| J5.1, top | U3.1, MCLR/VPP |
| J5.2 | U3.11 and U3.32, VDD |
| J5.3 | U3.12 and U3.31, VSS |
| J5.4 | U3.40, RB7/PGD |
| J5.5, bottom | U3.39, RB6/PGC |

The J3 signal pair includes nearby passive components. A functional path can include series components, so retain the individual segments when drawing the schematic. The [later programming results](../../app/pass-two-20261220.md) describe one bench setup. Keep signal common, protective earth and mains neutral separately identified.

## Three distinctions that matter

- The hopper switch at J15 is a **temperature safety device**. It provides no evidence of pellet level sensing.
- J13 powers the exhaust fan. J10 is the feedback connector identified by the manual.
- The [related 0404 drawing](../maxfire-motherboard-pinout.md) is a comparison source. A matching J number alone cannot transfer a pin assignment to this board.
