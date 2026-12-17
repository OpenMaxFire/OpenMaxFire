# Firmware 2.02 telemetry, format 04

The original controller uses a different slot order from the preserved
BixCheck releases. This comparison follows the data back from each UART
payload to its source in the recovered
[2.02 image](../../reverse-engineering/firmware/2.02/disassembly/Bixby_0202_260827_PICkit_portable_disassembly.asm)
and compares the producer and consumers with
[2.06](../../reverse-engineering/firmware/2.06/disassembly/Bixby_02060021_PICkit_portable_disassembly.asm).
Addresses are hexadecimal PIC program words. RAM addresses include the bank.
The [later BixCheck map](../protocol/telemetry-fields.md) supplies the
reference names. There is no matching preserved format-04 vendor display.

| 2.02 slot | Meaning | 2.02 RAM | 2.02 load | 2.06 slot | 2.06 load |
| --- | --- | --- | --- | --- | --- |
| T01 | Signed board temperature byte | 0A1 | 0DA8 | T00 | 0CFD |
| T02 | Thermocouple points | 056 | 0DAF | T01 | 0D05 |
| T03 | Fan trim input | 02E | 0DB7 | T02 | 0D10 |
| T04 | Feed trim input | 02F | 0DBF | T03 | 0D20 |
| T06 | Exhaust fan feedback count | 034 | 0DC7 | T04 | 0D2C |
| T07 | Convection fan command, percent | 029 | 0DCF | T06 | 0D48 |
| T0D, T0E | Ash accumulator | 03A, 039 | 0E64, 0E6C | T0A, T0B | 0D75, 0D7E |
| T10, T11 | Latched feed-on count | 045, 044 | 0E74, 0E7C | T0E, T0F | 0DA6, 0DAF |
| T12, T13 | Feed-off timer setting | 03E, 03D | 0E84, 0E8C | T10, T11 | 0DBB, 0DC3 |

The [producer trace](../../reverse-engineering/firmware/emulation/deep/telemetry-producer-access-summary.csv)
records the reads. The [sender trace](../../reverse-engineering/firmware/emulation/deep/telemetry-slot-matrix.csv)
also shows which paths write the payload at RAM 0CA. T00, T05, T0F and T15
have no fresh assignment in the 2.02 producer. Repeated bytes at those
positions are insufficient evidence for additional fields.

## Temperatures and trims

- **T01** shares its source with CR04 at 11C6. The I²C path at 0473–0497
  receives a byte, stores it in 0A1 and uses XOR 80 on both operands to
  make signed comparisons. Firmware 2.06 uses the equivalent sequence
  at 03BB–03DF with 0A2. Signed Celsius is consistent with the sensor path
  and [later display conventions](telemetry-conversions.md). The controller
  can adjust this byte before transmission.
- **T02** comes from AN1. At 0392–03A7 the firmware skips sampling while
  RB1 is high, selects AN1, starts conversion, stores ADRESH in 056 and
  can clear that value when bit 6 of 030 is set. The corresponding 2.06
  path at 031F–0339 selects channel 1 and stores ADRESH in 057. The guide
  describes the later field as uncalibrated points. A zero or repeated
  reading alone cannot establish a temperature.
- **T03 and T04** also appear at CR09 and CR0A, words 11F3 and 11F7.
  The [register trace](../../reverse-engineering/firmware/emulation/deep/cr-handler-dependencies.csv)
  confirms these addresses. Keep the original bytes for comparison with
  the [live knob captures](live-fw202-format04.md).

For an independent offline channel check, use the two PICkit HEX images in
the respective firmware `extracted` directories with the
[PIC emulator](../../tools/pic14_emulator.py) and
`synthetic_controller_eeprom(4)` or `synthetic_controller_eeprom(5)`.
Start each trial with a fresh emulator and set one ADC input to `0x200`.
Stop with RAM 02C equal to 1 at PC 03A5 for 2.02 or 033A for 2.06.
The AN1 trial produced `0x80` in ADRESH and the destination byte in both
images. The AN2 control produced zero in both. This tests the sampling
path independently of serial request timing.

## Fan signals

