# Minimal J3 service/loader cable electrical design

Status: pin-level candidate for P0 bench wiring; **not a released schematic**

## 1. Domains and crossings

| Domain | Supply/reference | Circuits |
| --- | --- | --- |
| Host | `VHOST` / `GND_HOST` from FTDI red/black | ADuM side 1, optocoupler LED |
| Target | `VTGT` from main-board J5-2; `GND_TGT` from J3-4 | ADuM side 2, J3 signals, optocoupler transistor, MCLR tap |

`GND_HOST` and `GND_TGT` must have no copper connection. The only intended
host-to-target crossings are the ADuM1201 internal isolation barrier and the
VOL618A optical barrier.

This isolation arrangement has not been assessed as a complete mains-safety
barrier. Component isolation ratings do not qualify the module PCB, cable,
connectors, enclosure, pollution environment, appliance source circuit, or
test equipment.

## 2. Candidate references and values

| Reference | Candidate | Purpose |
| --- | --- | --- |
| U101 | `ADuM1201ARZ`, SOIC-8 | isolated one-channel-each-direction UART |
| U301 | `VOL618A-3X001T`, LSOP-4 | isolated RTS#-controlled MCLR sink |
| C101 | `100 nF`, X7R | U101 host-side bypass |
| C201 | `100 nF`, X7R | U101 target-side bypass |
| R301 | `1.5 kOhm`, 1% preliminary | U301 LED current limit |
| R302 | `100 ohm`, 1% preliminary | MCLR external pull-low series limit |
| JP301 | two-pin header plus removable shunt | physical `RESET ARM` |
| D301 | `1N4148W`, optional/DNP | anti-parallel U301 LED protection |

The exact resistor MPNs, power ratings, footprints, connector families, and
ADuM order suffix are not frozen. The initial values must be verified against
the measured FTDI rail/output, VOL618A LED/CTR limits, and controller MCLR
network.

## 3. ADuM1201 bare-device wiring

The ADuM1201 direction is easy to reverse accidentally. With side 1 assigned to
the FTDI and side 2 assigned to the controller, use this exact mapping:

| U101 pin | Data-sheet name | Connection |
| ---: | --- | --- |
| 1 | `VDD1` | `VHOST`, FTDI red |
| 2 | `VOA` | FTDI RX, yellow |
| 3 | `VIB` | FTDI TX, orange |
| 4 | `GND1` | `GND_HOST`, FTDI black |
| 5 | `GND2` | `GND_TGT`, J3-4 |
| 6 | `VOB` | J3-1, stove RX |
| 7 | `VIA` | J3-2, stove TX |
| 8 | `VDD2` | `VTGT`, main-board J5-2 |

Channel B carries host TX from pin 3 to pin 6. Channel A carries target TX from
pin 7 to pin 2. Both channels are positive logic; no inversion is intended.

With `VDD1=5 V`, U101 requires a guaranteed input high of at least 3.5 V. The
FTDI cable documentation guarantees TX high only to 3.2 V minimum under its
specified load, so this nominal connection has no worst-case data-sheet margin.
Do not mistake a successful bench exchange for a production-corner proof. P0
must record the unloaded and connected high levels; Rev A must either prove a
valid bound, operate side 1 from a reviewed lower rail, or select a
TTL-input-compatible one-forward/one-reverse isolator.

Place C101 directly between pins 1 and 4 and C201 directly between pins 8 and 5.
Analog Devices recommends `0.01 uF` to `0.1 uF` at each side and a total lead
length no greater than 20 mm. The baseline uses `0.1 uF`.

Do not apply the bare-device pin numbers to the purchased breakout until its
traces and labels are verified. A breakout may rotate, swap, or rename the two
domains and may already contain bypass capacitors.

## 4. FTDI connector

| FTDI wire | Net | Destination |
| --- | --- | --- |
| Black | `GND_HOST` | U101-4 only |
| Red | `VHOST` | U101-1, C101, R301 |
| Orange | `FTDI_TXD` | U101-3 |
| Yellow | `FTDI_RXD` | U101-2 |
| Green | `FTDI_RTS_N` | U301-2/cathode |
| Brown | `FTDI_CTS_N` | no connection |

Wire color is not sufficient acceptance evidence. Continuity-test the exact
FTDI cable before building the harness.

## 5. Target connectors

### 5.1 J3

| J3 | Net | Destination |
| ---: | --- | --- |
| 1 | `STOVE_RX` | U101-6 |
| 2 | `STOVE_TX` | U101-7 |
| 3 | none | deliberate no-connect |
| 4 | `GND_TGT` | U101-5 and U301-3 |

### 5.2 `9067-0604` main-board J5 tap

