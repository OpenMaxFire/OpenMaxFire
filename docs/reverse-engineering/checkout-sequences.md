# Checkout tests 41–45 from recorded observations

BixCheck scores the four igniter rows in **two pairs**. The feed test
requires **51 consecutive acceptable observations in at most 120 iterations**.
One ordinary status read cannot establish either sequence.

The [offline evaluator](../../src/openmaxfire/checkout_sequences.py) accepts
data from a single attempt. It has no transport, delay, actuator or cleanup
operations. A pass means that supplied evidence met the reconstructed
software criteria. It does not prove heat, movement or a safe final state.

## Using the API

Call `evaluate_checkout_sequence(number, profile, observations, cancelled=False)`
once per group. It returns a tuple of `CheckoutResult` objects with source
`offline_sequence`. Each includes the original trace and the paired BixCheck
version. The duration of a paired observation is shared by both rows.

| Requested number | Rows returned | Required observations in order |
| --- | --- | --- |
| 41 or 42 | 41, 42 | Scan phase, 60 CR03 cycles, one final CR06 |
| 43 or 44 | 43, 44 | One separate follow-up CR06 |
| 45 | 45 | CR07 until the first pass or iteration 120 |

A synthetic follow-up example for firmware 2.71 gives opposite results
for the two sides. The thermostat bit has no effect.

```python
from openmaxfire.checkout_sequences import CheckoutObservation, evaluate_checkout_sequence
from openmaxfire.profiles import PROFILES_BY_KEY

trace = [CheckoutObservation(510, "CR06", 0x05)]
rows = evaluate_checkout_sequence(44, PROFILES_BY_KEY["fw271-format07"], trace)
assert [(r.test_number, r.outcome.value) for r in rows] == [(43, "pass"), (44, "fail")]
```

Use one `CheckoutObservation(elapsed_ms, register, value, fresh=True)` per
completed **logical step**. Time starts at entry to `ReadAutomaticResult`.
For CR06 and CR07 a step ends when the entire `IterativeRead` call finishes.
Multiple retries in that call contribute one result. A stream of individual
serial replies needs independent evidence of these boundaries before use.

## What each host checks

1. **41–42, timed test.** Each `SCAN` records the byte returned by
   `IterativeScan` after two nominal 500 ms waits. ASCII `I` (`0x49`)
   resets the consecutive miss count. Any other return increments it.
   Zero is a recorded empty return. Stop at five consecutive misses or
   270 total scans, whichever comes first. The manual's 4½ minutes
   describes the scan budget. It is neither a required duration nor the
   full procedure.
2. **Wait and sample.** BixCheck then runs 60 cycles of nine 100 ms
   delays, a CR03 check and another 100 ms delay. CR03 has no demonstrated
   pass mask here. A further 100 ms delay precedes the CR06 read helper.
   The host also waits approximately 10.1 seconds after the read while
   collecting responses and changing modes. The evaluator stops at the
   final CR06 observation. Its duration excludes these later waits.
3. **43–44, follow-up.** A separate read helper supplies CR06. In both
   groups bit 0 set checks side 1 and bit 1 set checks side 2. A clear bit
   fails its row. There is no dependency on the other side's verdict.
   The [manual, pages 22–23](../../preservation/original/manuals/1394047.pdf)
   repeats side 2 in the prose for 43. Its sample report, all three
   executable tables and the two checkbox offsets establish side 1.
4. **45, feed motor and sensor.** A CR07 byte from 16 through 104 inclusive
   increments the counter. Any other byte resets it to zero. The host
   initializes the row unchecked, checks it at a count greater than 50,
   and exits after at most 120 iterations. The 51st consecutive acceptable
   byte can still pass on iteration 120. The displayed feed time calculation
   uses `raw × 16 / 120`. Physical time units remain unverified.

### Nominal read delays

| BixCheck / firmware | CR06 | CR07 | How the helper waits |
| --- | ---: | ---: | --- |
| 5.0.21 / 2.06 | ≥2700 ms | ≥270 ms | Ten or one iterations respectively. Each has five 50 ms delays and one to four pairs of 10 ms delays. |
| 5.5.00 / 2.70 and 5.5.01 / 2.71 | ≥510 ms | ≥510 ms | The helper ignores the count argument. It waits 10 ms and then makes five passes indexed 0–4, waiting `50 + 10i` and `10 + 10i` ms per pass. |

