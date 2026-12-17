# Factory Checkout in Python

The [45 factory checks](../bixcheck/checkout-tests.md) cover communication,
settings, switches, operator observations and outputs. The supported
comparisons are BixCheck 5.0.21 with 2.06, 5.5.00 with 2.70 and 5.5.01
with 2.71. Firmware 2.02 has no paired program. Its six trim comparisons
and eight automatic results remain indeterminate even with synthetic
inputs. [6.1.00 uses a different protocol](../bixcheck/feature-parity.md#compatibility-boundary).

**No physical actuator test is enabled.** The simulator exercises command
handling. A simulated pass cannot certify a stove, actual airflow, ignition
or safe shutdown. The read-only runner issues reads only. It does not put a
controller into a special factory mode or prevent local controls from taking
effect.

## Start with recordings

Run the examples at the repository root with the library installed. Both
work offline. The first uses recorded serial evidence. The second uses
artificial readings and operator responses throughout.

```sh
python examples/replay_checkout.py
python examples/replay_checkout.py --json
python examples/simulate_checkout.py --profile fw271-format07
```

[Replay](../../examples/replay_checkout.py) keeps each recording separate.
It rejects incomplete backups and duplicate addresses. The callback
`replay_capture(path, on_frame=...)` supplies the original parsed responses,
including EEPROM bytes absent from a typed monitor snapshot.

| Recording | Link | Checksum | Format | Other evidence |
| --- | --- | --- | --- | --- |
| 2.02 backup | Pass | EFCE matches | 04 matches | 42 rows not run |
| 2.06 initial backup | Pass | D168 stored, 576B calculated | 05 matches | 42 rows not run |
| 2.02 fan trim at minimum | Not run | Not run | Not run | CR09 is 00. Test 26 has no paired host rule |
| 2.06 switch recording | Not run | Not run | Not run | Tests 11–14, 33–34, 36–37 pass. The door, drawer, thermostat and fuel selector all return to baseline |
| 2.06 later backup | Pass | 576B matches | 05 matches | 42 rows not run |

The switch replay requires two or more consecutive readings at the initial
position, the opposite position and the restored position. This filter is
specific to the replay. Each switch contributes two results. The 2.06
checksum mismatch belongs to the initial backup. Review
[physical evidence](../STATUS.md) before drawing conclusions about the
current controller.

## Collect a report

```python
import json
from openmaxfire import AuditTrail, ControllerSession, ReadOnlyCheckoutRunner

with ControllerSession.simulated("fw206-format05", audit=AuditTrail()) as session:
    runner = ReadOnlyCheckoutRunner(session)
    report = runner.run_report(
        [1, 2, 3, 4, 16, 17, 28],
        operator_id="simulator example",
        observations={17: True, 28: True},
        notes={28: "Synthetic fan trim at detent"},
    )

print(report.counts)
print(json.dumps(report.to_dict(), indent=2, allow_nan=False))
```

Here test 28 fails. The simulated reading is 120 and the vendor minimum
is 121. The observation confirms the knob position. It cannot override a
bad measurement. Every omitted check remains `not_run`.

- Use `run_test(number, observation=..., note=...)` for a single prompt.
  On rows 17, 25, 32 and 35 the answer records the operator's judgment.
  On rows 26–31 it confirms the requested position was reached and settled.
  Without an answer the runner skips these ten rows. For the thermometer,
  [review a recorded value first](../reverse-engineering/checkout-inputs.md)
  with `evaluate_checkout_input`.
- With no explicit selection, `run_report()` checks the 17 automatic
  read-only predicates plus supplied observations. Opposite switch positions
  require separate conditions. A failed predicate means the requested input
  was absent at sampling time. It cannot diagnose a broken switch by itself.
- Passive rows accept a polling window with `timeout_seconds` and
  `poll_interval`. Zero timeout requests one attempt. Never combine halves
  of a plate reading across polls. A 500 ms upper bound on their combined
  read time is a conservative library choice. Late, missing or contradictory
  evidence is indeterminate. The window cannot interrupt a blocking I/O call.
- Use an exclusive session with no other requests in flight. Before each
  Checkout read the built-in transports discard queued bytes from scoring.
  An attached serial audit retains them. Each register query is bounded by
  the serial timeout and 128 frames. The wire has no transaction ID to
  distinguish a late reply arriving after a new request.
- Supply a cooperative `cancel` callback such as `event.is_set`. The runner
  checks between reads, preserves completed rows and marks later ones
  unrun. A short configuration transfer is retried once from the beginning.
  Tests 1–3 share the bank in one batch. Standalone runs start fresh.
- `run_tests(numbers)` returns individual results. `runner.report(results)`
  keeps a sparse selection for existing clients. Use `include_unrun=True`
  for the full list. Generate the report before starting another batch.
  Reporting never reads the controller. Use `build_checkout_report` to
  combine offline results with the original identity and configuration.
  Supply one final result per number from the same run. Preserve earlier
  attempts in the serial audit. Conflicting bank digests are rejected.

## Evidence for each group

| Tests | How to evaluate | What the result establishes |
| --- | --- | --- |
| 1–3 | Runner or `evaluate_checkout_verification` | Probe and complete transfer, nonzero raw checksum over the controller's range, and format agreement. Test 2 separately reports the legacy checksum after display rounding. |
| 4–8, 11–14, 16, 33–34, 36–37 | Runner, optional independent observation | Exact buttons, door, drawer, plate signals, thermostat and fuel switch. Operator disagreement gives an indeterminate result. Both plate bits must clear. |
| 17, 35 | Operator | Plate position and wiring observation |
| 25–32 | Operator and `evaluate_checkout_input` | Signed board temperature, six measured trims, visual thermocouple check |
| 9–10, 15, 18–24 | `evaluate_checkout_output` | Operator confirmation. The pump also requires matching fresh CR03 feedback for a pass. Plate motion cannot be inferred from CR03. |
| 38–40 | `evaluate_checkout_sequence` | Exhaust full, half and stopped. Use one timed CR05 sample per completed five-read batch. |
| 41–44 | `evaluate_checkout_sequence` | One trace per pair. The timed and follow-up phases each yield separate left and right results. |
| 45 | `evaluate_checkout_sequence` | 51 consecutive in-range feed observations within 120 attempts |

For full evidence see [verification and signals](../reverse-engineering/checkout-passive.md),
[manual inputs](../reverse-engineering/checkout-inputs.md),
[output and exhaust timing](../reverse-engineering/checkout-outputs.md)
and [igniter and feed traces](../reverse-engineering/checkout-sequences.md).

[The synthetic example](../../examples/simulate_checkout.py) demonstrates all
45 rows. The optional `execute_simulated_checkout` path requires an actual
write-enabled simulator and `authorize=True`. Only rows 9–10, 18–24 and,
with a matched host, 38–40 have an action and cleanup pair. The simulation
issues one action and attempts cleanup even after failure or cancellation.
It omits vendor UI writes, repeated interactive sends and the LED relight
after test 10. Exhaust timing uses virtual batch intervals. Missing
feedback or failed cleanup prevents a pass. `cleanup_command_recorded`
only confirms that the simulator recorded the command. Rows 15 and 41–45
accept supplied observations only since their independent stops are unproven.

## Report interpretation

`openmaxfire.checkout-report.v2` includes the firmware identity, stored
configuration identity, operator, source, start time, duration, results,
diagnostic hints, audit spans and counts. A backup digest covers the exact
256 bytes. Pass `backup_reference` to identify a separately saved backup
containing both fuel tables. The report does not write or restore a backup.
Keep raw files with the report. Check each result's `source` before comparing
a synthetic fixture with a recording.

`executed` counts evaluated attempts, including indeterminate ones.
`complete` requires 45 distinct, decisive, uncancelled results and no abort.
`passed` additionally requires every result to pass. These flags summarize
the supplied evidence. They are never authorization for operation.
