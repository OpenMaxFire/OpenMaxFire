# Non-flashing API verification

**The library is ready for application development with recordings and the
simulator.** Treat those results as regression baselines. A live reply,
a recorded observation and a synthetic outcome each describe different
conditions. Keep the source visible on screen and in exports. Physical
validation can follow when an installed stove is available.

## Try the application workflow

For the installed CLI, Tk window or local browser, follow the
[application guide](../app/README.md). The example below demonstrates the
underlying library without a user interface.

Install OpenMaxFire and run the [diagnostic example](../../examples/simulate_diagnostics.py)
from the checkout. It creates a report, a separate lossless backup,
a three-row CSV, a raw serial audit and a replay summary. Use a fresh folder.

```sh
python examples/simulate_diagnostics.py --profile fw206-format05 --directory demo
```

The diagnostic API uses only reads. A client can display a complete snapshot,
alarms, an ash estimate where supported, controller and EEPROM identity,
calibration fields and three transfer checks without decoding a register.

```python
import json
from openmaxfire import ControllerSession, collect_diagnostics, session_features

with ControllerSession.simulated("fw206-format05") as stove:
    features = session_features(stove)
    report = collect_diagnostics(stove, request_delay=0)
    assert features.read_only_services and not features.control
    print(report.snapshot.current_heat_level, report.snapshot.target_heat_level)
    print([check.outcome.value for check in report.checks])
    print(json.dumps(report.to_dict(), allow_nan=False))
```

The zero delay in this example is for simulation. A complete read can still
return an invalid checksum. The report then omits decoded configuration
fields, shows the failed check and preserves the exact original image in
`report.backup`. To save a restore source use
`save_json_document(report.backup.to_dict(), path)`. A communication failure
raises an exception. Keep an older report labeled with its original origin
and time.

A separate recording needs no session or serial port.

```python
from openmaxfire import replay_capture

recording = replay_capture(
    "research/live/2026-08-23-fw202-control-faults/captures/fw202-fault8-traffic.jsonl"
)
summary = recording.to_dict()
print(summary["parsed_frames"], summary["alarm_history"])
```

## Interface checklist

| Area | Application calls | Evidence and limits |
| --- | --- | --- |
| Connect | `list_serial_ports`, `detect_controller`, `ControllerSession.connect`, `session_features` | Read-only probing. Detection must agree with the reopened controller. Unknown pairings are refused. |
| Monitor | `poll_snapshot`, `iter_snapshots`, `collect_diagnostics`, `replay_capture` | [Freshness and units](telemetry.md). Preserve unknown fields and show current and selected heat separately. |
| History and logging | `monitor.alarm_history`, `TelemetryRecorder.available_fields()`, `TelemetryRecorder`, `AuditTrail` | [Logging](telemetry-logging.md). Preserve the raw audit for replay. A retained warning can outlast an individual dark sample. |
| Control | `plan_control`, `execute_control` | [One press at a time](control.md). Simulator only. Contradictions within a poll prevent confirmation. |
| Checkout | `checkout_test`, `ReadOnlyCheckoutRunner`, `execute_simulated_checkout`, `evaluate_checkout_sequence`, `build_checkout_report` | [45 tests](checkout.md). Respect the separate manual, passive and output paths. Keep missing evidence indeterminate. |
| Configuration | `load_eeprom_backup`, `plan_configuration_update`, `preflight_configuration_restore`, `plan_saved_recovery` | [Backups and restoration](configuration.md). A profile mismatch blocks use even when the formats match. Simulator execution only. |
| Calibration | `calibration_choices`, `calculate_fuel_preset`, `preview_quickcal`, `compare_configuration_report` | Three exact 5.x pairings. Identity changes and formatting remain previews. |
| Research | `MaxFireClient`, `ResponseLineParser`, `parse_transaction_plan`, `execute_transaction` | Low-level operations are outside normal app controls. Keep raw write permissions out of the UI. |

`profile.capabilities` reports static evidence for a controller family.
`session_features(session)` describes the actual endpoint at the time of
the call. Refresh it after reconnecting or a failed read. It never grants
write authority. A write-enabled simulator still needs explicit authorization
and fresh interlocks for each action. Use `checkout_actions` for standalone
simulated actions and `checkout_unpaired` for missing version-specific rules.

