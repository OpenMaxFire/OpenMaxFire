# Safety policy

> **Modify your stove at your own risk.** To the extent permitted by law,
> OpenMaxFire is not responsible or liable for malfunctions, a bricked
> controller, stove damage, fire, injury or property damage caused by tampering
> with or modifying a stove, its wiring or its firmware.

This project interacts with a mains-powered solid-fuel appliance containing hot surfaces, moving mechanisms, igniters, fans, and combustion-safety logic. Reverse-engineering evidence is not a substitute for appliance-service training or the factory manual. The preserved [MaxFire Model 115 owner manual](preservation/original/manuals/7346103.pdf) remains the primary source for factory installation, operation, maintenance, clearances, and venting instructions.

## Non-negotiable boundaries

- Disconnect mains power and allow the stove to cool before opening, cleaning, or servicing it. Never operate it with the side panel removed.
- Operate only with the hopper door closed and the firebox door and ash drawer fully latched. The factory manual says a firebox door left open for about one minute or an ash drawer left open for about 20 minutes causes shutdown; opening the drawer also disables the ash dump and blocks startup.
- On the validated 9067-0604 controller, J3-1 is stove RX, J3-2 is stove TX,
  and J3-4 is ground. Unpowered continuity checks traced J3-3 to the PIC
  logic supply (VDD) through approximately 100 ohms. The 2026-09-10 bench
  measurement was 4.95 VDC from J3-3 to J3-4. The P0 cable uses that rail only for the ADuM1201 target side. Available current,
  source impedance, ramp behavior, and other board revisions remain
  unqualified; remeasure before connection and never inject adapter VCC into
  J3-3.
- Do not connect standard RS-232 voltage levels directly to J3. Historical
  functional UART tests used an FTDI TTL-232R-5V-WE with black/GND on J3-4,
  orange/adapter-TX on J3-1, yellow/adapter-RX on J3-2, and no VCC connection.
  That establishes pin direction, logic family, and baud behavior when
  communication succeeds; it does not establish a safe electrical reference,
  isolation, or partial-power behavior. The preserved photograph marked
  incorrect shows orange and yellow reversed; do not copy it.
- Do not describe a software receive-only capture as electrically passive.
  Opening a PC serial device can transition DTR/RTS before any payload byte is
  sent. The serial layer now requests both inactive before open, but software
  cannot eliminate driver/enumeration glitches. On the P0 cable, FTDI green
  RTS# and brown CTS# must remain physically disconnected and individually
  insulated.
