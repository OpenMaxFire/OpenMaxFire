# OpenMaxFire 0.14.0

> [!CAUTION]
> **Stove safety and release of claims.** Connecting to or changing a pellet stove can cause fire, carbon monoxide poisoning, electric shock, serious injury, death, or property damage. Read the [safety guidance](../../SAFETY.md) and [release of claims](../../RELEASE_TERMS.md) before using OpenMaxFire software, firmware, or bootloaders with a stove.

This guide covers the public app. For the later private maintenance
workflows, see the [Service history](service-history.md) and
[Preview 12 comparison](../research-record/preview-12.md).

Try the MaxFire 110 or 115 controls in the simulator with
**no stove, cable or account**.
Choose the desktop app, the local browser dashboard or the terminal. All three
use the same [workspace](../../src/openmaxfire/app/workspace.py) and
[Python API](../api/README.md). Each launch starts a separate session.

**Real serial connections in these three clients are read-only.** Start, Stop,
heat changes, edits and output demonstrations run in simulation. None of these
clients programs firmware. Read the [safety policy](../../SAFETY.md) before
connecting any equipment.

> **Unsupported firmware?** Some Bixby releases are missing from the archive. Email
> [contact@openmaxfire.com](mailto:contact@openmaxfire.com) or
> [open a GitHub issue](https://github.com/OpenMaxFire/OpenMaxFire/issues/new?template=preservation_lead.yml)
> to [request support](../../SUPPORT.md#report-unsupported-firmware).

For later private builds, see [physical qualification by route](../preservation/qualification.md),
[0.18 bench observations](preview-bench-20261220.md) and the
[Service history through Preview 12](service-history.md). This guide
continues to describe the public 0.14.0 application.

## Get started

### From a source checkout

Use Python 3.11 or later. The project's CI targets Python 3.11 through 3.13
on Windows, Linux and macOS. Run the following from the repository root.
The install includes pySerial for device discovery and serial reads.

**Windows PowerShell**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\openmaxfire.exe desktop
```

**macOS or Linux**

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
openmaxfire desktop
```

For the following examples, use `openmaxfire` in the active environment.
In PowerShell, you can keep using `.\.venv\Scripts\openmaxfire.exe` directly.
The installed app also runs as `python -m openmaxfire`.

| Start here | Command | What opens |
| --- | --- | --- |
| Desktop | `openmaxfire desktop` | Native Tk window, no web browser or server |
| Browser | `openmaxfire gui` | Local dashboard in your browser |
| Terminal | `openmaxfire shell` | Interactive session that remembers changes |
| Single reading | `openmaxfire` | Overview in the terminal, then exit |

### From a portable ZIP

Download the [portable ZIP](../../downloads/README.md) and extract the entire folder. The ZIP
includes pySerial and needs an installed Python 3.11+ interpreter. There is no
pip install step. Open **OpenMaxFire Desktop.pyw** on Windows or
**OpenMaxFire Desktop.command** on macOS. To launch from the extracted
folder on Linux or macOS, run `python3 OpenMaxFire.pyz desktop`. On Windows,
use `py -3 OpenMaxFire.pyz desktop`. Substitute `shell` or `gui` for `desktop`
to change interfaces. Running the portable archive without arguments opens
the browser. Keep the launcher and archive together.

### Try the controls

1. Confirm the header says **Simulator**. A fresh session starts on firmware
   2.06, operating at level 4 with fuel B.
2. On **Overview**, choose heat **6**, then step down once. Compare **Current
   heat** with the selected level. The stove can have a selected level even
   when it is off or in another phase.
3. Try **Stop stove** and **Start stove**. The simulated state changes do
   not model the time it takes a physical stove to ignite or cool.
4. Use **Stove status** to change the simulated fuel switch or thermostat.
   **Switches & trim** lets you try door, drawer and trim inputs. Selecting
   a fuel bank to edit is separate from moving the simulated fuel switch.
5. Open **Fuel settings** to inspect each level. Fan, feed and ash adjustments
   change simulator settings only. Example values are for learning the
   interface and have no calibration authority.

![Desktop Overview with heat level 4 and simulator controls](images/desktop.png)

The desktop uses Python's Tk support and a graphical display. Run
`python -m tkinter` in the same environment to check Tk 8.6 or newer. If it
is missing, install the matching Tk component for your Python distribution
(for example, `python3-tk` on Debian or Ubuntu). The shell and browser work
without Tk.

### Use the browser dashboard

`openmaxfire gui` starts a server on 127.0.0.1 and chooses an available
port. Keep the terminal open. If no tab appears, use the private URL printed
there on the same computer. To open it yourself, use
`openmaxfire gui --no-browser`. Keep the URL private and avoid forwarding
the port. Tabs using that URL share one controller session. Press **Ctrl+C**
in the terminal to end it.

![Browser Overview with stove controls, fuel and airflow, and live readings from a simulator](images/browser.png)

## Find a tool

The desktop groups related pages into tabs. The browser lists individual
pages in the sidebar. The terminal examples below run inside `openmaxfire shell`.

| Task | Desktop | Browser | Shell |
| --- | --- | --- | --- |
| Power, heat, switch inputs | Overview | Overview | `start`, `stop`, `heat 6`, `demo` |
| Fan, feed, ash, thermostat | Fuel settings | Fuel settings | `fuel B --level 4`, `settings` |
| QuickCal calculators | Fuel presets | Fuel presets | `calibration --bank both` |
| Sensor values and graphs | Monitor | Telemetry | `status`, `watch --count 5` |
| Warnings and alarms | Monitor | Flue monitor, Fault history | `flue`, `alarms` |
| Configuration and sensor checks | Monitor | Diagnostics | `diagnostics`, `read CR02` |
| Record, plot or replay | Logs & replay | Data logging, Replay | `log`, `review`, `audit`, `replay` |
| Factory tests | Checkout | Checkout | `checkout guide` |
| Save, compare and restore | Backups & reports | Backups & reports | `backup`, `report`, `restore` |

Use **Connection** on desktop or the source selector in the browser to
change profiles. Export your work before switching. A new connection starts
fresh, including its own logs, Checkout results and control history.

| Simulator firmware | Data format | BixCheck reference | Important differences |
| --- | --- | --- | --- |
| 2.02 | 04 | No paired host recovered | No paired QuickCal or 5.x flue display. Some Checkout rules remain unknown. |
| 2.06 | 05 | 5.0.21 | Default demo. Fuel B thermostat byte stays read-only. |
| 2.70 | 07 | 5.5.00 | Thermostat settings, lean burn and trim mode. |
| 2.71 | 07 | 5.5.01 | Wheat preset replaces Biomass-2. Additional flue history fields. |

Choose a profile before the command, for example
`openmaxfire --profile 2.71 desktop`. In the shell use `simulator 2.71`.
Unsupported versions do not inherit a nearby profile. This application
targets the four 2.x profiles listed above.

## Terminal walkthroughs

Run `openmaxfire shell` and type the lines in each block inside that shell.
Type `help`, `help checkout` or `exit`. For a single command outside the shell,
prefix it with `openmaxfire`. Two separate invocations will each start a new
simulator. Use `--json` for machine-readable output or `-o` where offered
to save a file. Choose a new filename each time. Run `openmaxfire --help`
outside the shell for the complete command list. For example,
`openmaxfire --profile 2.71 --json diagnostics` prints a simulated diagnostic
report suitable for a script. Check the process exit code as well as the
individual results in the report.

### See a change before applying it

```text
overview
heat 6 --preview
heat 6
heat
down
stop
start
demo --fuel A --thermostat idle
overview
```

The direct controls take effect immediately in simulation. `heat` without
a level reads both levels. The detailed `control level 5` command previews
a sequence and requires `--apply` to execute it. See the
[control guide](../api/control.md) for outcome and interlock details.

### Back up, edit and restore

```text
backup -o baseline.json
settings --bank A --filter fan
edit fuel_a.fan.level_1=71
edit fuel_a.fan.level_1=71 --apply
restore baseline.json
restore baseline.json --apply
```

A backup contains the full 256-byte settings image. A BixCheck text report
covers a subset. Save one with `report -o fuel.txt` and compare later with
`report fuel.txt`. Keep the JSON backup for restoration. Automatic
pre-change backups go to `.openmaxfire` in your home directory by default.
Use `openmaxfire --directory my-session shell` to select a different folder.
Explicit output paths use the location you supply.

For a 2.71 preset preview, run the following outside the shell.

```sh
openmaxfire --profile 2.71 calibration --bank both --fuel-a wheat --fuel-b wood-rich
```

Identity and format rehearsals use disposable copies. The beveled wheel
option remains experimental. See the [configuration guide](../api/configuration.md)
for field units, compatibility and checksum handling.

### Record a trend and inspect the traffic

```text
log start --fields observed_utc,current_heat_level,target_heat_level
watch --count 3 --interval 0.1
log stop
log export -o readings.csv
review readings.csv
audit -o traffic.jsonl
replay traffic.jsonl
```

- **Review** plots selected readings from a saved log. `fields` lists
  columns. Use `log pause` and `log resume` during recording. Each poll
  supplies a row. Export before starting another recording.
- **Replay** decodes raw traffic offline. It sends no commands. Try the
  portable ZIP's `MaxFire-2.06-cooldown.jsonl` in **Replay** or the
  desktop's **Logs & replay → Replay traffic**. A selected-column JSONL
  log belongs in Review, even though the filename extension is the same.
- The session audit rotates between workflows after 16,000 events.
  Save it regularly if you need the evidence. Review exports for device,
  operator and port identifiers before sharing them.

For one-shot capture outside the shell, run
`openmaxfire watch --count 5 --preset essentials -o trend.csv`.
See [telemetry](../api/telemetry.md) and [log fields](../api/telemetry-logging.md)
for freshness, unavailable measurements and units.

### Run a simulated Checkout

```text
checkout guide
checkout simulate --apply
checkout report -o checks.json
checkout print -o checks.txt
```

This covers all 45 rows on the default profile. Simulated passes, manual
observations and controller reads have different evidence labels.
`checkout practice` demonstrates an individual check from 4 through 37,
and `checkout automatic` covers 38 through 45. Both require `--apply`
in simulation. See [Checkout](../api/checkout.md) for the prerequisites
and limits of each result.

## Serial access and boundaries

`openmaxfire ports` lists available ports without probing them. Opening
a port can reset attached hardware even for a read. Review the
[safety policy](../../SAFETY.md) and the [J3 interface](../hardware/j3-interface.md)
first. Only use a qualified connection. Keep the simulator selected if
the setup is uncertain.

A serial session requires selecting an available device and acknowledging
read-only access. The terminal requires `--port DEVICE --ack-live` before
the command. Baud detection is automatic unless you also provide
`--baud 9600` or `--baud 19200`. The workspace allows only register reads on
this transport and refuses `--apply`. A stale reading, a failed checksum
or an unidentified controller requires investigation.

[The separate maxfirectl research CLI](../cli/cross-platform-service-tool.md)
has its own command syntax and hardware policy. The portable ZIP excludes
that entry point. [OMF-BL v1.0 bootloader experiments](../../firmware/openmaxfire/README.md)
run offline, separately from the application.

## Build and verify the portable app

From the checkout root in a clean virtual environment, with an empty
`dist` folder, use the following commands for 0.14.0.

```sh
python -m pip install "build>=1.2" "pyserial==3.5"
python -m build --wheel
python tools/build_app.py dist/openmaxfire-0.14.0-py3-none-any.whl
python -I -S dist/OpenMaxFire.pyz status --brief
python -I -S dist/OpenMaxFire.pyz checkout simulate --apply
```

The [builder](../../tools/build_app.py) creates a Python archive and
`dist/OpenMaxFire-0.14.0.zip` with launchers, licenses, instructions
and a sample capture. It bundles pySerial 3.5. Python and Tk remain
host dependencies for the native app. See the [verification guide](../api/verification.md)
and [platform test matrix](../../.github/workflows/cross-platform-tests.yml)
for additional checks. Emulator results cannot establish safe stove operation.
