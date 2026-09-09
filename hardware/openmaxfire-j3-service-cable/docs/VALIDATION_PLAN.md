# Minimal J3 service/loader cable validation plan

Status: proposed staged qualification; no stage has been executed

This plan is intentionally front-loaded with inspection and zero-write tests.
Passing one stage permits the next stage only; it does not release the cable for
an installed stove or enable physical flashing in OpenMaxFire.

## Global conditions

- Use only an expendable `9067-0604` controller with PIC16F877A on an
  electrically safe bench.
- Remove every mains, igniter, motor, fan, thermostat, sensor, and appliance
  harness not explicitly required by the reviewed bench setup.
- Do not attach a PICkit while the cable or its MCLR branch is connected.
- Use current-limited supplies and appropriately isolated/differential
  instruments until the target reference has been formally classified.
- Preserve photos, instrument models/settings, raw captures, cable serial,
  controller identity, firmware identity, and pass/fail results.
- Stop on any unexpected voltage, heat, smell, reset, UART byte, or target
  state. Do not improvise around a failed gate.

## Stage 0 — identify every physical part

- [ ] Photograph both sides of the purchased ADuM1201 module.
- [ ] Record its complete IC top marking, seller/listing, module markings, and
  dimensions.
- [ ] Trace module VDD/GND/input/output pins to the ADuM pins.
- [ ] Confirm whether both `100 nF` bypass capacitors are present and located
  appropriately.
- [ ] Verify the exact VOL618A suffix, option-1 marking, pin-1 mark, and package.
- [ ] Identify the exact FTDI cable by label, VID:PID, and serial.
- [ ] Positively identify main controller PCB `9067-0604`, U3 PIC16F877A, J3,
  and the five-contact main-board J5.
- [ ] Confirm that the target connector is not the auxiliary igniter-board J5.

**Gate:** every device and connector is positively identified. No unknown or
untraceable breakout is attached to the controller.

## Stage 1 — unpowered continuity and polarity

With USB, target power, and all controller harnesses absent:

- [ ] Repeat and record J5-1 to PIC pin 1/MCLR continuity.
- [ ] Repeat and record J5-2 to PIC VDD pins 11/32 continuity.
- [ ] Repeat and record J5-3 to PIC VSS pins 12/31 continuity.
- [ ] Verify J3-1/J3-2/J3-4 against the established RX/TX/ground map.
- [ ] Verify J3-3, J5-3, J5-4, J5-5, and FTDI CTS# are open at the adapter.
- [ ] Verify no continuity between `GND_HOST` and `GND_TGT`.
- [ ] Verify U301 collector-to-MCLR is open with `RESET ARM` removed.
- [ ] Verify correct resistance through R301 and R302.
- [ ] Check every adjacent connector pair for unintended shorts.
- [ ] Confirm the keyed housings cannot be offset or interchanged.

**Gate:** the recorded netlist matches
[ELECTRICAL_DESIGN.md](ELECTRICAL_DESIGN.md) exactly.

## Stage 2 — module-only two-domain proof

Before connecting a controller, use two isolated, current-limited 5 V bench
domains:

- [ ] Apply target-domain power only and record both supplies and all four UART
  pins.
- [ ] Apply host-domain power only and repeat the measurements.
- [ ] Apply both domains and prove host TX reaches the target output without
  inversion.
- [ ] Prove target TX reaches the host output without inversion.
- [ ] Test static high, static low, and 9,600/19,200-baud patterns in both
  directions.
- [ ] Record FTDI TX `VOH` at the U101 input and compare it against U101's
  worst-case `VIH`; do not approve Rev A from typical values alone.
- [ ] Remove and restore each rail in both orders while capturing the outputs.
- [ ] Confirm no host/target ground continuity develops through supplies,
  instruments, or cable shields.

Before this stage, the electrical review must set numeric allowable reverse
current, off-rail voltage, logic-threshold margin, and glitch-width limits for
the exact module. Qualitative descriptions such as “looks low” do not pass.

**Gate:** correct direction and logic are proven, and every single-supply/ramp
condition meets the recorded numeric limits.

## Stage 3 — optocoupler reset proof off-target

- [ ] Measure `VHOST` and FTDI RTS# high/low levels with the exact cable.
- [ ] Calculate and measure U301 LED current through R301.
- [ ] Confirm RTS# high leaves the phototransistor open.
- [ ] Confirm RTS# low turns the phototransistor on.
- [ ] Verify the target transistor can sink the calculated worst-case MCLR
  pull-up current while keeping its collector below `0.2 * VTGT`.
