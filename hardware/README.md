# OpenMaxFire hardware

OpenMaxFire intentionally preserves three hardware options. They solve
different problems and should not be collapsed into one expanding board.

> **Stove modifications are at your own risk.** To the extent permitted by law,
> OpenMaxFire is not responsible or liable for malfunctions, a bricked controller,
> stove damage, fire, injury or property damage caused by tampering or
> modifications. [Safety guidance](../SAFETY.md).
>
> **Unsupported firmware?** Some Bixby releases are missing from the archive. Email
> [contact@openmaxfire.com](mailto:contact@openmaxfire.com) or
> [open a GitHub issue](https://github.com/OpenMaxFire/OpenMaxFire/issues/new?template=preservation_lead.yml)
> to [request support](../SUPPORT.md#report-unsupported-firmware).

## Original Bixby controller

The [9067-0604 board study](../docs/hardware/9067-0604/README.md)
documents the factory MaxFire 115 controller, its component inventory
and the ongoing reconstruction. The three OpenMaxFire hardware projects
below have separate design records.

## Option ladder

| Order | Hardware option | Scope | Current state |
| ---: | --- | --- | --- |
| 1 | [Minimal J3 service/loader cable](openmaxfire-j3-service-cable/README.md) | External FTDI plus target-powered ADuM1201 J3 TX/RX; manual reset; no active J5 or PICkit/ICSP | **P0 assembled; J3-3 measured 4.95 V; isolated 2.06 application communication passed; first loader rehearsal next** |
| 2 | [Combined J3/J5 portable service adapter](openmaxfire-service-adapter/README.md) | Protected isolated J3 plus direct external-PICkit J5 pass-through | Complete design-input package; no schematic or PCB |
| 3 | [Full OpenMaxFire controller](openmaxfire-controller/CURRENT_STATUS.md) | ESP32, permanent power, thermostat fail-back, service interfaces, expansion | Paused reference design; not fabrication-ready |

## Active priority: minimal J3 cable

The first hardware proof is now the smallest cable that can answer the current
loader-entry question:

- the existing genuine FTDI `TTL-232R-5V-WE` remains external;
- an `ADuM1201` carries one isolated TX channel and one isolated RX channel;
- J3-3/J3-4 power only the target side (4.95 V observed on P0);
- FTDI RTS#/CTS# and every J5 contact remain disconnected;
- reset is a manual operator action; and
- all service and future loader bytes still travel through J3.

The attempted direct RTS#/diode-to-J5-1 reset branch caused resets on port
open, close, and state changes and is rejected. An optocoupler reset remains a
possible later, independently qualified revision rather than part of P0.

This option deliberately omits PICkit/ICSP, target buffering/supervision,
onboard USB, ESP32, thermostat, and permanent-installation functions. Its
[current checkpoint](openmaxfire-j3-service-cable/CURRENT_STATUS.md) records the
exact next bench session and the branch conditions that decide whether it can
remain minimal.

## Why the combined adapter remains

The minimum cable accepts an important unresolved tradeoff: the ADuM1201 alone
does not guarantee the target-off high-impedance behavior provided by the
combined adapter's buffer and power-good supervisor. If partial-power tests
show unacceptable back-power or UART glitches, development moves to the
combined adapter rather than adding unplanned circuitry one part at a time.

The combined adapter also remains the separate choice when direct in-circuit
PICkit access through main-board J5 is required.

## Current sequence

1. Finish identification and continuity review of the received breakout/cable.
2. Repeat the 4.95 V J3-3 measurement under module load.
3. Retain the passed 9,600-baud 2.06 identity/monitor/EEPROM evidence as the
   application baseline.
4. Verify partial-power behavior and independent PICkit recovery on a cold spare
   with hazardous loads disconnected.
5. Require one verified manual-reset `EA/EB -> ED/E4` rehearsal within
   `bench-flash` before programming. A standalone rehearsal is optional.
6. Review whole-chip readback and repeated reliability measurements before
   choosing the minimal bare-chip PCB or the buffered combined adapter.
7. Return to the full controller only after the service boundary is proven.

No hardware option in this directory is released for fabrication,
installation, energized-stove connection, or physical firmware programming.
