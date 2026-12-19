# OpenMaxFire

[![OpenMaxFire Software for the Bixby MaxFire 110 and 115. Live readings, diagnostics and simulation.](docs/openmaxfire.svg)](#get-the-app)

**OpenMaxFire is an open-source alternative to BixCheck for the Bixby MaxFire 110 and 115.**
Monitor temperatures and fan speeds, check fault lights and record sessions
for later playback on Windows, macOS or Linux. Choose the desktop app, a
local browser dashboard or the terminal.

Try the heat controls in the built-in simulator without connecting a stove.
All three interfaces use the same [open-source Python library](docs/api/README.md).

**[Open the MaxFire Wiki](https://github.com/OpenMaxFire/OpenMaxFire/wiki)** ·
[What plugs in where?](wiki/Connector-directory.md) ·
[Flashing lights](wiki/Fault-lights.md) ·
[Find a symptom](wiki/Troubleshooting.md) ·
[Firmware and settings](wiki/Data-formats.md) ·
[OpenMaxFire Bootloader](https://github.com/OpenMaxFire/OpenMaxFire/wiki/OMF1)

## Get the app

**[0.16.5 bench preview](downloads/OpenMaxFire-0.16.5-bench.zip)** ·
[SHA-256](downloads/SHA256SUMS) · [Bench handoff](docs/app/bench-handoff-20261218.md) ·
[Validation report](docs/app/validation-20261218.md)

Use this preview for offline files or an isolated, unloaded bench.
The 2.02 → 2.70 test left the old EEPROM format after a missed reply.
J5 restored the verified 2.06 backup. Read the [service guide](docs/app/service.md)
before working with any hardware.

Run `python3 OpenMaxFire.pyz image desktop` or choose **Image builder** in the browser.
The [file workflow](docs/app/image-cli.md) is independent of MPLAB and hardware.
[Microchip MPLAB X IPE 6.20](docs/app/programmer.md#local-software) is optional for PICkit integration.
The previous download below is a separate 0.14.0 build.

**[Download OpenMaxFire 0.14.0](https://github.com/OpenMaxFire/OpenMaxFire/raw/main/downloads/OpenMaxFire-0.14.0.zip)** ·
[Getting started](docs/app/README.md) · [Try the simulator](#try-it-without-hardware) ·
[All guides](wiki/Home.md) · [Technical library](docs/README.md) · [Research status](docs/STATUS.md)

> [!IMPORTANT]
> The local preview starts disconnected. Use `--simulate` for offline practice.
> The published 0.14.0 app starts with simulated 2.06. Start, stop, heat changes,
> normal configuration edits and actuator tests run in simulation only.
> The local preview adds a separate bench programming workflow with
> mandatory backup. Ordinary serial monitoring stays read-only.
> Keep all factory safety systems in place. Read [SAFETY.md](SAFETY.md)
> before connecting equipment.

> **Modify your stove at your own risk.** To the extent permitted by law,
> OpenMaxFire is not responsible or liable for malfunctions, a bricked controller,
> stove damage, fire, injury or property damage caused by tampering with or
> modifying a stove, its wiring or its firmware.
>
> **Unsupported firmware?** Some Bixby releases are missing from the archive.
> Email [contact@openmaxfire.com](mailto:contact@openmaxfire.com) or
> [open a GitHub issue](https://github.com/OpenMaxFire/OpenMaxFire/issues/new?template=preservation_lead.yml)
> with your model and firmware version to request support. Leave out serial numbers.

![OpenMaxFire desktop in simulation](docs/app/images/desktop.png)

## Try it without hardware

Install Python 3.11 or newer and extract the [portable ZIP](downloads/README.md).
For the published 0.14.0 ZIP, open **OpenMaxFire Desktop** or run one of
these commands in the extracted folder. For the bench preview, insert
`--simulate` directly after `OpenMaxFire.pyz`. Simulation needs no MPLAB installation.
On Windows, use `py` in place of `python3`.

| I want to… | Command |
| --- | --- |
| Use a desktop window without a browser | `python3 OpenMaxFire.pyz desktop` |
| Use the local browser dashboard | `python3 OpenMaxFire.pyz gui` |
| Keep one session in a terminal | `python3 OpenMaxFire.pyz shell` |
| Get a one-time status report | `python3 OpenMaxFire.pyz status --brief` |

Choose a heat level from 1 to 8 and compare the selected level with the
current state. Try **Stop stove** and **Start stove**. In the shell,
use `heat 6`, `overview`, `stop`, then `start`. A separate invocation creates
a fresh session. The [app guide](docs/app/README.md) also covers logging,
saved sessions, both fuel banks, backups and factory Checkout.

[![OpenMaxFire Bootloader for the MaxFire 110 and 115. OMF1 prototype.](docs/omf1.svg)](https://github.com/OpenMaxFire/OpenMaxFire/wiki/OMF1)

**What happens if a firmware update stops halfway through?** The bootloader
runs first when power returns. In a simulated interruption, the factory
bootloader tried to run a mix of old and new code. **OpenMaxFire Bootloader
v1 (OMF1)** detected the incomplete update and waited for a fresh copy.

[Early tests with the factory bootloader](wiki/Stock-loader.md) exposed a
short connection window and a byte-order error in the original flashing
tool. OMF1 gives the computer more time to connect, checks each block
after writing it and checks the whole program again at startup.

The original v1.0 build responded after **all 95,648 simulated interruptions**. At **588** of
those points, the tests also retried the full transfer. **All 588 succeeded.**

**OMF-BL v1.1** adds a J3 backup of the firmware and bootloader.
The app compares two reads before saving, checks the installed program again
before programming, and verifies all 8,192 words after an update.
[Version 1.1 emulator results](firmware/openmaxfire/verification.json) cover
a focused upgrade, downgrade and interrupted transfer.

**Bench status.** Four OMF-BL v1.1 J3 transfers ended with a matching
full-chip readback. A fifth committed the program and failed during the
settings check. The [bench record](docs/app/validation-20261218.md)
separates startup, settings, program and recovery results. Power-cycle
qualification and physical stock-loader updates remain open.

**[See how recovery works](https://github.com/OpenMaxFire/OpenMaxFire/wiki/OMF1)** ·
[Try the offline demo](wiki/OMF1.md#try-it-without-a-stove) ·
[Compare with stock](wiki/Bootloaders.md) · [View the source](firmware/openmaxfire/)

To check the application patch version, use **Check firmware patch** in
Diagnostics or run `python3 OpenMaxFire.pyz check-patch`. The check is
read-only. [Patch v1](wiki/Patches-and-recovery.md) is an emulator experiment.
The local preview can request warm entry only in its simulator.

## Where the project stands

The [verification guide](docs/api/verification.md) explains what replay,
simulation and hardware observations establish. The
[diagnostic example](examples/simulate_diagnostics.py) collects a report,
saves a backup, logs telemetry and replays the recorded traffic through
the same library.

| Area | Current state |
| --- | --- |
| Preservation | [Four MaxFire 110/115 firmware versions and three BixCheck 5.x releases](docs/preservation/README.md). |
| Protocol | The A/C/D register grammar, identity reads, EEPROM access, normal front-panel commands, telemetry framing, configuration checksum, and major version differences are reconstructed. |
| Service app | [Desktop, browser and CLI](docs/app/README.md) share a session API. The [review archive](docs/reviews/README.md) tracks BixCheck comparisons and evidence. |
| Python API | Profile-specific telemetry, control verification, factory Checkout, backup, settings, calibration, recording and replay. The separate `maxfirectl` CLI exposes low-level research tools. |
| OMF-CFW v1.0 | Planned [custom firmware](wiki/Custom-firmware.md). No stove application release. |
| OMF-BL v1.0 and v1.1 | [How OMF1 recovers](wiki/OMF1.md) · [Interruption and corruption tests](research/bootloader/README.md). The partial HEX is unsuitable for installation. |
| Compatibility | Only exact preserved identity profiles are accepted by typed or state-changing workflows. Unknown identities fail closed with project contact guidance. Firmware 2.73 is documented but not preserved or supported. |
| Physical validation | Earlier firmware-2.02 work validated 9,600-baud reads, input polarity, selected telemetry, EEPROM backups, and the OFF/ON/UP/DOWN command bytes. The assembled isolated P0 cable subsequently completed stable 2.06/format-05/build-21 identity, monitoring, and two matching checksum-valid EEPROM backups. High-level physical control remains blocked until outcomes can be verified automatically. |
| J3 firmware loader | See the [v1.1 bench results](docs/app/validation-20261218.md). The independent [stock J3 bench writer](docs/guides/manual-reset-j3-flashing.md) remains experimental. Generic production flashing stays locked. |
| Disposable spare write test | The separate [J3 diagnostic](docs/guides/disposable-spare-write-test.md) needs no rehearsal or working application. It writes an idle loop and disables normal startup. Tested in emulation only. |
| Minimal J3 cable | **Electrical qualification is pending.** P0 is assembled around the external FTDI and one ADuM1201 breakout. J3-3 measured 4.95 VDC, and isolated identity/monitor/EEPROM communication passed on 2.06. FTDI RTS#/CTS# are parked. The RTS/diode MCLR experiment is retired. Electrical qualification remains fixture-specific. |
| Combined service adapter | Preserved as the protected J3/J5/PICkit option if P0 partial-power or logic-margin tests fail. It remains design-only. |
| Full replacement controller | A substantial tscircuit Rev A engineering source exists, but its last near-complete route is obsolete after safety corrections. The design is paused reference work and is not fabrication-ready. |
| ESP32/Home Assistant | Architecture and safety boundaries are documented; implementation follows reliable service hardware and verified command outcomes. |

[Settings and calibration](docs/api/configuration.md) cover both fuel banks
on four profiles. [Replay ten archived backups](examples/replay_configuration.py)
or [simulate an edit, restore and interrupted recovery](examples/simulate_configuration.py).
Ordinary configuration writes stay disabled. The separate service workflow can migrate EEPROM during a reviewed update.

[Normal control](docs/api/control.md) covers power and selected heat levels.
Run the [simulator](examples/simulate_control.py) to see delayed and ignored
commands or [replay recorded sessions](examples/replay_control.py). The
high-level API keeps physical execution disabled.

For [factory Checkout](docs/api/checkout.md), run the
[recording example](examples/replay_checkout.py) for diagnostics from saved
traffic or the [synthetic example](examples/simulate_checkout.py) for all 45
rows. [Reading stove telemetry](docs/api/telemetry.md) covers heat selections,
operating states and alarm indications.

See [research status](docs/STATUS.md) for verified results and the
[roadmap](docs/ROADMAP.md) for planned work. The [bench notes](wiki/Bench-results.md)
distinguish reported J5 programming and J3 loader entry from the archived
[isolated-cable measurements](research/live/2026-09-09-isolated-cable/README.md).

## Preserved downloads

| Release | External archive |
| --- | --- |
| Firmware 2.02 | [Bixby MaxFire 110/115 Firmware 2.02](https://archive.org/details/bixby-maxfire-110-115-firmware-2.02) |
| Firmware 2.06 / BixCheck 5.0.21 | [Service package](https://archive.org/details/bixby-maxfire-110-115-firmware-2.06-bixcheck-5.0.21) |
| Firmware 2.70 / BixCheck 5.5.00 | [Service package](https://archive.org/details/bixby-maxfire-110-115-firmware-2.70-bixcheck-5.5.00) |
| Firmware 2.71 / BixCheck 5.5.01 | [Service package](https://archive.org/details/bixby-maxfire-110-115-firmware-2.71-bixcheck-5.5.01) |

The [stock bootloader](https://archive.org/details/bixby-maxfire-110-115-stock-bootloader)
is preserved separately from the [OpenMaxFire prototype](firmware/openmaxfire/README.md).

Repository copies, exact provenance, contents, and SHA-256 values are indexed
in [`preservation/MANIFEST.md`](preservation/MANIFEST.md). Recovered vendor
artifacts retain their original rights and are not relicensed by OpenMaxFire.

Found another release, dealer disc, manual or controller? The archive still
lacks a verified copy of firmware **2.73**. [Report what you found](SUPPORT.md#report-unsupported-firmware)
by email or GitHub issue. A version number alone can help. Keep backups and
personal information out of public reports.

## Install from source

From the checkout root, create a Python environment. On Windows PowerShell
use `py -m venv .venv` and `.\.venv\Scripts\Activate.ps1` for the first two steps.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
openmaxfire --version
openmaxfire status --brief
maxfirectl --version
```

Use `openmaxfire desktop`, `openmaxfire gui` or `openmaxfire shell` for the app.
The separate `maxfirectl` commands below run offline. The flash example
only creates a plan for the original vendor protocol.

```bash
maxfirectl encode read 0x0e
maxfirectl encode button up

maxfirectl replay \
  research/live/2026-08-22-fw202-format04/captures/fw202-identify-firebox-door-open-long.jsonl \
  --json

maxfirectl transaction examples/read-only-register-plan.json --dry-run

maxfirectl flash \
  reverse-engineering/firmware/2.70/extracted/Bixby_0270_070206.hex \
  --plan-only --current-profile fw206-format05
```

List serial devices without opening them:

```bash
maxfirectl ports --json
```

Every ordinary live `maxfirectl` command requires an explicit port, baud rate, and
unverified-I/O acknowledgement. State-changing commands require a second
acknowledgement and perform a read-only supported-controller preflight. The
serial layer requests DTR/RTS inactive before opening, but drivers may still
glitch those pins; the P0 cable therefore leaves FTDI green/brown physically
disconnected. Manual-reset loader work follows the separate
[bench guide](docs/guides/manual-reset-j3-flashing.md).

See the [service-tool guide](docs/cli/cross-platform-service-tool.md),
[low-level API boundary](docs/cli/low-level-service-layer.md), and
[serial command cheat sheet](docs/protocol/serial-command-cheat-sheet.md).

## Supported controller identities

Typed behavior requires a complete exact match; data format alone is never
enough after a full identity has been observed.

| Profile | Firmware | Data format | Application baud |
| --- | ---: | ---: | ---: |
| `fw202-format04` | 2.02 | 04 | 9,600 |
| `fw206-format05` | 2.06 | 05 | 9,600 |
| `fw270-format07` | 2.70 | 07 | 19,200 |
| `fw271-format07` | 2.71 | 07 | 19,200 |

Unknown firmware—including 2.73—must not be treated as a nearby profile. The
`maxfirectl` identity command still prints the observed bytes, returns exit code 6, and
provides contact/project details so new evidence can be preserved safely.
Low-level read and receive-only capture remain available as explicit research
primitives.

## Safety boundaries

- Generic loader APIs and `flash` remain physical-transport locked.
  `loader-rehearsal` is an optional no-write diagnostic. `bench-flash` checks
  one fresh rehearsal before a separate programming entry. Electrical,
  recovery and image checks remain in force on the expendable bench target.
- Generic raw/register APIs reject loader opcodes, reset-register traffic,
  fragmented requests, and indeterminate continuation after a write error.
- Physical configuration writing and Checkout actuator execution are blocked;
  simulator-only execution is kept separate from hardware transport.
- Derived PICkit images are deterministic research predictions, not qualified
  recovery releases.
- On the current P0 controller, J3-3 measured 4.95 VDC and powers only the
  ADuM target side. Source/load and power-transition behavior remain open
  qualification gates; do not generalize the result to another board.
- The rejected FTDI RTS#/diode-to-J5-1 reset lead must remain removed. Main-
  board J5 ICSP must never be confused with the mains-connected igniter-board
  J5.
- Neither hardware design is approved for fabrication, installation, or stove
  connection.

Relevant gates:

- [J3 interface evidence](docs/hardware/j3-interface.md)
- [J5 service safety](docs/guides/j5-service-safety.md)
- [Physical flash-session forensics](docs/reverse-engineering/physical-flash-session-forensics.md)
- [J3 flasher qualification plan](docs/guides/j3-flasher-qualification.md)
- [Real J3 write test on a disposable spare](docs/guides/disposable-spare-write-test.md)
- [Manual-reset J3 rehearsal/flashing](docs/guides/manual-reset-j3-flashing.md)
- [Minimal J3 cable package](hardware/openmaxfire-j3-service-cable/README.md)
- [Portable service-adapter package](hardware/openmaxfire-service-adapter/README.md)
- [Full-controller checkpoint](hardware/openmaxfire-controller/CURRENT_STATUS.md)

## Development and verification

Run the complete offline suite and repository checks:

```bash
python -m unittest discover -s tests -v
python -m tools.verify_api --examples-only
python -m tools.verify_omf_loader --demo
python tools/check_repository.py
bash tools/verify_archive.sh
```

Run deterministic firmware and evidence analysis:

```bash
python tools/analyze_bixcheck.py --repo-root .
python tools/pic14_emulator.py project --repo-root .
python tools/analyze_flash_sessions.py
```

The full-controller source has separate type, netlist, schematic-placement,
and placement gates:

```bash
cd hardware/openmaxfire-controller
bun install --frozen-lockfile
bun run check
```

CI targets Python 3.11, 3.12 and 3.13 across Windows, Linux, and macOS, builds and
installs the wheel, validates every repository JSON/JSONL/CSV/Python/TOML file and
internal Markdown target, verifies archival hashes, and runs the hardware
source gates.

## Repository map

- [`src/openmaxfire/`](src/openmaxfire/) — reusable Python API, app and CLI
- [`tests/`](tests/README.md) — offline regressions and evidence checks
- [`tools/`](tools/README.md) — deterministic analysis, emulation, and integrity tools
- [`preservation/`](preservation/README.md) — original artifacts, provenance, and hashes
- [`reverse-engineering/`](reverse-engineering/) — generated disassembly and recovered tables
- [`research/`](research/README.md) — physical sessions and separate bootloader simulations
- [`flash-sessions/`](flash-sessions/README.md) — historical loader-session evidence
- [`protocol/`](protocol/README.md) — machine-readable protocol evidence
- [`docs/`](docs/README.md) — documentation index and current status
- [`hardware/`](hardware/README.md) — minimal J3 cable, combined service adapter, and paused full-controller tracks
- [`examples/`](examples/) — safe offline transaction examples

Contribution, support, and reporting guidance is in
[`CONTRIBUTING.md`](CONTRIBUTING.md), [`SUPPORT.md`](SUPPORT.md), and
[`SECURITY.md`](SECURITY.md).

Start with the [documentation index](docs/README.md), [current status](docs/STATUS.md),
or the [minimal J3 service/loader cable](hardware/openmaxfire-j3-service-cable/README.md).

## License

OpenMaxFire-authored code and documentation are released under the MIT License.
Recovered Bixby artifacts and contributor photographs retain their respective
original rights. See [`preservation/README.md`](preservation/README.md).