These are sums of timer requests. The evaluator uses them as minimum gaps
between completed steps. Windows scheduling and transport latency can
increase elapsed time. No fixed upper time cutoff was recovered. In
particular, 120 CR07 iterations on a 5.5 host request 61.2 seconds of
delays before overhead.

### Where OpenMaxFire withholds a verdict

An empty trace is `not_run` for a paired profile. Unsupported profiles,
including unpaired 2.02, and cancelled attempts are `indeterminate`.
BixCheck can restore an earlier feed checkbox on cancellation. OpenMaxFire
records cancellation and keeps that earlier result out of the new attempt.

An incomplete trace, duplicate or decreasing time, premature step,
unexpected register, extra step after termination, `None` sample or
`fresh=False` also gives `indeterminate`. The timed pair additionally
requires an observed `I`. These are evidence requirements in the offline API.
The host can advance after five non-I returns and score its cached CR06.
An [idle controller can already report CR06 = 03](../protocol/register-map.md#cr06).
For follow-up, the caller must establish that CR06 belongs to the follow-up
attempt. An unchanging CR07 can likewise reflect a previously latched value.

## Reproduction and source addresses

The [tests](../../tests/test_checkout_sequences.py) read the original
[vendor archives](../../preservation/original/vendor-packages) as data,
verify their executable hashes, decode all three dispatch tables and check
the mask and boundary instructions. Run
`PYTHONPATH=src python -B -m unittest tests.test_checkout_sequences -v`.
Addresses below are hexadecimal PE virtual addresses. The two 5.5 builds
share these function offsets and normalized instruction sequences.

| Host evidence | [5.0.21](../../reverse-engineering/bixcheck/5.0.21/checkout-core.asm) | [5.5.00](../../reverse-engineering/bixcheck/5.5.00/checkout-core.asm) and [5.5.01](../../reverse-engineering/bixcheck/5.5.01/checkout-core.asm) |
| --- | --- | --- |
| Sender, reader and analyzer jump instructions | 403862, 403EB4, 403C84 | 403862, 403D74, 403B74 |
| No-op entries 41 and 43 in the same order | 4038E0, 403EF0, 403CC0 | 4038E0, 403DAE, 403BD0 |
| Scan cap and miss count | 403F8D–404004, 404257 | 403F29–403FA0, 404206 |
| CR03 wait, final CR06 and subsequent waits | 404006–404236 | 403FA2–4041D6 |
| Separate follow-up read | 40423B–404252 | 4041DB–404205 |
| Side masks for 41–42 and 43–44 | 403D57, 403D7E and 403D06, 403D2D | 403B92, 403BB9 and 403C20, 403C47 |
| Feed upper and lower comparisons | 403CE3, 403E73 | 403BF3, 403D27 |
| Feed reset, iteration cap, streak comparison | 40428A, 4042C7, 4043A7 | 4042B3, 4042F0, 4043D4 |
| Cancelled feed checkbox restoration | 404333–404363, 4043C9–4043F8 | 40435C–404390, 404416–404445 |
| IterativeRead and IterativeScan in original PE | 403950, 403B40 | 403950, 403A30 |

The last two helper functions are listed in each build's `functions.csv`
and can be inspected directly in the PE. The
[5.5.01 parser](../../reverse-engineering/bixcheck/5.5.01/protocol-core.asm#L1563)
returns `49` for the I status. The corresponding PIC paths are below,
using program word addresses.

| PIC image | I status path | CR06 packing | CR07 scaling |
| --- | --- | --- | --- |
| [2.06](../../reverse-engineering/firmware/2.06/disassembly/Bixby_02060021_Downloader_portable_disassembly.asm) | 10ED | 11AD | 11C1 |
| [2.70](../../reverse-engineering/firmware/2.70/disassembly/Bixby_0270_070206_portable_disassembly.asm) | 11ED | 129E | 12B2 |
| [2.71](../../reverse-engineering/firmware/2.71/disassembly/Bixby_0271_080315_portable_disassembly.asm) | 11C3 | 127C | 1290 |

CR06 copies RAM 2D bits 0–1 and the RB4 thermostat input into bit 2.
CR07 exposes a shifted [feeder-wheel interval](../../reverse-engineering/firmware/comparison/sensor-signal-paths.csv).
Which physical faults produce these patterns, actual timing under load,
freshness of the host buffer during a failed read, and safe shutdown or
recovery after interruption still require independent validation.