- Use current limiting, protection, and preferably galvanic isolation during initial electrical characterization.
- Do not issue undocumented writes, Checkout actuator commands, or firmware updates on a running production stove.
- Do not operate an unrecognized exact controller identity through a nearby
  firmware or data-format profile. Firmware 2.73 is explicitly unsupported
  until an authenticated image and profile are preserved; every other unknown
  identity also fails closed. Some Bixby releases are missing from the
  archive. Email [contact@openmaxfire.com](mailto:contact@openmaxfire.com)
  or [open a GitHub issue](https://github.com/OpenMaxFire/OpenMaxFire/issues/new?template=preservation_lead.yml)
  with your [model and version](SUPPORT.md#report-unsupported-firmware)
  to request support.
- Keep factory combustion control, interlocks, shutdown behavior, front-panel control, and thermostat operation intact.
- Back up all readable configuration and calibration data before modifying a controller you intend to use. The disposable diagnostic below assumes the entire contents of the selected spare may be lost.
- Treat remote ON as safety-sensitive. It must require verified stove state, fresh telemetry, command acknowledgement, and appropriate physical conditions.
- Firmware flashing can temporarily leave the stove non-functional if interrupted. Preserve a known-good image and recovery method first if the target needs to be returned to service.
- The original firmware-2.02 PIC is preservation media. Its sole pre-write
  complete read is preserved; the chip was subsequently programmed once during
  the 2026-08-30 emergency restore, so later reads cannot retroactively become
  independent pre-write captures. Do not Program or Erase it again absent
  an explicit recovery need, and stop if any read reports CP/CPD as enabled or
  unknown. Clearing PIC16F877A protection requires a destructive chip erase.
  Follow the [PICkit 3 preservation boundary](docs/guides/pickit3-firmware-preservation.md).

## Bench power and programming

- Never connect a loose controller to mains through an improvised power cord.
  A fuse, wire color or plug blade width cannot establish the connector pinout.
  See the [power input reference](docs/hardware/maxfire-motherboard-pinout.md#power-input-and-repeated-labels).
- Never attach the PICkit to an installed appliance. Keep discovery off
  and do not probe, reset or program a mains-connected controller. Use a
  removed spare in an isolated socket or a cold, isolated low-voltage
  bench fixture with all loads disconnected. Disconnect all power and USB
  before changing any connection. The PIC needs power during reads and
  writes. Keep PICkit target power off on a board or any externally
  powered target. Reserve programmer power for a removed chip alone in an
  isolated socket with no other supply.
- On the 9067-0604 main board, the 40-pin PIC16F877A uses DIP pins 25
  and 26 for J3 serial data and 40 and 39 for J5 programming data and
  clock. Separate pins prove neither electrical isolation nor safe joint
  attachment. Follow the fixture's electrical requirements. Both cables
  may stay attached only on a fixture qualified for both. Stop J3 traffic
  before PICkit operations. The programmer can hold the PIC in reset.
  Finish those operations and confirm reset is released before using J3.
  Closing a port provides no electrical isolation. A traced connector
  alone cannot qualify in-circuit programming. The igniter board also
  uses J5 for a mains circuit. See the [J5 service guide](docs/guides/j5-service-safety.md).
- The [desktop, browser and terminal app](docs/app/README.md) starts disconnected.
  Ordinary monitoring is read-only. Dedicated Service actions can erase and
  write a physical PIC. The image builder works offline without device access. A
  successful simulated action cannot confirm safe operation of a real stove.
- Both [bootloader extracts and prototype builds](docs/reverse-engineering/bootloader.md)
  are partial images. Never program one as a complete chip. The custom loader
  has only been exercised in software. Its integrity checks cannot establish
  that an application is safe to run on an appliance.

## Destructive spare-chip diagnostic

The source-only [J3 write test](docs/guides/disposable-spare-write-test.md)
overwrites a labeled spare with a fixed idle loop, without application
preflight or a rehearsal. It requires a known stock or OMF1 loader, a cold
load-free isolated bench with no mains connection, stable power and explicit
operator consent. No recovery history or calibration plan is needed for a
spare designated for destruction.
Keep the original chip out of the fixture. Treat the spare as unusable
until restored and verified externally. No software can establish isolation
or determine which physical chip the operator installed.

## Firmware-flashing boundary

The generic CLI/API loader path remains unavailable on physical transports:
`flash` is planning-only, and generic raw/register paths reject loader bytes
and `CW0FC4`. A separate prototype implementation is tied specifically to the
target-powered ADuM1201/manual-reset cable. `loader-rehearsal` can send only
`EA` and `ED`. `bench-flash` now performs and verifies one fresh rehearsal
in the programming session. A standalone rehearsal and prior logs are optional.
The writer still requires exact image, identity and EEPROM checks, tested
external recovery, host sleep inhibition and durable recovery state. Physical J3 recovery remains disabled.

The bare-FTDI/manual-AC/BREAK method remains retired. The later direct FTDI
green RTS# through a diode to J5-1/MCLR experiment is also rejected: it reset
the controller on port open, close, and other state transitions. Do not retry
it by changing diode polarity or RTS software state. The P0 cable uses isolated
TX/RX, physically parked control wires, one retained handle, and manual target
reset on safely powered spare hardware.

If a historical session may have sent an `E3`, preserve it and keep the stove
out of operation until the whole chip is verified or restored through the
[external-programmer recovery procedure](docs/guides/pickit3-emergency-recovery.md).
Historical
`RECOVERY_REQUIRED.txt` instructions that mention `--recover-from-session` are
preserved evidence but are superseded; the current J3 replay path is locked.
The 2026-08-30 original-controller restore produced a normal boot and matching
J3 identity/EEPROM, but it lacked a saved post-program whole-chip readback and
was not exercised on a spare; it is an observed one-time recovery, not a
qualified process. Do not assert that merely owning a PICkit, spare chip, or
known-good file proves recovery: authenticate the image, program it, read the
whole chip back, and exercise it on a spare PIC/controller first.

Repetition is optional for studying reliability on the bench. Production
qualification still requires multiple specimens, different hosts, controlled
interruption tests and independent readback. Bench results alone cannot
authorize a production-stove write.

The resident loader always uses 9,600 baud. A target 2.70/2.71 application uses
19,200 only after handoff. Do not reconnect igniters or operate the stove after
a data-format migration until the vendor calibration/Format procedure is
complete. See the [guarded flashing guide](docs/guides/safe-j3-firmware-flashing.md),
the [manual-reset procedure](docs/guides/manual-reset-j3-flashing.md), the
[fixture requirements](docs/hardware/j3-loader-entry-fixture.md), and the mandatory
[sacrificial-hardware qualification plan](docs/guides/j3-flasher-qualification.md).

## Fail-out-of-the-way requirement

A disconnected, crashed, unpowered, or removed OpenMaxFire device must not
prevent normal factory operation. Home Assistant, Wi-Fi, Ethernet, MQTT, the
ESP32, and the cross-platform service tool are optional supervisory layers,
never required safety controllers.

Factory Checkout functions that directly drive the feed mechanism, burn/ash plates, air pump, igniters, or fans remain isolated from the normal user API.
