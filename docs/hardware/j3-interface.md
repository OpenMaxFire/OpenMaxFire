# J3 hardware interface

Status: live-validated on serial 5215's `9067-0604` controller. The direct
interface passed at 9,600 baud on firmware 2.02/data format 04; the later P0
isolated cable passed identity, monitoring, and EEPROM reads on firmware 2.06/
format 05/build 21. Do not generalize the physical pinout to another board
revision without continuity checks.

## Vendor evidence

The BixCheck manual calls for custom Bixby PC cable P/N 2013324. The 2.06
release notes identify J3 as a black four-pin connector behind the exhaust-fan/
feed-rate trim-control tab. Standard PC serial ports or USB-to-RS-232 adapters
connect on the PC side of that active cable; they are not electrically
equivalent to the stove-side interface.

The preserved [MaxFire motherboard diagram](maxfire-motherboard-pinout.md)
independently labels J3 as `Computer Port` on a `9067-0404` board. The
[installed-controller photographs](installed-controller-photographs.md) locate
the equivalent connector, and the later
[bare-controller photographs](bare-controller-photographs.md) directly show
the complete `9067-0604` marking, both PCB sides, J3, PIC16F877A, and `10.000`
MHz oscillator.

## Live-validated pinout

The J3 square pad is pin 1. With the board upright in the documented view, pin
1 is the bottom contact and the confirmed ground/pin 4 is at the top.

| J3 pin | Function | Physical evidence |
| ---: | --- | --- |
| 1 | Stove RX | Corrected continuity/tracing toward PIC physical pin 26, `RC7/RX/DT`; successful transmit path |
| 2 | Stove TX | Corrected continuity/tracing toward PIC physical pin 25, `RC6/TX/CK`; successful receive path |
| 3 | Board VDD through approximately 100 ohms; observed 4.95 VDC relative to J3-4 | Bench notes report about 100 ohms to both PIC VDD pins with power off and a voltage reading on 2026-09-10. Available current and transient behavior remain unverified |
| 4 | Board/signal ground | Continuity to board power-input ground |

The two signal paths include nearby passive conditioning/protection components;
they are not routed through a visible MAX232, USB PHY, or RS-485 transceiver.

A preserved forum photograph shows a four-conductor historical cable and can
be visually interpreted as putting a red wire in its third housing position.
It does not show J3 pin numbering, cable electronics, continuity, or voltage.
That unverified color/position clue is deliberately ignored. It does not
override the successful original three-wire connection and is not the basis for
the later 4.95 V measurement. Never connect adapter VCC to J3-3. See the
[artifact-specific evidence limits](historical-j3-cable-photograph.md).

The 4.95 V J3-3 measurement closes the voltage-identification question only for
the current controller/test state. It does not qualify source impedance,
available current, power ramps, another board, or an injected supply. The P0
isolated cable uses J3-3 only as the ADuM target-domain input supply and must be
tested under that small load.

## Validated cable connection

The working adapter inventory is preserved as
[`maxfire-adapter-identification.json`](../../research/live/2026-08-22-fw202-format04/maxfire-adapter-identification.json):

- FTDI `TTL-232R-5V-WE`;
- VID:PID `0403:6001`;
- adapter serial `ABBAUPPN`.

| FTDI wire | Adapter signal | J3 |
| --- | --- | --- |
| Black | GND | Pin 4 / stove ground |
| Orange | TX | Pin 1 / stove RX |
| Yellow | RX | Pin 2 / stove TX |
| Red | VCC | Disconnected; do not connect to J3-3 without further validation |
| Brown/green | Flow control | Disconnected |

## Authoritative correct-wiring photograph

![Correct live-validated FTDI wiring on J3](../../preservation/original/photos/serial-5215-bare-controller/j3-ftdi-correct-wiring-solder-side.jpg)

**This is the correct, live-validated connection for serial 5215:** orange on
J3 pin 1, yellow on J3 pin 2, no connection on J3 pin 3, and black on J3 pin 4.
Only the orange, yellow, and black conductors terminate on J3. The loose green
conductor visible in the cable bundle is not connected. Because this is a
solder-side view, follow the numbered mapping rather than copying apparent
left-to-right screen position.

