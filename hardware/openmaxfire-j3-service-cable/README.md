# OpenMaxFire minimal J3 service/loader cable

**September 10, 2026 bench snapshot.** Tests on the assembled P0 cable
confirmed the target supply voltage and isolated communication with firmware 2.06.
The archived session includes no physical loader rehearsal.

This is the smallest OpenMaxFire service cable: the genuine external FTDI cable,
one ADuM1201 breakout, and a four-position J3 connector. It provides isolated
J3 TX/RX and uses a manual target reset for loader entry. It has no active J5
connection, automatic reset, PICkit pass-through, ESP32, or appliance-control
function.

> [!WARNING]
> P0 is an engineering prototype for a cold, expendable bench controller with
> both igniters and every hazardous actuator load physically disconnected. A
> 4.95 V spot measurement does not classify the appliance interface as SELV or
> qualify the hobby breakout as a mains-safety isolation barrier. Do not use
> this prototype on an installed or operating stove.

## As-built P0 architecture

```mermaid
flowchart LR
    FTDI["FTDI USB cable"] --> HOST["ADuM side 1"]
    HOST --> ISO["ADuM1201 barrier"]
    ISO --> TARGET["ADuM side 2"]
    TARGET --> J3["Controller J3"]
```

The ADuM carries only UART data across the barrier. Each side is powered from
its own domain:

- FTDI red/black power `VDD1/GND1` on the host side.
- Controller J3-3/J3-4 power `VDD2/GND2` on the target side.
- Host and target grounds do not connect.
- FTDI green RTS# and brown CTS# are individually insulated and unused.
- J5 is not part of the cable.

The voltage before connection on 2026-09-10 was **4.95 VDC from J3-3 to J3-4**. This establishes the observed voltage for this controller and
test state. Available current, source impedance, ramp behavior, and every
partial-power condition remain qualification items.

## Exact wire map

### FTDI to ADuM host side

| FTDI wire | ADuM module label | Function |
| --- | --- | --- |
| Red | `VDD1` | Host-side +5 V |
| Yellow | `VOA` | Isolated target TX output into FTDI RX |
| Orange | `VIB` | FTDI TX input into the isolator |
| Black | `GND1` | Host-side ground only |
| Green | none | RTS# parked, disconnected, insulated |
| Brown | none | CTS# parked, disconnected, insulated |

### ADuM target side to controller J3

| ADuM module label | Target wire | J3 pin | Function |
| --- | --- | ---: | --- |
| `VDD2` | Red | 3 | Measured target-side supply, 4.95 VDC |
| `VIA` | Yellow | 2 | Controller TX into isolated FTDI RX path |
| `VOB` | Orange | 1 | Isolated FTDI TX into controller RX |
| `GND2` | Black | 4 | Target-side reference only |

The signal paths are therefore:

- FTDI orange TX -> `VIB` -> isolation -> `VOB` -> J3-1/controller RX.
- J3-2/controller TX -> `VIA` -> isolation -> `VOA` -> FTDI yellow RX.

Wire color is only an assembly aid. Continuity, module labels, and connector
pin numbers are authoritative.

## Reset decision

P0 has **manual reset only**. The computer never controls MCLR and the software
never uses DTR, RTS, UART BREAK, or `CW0FC4` for loader entry.

A trial connection from FTDI green RTS# through a diode to J5-1/MCLR was
rejected. It caused additional resets when the serial port opened, closed, or
changed state. That result is expected from a modem-control output and makes
the arrangement unsuitable for this cable. The diode lead must remain removed;
software settings are not a substitute for physically parking the green wire.

For a rehearsal or flash, the program opens one exclusive serial handle during
normal application preflight and keeps that same handle open. The operator
then either holds the target in a separately approved target-domain reset or
switches target power off, confirms the prompt, and immediately releases reset
or restores target power while bounded `EA` probes are already running.

Reset alone does not enter flashing mode. The resident loader must answer:

