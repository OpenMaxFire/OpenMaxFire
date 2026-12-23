# Components and preliminary bill of materials

[Board map](README.md) · [Connector inventory](connectors.md) · [Filterable site list](sites.csv)

The current design accounts for **54 electrical placements**. The count is 22 integrated circuits including the regulator, 10 triacs, 17 connector footprints, two large capacitors, one inductor, one transformer and one fuse-holder footprint. The fuse and its holder share one location. The six mounting holes are counted separately.

Use the fitted part marking first. The project uses substitute library symbols and generic headers where exact parts were unavailable. Their descriptions, datasheets and current ratings can survive a change to the displayed value.

## Control, memory and sensing

| Site | Qty | Identification | Function and evidence |
| --- | ---: | --- | --- |
| U2 | 1 | Microchip 24C02C /P | External serial EEPROM. Photo 34 shows the through-hole package. The symbol and value use the surface-mount suffix `-SN`. Retain the DIP-8 placement pending pin checks. Contents unknown. |
| U3 | 1 | PIC16F877A-I/P | Main controller in the earlier [board photo record](../bare-controller-photographs.md). The 40-pin socket is empty in the project image. The PIC holds the documented settings. |
| U4 | 1 | LM1815N | Sensor interface. The marking agrees with the project. Identify the input source by tracing it. The custom symbol types all 14 pins as passive. |
| U6, U7 | 2 | 74HC259N family | Addressable latches. Project value MM74HC259N, library symbol 74LS259. Verify the exact suffix and which outputs they drive. |
| U19 | 1 | 74HC251N family | Eight-input multiplexer. Project value MM74HC251N, library symbol 74LS251. The firmware scans multiple inputs. Trace the select and return lines to confirm U19's role. |
| U21 | 1 | LMC6462, marking BIN | Dual op-amp. The LMC6482 stand-in has three schematic units. Only A is placed. See the [pin table](signals.md). |
| VR3 | 1 | LM2574N-5.0 | Switching regulator marked for 5 V. Verify support components before describing the complete supply. |

**Two different memories matter here.** The service settings in formats 04, 05 and 07 use U3's internal 256-byte data EEPROM. The [firmware's EEPROM access](../../reverse-engineering/emulator-deep-pass.md#eeprom-correction-and-model) establishes this independently of U2. A normal settings backup says nothing about U2's bytes. There is no evidence yet for calling U2 a settings mirror, a calibration store or an unused device.

## Isolation and output switching

| Site | Qty | Part recorded | What to retain |
| --- | ---: | --- | --- |
| U1, U5 | 2 | 4N32 in CAD | Faint markings. Check both independently. The 4N25 symbol is a stand-in. |
| U18 | 1 | 4N32 | Photo 32 supports the value. The 4N25 symbol description still needs review. |
| U8–U11, U13–U17 | 9 | MOC3163 in CAD | White six-pin devices. Keep each position separate for individual marking checks. |
| U12 | 1 | MOC3023 | Photo 23 shows the different fifth driver. This is a random-phase part, unlike the zero-crossing MOC3163 family. The photo cannot tell us whether it was fitted originally. |
| U20 | 1 | MOC3163 | Photo 19 shows the part beside the empty J16 position. Its trace is discussed in the [signal notes](signals.md). |
| Q1–Q9 | 9 | BTA10-600B in CAD | Check markings individually, including terminal order and tab isolation. |
| Q10 | 1 | Q4025L6 in CAD | The assignment to this exact position remains provisional. U12's location alone cannot identify its corresponding triac. |

All ten triac symbols use **BTA16-600B**. Their inherited 16 A description is unsuitable as a specification for the fitted parts. The metal rail also does not establish a shared electrical node.

## Power and mechanical parts

| Site | Qty | Current record | What is open |
| --- | ---: | --- | --- |
| NL1 | 1 | ST-2-48 transformer, CAD | Verify label, lead arrangement and winding groups. The custom symbol itself calls pins 2 and 3 unverified. |
| L1 | 1 | PE-52627, CAD value 330 µH | Photo 37 supports the part marking. Check the inductance and support circuit independently. |
| C11, C14 | 2 | 3300 µF, 35 V in CAD | Verify each can's side printing, polarity, diameter and lead spacing. |
| F1 in CAD, F3 on board | 1 site | 5 × 20 mm holder, four solder pads | Two pads per clip. The CAD value is 4 A, 250 V. The [manual and related drawing disagree](../../../wiki/Auxiliary-board.md#why-the-fuse-ratings-differ-across-references) on current. Verify the exact assembly and fuse characteristics separately. |
| MH1–MH6 | 6 | 3.7 mm holes in CAD | Confirm diameter and center distances. MH1 has an additional visible electrical feature. |

## Missing from the current placements

- **X1** is fitted and marked `10.000` in the photos. Check its lead spacing, case attachment and paths toward U3 pins 13 and 14.
- **J16** has two physical solder sites and an outline. The photographed board has no connector body there. Preserve that distinction in any assembly list.
- **Small parts** still need an inventory. Start with R97–R102 around U21, C16 and C17 by X1, the indicator by J5 and J8, the supply diodes and capacitors, and the resistors and diodes along the output rail. Several other parts remain outside the 54 placements.

The [photo index](photo-index.csv) identifies the private source frames used for marking checks. A BOM exported from this snapshot is a progress record. Ordering parts requires verified markings, packages and electrical specifications.