The older preserved
[`j3-ftdi-incorrect-wiring-solder-side.jpg`](../../preservation/original/photos/serial-5215-bare-controller/j3-ftdi-incorrect-wiring-solder-side.jpg)
shows orange and yellow in the opposite positions. It records an incorrect
pre-validation attachment, is retained only as evidence, and must not be used
as a wiring guide.

The table above is the corrected connection that returned valid `CR0000` and
firmware identity at 9,600
8N1. The red VCC wire was never connected. A DB9/bipolar RS-232 adapter, USB
data cable, or unknown-color generic adapter must not be substituted directly.

## Current P0 isolated cable

The original direct FTDI connection above remains historical live evidence.
The 2026-09-10 P0 prototype inserts a target-powered ADuM1201 breakout:

| Path | P0 connection |
| --- | --- |
| Host TX | FTDI orange -> `VIB` / `VOB` -> J3-1 |
| Target TX | J3-2 -> `VIA` / `VOA` -> FTDI yellow |
| Host supply | FTDI red/black -> `VDD1/GND1` only |
| Target supply | J3-3/J3-4 -> `VDD2/GND2` only |
| Modem control | FTDI green RTS# and brown CTS# disconnected/insulated |
| Reset/J5 | no cable connection; reset is manual |

A separate RTS#/diode-to-J5-1 trial caused resets on port open, close, and
state changes and is rejected. It is not part of the P0 pinout.

With that branch removed, the exact P0 assembly completed ten monitor cycles
covering 150 CR reads with zero timeouts and produced two byte-identical,
checksum-valid EEPROM backups. See the
[preserved session report](../../research/live/2026-09-09-isolated-cable/README.md).
No physical loader byte was sent; this proves application communication only.

## J3 opens but the controller stays silent

**For J3-only bench work, leave the main-board J5 header empty.** A PICkit 3
left attached to J5 without USB power can interfere with J3 communication.
Unplugging its USB cable leaves the programmer connected to the PIC's reset
line. Disabling programmer-supplied target power is a separate setting.

On a detached, isolated, unloaded bench, finish any active operation and
disconnect all power and USB sources before changing connections. Once the
board is safely de-energized, remove the programmer lead from
[main-board J5](../guides/j5-service-safety.md). Start the controller normally
with only the isolated J3 interface attached and retry read-only identification.

**Bench observation, 20 December 2026.** On one MaxFire 115, the FTDI port
opened but returned no bytes at 9,600 or 19,200 baud. The operator reported
that the PICkit 3 was still attached to J5 without USB power. After removing
the J5 lead and power cycling, OpenMaxFire `0.18.0+preview.5` logged a
successful serial connection followed by repeated successful status reads.
No firmware or settings write was needed. Both conditions changed together.
The reset line was not measured, so the electrical cause remains unconfirmed.

## Remaining electrical limits

- J3-3 measures 4.95 V on the present target and powers only the P0 ADuM target
  side; current/source impedance and partial-power behavior remain unverified.
- The successful isolated adapter proves application-UART compatibility for
  this board/cable pair but is not a substitute for measuring an unknown
  controller revision or testing loader entry.
- The USB-powered FTDI TX idles high. During stove power removal it can
  plausibly inject through the PIC RX protection network; with USB removed,
  the stove TX can backfeed the FTDI receiver in the opposite direction. The
  saved loader sessions show nondeterministic reset entry, so this direct cable
  is not qualified for another program frame.
- Controller-side isolation remains recommended for a permanent installation,
  but its stove-facing output must also be target-powered or explicitly
  high-impedance at target VDD=0. An upstream USB isolator or always-powered
  isolated secondary is insufficient by itself.
- The test was performed cold/off and did not validate noise margins while
  motors, igniters, or phase-controlled outputs are operating.
- The stove contains exposed mains circuitry. Perform continuity work only
  while fully disconnected from power.

Protocol framing, live captures, and the read-only test sequence are documented
in [the J3 protocol specification](../protocol/j3-protocol.md) and
[the firmware-2.02 live report](../reverse-engineering/live-fw202-format04.md).
The loader power-boundary evidence and replacement interface requirements are
in the [physical flash-session forensics](../reverse-engineering/physical-flash-session-forensics.md)
and [loader-entry fixture](j3-loader-entry-fixture.md).
