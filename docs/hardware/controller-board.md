# Controller-board notes

## Original PCB reconstruction

The [9067-0604 study](9067-0604/README.md) records the photographed
components, KiCad placement and owner measurements. The [signal notes](9067-0604/signals.md)
distinguish PIC behavior from physical connector assignments.

## Confirmed from firmware

Firmware metadata and valid code disassembly identify the controller as a Microchip PIC16F877A.

Startup TRIS configuration makes these pins inputs:

- RA0-RA5
- RB0, RB4, RB6, and RB7
- RD0, RD1, RD3, and RD4
- RE0 and RE1

RB1 and RB5 are outputs even though CR03 reports their states.

All four recovered applications establish two RD3 multiplexer banks. RD2
selects the active-low four-button bank, while RD7 selects an active-high
three-input external-switch bank; RD6:RD5 select the individual input in each
bank. The results are exposed as CR01 and CR02 bits 0-2. Firmware 2.02 uses
bank-0 RAM staging (`0x51`→`0x52` for buttons and `0x50` for external
inputs); later versions use bank-1 `0x52`→`0x53` and `0x51`. See the
[multiplexer cross-reference](maxfire-motherboard-pinout.md).

Two additional sensor paths occur in all four applications:

- RA4/T0CKI counts exhaust-sensor falling edges in TMR0. The firmware
  latches that count to RAM `0x34`, which is returned as `CR05`.
- RD0 detects a high-then-low feeder-wheel sensor cycle while RB1 is active.
  The elapsed RB0-interrupt count is latched and scaled into `CR07`; 2.02
  shifts once during the latch before the common four-bit protocol scaling,
  while later versions copy the count directly. The instantaneous RD0 state
  is also exposed as `CR02.4`.

Figure 37 assigns exhaust speed feedback to J10. The J9 feeder-wheel
label comes from the 9067-0404 drawing. End-to-end traces on the 0604
are still needed for both [physical paths](9067-0604/connectors.md).

The exact instruction PCs and transforms are in the
[register map](../protocol/register-map.md). The RB0 interrupt is the
phase-control timebase and is strongly consistent with AC zero crossing, but
that physical role and the resulting CR05/CR07 engineering units remain
unmeasured.

## Board identification

The [installed photographs](installed-controller-photographs.md) show the
controller in stove 5215, the harness, auxiliary board and four-contact J3.
The [bare-board photographs](bare-controller-photographs.md) confirm the
full `9067-0604` marking, both PCB sides, U3 and the `10.000` oscillator.
The owner report lists December 2005 as the manufacture date and `12/15`
as the assembly mark.

The [9067-0404 diagram](maxfire-motherboard-pinout.md) provides family
context. Pin order, routing and polarity require evidence for the exact
revision. See the [J5 identification guide](../guides/j5-service-safety.md)
before interpreting repeated connector labels on separate boards.
