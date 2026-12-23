# Evidence log and next checks

[Board study](README.md) · [Placement data](sites.csv) · [Path register](traces.csv) · [Photo index](photo-index.csv)

## Checkpoint 01 · 23 December 2026

The starting point is the owner's KiCad 10 placement of the 9067-0604 controller, the earlier underside scan, 41 additional photographs, reported continuity observations and the project's [original evidence](../stove-5215.md). This pass reviewed existing inputs and replayed startup in software. It added no physical measurements or changes to the board.

| Evidence | What changed in this record |
| --- | --- |
| Markings | Close-up 35 identifies J1. Frames 18, 19, 23 and 34 identify the fuse legend F3, empty J16, U12 exception and U2 package respectively. |
| Controller identity | The earlier photos show the fitted PIC. The project image shows the socket empty. These observations describe different stages of the same investigation. |
| Earlier scan | Six mounting centers now use physical MH names. The fit covers another 37 centers. The partial drawing guides remain separate from electrical evidence. |
| Owner reports | The final trace description supersedes the early interpretation of a direct J17-to-PIC connection. R99 and R100 remain separate components. The last U21.7 to U3.3 and U21.8 to U3.11 readings are preserved as reported. |
| Conflicting measurements | A reading near 1.44 kΩ between PIC pins 2 and 3 drifted. Earlier readings through the network also changed with meter range. None establishes a direct short or a resistor value. |
| Firmware | Startup was replayed for 2.02, 2.06, 2.70 and 2.71. The [ADC record](signals.md) distinguishes setup writes from sensor readings. |
| Release boundary | No complete schematic, production BOM, verified replacement board or approved expansion input exists at this checkpoint. |

## Work in order

| Priority | Area | Evidence that closes the question |
| --- | --- | --- |
| 1 | Original geometry | Measured outline, hole sizes, MH1 construction, mounting distances, socket pitch and orientation. Record any difference from the fitted image. |
| 2 | Identity and symbols | Reconcile F1/F3, U2 package, U21 units and the missing J16 and X1 sites. Confirm every stand-in pin number before syncing the schematic. |
| 3 | Analog section | Document R97–R102, J17, J18 and U21 pin by pin. Account for the bias paths, both output routes and both supply pins. |
| 4 | CPU and memory | Verify X1 and its capacitors, reset components, J3/J5 networks, U2 bus endpoints, U3.8 and every unassigned PIC pin. |
| 5 | User inputs | Trace J1, J2, J6–J11, U4, U6, U7 and U19. Preserve the J9 discrepancy until both physical endpoints are established. |
| 6 | Power and outputs | Document the transformer, supply, protection, isolation boundaries and each driver-to-load path. Verify the individual triacs, U12, U20 and J16. Require qualified review of the mains and earth circuitry. |
| 7 | Reconciliation | Compare a schematic-derived netlist with independently recorded paths. Check both board faces, component clearances, missing parts and new rule findings before considering any fabrication review. |

## How to add a finding

1. Record the PCB number, date, device state and view. Assign a photo or record ID. Use a component and physical pin for each endpoint.
2. Keep **observed**, **reported**, **inferred** and **unknown** separate. A visible line, a meter reading and an emulator event establish different things.
3. For an unpowered measurement, note which cables and chips were present, meter mode, units, shorted-probe reading and observed range. Record OL and unstable readings explicitly. A path through a resistor, diode or populated IC is different from uninterrupted copper.
4. Give each new path a permanent ID. Preserve its previous evidence when updating it. Use the next dated entry to explain what changed and why.
5. Update the public-facing [board guide](../../../wiki/Board-study.md) only when the conclusion changes. Keep raw private photographs and working CAD separate from reader documentation.

Suggested entry for the next pass

~~~text
Date / board / checkpoint
Site and physical endpoints
Evidence ID and view
Observation and conditions
Interpretation and remaining uncertainty
Affected rows, previous interpretation and reason for change
~~~

## Source fingerprints

The original archive and source files were kept unchanged. Hashes identify the reviewed snapshot even if a later upload reuses the same filename.

| File | SHA-256 |
| --- | --- |
| PCB.zip | `0d58bfa5a9680118fc45337bd0cf1f0246a4fe9dc16bbbfd6504f3e74e52a515` |
| PCB.kicad_pcb | `65fcfd31b12555010fc8c49e496f7c81505fbd1628f2eb1971e72fdabe382c65` |
| PCB.kicad_sch | `6f52fdc3e35d5f37a6ae9045a16ce88b7d79b64d33085daf5f2117e02cf1cca1` |
| PCB.kicad_pro | `04bb206bc90c26a95e9417315e7cdd91242539850d107aa616f831da342f22b9` |

The [frame index](photo-index.csv) uses the zero-based intake order and SHA-256 of each cited original. Private access links and image metadata are excluded. The earlier portrait photographs remain in the [project photo record](../bare-controller-photographs.md).
