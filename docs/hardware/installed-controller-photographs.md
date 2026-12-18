# Installed controller photographs: serial 5215

## Evidence identity

The eleven photos supplied on 2026-08-21 show the installed controller and
stove interior. The archive preserves the original JPEG bytes and filenames under
[`preservation/original/photos/serial-5215-installed-controller/`](../../preservation/original/photos/serial-5215-installed-controller/).
The files contain no recoverable camera, capture-time, orientation, or GPS
metadata, so the receipt date is not presented as the capture date.

| Original | Dimensions | Directly useful view |
| --- | ---: | --- |
| [`1000000390.jpg`](../../preservation/original/photos/serial-5215-installed-controller/1000000390.jpg) | 1536 x 1157 | Main PCB component side, low-voltage/control area, transformer, capacitors, and output devices |
| [`1000000391.jpg`](../../preservation/original/photos/serial-5215-installed-controller/1000000391.jpg) | 1536 x 1157 | Main PCB connector bank and legible `-0604` part-number suffix |
| [`1000000392.jpg`](../../preservation/original/photos/serial-5215-installed-controller/1000000392.jpg) | 1536 x 1157 | Installed harness around J16/J17 and the auxiliary output board |
| [`1000000393.jpg`](../../preservation/original/photos/serial-5215-installed-controller/1000000393.jpg) | 1157 x 1536 | Installed main-board power/output section and harness routing |
| [`1000000394.jpg`](../../preservation/original/photos/serial-5215-installed-controller/1000000394.jpg) | 1157 x 1536 | Closest unobstructed view of the main-board J3 connector and nearby components |
| [`1000000395.jpg`](../../preservation/original/photos/serial-5215-installed-controller/1000000395.jpg) | 1536 x 1157 | Wider J16/J17 harness routing and board copyright marking |
| [`1000000396.jpg`](../../preservation/original/photos/serial-5215-installed-controller/1000000396.jpg) | 1157 x 1536 | Main-board J3, J7 ribbon cable, controller area, and board stack |
| [`1000000397.jpg`](../../preservation/original/photos/serial-5215-installed-controller/1000000397.jpg) | 1536 x 1157 | Harness displaced enough to expose J15/J16/J17 and fuse/output-board details |
| [`1000000398.jpg`](../../preservation/original/photos/serial-5215-installed-controller/1000000398.jpg) | 1157 x 1536 | Auxiliary igniter/output PCB, its connector designators, and adjacent ducting |
| [`1000000399.jpg`](../../preservation/original/photos/serial-5215-installed-controller/1000000399.jpg) | 1157 x 1536 | Installed controller/auxiliary-board stack and wiring overview |
| [`1000000400.jpg`](../../preservation/original/photos/serial-5215-installed-controller/1000000400.jpg) | 1157 x 1536 | Wide stove-interior view showing controller placement, motors, ducts, and harness routing |

## Direct observations

- `1000000391.jpg` makes the installed PCB's `-0604` part-number suffix legible.
  The installed connectors obscure the preceding characters. The visible
  suffix strongly supports the reported part number `9067-0604`, but the
  full number isn't visible here.
- `1000000392.jpg` and `1000000395.jpg` visibly carry `Copyright (C) 2002, 2003
  Bixby Energy Systems` on the installed board.
- `1000000394.jpg` resolves the main-board J3 housing and all four contacts. Its
  black, single-row, four-contact form and edge location agree with the vendor
  release notes and the related `9067-0404` diagram.
- `1000000394.jpg` also makes the nearby `LM1815N` package marking readable.
  Its electrical relationship to J3 or any sensor path has **not** been traced;
  proximity alone is not a net-level conclusion.
- The images document the installed component side and harness positions, but
  not the solder side, connector continuity, trace routing under components, or
  oscillator marking.

Those earlier limits are addressed by the separately preserved
[bare-controller photograph set](bare-controller-photographs.md), which exposes
both sides, the complete `9067-0604` marking, and the `10.000` oscillator.

The auxiliary output PCB also has its own `J3` designator. References to the
computer/service port in OpenMaxFire mean the black four-contact **main-board
J3** shown in `1000000394.jpg`, not the auxiliary-board connector visible in
`1000000398.jpg`.

## Limits and safety

These photographs establish physical identity and placement only. They do not
identify J3 ground, TX, RX, supply, signaling voltage, polarity, isolation, or
pin order. Wire color is not a substitute for continuity testing. The stove
contains exposed 120 V AC circuits; power must be disconnected before access,
and the side panel must be installed for operation as required by the appliance
warning label.