| J5 | Net | Destination |
| ---: | --- | --- |
| 1 | `MCLR_VPP` | JP301 through R302 and U301 collector |
| 2 | `VTGT` | U101-8 and C201 |
| 3 | none | deliberate no-connect in minimum baseline |
| 4 | none | deliberate no-connect; no PGD |
| 5 | none | deliberate no-connect; no PGC |

Use the full keyed five-position mating housing with only contacts 1 and 2
fitted. Mark the housing and cable `9067-0604 MAIN-BOARD J5 POWER/RESET TAP —
NOT ICSP — NOT IGNITER J5`.

## 6. Isolated reset branch

U301 uses the Vishay pin order 1=anode, 2=cathode, 3=emitter, 4=collector.

```text
VHOST -> R301 1.5 kOhm -> U301 pin 1, LED anode
FTDI_RTS_N ------------> U301 pin 2, LED cathode

GND_TGT <--------------- U301 pin 3, emitter
U301 pin 4, collector -> R302 100 ohm -> JP301 -> J5-1 MCLR/VPP
```

If D301 is fitted, connect it anti-parallel across the optocoupler LED:

- D301 cathode to U301 pin 1 / LED anode; and
- D301 anode to U301 pin 2 / LED cathode.

D301 never connects to MCLR. It is optional in the nominal first build because
both LED terminals are within the same FTDI-powered domain; its need must be
decided from measured transients.

### Logic

| Physical RTS# | U301 LED | U301 transistor | MCLR result when armed |
| --- | --- | --- | --- |
| High/inactive | Off | Open | released by controller pull-up |
| Low/active | On | Conducting | pulled low/reset asserted |
| USB absent | Off | Open | released |

The `RESET ARM` shunt is normally absent. With it absent, U301 cannot affect
MCLR regardless of RTS# state.

The PIC16F877A data sheet specifies MCLR low at no more than `0.2 * VDD`, MCLR
high at no less than `0.8 * VDD`, and a minimum low pulse of 2 us at 5 V. For a
nominal 5 V controller, qualification targets are below 1.0 V asserted and
above 4.0 V released. Reset-to-loader timing must still come from captured
waveforms and loader replies rather than the 2 us minimum alone.

Microchip also recommends `50-100 ohm` series resistance when an external
circuit pulls MCLR low to limit negative transient current. R302 is therefore
not optional.

## 7. Partial-power behavior and operating compromise

The ADuM1201 truth table states:

- target powered, host unpowered: the target output toward J3-1 defaults high;
- host powered, target unpowered: that target output is indeterminate.

The device does not provide the explicit `Ioff`/high-impedance target-off
contract used by the larger combined adapter. Until physical tests establish
otherwise, the minimum cable requires target power before USB and USB removal
before target power removal.

The P0 test must measure, not assume:

- voltage/current appearing on `VTGT` with host power only;
- voltage/current appearing on `VHOST` with target power only;
- J3-1 and J3-2 states during each power order and ramp;
- any PIC VDD rise caused by the interface; and
- false UART start bits or low pulses during plug/open/close events.

Failure of the partial-power gate ends this design revision. The approved
fallback is the [combined adapter](../../openmaxfire-service-adapter/README.md),
which adds a target buffer and power-good supervisor.

## 8. Software boundary

The current OpenMaxFire serial transport records and uses DTR/RTS active on
port open, and all physical loader execution is disabled. Therefore:

- use ordinary J3 functions only with `RESET ARM` removed;
- do not connect the reset branch to current generic serial commands;
- implement any future reset-aware transport so it configures RTS inactive
  before arming and controls the complete assert/release/`EA` sequence; and
- preserve the public physical-loader lock until the full cable qualification
  and software review are complete.

## 9. No-connect list

The first revision must have no electrical connection to:

- J3-3;
- main-board J5-3, J5-4, or J5-5;
- PICkit or any programming-voltage source;
- FTDI CTS#;
- appliance thermostat, sensors, motors, igniters, or other outputs; or
- any host/target ground bridge, shield bridge, conductive enclosure, or
  grounded instrument that bypasses isolation.

## 10. Source documents

- [ADuM1200/ADuM1201 data sheet](https://www.analog.com/media/en/technical-documentation/data-sheets/ADuM1200_1201.pdf)
- [FTDI TTL-232R cable data sheet](https://ftdichip.com/Support/Documents/DataSheets/Cables/DS_TTL-232R_CABLES.pdf)
- [VOL618A data sheet](https://www.vishay.com/docs/82405/vol618a.pdf)
- [PIC16F87XA data sheet](https://ww1.microchip.com/downloads/en/DeviceDoc/39582C.pdf)
- [OpenMaxFire J3 interface evidence](../../../docs/hardware/j3-interface.md)
- [OpenMaxFire J5 continuity evidence](../../../docs/hardware/j5-continuity-evidence.md)
