# Minimal J3 service/loader cable decision record

Status: first-prototype decisions, 2026-09-09

## D-001 — make the minimum cable the first hardware proof

**Decision:** build and test the minimal J3 cable before either larger hardware
option.

**Reason:** the immediate unknown is whether target-powered UART isolation plus
controlled MCLR reset can produce repeatable loader entry. A PICkit pass-through,
ESP32, thermostat interface, and permanent power system do not help answer that
question.

## D-002 — preserve multiple hardware options

**Decision:** this design is an additional product, not a replacement for the
combined J3/J5 adapter or full controller.

**Reason:** minimal component count trades away powered-off output gating,
supervision, and ICSP recovery. The larger designs remain valid fallback and
future options if qualification shows those functions are required.

## D-003 — retain the external FTDI cable

**Decision:** use the live-validated genuine FTDI `TTL-232R-5V-WE`; do not add
an onboard USB/UART bridge.

**Reason:** it already provides USB enumeration, a 5 V UART, TX/RX, +5 V host
power, and active-low RTS#. Recreating those functions would add cost and a new
driver/hardware validation problem.

## D-004 — use ADuM1201 for the first UART proof

**Decision:** use the already ordered ADuM1201-class module for P0, followed by
a bare `ADuM1201ARZ` candidate on Rev A if P0 succeeds.

**Reason:** ADuM1201 has one channel in each direction and accepts independent
2.7 V to 5.5 V supplies. The A-grade 1 Mbps limit is more than adequate for
9,600/19,200-baud UART.

**Accepted limitation:** ADuM1201 does not provide the same explicit target-off
high-impedance guarantee as the buffered combined adapter. The minimum cable is
therefore an attended, sequence-controlled prototype until partial-power tests
prove acceptable behavior.

At 5 V the ADuM1201 guaranteed input-high threshold is 3.5 V, while the FTDI
cable's documented minimum high output is 3.2 V under its specified load. The
ordered module and exact FTDI may work at their actual light load, but Rev A
cannot be released around that unproven margin. A lower host-side supply or a
different isolator remains an explicit branch after P0 measurement.

## D-005 — power the target side from main-board J5-2

**Decision:** baseline target power is main-board J5-2/VDD; target ground is
J3-4. J3-3 remains disconnected.

**Reason:** J3-3 has only an unpowered resistance trace to VDD. Its live voltage,
source impedance, and available current are unknown. Main-board J5-2 is the
documented VDD access point, although its mapping and powered behavior still
require independent confirmation.

**Future simplification:** if J3-3 is later proven to be a safe and adequate
target supply, a one-MCLR-wire J5 variant may be evaluated. It is not part of
the current baseline.

## D-006 — isolate MCLR with a pull-down-only optocoupler

**Decision:** FTDI RTS# drives a `VOL618A-3X001T`; its phototransistor may only
sink MCLR through `100 ohm`.

**Reason:** the extra reset command must cross the isolation boundary without
joining grounds. Open-collector behavior preserves the controller's existing
MCLR pull-up and cannot intentionally drive the MCLR/VPP node high.

A direct RTS#/diode lead to MCLR is not part of this design because it would
need a shared ground, defeat system isolation, and expose the FTDI control pin
to a node that is also used for ICSP programming voltage.

## D-007 — include a physical reset-arm disconnect

**Decision:** the MCLR branch includes a normally removed two-pin
`RESET ARM` shunt.

**Reason:** common serial drivers transition RTS# during USB enumeration and
port open/close. The current OpenMaxFire transport also opens the FTDI with RTS
active. A passive component cannot distinguish intentional loader entry from
those transitions, so ordinary monitoring must physically disconnect the reset
sink.

## D-008 — omit ICSP completely

**Decision:** J5-3/VSS, J5-4/PGD, and J5-5/PGC are not populated in the minimum
baseline; there is no PICkit header.

**Reason:** J5 is present only to supply target-domain power and expose MCLR.
Programming data stays on J3. A PICkit must never be attached simultaneously
with this reset branch.

## D-009 — keep mandatory passives, omit conveniences

**Decision:** fit both ADuM bypass capacitors, the optocoupler LED resistor, the
MCLR series resistor, and the reset-arm header. Omit LEDs, fuses, regulators,
USB bridge, supervisor, buffer, and isolated DC/DC converter from P0/Rev A.

**Reason:** the four passives are required by the device application and reset
circuit. The omitted functions are not required to answer the first
qualification question. Any failure caused by an omitted protection function
promotes the design to the combined adapter rather than silently expanding this
board.

## D-010 — qualify without programming

**Decision:** the first 100-cycle loader test may transmit only `EA`, require
`EB`, transmit `ED`, and require `E4`. `E3` remains prohibited.

**Reason:** this proves reset timing and loader entry without modifying program
memory. Physical programming remains behind the project's separate flasher
qualification and external-recovery gates.
