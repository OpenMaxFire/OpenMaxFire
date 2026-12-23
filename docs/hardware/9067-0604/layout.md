# Physical layout and KiCad checks

[Board map](README.md) · [All pad coordinates](pads.csv) · [Alignment results](registration.csv)

**Keep the current placement as the starting point.** The photo and scan comparisons support the overall arrangement. Check mechanical dimensions on the real board before adjusting any footprint.

## Coordinate system

| Property | KiCad 10 checkpoint |
| --- | --- |
| Edge.Cuts | Rectangle from (19.0, 28.9) to (278.0, 161.1) mm |
| Width × height | 259.0 × 132.2 mm in CAD |
| Thickness and copper layers | 1.6 mm and two layers in the file. Physical stackup unverified. |
| Component view | J4 at left, J7 at right. X increases right, Y increases down. |
| User.3 | Component image, 3188 × 1627 pixels |
| User.1 | Already mirrored solder image, 3909 × 1995 pixels |
| Positions | 356 component pads plus six non-plated holes in the file |
| Electrical progress | Zero schematic wires, PCB tracks, vias or zones. Automatic unconnected net names carry no physical evidence. |

Coordinates in the [site table](sites.csv) are the arithmetic mean of the footprint's pad centers, including both holes per fuse clip. The [pad table](pads.csv) uses absolute KiCad millimeters. Subtract 19.0 from X and 28.9 from Y for distances measured from the outline's upper-left corner. X1 and J16 are estimates excluded from pad totals.

## Mounting positions

The original board legends supply the names. KiCad still uses `REF**` for each mount. The oldest scan used temporary names in a different orientation.

| Original legend | KiCad X (mm) | KiCad Y (mm) | Scan 02 local name |
| --- | ---: | ---: | --- |
| MH1 | 23.73 | 33.81 | MH5 |
| MH2 | 150.55 | 34.23 | MH6 |
| MH3 | 272.79 | 33.91 | MH1 |
| MH4 | 23.84 | 156.08 | MH4 |
| MH5 | 122.94 | 155.88 | MH3 |
| MH6 | 273.05 | 156.32 | MH2 |

**MH1 requires electrical review.** The component photo shows an earth symbol, an exposed ring and two visible copper paths. The solder-side photo also shows a ring. The model currently gives all six positions identical 3.7 mm non-plated holes. Verify the contact surfaces, barrel, hardware and protective-earth path before deciding how to reproduce MH1. A photograph cannot settle plating or continuity.

## How the comparison was made

The initial scan study used a 1344 × 1848 view, estimated corners and nominal 2.54 mm pitch. Its 131.6 × 258.3 mm portrait rectangle was approximate. It also contained 23 partial underside lines as drawing guides. Those fragments are excluded from routed-copper counts.

The six mounting centers were matched by physical legend. A least-squares affine transform put the earlier scan into the KiCad view. The comparison used 37 additional chip and connector centers, excluding all six fit points. Distance is the square root of the sum of squared X and Y differences.

- Median center difference was **0.29 mm**. The largest was **0.57 mm at J9**.
- J17 and J10 followed at about 0.52 and 0.50 mm. Check those three sites first.
- A center can match when a part is rotated 180 degrees. Verify pad 1, row direction and keying independently.
- The fit absorbs scale and skew. It cannot certify absolute board size, hole diameter or mechanical tolerances.

## What KiCad reported

KiCad CLI 10.0.9 checked a copy of the submitted project. The original project, board and schematic hashes stayed unchanged.

| Check | Result and interpretation |
| --- | --- |
| Schematic association | All 54 placed references link by symbol UUID and agree on displayed value. |
| Schematic units | U21 B and C absent. Five footprint pads lack placed pin definitions. The pad table marks their proposed functions from the cached symbol. |
| Parity | 17 findings. Six extra board-only mounts and five duplicate-name findings come from `REF**`. The other six are footprint ID differences. |
| Footprint links | F1, J4, J11, J13, J14 and J15 use bare names in the schematic and qualified names on the PCB. Base names agree. Check the library prefix before synchronization. |
| Custom footprints | All 18 placements with local footprint files agree on pad numbers, centers and drills. L1 pad 2 is rectangular on the board and circular in the library. |
| ERC | 322 unconnected pins, 45 undriven inputs and 15 undriven supply pins during placement. U21 also reports missing units, input and supply. |
| PCB connectivity | Two unconnected pairs are the duplicated pads of the two fuse clips. This count only covers connections KiCad already knows about. |
| Silk | Nine overlaps involving C14 and C11, four text-to-pad conflicts at J4, J11, J14 and C11, two edge warnings at mounts. |

The schematic references U4 through `OpenMaxFire:LM1815N_NOPB`, while the project table lists the symbol under `LM1815N_NOPB`. Check it in a clean profile. Four referenced STEP models are missing for J4, J11, J13, J14 and J15. Several aliases share the Models directory. Library availability warnings from the isolated checker do not by themselves establish a bad footprint.

## Repeat on the next snapshot

On a copy of the project, run these checks from its directory with KiCad 10. Record the version, reviewed source hashes, counts and newly resolved items in the [evidence log](record.md).

~~~sh
kicad-cli version
kicad-cli sch erc --format json --output erc.json PCB.kicad_sch
kicad-cli pcb drc --schematic-parity --format json --output parity.json PCB.kicad_pcb
~~~

Compare the embedded footprints with the saved library before refreshing. Keep the original images aligned while reviewing changes. A clean rule check can only test the connections, geometry and rules actually present in the design.
