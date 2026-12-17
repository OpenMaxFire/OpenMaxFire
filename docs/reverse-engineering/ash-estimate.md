# Time to ash dump

`estimate_time_to_ash_dump(snapshot, configuration)` reconstructs the BixCheck
Monitor estimate for 2.06/05, 2.70/07 and 2.71/07. It reads a typed snapshot
and a checksum-valid `ConfigurationImage` from the same controller. It performs
no serial I/O. The estimate describes the vendor's display under the current
feed conditions. It does not predict safe access to the appliance.

The [BixCheck guide](../../preservation/original/manuals/1394047.pdf), page 14,
calls the result approximate. The telemetry tables give this computed value
key V1B in 5.0.21 and 5.5.00, and V1C in 5.5.01. There is no dedicated T frame
for the countdown.

## Calculation

1. Read the state from T09. Family 3 uses level 1. Families 4 and 5 select
   level `(T09 & 7) + 1`. The separate target display derived from T14 does
   not select the increment. Family 6 displays `Imminent` even without a
   configuration image. The remaining states yield no numeric estimate.
2. Read CR02 bit 2. A set bit selects Fuel A and A50–A57. A clear bit selects
   Fuel B and A80–A87. Each bank has eight unsigned ash increments. Use the
   chosen level and treat an increment of zero as one for this calculation.
3. Use the T0A/B ash level, T0C/D ash target, T0E/F feed-on ticks and T10/11
   feed-off ticks. All four are big-endian unsigned words. Floor the ash
   level at 100, then floor the target at that adjusted level.
4. Truncate the number of cycles **before** multiplying by cycle duration.
   The vendor stores cycle duration in single precision.

```text
cycles = (adjusted_target - adjusted_level) // effective_increment
seconds = cycles * binary32((on_ticks + off_ticks) / 120)
hours = trunc(seconds / 3600)
minutes = trunc((seconds - hours * 3600) / 60)
hundredths = trunc((binary32(seconds) - hours * 3600) / 36)
```

The display uses hours and minutes. The vendor log uses hours and hundredths
of an hour, with a separate single-precision reload. For example, 180 cycles
of ten seconds give `00:30` on the display and `00.50` in the log. A zero
numeric countdown and the explicit `Imminent` state are separate outcomes.
Use `seconds` for calculations. A single-precision reload can round the
total up to the next hour after the hour digit has already been saved. In
that case the vendor's `%0.2d.%0.2d` format produces a suffix of `.100`.

## Evidence

These line numbers refer to the preserved `Bixby110UpdateData` disassemblies
linked in the first column. Table keys and calibration addresses are in each
release's adjacent `data-elements.csv`.

| Program | T09 state and level | Ash level / target stores | Feed duration | Estimate and formatting | Fuel B / startup branches |
| --- | --- | --- | --- | --- | --- |
| [5.0.21](../../reverse-engineering/bixcheck/5.0.21/telemetry-core.asm) | 1983–2008 | 1891 / 1857 | 2054–2088 | 1433–1558, 2988–2995 | 3029–3032 / 2363 |
| [5.5.00](../../reverse-engineering/bixcheck/5.5.00/telemetry-core.asm) | 2238–2263 | 2161 / 2133 | 2490–2524 | 1773–1901 | 2848–2851 / 3188 |
| [5.5.01](../../reverse-engineering/bixcheck/5.5.01/telemetry-core.asm) | 1745–1770 | 2545 / 1851 | 2332–2367 | 1942–2075 | 3108–3111 / 3372 |

The raw executables in the [preserved packages](../../preservation/original/vendor-packages/)
also provide the following cross-checks. Addresses are hexadecimal virtual
addresses in the respective Windows image. The CR02 mask is `04` and the
cached bank selector is zero for Fuel A and one for Fuel B. The constants
are three consecutive binary32 values, 3600, 60 and 36.

| Program | Fuel A / B selector stores | Constants start | Feed ticks per second, 120 |
| --- | --- | --- | --- |
| 5.0.21 | 418A5C / 4190A7 | 440448 | 440474 |
| 5.5.00 | 41B0B8 / 41B577 | 443FE0 | 44400C |
| 5.5.01 | 41B3D8 / 41B95B | 444FE0 | 44500C |

The state family is cached from the high digit of the formatted T09 value
before its bit-7 mask. The estimator therefore declines high-bit states
even when the ordinary state decoder can identify the normalized family.

## Limits and verification

Run `PYTHONPATH=src python -m unittest discover -s tests -p test_ash.py`
from the repository root. The replay test combines the
[physical 2.06 Prefill capture](../../research/live/2026-08-30-fw206-compatibility/live-qualification/README.md)
with the [post-repair EEPROM image](../../research/live/2026-08-30-fw206-compatibility/checksum-repair/post-coldboot-eeprom.json).
The recorded values are ash level 0, target 16000, feed ticks 1300 and 6276,
and Fuel B at startup with an increment of 9. These yield 1766 cycles,
`30:58` and `30.97` in the reconstruction. Only the inputs were recorded.
The controller had no fuel during that capture.

- The library returns `unavailable` with a reason for unsupported profiles,
  absent or stale state, missing fuel selection, an incomplete or mixed
  telemetry sweep, and missing or invalid configuration. It declines values
  above 255 hours because the vendor stores the displayed hour in one byte.
  For inactive states the API reports no estimate instead of formatting the
  vendor's numeric undefined-state string.
- Checksum and format verification cannot prove which stove supplied an
  image. Use the configuration obtained for that exact controller. Recalculate
  with current settings and a fresh sweep when the fuel or level changes.
- The Windows programs update cached state while handling incoming traffic.
  The pure API evaluates one coherent set of inputs. It does not reproduce
  intermediate screen refresh timing.
- [Offline tests](../../tests/test_ash.py) cover both fuel banks, startup,
  operating and ramp levels, integer and binary32 boundaries, missing inputs
  and sweep changes. The calculation comes from static analysis. A matching
  BixCheck screen and log from real running hardware remain unverified, as
  does agreement with the actual time of the next dump.
