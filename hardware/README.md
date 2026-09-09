# OpenMaxFire hardware

OpenMaxFire intentionally preserves three hardware options. They solve
different problems and should not be collapsed into one expanding board.

## Option ladder

| Order | Hardware option | Scope | Current state |
| ---: | --- | --- | --- |
| 1 | [Minimal J3 service/loader cable](openmaxfire-j3-service-cable/README.md) | External FTDI, ADuM1201 isolated J3 TX/RX, optocoupler MCLR reset; no PICkit/ICSP | **Selected first prototype; documented, not built** |
| 2 | [Combined J3/J5 portable service adapter](openmaxfire-service-adapter/README.md) | Protected isolated J3 plus direct external-PICkit J5 pass-through | Complete design-input package; no schematic or PCB |
| 3 | [Full OpenMaxFire controller](openmaxfire-controller/CURRENT_STATUS.md) | ESP32, permanent power, thermostat fail-back, service interfaces, expansion | Paused reference design; not fabrication-ready |

## Active priority: minimal J3 cable

The first hardware proof is now the smallest cable that can answer the current
loader-entry question:

- the existing genuine FTDI `TTL-232R-5V-WE` remains external;
- an `ADuM1201` carries one isolated TX channel and one isolated RX channel;
- a `VOL618A-3X001T` optocoupler lets FTDI RTS# pull MCLR low without joining
  host and target grounds;
- main-board J5 contributes only target VDD and the MCLR tap; and
- all service and future loader bytes still travel through J3.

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

1. identify and characterize the received ADuM1201 breakout;
2. repeat main-board J5 power/reset continuity and measure target VDD;
3. build the two-active-device P0 bench prototype;
4. qualify partial-power behavior, J3 UART, and optocoupler MCLR reset;
5. prove 100/100 `EA/EB -> ED/E4` zero-write loader entries;
6. choose the minimal bare-chip PCB or promote the buffered combined adapter;
7. consider physical program/write qualification only after that separate gate;
   and
8. return to the full controller only after the service boundary is proven.

No hardware option in this directory is released for fabrication,
installation, energized-stove connection, or physical firmware programming.
