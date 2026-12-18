# What does Checkout test?

**Checkout is the 45-check BixCheck service checklist.** It combines readings, operator observations and tests of physical outputs. OpenMaxFire can evaluate recorded readings and simulate the checklist. A simulated pass describes the supplied data. It cannot certify a stove, airflow, ignition or shutdown.

## Find a factory check

The first 37 checks are interactive or verification steps. The last eight use automatic sequences. A ninth automatic entry in the vendor files is unreachable.

| Number | What it checks | Evidence needed |
| --- | --- | --- |
| 1–3 | Communications, settings checksum, matching [data format](Data-formats.md) | Probe and all 256 EEPROM bytes, checksum over the correct range, expected versus saved format |
| 4–8 | No button, On, Off, Up, Down | `CR01` for each button condition |
| 9–10 | Panel lights on and off | Visual observations |
| 11–14 | Door open and closed, drawer open and closed | `CR02` sampled separately for each condition |
| 15–17 | Plate drive running, stopped, plates in burn position | Observation for motion and position. Stop requires both `CR02` bit 0 and `CR03` bit 1 clear. |
| 18–19 | Air pump on and off | Observation plus matching `CR03` bit 2 |
| 20–24 | Convection fan at 25, 50, 75, 100 percent and off | Operator observations |
| 25–32 | Board thermometer, fan and feed knobs at low, high and center, thermocouple connection | Temperature and visual judgment, plus `CR09` and `CR0A` at confirmed knob positions |
| 33–37 | Thermostat open and closed, inlet wiring observation, Fuel B and Fuel A | `CR06`, an operator observation and `CR02` |
| 38–40 | Exhaust fan full, half and stopped | Timed `CR05` feedback from completed batches |
| 41–44 | Left and right igniters, timed test and follow-up | Paired observations for each phase |
| 45 | Feed motor and sensor | 51 consecutive in-range `CR07` observations within 120 attempts |

**Connected read.** The read-only runner can assess 17 checks from controller reads and ten more with operator input. A failed switch check may simply mean the switch was in the other position. The runner never drives the outputs. See [serial input masks](Serial-protocol.md).

## Interpret a report

| Result | Meaning |
| --- | --- |
| `pass` | Evidence met the rule for that check. Check the source to distinguish a simulator result from a recording. |
| `fail` | The observed condition missed the rule. |
| `indeterminate` | Evidence was missing, contradictory, too late or lacked a matched comparison rule. |
| `not_run` | No result was supplied for this row. |

**Unpaired** describes firmware compatibility. The known [BixCheck](BixCheck.md) pairs are 2.06 with 5.0.21, 2.70 with 5.5.00 and 2.71 with 5.5.01. Firmware 2.02 has no paired host. Its six trim comparisons and eight automatic checks remain indeterminate. Basic reads can still pass.

A report is complete when all 45 checks are decisive and the run finished without cancellation or abort. A complete report can still contain failures.

## Save a simulated report and replay its traffic

**Simulation.** Launch `python -m openmaxfire --profile 2.06 shell`. Use new filenames and keep everything in this one shell.

```text
checkout guide
checkout simulate --apply
checkout report -o checks.json
audit -o checks.jsonl
replay checks.jsonl
exit
```

The default 2.06 exercise supplies synthetic evidence for 45 passes. `checks.json` preserves results, including supplied observations. `checks.jsonl` contains the session traffic. Replay decodes that traffic offline. It cannot recover judgments that only appear in the report. Keep both files and any separate configuration backup. See [logging and replay](Logging.md).

## Compare with real recordings

**Replay.** With [OpenMaxFire](OpenMaxFire.md) installed, run this from the repository root. No hardware is involved.

```sh
python examples/replay_checkout.py
```

The initial 2.06 backup passed communications and format checks but **failed the checksum**. The saved value was `D168` and the calculated value was `576B`. A later recording passed all three with `576B`. Each report leaves the other 42 checks untested. These are separate points in time.

## Sources

- [Factory test numbers and predicates](../docs/bixcheck/checkout-tests.md)
- [Checkout API, coverage and report rules](../docs/api/checkout.md)
- [Output checks](../docs/reverse-engineering/checkout-outputs.md) and [automatic sequences](../docs/reverse-engineering/checkout-sequences.md)
- [Replay example](../examples/replay_checkout.py) and [app commands](../docs/app/README.md)

---

[All guides](Home.md)  /  **Signals and diagnostics**  /  Previous • [Control examples](Commands.md)  /  Next • [Flue monitor](Flue-monitor.md)