**T06** and CR05 (11C9) read the same byte. The
[live no-fuel session](live-fw202-format04.md#bounded-j9j10-and-light-1-correlation)
recorded CR05 moving from 00 to 0C during observed blower operation
and back to 00 after shutdown. The earlier association between T06 and
opening the door is an observation during that test. Firmware identifies
the source as the fan counter.

| Operation | 2.02 | 2.06 |
| --- | --- | --- |
| Set OPTION_REG to BF, clear TMR0 and overflow | 0264–0269 | 0221–0226 |
| Dispatch external interrupt | 0019–001C, 003C–003E, 0196 | 0019–001C, 003C–003E, 0163 |
| Increment 035, test bit 5, reload 82, latch TMR0 in 034, clear counter and overflow | 01AB–01B5 | 0178–0182 |
| Compare 034 with target 033 and adjust phase 037 | 0B79–0B85 | 08E8–08F4 |

Both images count external TMR0 edges without a prescaler. After the reload,
30 passes advance 035 from 82 to A0, triggering the next latch. The initial
window starts at zero and lasts 32 passes. An overflow forces FF, so the
maximum reading may represent saturation. The two steady-state counting
paths support the same **relative scale**. Later BixCheck displays
`count × 24` RPM. That gives a comparison estimate for 2.02 under the same
interrupt frequency and pulses per revolution. Neither an independent
tachometer measurement nor a format-04 BixCheck formatter establishes
absolute RPM here. Preserve the count.

**T07** reads the byte written at 1111 by CW08. The
[offline handler trace](../../reverse-engineering/firmware/emulation/deep/cw-handler-change-summary.csv)
shows the byte changing to 32 hex (50 decimal). The automatic path caps
the value at 100 at 093F–0944. Words 01BE–01C7 add the command to an
accumulator and subtract 100 when it reaches the threshold. Firmware 2.06
uses the same arithmetic at 018A–0193. This establishes a percentage
command, independent of measured motor speed.

## Igniter status and display

T08 samples the display byte 048 at 0DD7. The [alarm history](../api/fault-model.md)
tracks the held pattern independently of the instantaneous display.
T09 at 0DDF reads 02D. The 2.02 igniter routine starts with low bits 7
at 1000–1002 and clears bits 1 and 2 at 1023–1024 or bits 0 and 2 at
1041–1042. CR06 mirrors the two low bits at 11D0 and 11D5. Compare the
paired clear paths at 0FB9–0FBA and 0FD1–0FD2 on 2.06. The API retains
this as `format04_igniter_status_raw`. Initialization alone can produce
07, so that value cannot establish a successful igniter test.

## Three unsigned words

Combine the high and low bytes as `(high << 8) | low` from the same
telemetry cycle. The fields have distinct purposes.

- **T0D and T0E** form the ash accumulator. The feeder path adds an
  increment to 039 and propagates carry into 03A at 0D19–0D1C.
  Firmware 2.06 performs the same operation at 0BA4–0BA7. The 2.02 slots
  alone supply no ash target for a time-to-dump estimate.
- **T10 and T11** form a latched interval. While RB1 is high, 01A4–01A8
  increments the 047/046 counter. At 0CD2–0CE1 the controller stores half
  that count in 045/044 and substitutes 360 for results below 100.
  CR07 extracts `(word >> 4) & 0xFF` at 11E1–11ED. For example, the
  initialization value 02D0 at 1852–1855 yields the cold CR07 value 2D.
  Firmware 2.06 copies the unhalved count at 0B5A–0B5D and applies a
  different limit.
- **T12 and T13** carry the off-time setting. The routine at 07A6
  clears RB1. Words 07BE–07D2 load the interval and copy 03E/03D into
  the working countdown 072/071, decremented at 019A–01A1. The feed
  restart path checks for zero at 0CF9–0CFE before setting RB1 at 0D03.
  Compare 2.06 words 06C8–06F8 and 0167–016E. A constant T13 during a
  fault is consistent with the low byte of this setting.

Those paths establish the raw words. The later conversion of both feed
fields by 120 ticks per second and their sum as a cycle duration would
require separate timing evidence for 2.02, especially given the halving
of the feed-on count.
