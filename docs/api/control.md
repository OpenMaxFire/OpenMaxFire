# Normal stove control

The Python API plans and verifies **ON, OFF, UP, DOWN and a selected heat
level from 1 to 8**. `execute_control` accepts only an in-memory simulator.
These tests establish how software handles observations. They cannot
establish safe physical operation, actual heat output or combustion.

## Try it offline

From a source checkout with OpenMaxFire installed, run

```sh
python examples/simulate_control.py --profile fw206-format05
python examples/simulate_control.py --profile fw202-format04 --json
python examples/replay_control.py
```

The [simulation](../../examples/simulate_control.py) starts at Off. It
shows a delayed start, changes the selection, repeats the same request,
observes shutdown and demonstrates a separate ignored OFF. The
[replay](../../examples/replay_control.py) reads archived traffic only.
Neither example opens a port.

```python
from openmaxfire import AuditTrail, ControlOutcome, ControllerSession, execute_control

with ControllerSession.simulated("fw271-format07", allow_writes=True, audit=AuditTrail()) as stove:
    # This fixture starts at operating level 4 with level 4 selected.
    result = execute_control(stove, "set_level", target_level=6, authorize=True)
    assert result.outcome is ControlOutcome.VERIFIED
    assert len(result.steps) == 2
    assert result.after.target_heat_level == 6
    assert result.after.current_heat_level == 4
    same = execute_control(stove, "set_level", target_level=6)
    assert same.outcome is ControlOutcome.ALREADY_SATISFIED
    assert not same.transmitted
```

## What counts as a response

| Firmware | State | Selection | Paired BixCheck |
| --- | --- | --- | --- |
| 2.02 / 04 | T0C | T0B | No paired host. Controller and recorded evidence only |
| 2.06 / 05 | T09 | T14 | 5.0.21 |
| 2.70 / 07 | T09 | T14 | 5.5.00 |
| 2.71 / 07 | T09 | T14 | 5.5.01 |

The [selected level](telemetry.md) uses the three low selection bits plus
one. Startup substates and changes in operating heat never establish a
selection. CR01 reads the physical buttons. A CW0E receipt or echo alone
cannot confirm a change.

The executor observes every frame during each simulated poll. Conflicting
phase, selection or interlock samples can prevent a press or leave its
outcome uncertain even if the last snapshot looks correct. A hidden
selection jump stops further presses. Cancellation also applies to a
pending no-op decision. Inspect the retained steps for any confirmed
partial change.

| Request | Precondition for a press | Confirmation |
| --- | --- | --- |
| ON | Off | Two consecutive observations of startup, operation or ramping. This does not confirm ignition. |
| OFF | A known state outside Off and Cooldown | Two shutdown observations establish acceptance. Two consecutive Off observations confirm Off. |
| UP or DOWN | Startup, operation or ramping with a known selection | The next changed selection must be exactly one step in the requested direction. |
| Set level | Same as UP or DOWN | Verify each step, poll again and replan before continuing. Stop at the requested selection, with at most seven presses. |

ON during an active phase, confirmed Off, the same selection and presses
at the corresponding limit are no-ops. OFF during Cooldown observes the
ongoing shutdown without sending another press. The executor refuses to
restart during Cooldown. A missing or unknown state cannot establish a
no-op. The operating phase restrictions are conservative library choices.

## Interpreting results

`ControlResult.to_dict()` returns `openmaxfire.control-result.v2`. It keeps
the before and after snapshots, target, per-button steps, request receipts,
cancellation flag and optional audit span. Each step carries its own
baseline, transmission time and raw timestamped observations. Use the
overall outcome even if some steps succeeded. A missing receipt after a
transport error leaves delivery uncertain.

| Outcome | Interpretation |
| --- | --- |
| `already_satisfied` | The requested condition was present. No press was sent. |
| `sent` | Interim state of a single open observation window. More evidence is needed. |
| `accepted` | Shutdown is underway or was already underway. Fully Off is unconfirmed. Check `transmitted` separately. |
| `verified` | The requested state or selection met the observation rule. |
| `rejected` | Local phase policy declined a change. The firmware supplies no demonstrated negative acknowledgement. |
| `timed_out` | Relevant fresh samples continued without the requested change until the polling window closed. A later change remains possible. |
| `indeterminate` | Missing, contradictory, interrupted or insufficient evidence. A command may have taken effect. |

