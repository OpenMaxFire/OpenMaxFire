# BixCheck telemetry conversions

This comparison covers the BixCheck 5.0.21 / firmware 2.06, 5.5.00 / 2.70
and 5.5.01 / 2.71 pairings. Firmware 2.02 uses a different telemetry layout.
The evidence is static. No vendor program or appliance was run for this review.

## What the monitor displays

| Field | Interpretation | Limits |
| --- | --- | --- |
| T00 | Board temperature in degrees Celsius and Fahrenheit | BixCheck versions disagree on signedness and overflow. Keep the raw byte. |
| T01 | Thermocouple points | The guide calls these uncalibrated. Do not assign degrees. |
| T02 and T03 | Fan and feed trims in percent, rounded to one decimal | Apply the ±30% conversion to formats 05 and 07 only in this comparison. |
| T04 and T18 | Measured and target fan counts multiplied by 24 for displayed RPM | The sensor conversion still needs independent measurement. |
| T05 | Exhaust phase count and a derived value labeled `us` by BixCheck | This label does not establish physical microseconds. |
| T16 and T17 | Door ticks divided by 3 and drawer ticks multiplied by 16/3 for seconds | Guide-defined units. Physical timer accuracy remains unmeasured. |

The [vendor guide, page 14](../../preservation/original/manuals/1394047.pdf)
gives the timer units and calls the exhaust phase an internal control parameter.
The [telemetry map](../protocol/telemetry-fields.md) describes the full stream.

## Trim precision

All three programs convert the unsigned byte to floating point, read the
format through C08 and select the same path for formats above 2. The arithmetic
is `raw × 60 / 255 − 30`. The monitor uses `%u: %+0.1f %c` and the log
uses `%u, %+0.1f`. The other branch uses a span of 40 and an offset of 20.

| Raw decimal | 0 | 1 | 64 | 127 | 128 | 191 | 254 | 255 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Displayed percent | −30.0 | −29.8 | −14.9 | −0.1 | +0.1 | +14.9 | +29.8 | +30.0 |

Across all 256 inputs, storing the intermediate result as a 32-bit float
and then formatting to one decimal agrees with rounding the Python formula
to one decimal. Integer floor division disagrees on 240 inputs. The two
bytes around the center illustrate why a trim reading alone cannot identify
the mechanical detent.

## Temperature and legacy display quirks

The table type for T00 is 2 in each executable. The conversion code varies.

- **5.0.21** uses `MOVZX` to load Celsius, then divides nine times this
  unsigned value by five, truncates and adds 32. The Fahrenheit argument is
  taken from the 16-bit result.
- **5.5.00 and 5.5.01** use `MOVSX` for Celsius, truncate the signed
  product divided by five toward zero and add 32. A second `MOVSX` from
  `DL` narrows Fahrenheit to a signed byte before formatting.

For example, raw `0xFF` gives 255 °C and 491 °F in the 5.0.21 display
path, versus −1 °C and 31 °F in 5.5.x. Raw `0x36` is 54 °C in both.
The calculated 129 °F becomes −127 °F in the 5.5.x display. These are
predictions from isolated formatter logic, not observed temperatures.
For a normalized reading, interpret Celsius as a signed byte and keep
`trunc(C × 9 / 5) + 32` without wrapping. Exact legacy display emulation
would need the release-specific handling above.

## Exhaust phase units

The three builds all calculate `8.0 − raw × 0.0264`. The first constant
is single precision and the second is double precision. The product is
subtracted before storing a single-precision result. The vendor UI formats
it as `%u: %0.1f us` and the log uses `%u, %0.1f`. For counts 0, 128 and
255, the displayed numbers are 8.0, 4.6 and 1.3 respectively.

There is an important discrepancy with the PIC timing path. Each image
copies bank-0 RAM `0x37` to the T05 payload. The Timer2 interrupt handler
copies this same byte to a countdown at `0x38` and decrements a nonzero
value on subsequent ticks. With `T2CON = 0x04` and `PR2 = 0x42`, the
PIC16F877A has 1:1 prescale and postscale. At the photographed
[10 MHz oscillator](../hardware/bare-controller-photographs.md) the nominal
interrupt period is `(66 + 1) × 4 / 10 MHz = 26.8 µs`. The slope implied
by the BixCheck label would be only 0.0264 µs per count.

| Firmware | T05 source word | Timer2 countdown words | Timer2 setup words |
| --- | --- | --- | --- |
| [2.06](../../reverse-engineering/firmware/2.06/disassembly/Bixby_02060021_PICkit_portable_disassembly.asm) | 0D3C | 01AB–01B5 | 0246–0250 |
| [2.70](../../reverse-engineering/firmware/2.70/disassembly/Bixby_0270_070206_portable_disassembly.asm) | 0E04 | 018F–0199 | 0224–022E |
| [2.71](../../reverse-engineering/firmware/2.71/disassembly/Bixby_0271_080315_portable_disassembly.asm) | 0DED | 018F–0199 | 0224–022E |

A millisecond scale is plausible, but even 26.4 µs differs from 26.8 µs.
The count alone does not resolve the physical reference edge, latency,
zero-count behavior or delivered on-time. Preserve the count and label
the numerical conversion as a BixCheck display value. Do not use it
for timing decisions.

## Reproducing the static comparison

The links below point to `Bixby110UpdateData` in the extracted assembly.
Addresses in the table are hexadecimal virtual addresses in the original
Windows programs. The two trim entries identify their respective multiply
instructions. The phase address identifies the load of 8.0.

| BixCheck | Temperature load | Trim multiplies | Phase load | Phase format string | Trim format string |
| --- | --- | --- | --- | --- | --- |
| [5.0.21](../../reverse-engineering/bixcheck/5.0.21/telemetry-core.asm) | 411072 | 411B67, 411C17 | 411170 | 4403D3 | 4403F2 |
| [5.5.00](../../reverse-engineering/bixcheck/5.5.00/telemetry-core.asm) | 412E8A | 41353E, 41360F | 412FB7 | 443F77 | 443F8A |
| [5.5.01](../../reverse-engineering/bixcheck/5.5.01/telemetry-core.asm) | 413380 | 4136DF, 4139D7 | 412D8B | 444F44 | 444F8A |

For this review, each ZIP member matched its SHA-256 in
[the static analyzer](../../tools/analyze_bixcheck.py). Resolve each
referenced data address using the corresponding archived `summary.json`
PE sections. The file offset is the section's raw pointer plus the virtual
address minus the image base and section RVA. Read the little-endian floats
and NUL-terminated format strings at those offsets. This verifies the
constants and labels independently of the transcribed formulas.
