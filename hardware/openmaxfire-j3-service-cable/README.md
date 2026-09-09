# OpenMaxFire minimal J3 service/loader cable

Status: **selected first prototype; documented design only; not yet built or
qualified**

Snapshot: 2026-09-09

This is the smallest OpenMaxFire hardware option intended to make the existing
FTDI J3 connection repeatable and to add deterministic PIC reset for future J3
loader testing. It is deliberately separate from the larger
[combined J3/J5 service adapter](../openmaxfire-service-adapter/README.md).

Functionally, this is a **J3-only service tool**:

- all serial monitoring, control, and future loader traffic travels through J3;
- main-board J5 is used only as a target-power and MCLR/reset tap;
- no PICkit connector, PGD, PGC, ICSP programming, ESP32, thermostat, or
  appliance-control circuitry is included.

> [!WARNING]
> This package records an engineering direction, not a construction release.
> The first prototype must be used only with expendable controller hardware on
> an electrically safe bench with every mains and actuator connection removed.
> It is not approved for an installed or energized stove.

## Selected architecture

Only two active devices are required:

1. an `ADuM1201` one-channel-each-direction digital isolator for J3 TX/RX; and
2. a `VOL618A-3X001T` optocoupler used as an isolated, pull-low-only MCLR switch.

The minimum supporting parts are two `100 nF` ADuM bypass capacitors, a
preliminary `1.5 kOhm` optocoupler LED resistor, a `100 ohm` MCLR series
resistor, and a removable `RESET ARM` jumper. An anti-parallel `1N4148W`
footprint may be reserved across the optocoupler LED but is not required to be
fitted for the first nominal bench circuit.

```mermaid
flowchart LR
    FTDI["FTDI cable"] --> HOST["Host side"]
    HOST --> ISO["ADuM1201 TX/RX"]
    ISO --> J3["Main-board J3"]
    HOST --> OPTO["VOL618A reset"]
    OPTO --> TAP["J5-1 MCLR tap"]
    PWR["J5-2 target VDD"] --> ISO
```

The diagram shows signal relationships only. The host and target grounds do
not cross the isolation barrier. Exact pin-level wiring is in the
[electrical design](docs/ELECTRICAL_DESIGN.md).

## External connections

### Existing FTDI `TTL-232R-5V-WE`

| FTDI wire | Use in this cable |
| --- | --- |
| Black | Host ground only |
| Red | Host-side +5 V for ADuM side 1 and the optocoupler LED |
| Orange | FTDI TX through ADuM to J3 pin 1 / stove RX |
| Yellow | FTDI RX through ADuM from J3 pin 2 / stove TX |
| Green | Active-low RTS# control for the optocoupler reset LED |
| Brown | No connection |

### Main-board J3

| J3 pin | Connection |
| ---: | --- |
| 1 | Isolated host TX output / stove RX |
| 2 | Stove TX input to isolated host RX |
| 3 | **No connection** until its powered source behavior is qualified |
| 4 | Target ground for ADuM side 2 and the optocoupler transistor |

### `9067-0604` main-board J5 tap

Use a full keyed five-position housing even though only two contacts are
populated. This reduces the chance of offset connection and distinguishes the
tap from the unrelated, hazardous igniter-board connector also labeled J5.

| Main-board J5 pin | Connection |
| ---: | --- |
| 1, square pad | MCLR/VPP through `100 ohm` and the removable reset-arm link |
| 2 | Target VDD for ADuM side 2 |
| 3 | No connection in the minimum baseline; target ground comes from J3-4 |
| 4 | No connection; PGD omitted |
| 5 | No connection; PGC omitted |

The J5 map has one documented continuity pass on a `9067-0604` controller and
must be independently repeated before connection. J5-1 is the same electrical
node as PIC16F877A pin 1, `MCLR/VPP`.

## Reset behavior

FTDI RTS# is active low. The intended host-side optocoupler connection is:

```text
FTDI red +5 V -> 1.5 kOhm -> VOL618A LED anode
FTDI green RTS# ------------> VOL618A LED cathode
```

On the target side:

```text
VOL618A collector -> 100 ohm -> RESET ARM -> J5-1 / PIC MCLR
VOL618A emitter ---------------------------> target ground
```

When RTS# goes low, the optocoupler turns on and pulls MCLR low. Releasing RTS#
turns the optocoupler off, allowing the controller's existing MCLR pull-up to
restart the PIC. The optocoupler never drives MCLR high and does not connect
host ground to target ground.

The `100 ohm` resistor follows Microchip's recommendation to limit negative
MCLR transient current when an external circuit pulls the pin low. The
controller's existing MCLR pull-up/RC network remains authoritative.

Reset alone does not keep the Bixby resident loader active. After MCLR is
released, software must transmit `EA` at 9,600 8N1 within the measured loader
window, require `EB`, then use only `ED`/`E4` during initial zero-write
qualification. No physical `E3` programming frame is authorized by this design
record.

