# Minimal J3 service/loader cable electrical design

Status: **P0 as-built net definition; not a released schematic**

Snapshot: 2026-09-10

## 1. P0 scope

P0 contains one active module: an ADuM1201-class one-channel-each-direction
digital-isolator breakout. It has two independent supply/reference domains and
no automatic reset circuit.

| Domain | Supply/reference | Connected circuits |
| --- | --- | --- |
| Host | FTDI red `VHOST` / black `GND_HOST` | ADuM side 1 |
| Target | J3-3 `VTGT` / J3-4 `GND_TGT` | ADuM side 2 and J3 UART |

There must be no continuity between `GND_HOST` and `GND_TGT`. The ADuM internal
barrier is the only intended host-to-target crossing.

The owner measured `VTGT` at **4.95 VDC from J3-3 to J3-4** on the test
controller. This records voltage, not source-current capacity or safety
classification.

## 2. As-built breakout wiring

The module labels, not its physical left/right orientation in a photograph, are
authoritative.

### Side 1: FTDI/host

| Module label | FTDI color | FTDI function |
| --- | --- | --- |
| `VDD1` | Red | +5 V host supply |
| `VOA` | Yellow | FTDI RX input |
| `VIB` | Orange | FTDI TX output |
| `GND1` | Black | host ground |

### Side 2: controller/target

| Module label | Target color | J3 pin | J3 function |
| --- | --- | ---: | --- |
| `VDD2` | Red | 3 | measured target supply |
| `VIA` | Yellow | 2 | controller TX |
| `VOB` | Orange | 1 | controller RX |
| `GND2` | Black | 4 | target reference |

### Direction check

The ADuM1201 direction is easy to reverse. The complete paths must be:

| Direction | Path |
| --- | --- |
| Host to controller | FTDI orange TX -> `VIB` -> `VOB` -> J3-1 |
| Controller to host | J3-2 -> `VIA` -> `VOA` -> FTDI yellow RX |

Both channels use positive logic. UART idle is high; no inverter belongs in
either path.

## 3. Mandatory no-connects

The active P0 cable has no electrical connection to:

- FTDI green RTS#;
- FTDI brown CTS#;
- any J5 pin, including J5-1/MCLR/VPP;
- PICkit, PGD, PGC, or programming voltage;
- a host/target ground bridge;
- an external VCC source on J3-3; or
- appliance sensors, thermostat, igniters, motors, or other loads.

Green and brown must be insulated separately. Do not tie them together or rely
on a software state.

## 4. Rejected direct-diode reset

The tested FTDI RTS#-through-diode connection to J5-1/MCLR is not part of this
design. It caused resets on port open, port close, and other serial state
changes. It also bypassed the intended system isolation by requiring a return
path.

The branch is removed. Reversing the diode or toggling RTS in software is not an
approved corrective action.

With the branch absent, this exact map passed 9,600-baud application traffic on
2.06/format 05/build 21, including ten monitor cycles and two matching
checksum-valid EEPROM reads. That evidence validates direction and nominal
operation for the tested pair; it does not close the electrical gates in
Section 7 or prove loader entry.

If automatic reset is reconsidered later, it requires a separate isolated,
open-collector/pull-low MCLR channel with a physical arm disconnect and its own
USB/open/close/failure qualification. It remains outside P0.

## 5. Manual-reset operating model

The computer does not generate reset. One serial handle is opened before the
operator acts and stays open through loader handoff.

1. Target application is running for identity and EEPROM preflight.
2. Software changes the retained handle to 9,600 baud.
3. Operator manually holds reset or removes target power.
4. Operator types the exact arm phrase.
5. Software begins bounded complete-byte `EA` probes.
6. Operator releases reset or restores target power.
7. Exactly `EB` identifies the loader.
8. Rehearsal sends `ED` and requires `E4`. A qualified flash sends only the
   authenticated `E3` plan, then `ED/E4`.
9. The same handle changes to application baud and remains transmit-silent
   until unsolicited `T` or `DW` telemetry proves application readiness.

No DTR, RTS, BREAK, or `CW0FC4` action occurs in this sequence.

## 6. Breakout and future bare-device notes

The purchased module appears to include local components, but the exact chip
suffix, module schematic, capacitor values, creepage, and isolation ratings
have not been established from a traceable source. Record both-side photographs
and the purchase listing before treating it as more than a bench prototype.

A future bare-device board may use an `ADuM1201ARZ`-class SOIC-8 device:

| Bare IC pin | Name | P0-equivalent connection |
| ---: | --- | --- |
| 1 | `VDD1` | FTDI red |
| 2 | `VOA` | FTDI yellow RX |
| 3 | `VIB` | FTDI orange TX |
| 4 | `GND1` | FTDI black |
| 5 | `GND2` | J3-4 |
| 6 | `VOB` | J3-1 |
| 7 | `VIA` | J3-2 |
| 8 | `VDD2` | J3-3 |

A bare design requires one close `100 nF` bypass capacitor from pins 1-4 and
another from pins 8-5. The exact orderable suffix and layout remain review
gates.

## 7. Open electrical gates

Before release or installed-appliance use, measure:

- J3-3 current under the exact module load and source impedance;
- `VDD1` and `VDD2` current in normal operation;
- host-only and target-only reverse current/off-rail voltage;
- J3-1/J3-2 idle and transition levels during both power orders;
- UART `VOH/VIH` and `VOL/VIL` margins for the exact FTDI/module pair;
- false start bits or low pulses during USB insertion, enumeration, port open,
  port close, process exit, and target power ramps; and
- barrier creepage/clearance and source-circuit safety classification.

At a nominal 5 V, the ADuM1201's guaranteed high-input threshold and the FTDI
cable's published worst-case loaded high output do not overlap. A successful
bench exchange does not close that production-corner issue.

## 8. Source documents

- [Cable overview](../README.md)
- [Validation plan](VALIDATION_PLAN.md)
- [J3 interface evidence](../../../docs/hardware/j3-interface.md)
- [Manual-reset procedure](../../../docs/guides/manual-reset-j3-flashing.md)
- [ADuM1200/ADuM1201 data sheet](https://www.analog.com/media/en/technical-documentation/data-sheets/ADuM1200_1201.pdf)
- [FTDI TTL-232R cable data sheet](https://ftdichip.com/Support/Documents/DataSheets/Cables/DS_TTL-232R_CABLES.pdf)
