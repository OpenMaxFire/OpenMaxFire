# Does the simulator actually heat up?

**The display warms up and cools down in a repeatable model.** The MaxFire demonstration moves readings toward targets as time passes. Heat level changes those targets. A small repeating variation gives the chart movement. The simulator does not calculate combustion or predict a real stove's safe temperatures.

## Something to try without a stove

In the [public simulator](Getting-started.md), try the 2.06 profile. Leave the selected heat at 4 and turn thermostat demand off. The current level drops to 1. Select 6 and bring demand back. The display should distinguish what you selected from what the controller is using. The real stove may take longer.

The model uses four short startup stages. The graph can already have a minute of examples when it opens. Those first points come from a separate demo session. They are not readings from a previously connected stove.

## Why are there several kinds of simulation?

| If the report says… | What the test did |
| --- | --- |
| Demonstration | Moved the app through a realistic sequence so you could see controls and readings change. |
| Replay | Decoded an existing recording. The events really happened in that recording, but the file cannot answer new requests. |
| Simulated controller | Replied to commands with modeled settings, faults and registers. Useful for testing missing replies and recovery. |
| PIC emulator | Ran controller instructions with modeled memory and peripherals. Missing timer events can change startup. |
| In-memory programmer | Checked a planned update and readback without a PICkit or physical controller. |
| Bench test | Used an actual board. The December tests used a detached spare, so a good result says nothing about real ignition or combustion. |

A useful example is the [2.02 timing study](../docs/research-record/stock-lab.md#what-changed-the-202-emulator-result). The early model reached the program and stopped advancing. Later experiments supplied two timing signals and completed full reads without forcing the stove state. Neither observation alone settles a physical startup problem.

[Controls and test evidence](../docs/research-record/controls-lab.md) · [Loader interruption tests](Simulator-results.md) · [What ran on a board](Test-results.md) · [All guides](Home.md)
