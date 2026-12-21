# Heat, controls and the simulator

The application can show a stove warming up, reacting to a thermostat and
cooling down. The curves come from **a repeatable display model**. The
controller simulator, the PIC emulator and a replay of an owner's stove
answer different questions. This chapter covers the original 0.11 library
through the public 0.14.0 application for the Bixby MaxFire 110/115.

## What moves when you change the heat

Try this in the [0.14.0 simulator](../app/README.md). Start with heat 4
and turn thermostat demand off. In the default 2.06 example the current
level falls to 1 and the selection stays at 4. Select 6, then turn demand
back on. The active level follows the selection again. A real thermostat
can take longer to produce a response.

| Layer | What changes | How to check the result |
| --- | --- | --- |
| [App demonstration](../../src/openmaxfire/app/demo.py) | A clock drives four two-second startup stages. Heat level sets the targets for board temperature and thermocouple points. Both move toward the targets gradually, with a repeating wave superimposed. The time constants are 45 and 12 seconds respectively. | [Application tests](../../tests/test_app_workspace.py) advance a test clock. After a simulated stop and restart they see Prefill, then the selected level 8 after nine seconds. Those times have no value for diagnosing real ignition. |
| [Graphs](../../src/openmaxfire/app/workspace.py) | A separate simulated session supplies 30 initial points spaced two seconds apart, covering times −60 through −2 seconds. | The graph can open with a minute of activity before the first user action. The test checks that the real session's audit stays unchanged and no serial port opens. |
| [Controller simulator](../../src/openmaxfire/simulator.py) | In-memory registers, a 256-byte settings image and simulated button responses. Test cases can delay or ignore a press, drop a reply, inject a malformed prefix or disconnect. Successful status polls advance the delayed actions. | [Fault tests](../../tests/test_control_simulator.py) check that an ignored press can still echo and a second Stop cannot shorten an existing simulated cooldown. |
| [Recorded sessions](../reviews/api/Captures.csv) | The decoder sees the saved replies and gaps. A replay cannot answer a new request. | The API verification set contains 79 recordings, 36,735 parsed frames and seven rejected lines. Twenty-eight recordings lack enough information for exact identity. |
| [PIC execution](../reviews/api/PIC-checks.txt) | The model executes firmware instructions. It can show which settings bytes changed. | All four images were checked after edits and restoration. Firmware 2.02 needed batches of 32 reads from snapshots and a fresh emulator for restore. |

In the display model, fan and feed edits on formats 05 and 07 change the
illustrated fan response and feed cadence. Format 04 uses fallback curves.
The model advances the ash counter with simulated feed cycles. It does
not predict combustion, airflow, fuel quality, actual ash mass, sensor
accuracy or the time needed to shut down safely.

## Why current and selected heat can differ

The original planner could see level 4, miss that 6 was already selected
and propose **two extra Up presses**. The [baseline probe](../reviews/baseline/heat-level-results.txt)
and [corrected probe](../reviews/api/heat-checks.txt) varied actual and
selected levels independently. On **each** of 2.06, 2.70 and 2.71, the
mismatches went from 56 of 64 pairs to zero. These were deliberately
constructed pairs. That fraction says nothing about how often owners saw
the problem. The separate 2.02 test checked 64 combinations of three
telemetry slots.

The [control matrix](../reviews/api/control-heat-levels.csv) starts at
each of eight selections and requests each of eight levels on four
firmwares. All 256 final selections matched. Thirty-two already matched
before the request. The remaining 224 took **672 simulated presses** in
total. The table records each intermediate selection.

The [recordings](../reviews/api/control-recorded-checks.txt) put an
important limit on that result. On 2.02 a Down press changed the selection
from 2 to 1 during Prefill. There was no sample between On and Up, so their
individual effects remain uncertain. On 2.06 one Stop attempt lacked a
baseline and a later attempt reached Cooldown. A separate passive recording
eventually showed Off. The [control API](../api/control.md) distinguishes
shutdown accepted from Off confirmed.

## Other display errors caught by the probes

| Observation in the [first telemetry audit](../reviews/baseline/telemetry-results.txt) | Follow-up result |
| --- | --- |
| Moving the fan trim through 256 raw positions gave 240 mismatches per paired firmware against BixCheck's one-decimal display. | The corrected sweep gave zero mismatches on each of the three pairings. The two center positions show −0.1 and +0.1. |
| On 2.06 the first byte of a new ash reading could combine with the second byte of the previous reading. The stream still looked fresh. | The partial value stayed unknown until the second byte arrived. Freshness must be checked per field. |
| A synthetic lean-burn limit in slot T1E appeared on all three later profiles. | Only 2.71 decoded it. A shared format 07 alone cannot identify the installed version. |