| Controller | Vendor pairing | Named adjustments | Editable offline | Synthetic Checkout | Recorded evidence |
| --- | --- | ---: | ---: | --- | --- |
| 2.02 / 04 | Unknown | 58 | 58 | 31 pass, 14 indeterminate | Reads, switches, selected heat and startup observations |
| 2.06 / 05 | 5.0.21 | 71 | 70 | 45 pass | Identity, monitoring, inputs, backups and checksum-only repair |
| 2.70 / 07 | 5.5.00 | 82 | 82 | 45 pass | Emulation only |
| 2.71 / 07 | 5.5.01 | 82 | 82 | 45 pass | Emulation only |

2.02 lacks vendor rules for tests 26–31 and 38–45 and a matching calculator.
Its emulated configuration readback uses 32-byte batches because the model
stalls on a timer wait. The 2.06 Fuel B thermostat byte stays read-only.
Keep convection calibration in raw points pending confirmation of the display
conversion. High-level physical control, configuration writes and Checkout
actuation remain disabled. Firmware flashing is outside this verification.

## Session lifecycle

- Use one worker per controller. The session rejects competing reads and
  state-changing workflows with `SafetyInterlockError`. Frame callbacks should
  queue data for the UI and return. Never issue nested requests from them.
  Keep low-level client access separate from session work.
- Read `session.link_status` separately from `snapshot.fresh`. A recent
  value can survive a timeout. Handle `TimeoutError` before other `OSError`
  failures. Stop scheduling changes and require fresh evidence after reconnect.
- A changed identity closes the session and raises `IdentityChangedError`.
  Reopen explicitly. Both firmware 2.70 and 2.71 use format 07. Identity
  agreement does not prove two physical boards are the same unit.
- Register queries default to a 128-frame bound in addition to the transport
  timeout. A frame limit is not a wall-clock deadline. After an incomplete
  query the next query discards buffered leftovers on transports that support
  it. The wire has no transaction IDs. Keep late replies and timing in the
  physical verification plan.
- An ordinary transaction checks every operation before the first request,
  including manually constructed plans. Writes require literal `True`.
  Successful transmission alone cannot certify a physical outcome.

## Reproduce the verification

From a fresh environment at the repository root, run the following commands.
The tests use standard Python and the project's serial dependency. Linux
also runs real pySerial against a kernel pseudo-terminal with a scripted
read-only peer. No stove or physical port is required.

```sh
python -m pip install .
python -m tools.verify_api
python -m tools.verify_captures --csv captures.csv
python -m tools.verify_configuration
python -m tools.verify_settings_fields
```

[API verification](../../tools/verify_api.py) runs the non-flashing tests and
20 example invocations. The filtered count excludes programming, loader and
image tooling. The existing general suite still covers those separately.
[Capture verification](../../tools/verify_captures.py) selects original serial
logs by schema and compares complete EEPROM transfers with preserved backups.

The 79 archived recordings contain 36,735 successfully parsed frames, five
isolated NUL lines and two incomplete hexadecimal fragments. There are 25
recordings with exact 2.02 identity and 26 with 2.06. The other 28 do not
establish a full identity. All 11 complete EEPROM transfers match one of
the three distinct saved images, including the pre-repair image with the
bad checksum. Multiple transfers came from the same controller.

For optional entry point coverage, use a separate development environment.

```sh
python -m pip install "coverage>=7.7"
python -m coverage run --source=openmaxfire -m tools.verify_api --tests-only
python -m coverage json -o coverage.json
python -m tools.api_coverage coverage.json --csv methods.csv
```

[The inventory](../../tools/api_coverage.py) checks named public functions,
methods and properties with executable bodies. It excludes private and
special methods, nested functions, protocol stubs, generated methods, CLI
code, firmware programming, preservation and loader-specific helpers.
Reaching an entry point establishes execution only. Inspect the CSV for
uncovered lines. The [independent calculator checks](../reverse-engineering/calculator-validation.md)
use the original x86 routines in isolation.

On Linux the installed wheel passed 530 non-flashing tests and 20 example
runs on each of Python 3.11, 3.12 and 3.13. The 3.12 coverage run reached
all 246 inventoried entry points and 1,990 of 2,128 statements within those
definitions. Nine tests exercised pySerial against Linux virtual ports.
These figures describe this verification baseline. The [CI matrix](../../.github/workflows/cross-platform-tests.yml)
runs the installed examples and tests on Linux, Windows and macOS.
Native Windows and macOS results are still pending. Later hardware checks
should cover read timing, input polarity and scaling first, then supervised
control, safe stop and recovery, persistence and individual output tests.