`plan_control(action, profile, snapshot, target_level=...)` works offline.
It validates identity, freshness, phase and field consistency. A projected
button list is a preview. All physical write plans remain blocked.
`evaluate_control_step(action, profile, before, samples, sent_ns=...,
timed_out=True)` grades one completed recorded button window. Pass
`ControlSample(monotonic_ns, index, value)` objects from the same clock.
OpenMaxFire records live observations, transmission times and poll boundaries
using `time.perf_counter_ns()`. On Windows with Python 3.11 or 3.12,
`time.monotonic_ns()` can assign an entire poll the same timestamp. A reading
must still be strictly newer than its boundary. Replay keeps the original
recorded timestamps. Never combine clock values from different sessions.
The caller establishes identity, baseline age and command boundaries.
Pass `timed_out=False` while awaiting more samples. A wrong slot,
duplicate time or pre-command reading cannot confirm the result.
A multi-press target uses one window per button.

## Guardrails and timing

- Use one exclusive session. Concurrent `execute_control` calls are refused.
  Each poll excludes prequeued bytes from scoring. An attached audit keeps
  them. Identity, phase, panel, door and drawer readings must belong to
  the new poll. Heat requests also need a new selection. The simulator,
  controller and session must stay the same throughout.
- Physical execution raises `CapabilityUnavailableError`. A press needs a
  write-enabled simulator and literal `authorize=True`. Missing authorization
  raises `PermissionError`. An open door or drawer, active local button,
  recognized fault or door warning blocks non-OFF presses. Initial input
  and rate interlocks raise `SafetyInterlockError`. An interruption after
  transmission returns a result retaining completed steps.
- The default minimum interval between presses is 0.25 seconds. A target
  sequence waits between steps. A separate call inside the interval is
  refused. Each button has a 1-second observation window, 0.05-second poll
  interval and 32-poll ceiling. The first poll is immediate. Zero timeout
  permits only that poll, which cannot establish a power transition.
  The deadline cannot interrupt an in-progress I/O call. These simulation
  budgets have no demonstrated relationship to physical timing.
- The optional `cancel` callback is checked between polls, before each
  press and during waits. A cancellation, a jump past the requested
  level, disagreement between polls or communication loss stops the
  sequence. The API never automatically resends a press or attempts to
  reverse earlier commands. Re-establish state before any further decision.
- `SimulationFaults` supports `ignore_remote_buttons`,
  `remote_button_delay_polls` and `off_cooldown_polls`. The latter two
  count successful simulated CR00 polls. They describe test fixtures.
  If a delayed press remains queued after a timeout, the executor withholds
  new presses and no-op claims until fresh polling resolves it. Only the
  simulator exposes this queue. No equivalent physical signal is established.

## Evidence and remaining work

The [firmware experiments](../reverse-engineering/control-firmware.md)
separate selection arithmetic from serial dispatch. The
[physical replay](../reverse-engineering/control-replay.md) includes a
2.02 selection change during Prefill, startup silence and a 2.06 OFF
followed by continued Prefill. Only a later OFF was followed by Cooldown.
The later passive Off observation belongs to another recording.

The existing [guided validation tool](../../tools/live_validation_session.py)
is separate from the simulator API. Its manually authorized workflow
rechecks prerequisites after prompts, requires a confirmed UP before a
restoring DOWN and separates shutdown acceptance from fully Off. It
retains its existing bounded OFF recovery procedure. Buffered bytes and
bytes still travelling over the wire cannot always be distinguished on
physical connections.

Each profile still needs supervised evidence for state and selection
timing, thermostat and ramp behavior, interlocks, ignored commands,
communication gaps and reliable shutdown. Normal control, factory
[Checkout](checkout.md) and firmware servicing remain separate.
