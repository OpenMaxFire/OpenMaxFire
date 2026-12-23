# Signal paths and firmware checks

[Board map](README.md) · [Path register](traces.csv) · [ADC event table](adc-startup.csv)

**J17 remains unidentified.** The owner found a plausible analog path to the PIC through U21. The other side of that amplifier sits by J18, the labeled flame sensor. Nothing in this record establishes an available hopper sensor connection.

## J17, J18 and U21

In landscape view U21 pin 1 is at the lower left. Pin numbers below refer to the physical IC, even where the symbol is incomplete. The project uses an LMC6482 symbol for the LMC6462 marking. The first three pins are represented in unit A. The second channel and the supply pins still need their schematic units.

| U21 | Function | Evidence on this board |
| --- | --- | --- |
| 1 | A output | Owner traced this to U3.2 and one end of R100. |
| 2 | A inverting input | Owner traced a junction here with R99 and the opposite end of R100. |
| 3 | A non-inverting input | R101/R102 area is a lead. The bias source, exact endpoints and values remain open. |
| 4 | Negative supply | Unit C absent. Confirm the physical return. |
| 5 | B non-inverting input | Unit B absent. Trace the red and yellow input networks independently. |
| 6 | B inverting input | Unit B absent. Check the feedback network. |
| 7 | B output | Owner reported a 0 display to U3.3. Record the meter range and shorted-probe value on a repeat check. |
| 8 | Positive supply | Owner reported a 0 display to U3.11 and an open reading to U3.3. Unit C absent. |

### Channel A working sketch

This sketch represents the owner's final trace report. The arrows and junctions have no KiCad net assignments yet.

~~~text
J17 round pad ── R99 ───┬── U21 pin 2  (A −)
                        │
                       R100
                        │
U3 pin 2  (RA0/AN0) ────┴── U21 pin 1  (A output)

J17 square pad ──────────── reported circuit common
U21 pin 3  (A +) ────────── bias path unresolved
~~~

The reported layout puts R100 in a feedback path. An early reading between the connector and the PIC could therefore include several paths through the assembled circuit. The reported R100 readings near 1 kΩ and changing readings across R99 and the other resistors do not establish individual part values. The exact reference rail and channel gain remain open.

### Channel B and the sensor label

The housing beside the words **Flame Sensor** is J18. The lower square position is beside Yellow and the upper position is beside Red. The owner identified R97 and R98 as possible parts of this path. Their destinations on U21 are unverified. The manual's thermocouple assignment, the U21.7 to U3.3 meter report and the firmware's AN1 path are three pieces of evidence. An end-to-end trace from the connector through both input networks would tie them together.

## Pin 8 and the proposed hopper sensor

**U3.8** is RE0/AN5 on the PIC. **U21.8** is the amplifier supply. The owner saw no obvious connection at U3.8 during socket inspection. An unused-looking pad can still have a hidden trace or a digital function. No modification or sensor connection is qualified. Preserve U3.2 and U3.3 as occupied candidates and keep any interposer or level-sensor proposal separate from the original-board drawing.

## What the four stock applications did at startup

A read-only emulator replay used the four application images, a fresh synthetic settings image of the expected format and a limit of 250,000 instructions per trial. AN0 was set to `0x100`. The [17 recorded events](adc-startup.csv) are writes to ADCON0 with GO/DONE set. The table gives the instruction word addresses in hexadecimal. To repeat the check, initialize a fresh PIC16F877A for each entry in the emulator’s `APPLICATION_SPECS` with `synthetic_controller_eeprom`. Log the channel and ADCON1 before each qualifying write in `_write_effective`. At these sequential writes the program counter has already advanced one word, so the instruction address is PC minus one.

| Firmware | AN0 setup | AN1 | AN2 | AN3 | AN4 | AN5–AN7 |
| --- | --- | --- | --- | --- | --- | --- |
| 2.02 | 1808 | 03A0 | 03B7 | 03E7 | 03FB | None observed |
| 2.06 | — | 0335 | 033E | 036C | 0375 | None observed |
| 2.70 | — | 030B | 0314 | 0342 | 034B | None observed |
| 2.71 | — | 030B | 0314 | 0342 | 034B | None observed |

**The 2.02 exception matters.** At 1808, ADCON0 receives `07` while ADCON1 is `06`, the digital configuration. The [emulator](../../../tools/pic14_emulator.py) logs a conversion whenever the GO bit is written. The regular AN1–AN4 events occur with ADCON1 at `09`. Counting that single AN0 event as a working J17 sensor reading would overstate the evidence.

The earlier [128-case ADC sweep](../../../reverse-engineering/firmware/emulation/deep/adc-scenarios.csv) shows the same event pattern. For 2.02 the CR09 and CR0A stimulus reads timed out. Their appearance in the changed-register column is inconclusive. The [separate channel test](../../reverse-engineering/format04-telemetry.md#temperatures-and-trims) links AN1 to T02 in 2.02 and 2.06. T02 reports raw points. Converting them to temperature requires calibration. These short startup runs do not exclude later sampling or digital I/O.

## Other signals to trace

| Function | Known behavior | Physical question |
| --- | --- | --- |
| Trim controls | AN3 to CR09 and AN4 to CR0A. Both knobs have live evidence. | Identify individual J8 positions and intervening parts. |
| Exhaust speed | RA4/T0CKI counts pulses. CR05 reports a count. | Trace J10 and the conditioner before naming an RPM conversion. |
| Feed cycle | RD0 supplies the edge input, CR02.4 the instantaneous state and CR07 the timing result. | Establish whether J9 carries this signal on 0604. |
| Switches and panel | RD3 is a multiplexed input. RD1 and RD4 report fire door and ash drawer. RB4 reports thermostat state. | Trace U19, J6, J7 and J11. Confirm each select line and physical polarity. |
| Output bank | U8–U17 are beside Q1–Q10. U12 is a different driver type. | Trace both sides of each driver before assigning any J12–J15 load. |
| Empty J16 | A visible path appears to join its upper round pad to U20.4. The owner reported a possible mains path at U20. | Keep this site in the power-circuit review. Both endpoints and the intended load remain unverified. |

See the [firmware and switch evidence](../maxfire-motherboard-pinout.md) and [register map](../../protocol/register-map.md). An observation at a CPU pin does not by itself identify the cable at the other end.