## Two implementation stages

### P0 module prototype

Use the already ordered ADuM1201-class breakout to test channel direction,
power sequencing, UART integrity, partial-power behavior, and MCLR timing. The
module's exact IC suffix, pin labels, decoupling, and PCB isolation geometry
must be photographed and recorded before wiring. A module label alone is not a
verified pinout or safety rating.

### Rev A bare-chip PCB

If P0 passes, replace the breakout with a bare SOIC-8 device on a tiny two-layer
inline PCB. `ADuM1201ARZ` is the current low-speed candidate: its 1 Mbps rating
is far above the 9,600/19,200-baud requirement, it operates from independent
2.7 V to 5.5 V supplies, and Analog Devices currently lists it as a production
part. The exact orderable suffix remains a release gate.

The `VOL618A-3X001T` is a bare LSOP-4 optocoupler with pins 1=A, 2=K, 3=E,
and 4=C. Bare components are preferred for the final small PCB; breakout boards
are only for the first bench proof.

## Intentional minimal-design tradeoff

The ADuM1201 data sheet does not promise a high-impedance target output for
every asymmetric power condition. In the chosen domain assignment, the target
TX output toward J3 can be indeterminate when the host is powered while target
VDD is absent. Therefore the minimum design has a strict interim sequence:

1. connect the J3 and correctly identified main-board J5 tap;
2. power and verify the target;
3. connect USB/FTDI;
4. perform service work with `RESET ARM` removed unless loader entry is being
   deliberately tested;
5. remove `RESET ARM`;
6. disconnect USB/FTDI; and
7. only then remove target power and target connectors.

Host-only and target-only back-power testing is a release gate. If the minimum
circuit cannot meet the measured limits, it must not be patched with procedure
alone; development moves to the combined adapter's target buffer and power-good
supervisor.

There is also no guaranteed worst-case high-level margin with both ADuM sides
operated directly at 5 V: ADuM1201 specifies `VIH >= 0.7 * VDD` (3.5 V at
5 V), while the FTDI cable documentation guarantees only 3.2 V minimum `VOH`
under its stated load. The exact cable will likely drive higher into the
ADuM's tiny input current, but “likely” is not a release calculation. P0 must
measure the exact pair. A released bare-chip design may require a lower
host-side ADuM supply or a different TTL-input-compatible isolator, even though
that would change the two-active-device target.

## Deliberately omitted

- PICkit header and all J5 PGD/PGC connections
- in-circuit programming or programmer-supplied target power
- target-side buffer and supervisor
- fuses, LEDs, regulators, and isolated DC/DC power
- onboard USB bridge or microcontroller
- ESP32/Home Assistant and thermostat functions
- permanent installation

## Definition of success

The cable advances beyond an experimental prototype only after it passes the
[validation plan](docs/VALIDATION_PLAN.md), including:

- no unacceptable back-power in host-only or target-only conditions;
- clean non-inverted J3 UART at 9,600 and 19,200 baud;
- no reset caused by USB insertion, port open/close, application exit, or host
  failure while `RESET ARM` is removed;
- MCLR below `0.2 * VDD` while asserted and above `0.8 * VDD` while released;
- 100 consecutive `EA/EB -> ED/E4` zero-write cycles on expendable hardware;
  and
- zero transmitted `E3` frames during those qualification cycles.

## Design package

| Document | Purpose |
| --- | --- |
| [Current status](CURRENT_STATUS.md) | Exact continuation point and open gates |
| [Decision record](docs/DECISIONS.md) | What was selected and what remains a separate option |
| [Electrical design](docs/ELECTRICAL_DESIGN.md) | Pin-level net and component definition |
| [Validation plan](docs/VALIDATION_PLAN.md) | Staged bench proof and acceptance gates |
| [Preliminary BOM](bom/preliminary-bom.csv) | Minimum fitted and optional parts |

Related evidence and safety boundaries:

- [J3 hardware interface](../../docs/hardware/j3-interface.md)
- [Main-board J5 continuity evidence](../../docs/hardware/j5-continuity-evidence.md)
- [Deterministic loader-entry requirements](../../docs/hardware/j3-loader-entry-fixture.md)
- [J3 flasher qualification plan](../../docs/guides/j3-flasher-qualification.md)
- [Project safety policy](../../SAFETY.md)

Manufacturer references:

- [Analog Devices ADuM1200/ADuM1201 data sheet](https://www.analog.com/media/en/technical-documentation/data-sheets/ADuM1200_1201.pdf)
- [FTDI TTL-232R cable data sheet](https://ftdichip.com/Support/Documents/DataSheets/Cables/DS_TTL-232R_CABLES.pdf)
- [Vishay VOL618A data sheet](https://www.vishay.com/docs/82405/vol618a.pdf)
- [Microchip PIC16F87XA data sheet](https://ww1.microchip.com/downloads/en/DeviceDoc/39582C.pdf)