- [ ] Characterize USB insertion, enumeration, port open, port close,
  application exit, host reset, and cable removal.
- [ ] Verify `RESET ARM` removal prevents every host event from reaching the
  simulated MCLR load.

**Gate:** reset polarity, current margin, and the physical arm disconnect are
proven without a controller.

## Stage 4 — powered controller, UART only

Keep `RESET ARM` removed.

- [ ] Measure main-board J5-2 VDD and J3-4/J5-3 ground relationship on the
  unloaded spare controller.
- [ ] Power the target first, then connect USB.
- [ ] Measure J3-1/J3-2 idle levels and confirm no false BREAK/start condition.
- [ ] Identify firmware using `CR00` and the complete read-only identity set.
- [ ] Complete at least 100 consecutive `CR00` exchanges at 9,600 baud with no
  malformed line, timeout, or identity change.
- [ ] Repeat applicable UART tests at 19,200 baud using a compatible spare
  firmware profile; do not infer support from a silent 2.02 target.
- [ ] Disconnect USB first, then target power, while capturing both rails and
  J3 signals.
- [ ] Repeat host-only and target-only tests with the controller attached and
  measure any back-power into PIC VDD.

**Gate:** UART and partial-power behavior meet the signed limits. Any
unacceptable back-power promotes the project to the buffered combined adapter.

## Stage 5 — controller MCLR proof

Transmit no loader or application bytes during the first reset tests.

- [ ] Measure released MCLR before attaching the optocoupler branch.
- [ ] Attach the branch with `RESET ARM` still removed and prove no change.
- [ ] Set RTS# inactive, fit `RESET ARM`, then assert RTS# deliberately.
- [ ] Verify asserted MCLR is below `0.2 * VDD` and released MCLR is above
  `0.8 * VDD`.
- [ ] Capture reset-low duration, fall/rise edges, release behavior, oscillator
  restart, J3 TX/RX, and controller VDD.
- [ ] Verify the PIC restarts normally and returns the same application
  identity after reset.
- [ ] Repeat USB/port/software failure events with `RESET ARM` removed and prove
  they cannot reset the PIC.

**Gate:** MCLR reset is repeatable, within data-sheet thresholds, produces no
  rail disturbance, and defaults disconnected for ordinary service.

## Stage 6 — zero-write loader entry

No `E3` frame is permitted in this stage.

For each cycle:

1. Open/configure the UART at 9,600 8N1 and drain receive buffers.
2. Establish RTS# inactive, then fit/enable `RESET ARM` under the controlled
   bench procedure.
3. Assert MCLR for the characterized interval while transmitting nothing.
4. Release MCLR and send a complete `EA` at the scope-qualified delay.
5. Require exactly `EB`.
6. Send `ED` and require exactly `E4`.
7. Remove/disarm the MCLR link.
8. Wait for application handoff and verify the same controller identity.

- [ ] Complete 100 consecutive successful cycles.
- [ ] Preserve a byte-exact and waveform record for representative early,
  middle, and late cycles.
- [ ] Audit the complete traffic log and prove zero `E3` bytes/frames were sent.
- [ ] Repeat port-open/close and process-failure cases with `RESET ARM` removed.

**Gate:** 100/100 zero-write cycles pass with stable identity and no rail,
UART, reset, or traffic anomaly.

## Stage 7 — decision, not automatic continuation

After Stage 6, publish a dated qualification report and choose one path:

- approve schematic capture of the bare-chip minimal cable;
- retain the cable for UART only and investigate loader timing further; or
- stop the minimal design and promote the combined adapter.

Stage 6 does **not** authorize physical programming. Any future `E3` test needs
the separate project-wide J3 flasher qualification, an authenticated recovery
image, expendable hardware, and proven external PICkit readback/recovery.

## Required result record

At minimum, record:

| Field | Required value |
| --- | --- |
| Date/operator | UTC timestamp and operator |
| Controller | PCB, PIC, controller serial, firmware/data format/build |
| Cable | revision, serial, complete as-built BOM |
| FTDI | model, VID:PID, serial, host OS/driver |
| Instruments | model, serial, probes, bandwidth, grounding method |
| Supply | model, voltage/current limits, power order |
| Limits | approved numeric pass/fail thresholds |
| UART | baud, frame count, errors, raw capture hashes |
| Reset | low/high voltage, pulse width, release-to-EA delay |
| Loader | EA/EB count, ED/E4 count, E3 count |
| Partial power | reverse current and off-rail voltage in every condition |
| Outcome | pass/fail, anomaly list, reviewer |