1. host `EA` -> controller `EB`;
2. rehearsal host `ED` -> controller `E4`; or
3. only after qualification, authenticated `E3` blocks followed by `ED/E4`.

## Software gates

Two fixture-specific commands now exist:

- `loader-rehearsal` performs preflight and one or more manual-reset
  `EA/EB -> ED/E4` cycles. Its executor has no code path that can send `E3`.
- `bench-flash` uses the same manual-reset cable but refuses `E3` unless it can
  authenticate the exact image, match the controller and EEPROM baseline,
  verify one fresh zero-write rehearsal in this session, acquire a host
  sleep inhibitor, and durably arm the recovery marker and byte audit.
  No prior run is required. If supplied, `--qualification` must match the
  setup and pass the evidence checks.

The generic `flash` command remains planning-only. The simulator-only public
executor remains locked against physical transports. The prototype writer is
not a production updater and does not make `live_flashing_supported()` true.

Before any physical loader test, use the exact procedure in
[manual reset flashing](../../docs/guides/manual-reset-j3-flashing.md).

## P0 versus a future bare-chip board

The received breakout is appropriate for direction and bench proof. If P0
passes, a tiny board can use a bare `ADuM1201ARZ`-class SOIC-8 device plus its
two required bypass capacitors. A later automatic-reset variant would require
a separately qualified, physically armed optocoupler/open-collector MCLR
channel. It is not part of P0 and must not reintroduce a direct RTS/diode path.

The ADuM1201 still has two unresolved release-level concerns:

- its asymmetric power truth table must be measured during host-only,
  target-only, power-up, and power-down states; and
- at 5 V, its guaranteed input-high threshold does not overlap the FTDI cable's
  published worst-case high-output guarantee under the latter's specified
  load. A working sample is useful evidence, not a production-corner proof.

If those gates fail, development moves to the
[combined service adapter](../openmaxfire-service-adapter/README.md), which has
target power-good gating and a protected buffer.

## Deliberately omitted

- J5 connector and MCLR/VPP wiring
- diode, optocoupler, and reset-arm circuitry
- PICkit/ICSP and PGD/PGC
- target supervisor or output buffer
- LEDs, fuses, regulators, and isolated DC/DC power
- onboard USB bridge or microcontroller
- permanent installation

## Definition of the next pass

Ordinary 9,600-baud communication has passed on the exact 2.06/05/21 target:
ten monitor cycles completed 150 CR reads without timeout, and two complete
EEPROM backups matched and passed checksum validation. See the
[September 9 isolated-cable report](../../research/live/2026-09-09-isolated-cable/README.md)
for the raw captures and evidence limits.

For an expendable bench update to 2.70, the following checks remain essential.

- Confirm stable identity and complete EEPROM preflight.
- Resolve any partial-power and UART anomalies.
- Prove the exact PICkit recovery image and external recovery procedure on
  the expendable target.
- Verify one fresh `EA/EB -> ED/E4` rehearsal with zero `E3` frames inside
  the flash session. Standalone cycles are optional.
- Confirm the recovery and calibration plan with the operator.

## Design package

| Document | Purpose |
| --- | --- |
| [Current status](CURRENT_STATUS.md) | Exact continuation point and observed evidence |
| [Decision record](docs/DECISIONS.md) | Accepted and rejected design choices |
| [Electrical design](docs/ELECTRICAL_DESIGN.md) | Pin-level P0 and future bare-device map |
| [Validation plan](docs/VALIDATION_PLAN.md) | Communication, rehearsal, and flash gates |
| [Preliminary BOM](bom/preliminary-bom.csv) | P0 parts and future PCB candidates |

Related project documents:

- [Manual-reset rehearsal/flashing procedure](../../docs/guides/manual-reset-j3-flashing.md)
- [J3 hardware interface](../../docs/hardware/j3-interface.md)
- [Loader-entry evidence](../../docs/hardware/j3-loader-entry-fixture.md)
- [Project-wide flasher qualification](../../docs/guides/j3-flasher-qualification.md)
- [Safety policy](../../SAFETY.md)
