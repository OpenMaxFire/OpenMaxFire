# Auxiliary power and igniter board

**The narrow board beside the black ribbed hose serves the igniters and distributes power.** It has its own J numbers. **Auxiliary J5 is a 120 V igniter connection.** The programming header is on the [large main board](J3-and-J5.md).

[Whole stove interior](../preservation/original/photos/serial-5215-installed-controller/1000000400.jpg) · [Both boards together](../preservation/original/photos/serial-5215-installed-controller/1000000399.jpg) · [Find a part](Connector-directory.md)

> This page identifies assemblies only. Let the stove finish shutdown and cool, then unplug it before access. Leave mains wiring, fuse selection and electrical testing to a qualified technician.

![Small board on Model 115 serial 5215. The dark ribbon plugs into the left edge. The two pairs of white housings are below the black power components.](../preservation/original/photos/serial-5215-installed-controller/1000000398.jpg)

## Read the picture

The board’s own revision is unreadable in the preserved photos. **9067-0604 identifies the neighboring main board.** Picture directions below refer to this photo. Figure 37 is a schematic, so its left and right positions differ from the photo.

| Auxiliary | Where in the photo | What the records show |
| --- | --- | --- |
| J1 | Long exposed double row across the top | No cable shown. Purpose unknown |
| J2 | Small white header at upper right | No cable shown. Purpose unknown |
| J3 | Dark ribbon on the left edge, [label visible here](../preservation/original/photos/serial-5215-installed-controller/1000000399.jpg) | Main J2 communication link in Figure 37 |
| J4 | Upper of the two wider plugs at lower left | Power link to main J4 in Figure 37 |
| J5 | Upper of the two narrow plugs at lower right | Igniter in Figure 37. Related drawing labels it **left** |
| J6 | Lower wide plug, label obscured | Power cord receptacle in Figure 37. Physical position inferred from the related drawing |
| J7 | Lower narrow plug at right | Igniter in Figure 37. Related drawing labels it **right** |

The related drawing shows three positions on the wider power housings and two on each igniter housing. The installed plugs obscure the contacts in this stove. **Left and right igniter assignments come only from the related drawing.** Figure 37 calls both “Igniter.” No connector contact order has been established here.

## Why the fuse ratings differ across references

The [installed view](../preservation/original/photos/serial-5215-installed-controller/1000000397.jpg) shows the fuse area above the white plugs. The main board has a separate glass fuse next to its transformer and J4. The two drawings disagree.

| Reference | Main board | Auxiliary board |
| --- | --- | --- |
| Model 115 manual, Figure 37 | One 5 × 20 mm, 4 A | Two 5 × 20 mm, 6.3 A each |
| Drawing with 9067-0404 main board | F3, 6 A | F1 and F2, 6 A each |

The photos do not establish the correct replacement rating, voltage or speed for this particular assembly. Have a technician match the exact appliance and board documentation. Never increase a fuse rating to stop a fuse from blowing.

## Is this the same J number as on the big board?

| Label | Auxiliary board | [Main controller](Main-board.md) |
| --- | --- | --- |
| J3 | Board link | Computer port |
| J5 | Igniter | PIC programming |
| J6 | Power cord circuit | Thermostat |
| J7 | Igniter | Front panel |

If ignition is the problem, record the [flashing light pattern](Fault-lights.md) and follow [troubleshooting](Troubleshooting.md). A failed start alone cannot identify a bad igniter.

## Sources

[Installed photo record](../docs/hardware/installed-controller-photographs.md) · [Model 115 manual, Figure 37, printed p. 31](../preservation/original/manuals/7346103.pdf#page=33) · [Related 9067-0404 drawing](../preservation/original/diagrams/maxfire-mother-board-pinout.jpg) · [J5 identification warning](../docs/guides/j5-service-safety.md)

---

[All guides](Home.md)  /  **Hardware**  /  Previous • [Main board](Main-board.md)  /  Next • [Ribbons and switches](Panel-and-harnesses.md)
