# BixCheck feature-parity target

The cross-platform OpenMaxFire application targets the behavior of
[BixCheck 5.0.21, 5.5.00 and 5.5.01](../reverse-engineering/bixcheck-comparison.md)
for the 2.x controllers. Evidence for 2.02 comes from the firmware image and
recorded sessions. Windows and Linux are first-class targets. Support for
macOS is best effort. The [permanent ESP32 controller](../ARCHITECTURE.md)
has a much smaller scope.

### Compatibility boundary

Compare the exact firmware version, build and data format with a supported
profile before interpreting readings. The PIC emulator returned replies to
`CR08`, `CR0B` and `AR02` on all four 2.x versions. The [recorded replies](../preservation/README.md#identity-checks)
show why a format number alone cannot distinguish 2.70 from 2.71.
The [telemetry map](../api/telemetry.md) also varies by firmware.

## Connection and identity

- Enumerate and open PC serial ports.
- Select the stove family/version and validate communications.
- Read stove software version, database/data-format version, internal checksum, serial number, production date, and model name.
- Provide raw request/response capture and replay for research.
- Recover cleanly from stale or partial frames.

## Monitor and normal control

See the [telemetry API and evidence limits](../api/telemetry.md) and
[recording API](../api/telemetry-logging.md). The following items describe
the target. Physical outcomes still require verification.

- Live current/target heat level and operating state.
- [Normal control](../api/control.md) verifies ON, OFF, UP, DOWN and a target
  level in simulation. [Recorded evidence](../reverse-engineering/control-replay.md)
  includes startup silence and separate Cooldown and Off observations.
- Ambient/control-board temperature and exhaust thermocouple value.
- Exhaust-fan measured/target values and phase control value.
- Convection-fan level, igniter state/current, panel LEDs, alarms, flags, IIC status, feed timing, ash values, and door/drawer timers.
- Blocked-flue warning/detected/shutdown state and history.
- Lean-burn/low-temperature indicators where exposed.
- Thermostat, fuel-selection switch, front-panel switches, and trim-pot modes/readings.

## Configuration and calibration

The [offline settings API](../api/configuration.md) covers both banks on
all four profiles. Vendor calculation and report comparisons apply to the
three 5.x pairings. Identity and Format are preview-only. Physical execution
remains disabled. The following list describes the vendor feature target.

- Complete configuration/EEPROM readback.
- Save, compare, restore, and print durable backups.
- Read and write individual calibration values.
- Fuel A and Fuel B calculations for model, altitude, fuel, fan curve, and feed-wheel selections.
- Fan, feed, ash, startup, igniter, ash-dump, and convection-fan calibration.
- Serial-number, production-date, model-name, checksum, and data-format handling.
- Full configuration format/individualization workflow with version guards and verification.
- Calibration wizard and post-firmware-update recalibration.

## Logging and diagnosis

- Selectable telemetry fields.
- Start, hold, resume, and stop logs.
- Stable CSV and JSON formats with timestamps, identity, units, and raw values.
- Long-term logging and graphs without requiring proprietary software.
- Capture files suitable for offline parser tests.

## Factory Checkout

See [offline reports and evidence requirements](../api/checkout.md).

- All 45 documented interactive/automatic tests.
- Operator identity, test timing, pass/fail/not-performed result, diagnostic hints, and complete report.
- Direct tests for front panel, LEDs, door and ash-drawer switches, plate drive, air pump, convection and exhaust fans, igniters, feed motor/sensor, thermocouple, thermometer, thermostat, fuel switch, and trim pots.
- Safety isolation between Checkout actuator control and the ordinary API.

## Firmware servicing

Firmware servicing remains a parity target. The generic CLI supports
authenticated offline planning. The [P0 manual-reset bench workflow](../guides/manual-reset-j3-flashing.md)
has an experimental stock writer. The separate
[disposable spare diagnostic](../guides/disposable-spare-write-test.md)
can only write a fixed idle test program. Each `bench-flash` session verifies one
fresh zero-write rehearsal before it can send `E3`. All expendable-hardware
interlocks still apply. The repository has no verified P0 firmware update.

- Identify installed firmware and expected database format.
- Load embedded or external firmware.
- Communicate with the stove downloader/bootloader.
- Flash firmware with progress, retry/recovery, and compatibility checks.
- Support the distinction between `_Downloader.hex` and PICkit-programmer images.
- Verify the result and guide post-flash calibration.

## Help and preservation

- Contextual help for every service operation.
- Versioned protocol/register documentation.
- Preserve original vendor files, hashes, provenance, disassembly, derived work, and modified firmware separately.
