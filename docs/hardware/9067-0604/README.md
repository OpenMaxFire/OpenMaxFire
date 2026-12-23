# Bixby MaxFire 115 main board · 9067-0604

**Checkpoint 01 · 23 December 2026 · Component placement**

This is the original Bixby board in the [Model 115, serial 5215](../stove-5215.md). The immediate goal is to identify the parts and trace the original circuits so repairs and a future one-to-one reconstruction can be checked against the physical board. The [OpenMaxFire controller design](../../../hardware/openmaxfire-controller/CURRENT_STATUS.md) is a separate project.

The current KiCad drawing locates 54 components and six mounting holes. There are no schematic wires or routed tracks yet. The placement is useful for locating parts, but it cannot establish which pads connect.

> **For identification and research.** This assembly contains mains circuits. The drawing is incomplete. Do not fabricate it, use it as wiring instructions or select replacement ratings from its provisional values. Follow the [safety guidance](../../../SAFETY.md). Leave mains and protective-earth work to a qualified technician.

![Component side of board 9067-0604 with J4 at left and J7 at right. J16 and X1 are estimates.](board-map.svg)

## Find a part or circuit

| If you want to… | Start here |
| --- | --- |
| Identify a plug or distinguish the two boards | [Main connectors J1–J18](connectors.md) · [Stove harness directory](../../../wiki/Connector-directory.md) |
| Identify a chip, its job or a substitute symbol | [Components and preliminary BOM](components.md) · [All sites](sites.csv) |
| Follow a signal through the PIC | [Signal paths and firmware checks](signals.md) · [Recorded path segments](traces.csv) |
| Compare the layout with a scan | [Geometry and KiCad checks](layout.md) · [Pad coordinates](pads.csv) · [Scan comparison](registration.csv) |
| Add a finding without losing earlier evidence | [Evidence log and next checks](record.md) · [Photo index](photo-index.csv) |

## Read the board from left to right

- **Power.** In this view J4, the fuse clips, transformer, large capacitors and regulator sit at the left. The fuse is marked **F3** on the real board. The project calls it **F1**.
- **Control.** The 40-pin socket is U3. The older [populated photo](../../../preservation/original/photos/serial-5215-bare-controller/j3-pic-component-side.jpg) identifies a PIC16F877A-I/P. The newer project photo shows the chip removed. The separate memory chip U2 sits above the socket.
- **Outputs.** The row of optically isolated drivers runs across the middle. U12 is a different part from its neighbors. Q1–Q10 share a metal mounting rail. A driver and a nearby triac still need a trace between them before assigning a load.
- **Harnesses.** J12–J15 sit along the lower edge. The large J11 switch connector and the J7 panel ribbon are on the right.
- **Sensors.** U21 sits between J17 and J18. J18 is the exhaust thermocouple. J17 has a partially traced circuit and an unknown purpose.

The earlier [portrait photographs](../bare-controller-photographs.md) put J7 at the top. Rotate that component view clockwise a quarter turn to match this map. The KiCad solder-side image is already mirrored. Square map markers denote KiCad pad 1. Match the physical orientation before relying on a pad number.

## What is established

The **observation** column in the inventory describes what can be seen. **CAD** records a choice in the project. A **reported measurement** comes from the owner's bench notes. A **firmware observation** describes code or emulation. A proposed link between two such observations stays open until there is evidence for the entire path.

The most consequential open items are the earth contact at MH1, the second amplifier and supply units for U21, the two missing sites J16 and X1, and the unplaced passive components. The [work list](record.md) keeps these separate from later library and silkscreen cleanup.