The saved follow-up sweep was `final-telemetry.log`. The public
[regression cases](../../tests/test_telemetry.py) cover the field rules.
The [2.06 cooldown replay](../reviews/api/telemetry-replay.txt) separately
parsed 10,595 frames with no malformed lines. It is one recording within
the larger verification set.

## What a Checkout pass means

The [45-row comparison](../reviews/api/checkout-coverage.csv) separates
17 read-only checks, 10 operator inputs, six observation-only steps and
12 simulated command and cleanup sequences. Automatic answers in the
fixtures stand in for a person. No observation of actual motor movement,
airflow or ignition follows from a synthetic pass.

- On 2.06, 2.70 and 2.71 the synthetic fixtures passed all 45 checks. On
  2.02 the 31 supported checks passed. Numbers 26–31 and 38–45 remain
  indeterminate because the matching BixCheck reference is missing.
- The [2.06 switch recording](../reviews/api/checkout-recorded-checks.txt)
  showed both positions of the door, drawer, thermostat and fuel switches.
  Those eight findings came from one session. No recording in this set
  demonstrates a complete physical Checkout.
- The [preset arithmetic](../reviews/api/Verification.md) matched 28,080
  displayed values across 720 cases. This compares the three vendor
  calculators. The archive has no corresponding calculator for 2.02.
- The [field sweep](../reviews/api/Field-checks.txt) covered 66,150 normal
  inputs and 4,080 additional shared-bit cases. Of 70,230 accepted plans,
  2,324 changed nothing. Another 3,080 invalid inputs were rejected.
  [Interrupted edits](../reviews/api/settings-simulated-checks.txt) on all
  four profiles recovered the original image exactly. These tests used
  the same profile throughout each restore.

## Development runs and failures

These are successive snapshots of overlapping suites. Adding the rows
would count the same tests many times. The [original review index](../reviews/README.md)
identifies the source revisions and distinguishes the 53 initial feature
groups from the later [69-workflow inventory](../reviews/controls/workflows.csv).

| Saved checkpoint | Recorded result | Source record |
| --- | --- | --- |
| Initial candidate and corrected telemetry | 338 then 398 passed | [Baseline log](../reviews/baseline/offline-suite.txt), `telemetry-final.log` |
| Checkout, controls, settings | 478, 535 and 607 respectively in successive test suites | Checkout `tests.log`, control and settings `tests-312.log`, corresponding `tests-313.log` runs |
| Non-flashing API | 530 tests and 20 example runs on each of Linux Python 3.11, 3.12 and 3.13 | [API report](../reviews/api/Verification.md). All 246 inventoried entry points ran. [Statement coverage](../reviews/api/Coverage.txt) was 1,990 of 2,128 in those definitions. |
| First app, controls review, native desktop | 737, 767 and 795 passed respectively | `app-regression.log`, `controls/alltests.log`, `desktop/full.log` |
| Public app packaging and desktop follow-up | 827 then 828 passed, with 20 example runs recorded separately | `publish/all.log`, `desktop-final.log`, `examples-final.log` |

The first Python 3.11 desktop run timed out during the front-panel profile
test. Tk also reported cleanup outside the main loop. Subsequent 25-test
runs passed on all three Python versions. A separate [Overview fix](https://github.com/OpenMaxFire/OpenMaxFire/commit/f8adefe70875112eea6c113cbd3b186fb167ef15)
was checked by repeating the read-failure recovery test 16 times and once
with the initial tab-change event withheld. All 17 checks passed.

Two other suite logs, with 814 and 842 tests respectively, show 12
browser-bridge errors each during local socket creation. They also recorded
17 and 19 skips. The later isolated browser run passed all 12 tests.
The earlier failed suites remain failed in the record. A desktop run
without a display can skip the widget tests, so a green headless run alone
cannot establish that the application window worked.

For a repeatable offline comparison, follow the
[simulator snapshot instructions](../reviews/README.md#repeat-the-simulator-comparison).
The [four reference rows](../reviews/controls/simulator.csv) check one
exported row per profile, including the 19-column essentials preset on
2.02 and 56, 56 and 60 columns respectively on the three paired versions.
Those checks exercise shared application logic. Native window behavior and
real stove operation require separate evidence.
