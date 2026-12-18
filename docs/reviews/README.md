# BixCheck and OpenMaxFire review history

For the current application, start with the [operator guide](../app/README.md).
For a workflow comparison, open the [69-row control review](controls/workflows.csv).
The reports below describe earlier revisions. A pass in a simulator or replay
does not establish the safety of a physical command.

## What changed

| Stage | What the evidence established | Where to look |
| --- | --- | --- |
| Initial 0.11 candidate, `790f559` | The audit found that one heat reading was being used for two different displays. The planner could ask for two extra Up presses. | [Five-page report](baseline/OpenMaxFire-audit.pdf), [workbook](baseline/OpenMaxFire-BixCheck-audit.xlsx), [six detailed reviews and probes](baseline/README.md) |
| Telemetry, `f01bf9b` | The library now separates actual heat 4 from selected heat 6. Requesting 6 again plans zero presses. | [Original behavior](baseline/heat-level-results.txt), [corrected behavior](api/heat-checks.txt), [recording replay](api/telemetry-replay.txt) |
| Factory Checkout, `8a36738` | The paired profiles produced 45 synthetic passes. On 2.02, 14 decisions remain unpaired. | [45-row comparison](api/checkout-coverage.csv), [recorded checks](api/checkout-recorded-checks.txt) |
| Normal controls, `7f9b9ff` | All 256 start and target combinations were simulated. The recorded OFF attempts show why command receipt and shutdown completion must be distinguished. | [Heat steps](api/control-heat-levels.csv), [simulations](api/control-simulated-checks.txt), [recordings](api/control-recorded-checks.txt) |
| Settings, `d41e541` | Schema, editable ranges, bank selection and restoration were checked separately. The 2.06 Fuel B thermostat byte remains read-only. | [Field map](api/settings-fields.csv), [archived checksums](api/settings-recorded-checks.json), [interrupted edits](api/settings-simulated-checks.txt) |
| Non-flashing library, `e38ac54` | On Linux, 530 tests and 20 example runs passed on each of three Python versions. This narrower suite excludes firmware updates. | [Verification results and coverage](api/Verification.md), [current API guide](../api/verification.md) |
| 0.13 application | The comparison traces the controls and diagnostics to the terminal and web app, with separate labels for simulated, partial and deferred functions. | [Controls workbook](controls/OpenMaxFire-Controls-audit.xlsx), [individual Checkout prompts](controls/checkout.csv), [open checks](controls/next-checks.csv) |
| 0.14 application | The shared application logic reproduced the four earlier simulator records. The check exercises no GUI widgets or physical controllers. | [Recorded expectations](controls/simulator.csv), [offline comparison script](controls/verify_snapshot.py) |

The [original priorities](original-plan.md) preserve the order of work. Consult
the [roadmap](../ROADMAP.md) and [current status](../STATUS.md) for subsequent
decisions. The initial inventory grouped 53 workflows. The later application
review split and added workflows to cover 69. Neither count is a completion
percentage.

## How to read the versions

| Firmware | Data format | BixCheck comparison | Named adjustments | Editable in simulation | Synthetic Checkout |
| --- | --- | --- | ---: | ---: | --- |
| 2.02 | 04 | No matching host | 58 | 58 | 31 passed, 14 indeterminate |
| 2.06 | 05 | 5.0.21 | 71 | 70 | 45 passed |
| 2.70 | 07 | 5.5.00 | 82 | 82 | 45 passed |
| 2.71 | 07 | 5.5.01 | 82 | 82 | 45 passed |

The settings schema also includes five identity or format fields on each
profile. This accounts for the 313 schema rows across versions. The original
319 vendor records cover three hosts and include selectors and repeated fields.
The two totals answer different questions. A format of 07 alone cannot separate
2.70 from 2.71. [BixCheck 6.1.00](../bixcheck/feature-parity.md) uses a
different protocol and is outside the 2.x comparison.

## Repeat the simulator comparison

Install the project as described in the [application guide](../app/README.md).
From the checkout root, run these commands with the installed interpreter.

```sh
python docs/reviews/controls/verify_snapshot.py
python -m tools.verify_api --examples-only
```

The first command opens four in-memory controllers. It checks settings counts,
the selected CSV preset, the exported data row count, Up, Down, Off, On and
Checkout outcomes. The second runs the library examples. The examples and
[original recordings](../../research/live/) remain in their source locations.
Configuration receipts, raw traffic, old wheel builds and patch bundles are
omitted here where the repository already contains their source or generators.

Physical evidence has its own [safety boundaries](../../SAFETY.md).
[Bootloader experiments](../../research/bootloader/README.md) are a separate
test series. The historical app and API results do not cover flashing.
