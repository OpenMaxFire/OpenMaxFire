# Checkout inputs 25–32

`evaluate_checkout_input(number, profile, observations)` evaluates a single
record without opening a port. Supply integer register bytes and set
`fresh=True` only for a current observation of the requested input. If
working from a snapshot, pass its `stale_fields` as well. Record the
operator's judgment as a boolean and any explanation in `notes`.

| Test | Read | Operator evidence | Decision |
| --- | --- | --- | --- |
| 25 | CR04 | `plausible` | The operator assesses the reported temperature. BixCheck supplies no numeric threshold. |
| 26 / 29 | CR09 / CR0A | `position_confirmed` | Low accepts 0–3. |
| 27 / 30 | CR09 / CR0A | `position_confirmed` | High accepts 252–255. |
| 28 / 31 | CR09 / CR0A | `position_confirmed` | Center detent accepts 121–134. |
| 32 | None | `connected` | Visual observation. Optional raw thermocouple points cannot establish a connection. |

For example, a caller can show the reading before collecting the operator's
answer. These example inputs are synthetic.

```python
from openmaxfire import PROFILES_BY_KEY, evaluate_checkout_input

profile = PROFILES_BY_KEY["fw206-format05"]
reading = {"CR04": 21, "fresh": True}
pending = evaluate_checkout_input(25, profile, reading)
print(pending.observations["board_temperature_c"])  # 21
answer = {**reading, "plausible": True, "notes": "Compared with room thermometer"}
result = evaluate_checkout_input(25, profile, answer)
```

An empty record gives `not_run`. Incomplete or stale evidence gives
`indeterminate`. For 25 and 32 a negative operator answer gives `fail` when
the required evidence is present. For trims, a position that was never
confirmed gives `indeterminate`. A note or confirmation cannot override
the measured byte. The range comparison is inclusive and uses decimal
values. Firmware 2.02 has no paired BixCheck release, so its trim comparisons
remain `indeterminate` with `in_vendor_range` reported separately.

## What the three programs check

The interactive index is the test number minus four. The original
[Windows packages](../../preservation/original/vendor-packages/) contain
these jump tables, listed as hexadecimal virtual addresses.

| Disassembly | Send action | Read result | Analyze result |
| --- | --- | --- | --- |
| [5.0.21](../../reverse-engineering/bixcheck/5.0.21/checkout-core.asm) | 43E030 | 43E088 | 43E118 |
| [5.5.00](../../reverse-engineering/bixcheck/5.5.00/checkout-core.asm) | 441030 | 441088 | 441118 |
| [5.5.01](../../reverse-engineering/bixcheck/5.5.01/checkout-core.asm) | 442030 | 442088 | 442118 |

All three resolve to the same code paths for these tests.

- **25** sends a C04 read at `4030FC`. Lines 49–100 sign-extend Celsius,
  compute `trunc(C × 9 / 5) + 32` and narrow Fahrenheit to a signed byte.
  The result contains unwrapped `board_temperature_f` and, for paired
  hosts, `bixcheck_checkout_temperature_f`. For 54 °C these are 129 °F and
  −127 °F. This differs from the [5.0.21 Monitor](telemetry-conversions.md).
- **26–31** enter the read routine at `403320` or `4032CA` and delay
  500 ms before reading C09 or C0A. The analyzer targets in order are
  `403650`, `4036F8`, `4034C9`, `40349F`, `403475` and `403439`.
  Lines 275–322 and 396–440 compare unsigned values. The evaluator assumes
  the supplied reading was taken with the knob settled.
- **32** has no send action or register predicate. Its read and analysis
  entries return at `4032AB` and `4033A0`. The
  [interactive record](../../reverse-engineering/bixcheck/5.5.01/checkout-tests.csv)
  asks the operator to verify the plug.

## Controller evidence

The [addressed reads](../../reverse-engineering/firmware/emulation/deep/cr-handler-dependencies.csv)
and [periodic telemetry](../../reverse-engineering/firmware/emulation/deep/telemetry-producer-access-summary.csv)
share RAM sources. The following hexadecimal PIC word addresses identify
the CR04, CR09 and CR0A loads in that order.

| Firmware | CR load addresses | Board / fan / feed slots | Thermocouple points |
| --- | --- | --- | --- |
| 2.02 | 11C6 / 11F3 / 11F7 | T01 / T03 / T04 | T02 |
| 2.06 | 11A6 / 11D3 / 11D7 | T00 / T02 / T03 | T01 |
| 2.70 | 1297 / 12C4 / 12C8 | T00 / T02 / T03 | T01 |
| 2.71 | 1275 / 12A2 / 12A6 | T00 / T02 / T03 | T01 |

The samples can differ in time. At the end of the
[physical 2.06 Prefill recording](../../research/live/2026-08-30-fw206-compatibility/live-qualification/accidental-on-off-monitor-traffic.jsonl)
CR09 was 99 and T02 was 98. The evaluator requires the addressed read.

The [2.02 physical detents](live-fw202-format04.md#trim-potentiometers)
were 120 for fan and 121 for feed. Fan falls one count below the preserved
vendor window. Feed sits on its lower boundary. The
[2.02 ADC paths](../../reverse-engineering/firmware/2.02/disassembly/Bixby_0202_260827_PICkit_portable_annotated.asm)
at `03DB–03EB` and `03EF–03FF` select AN3 and AN4 and store the high ADC
bytes at RAM 02E and 02F. The [ADC simulations](../../reverse-engineering/firmware/emulation/deep/adc-scenarios.csv)
timed out for 2.02. Only the later profiles have the corresponding
[successful sweeps](../../reverse-engineering/firmware/emulation/deep/adc-effects.csv).
The [offline tests](../../tests/test_checkout_inputs.py) exercise every trim
byte on each paired profile. A physical Checkout run is still unverified.
