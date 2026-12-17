# OpenMaxFire

OpenMaxFire preserves and reverse-engineers the discontinued Bixby MaxFire
110/115 biomass-stove ecosystem. The repository contains original BixCheck
software and firmware, a documented J3 service protocol, a cross-platform
Python API and CLI, deterministic firmware-analysis tools, physical evidence,
and engineering work toward safe service hardware.

> [!WARNING]
> OpenMaxFire interacts with a combustion appliance. The factory controller,
> interlocks, front panel, thermostat, and shutdown behavior remain
> authoritative. Do not use this project to bypass a safety device or operate
> an unattended stove. Read [SAFETY.md](SAFETY.md) before connecting hardware.

## Where the project stands

See the [application API guide](docs/api/verification.md) for offline
verification and physical limits. The [diagnostic example](examples/simulate_diagnostics.py)
collects a read-only report, saves a backup, logs telemetry and replays
the recorded traffic through the same library.

Snapshot: **2026-09-10**, Python package **0.11.0**.

| Area | Current state |
| --- | --- |
| Preservation | Firmware 2.02, 2.06, 2.70, and 2.71; three BixCheck generations; manuals, photographs, provenance, hashes, and deterministic analysis outputs are retained. |
| Protocol | The A/C/D register grammar, identity reads, EEPROM access, normal front-panel commands, telemetry framing, configuration checksum, and major version differences are reconstructed. |
| Python API/CLI | Read-only discovery, monitoring, capture/replay, EEPROM backup, transaction planning, typed models, audit trails, simulation, and offline firmware planning are implemented and tested on Python 3.11-3.13. Windows and Linux are first-class targets; macOS is best effort. |
| Compatibility | Only exact preserved identity profiles are accepted by typed or state-changing workflows. Unknown identities fail closed with project contact guidance. Firmware 2.73 is documented but not preserved or supported. |
| Physical validation | Earlier firmware-2.02 work validated 9,600-baud reads, input polarity, selected telemetry, EEPROM backups, and the OFF/ON/UP/DOWN command bytes. The assembled isolated P0 cable subsequently completed stable 2.06/format-05/build-21 identity, monitoring, and two matching checksum-valid EEPROM backups. High-level physical control remains blocked until outcomes can be verified automatically. |
| J3 firmware loader | The generic path remains simulator/planning-only. A separate cold-bench `loader-rehearsal` now supports manual-reset zero-write tests on the exact target-powered ADuM1201 cable; `bench-flash` exists but refuses `E3` until a matching 100-cycle corpus, fresh rehearsal, durable recovery state, and external-recovery interlocks pass. Physical J3 recovery remains disabled. |
| Minimal J3 cable | **Flashing work is on hold.** P0 is assembled around the external FTDI and one ADuM1201 breakout. J3-3 measured 4.95 VDC, and isolated identity/monitor/EEPROM communication passed on 2.06. FTDI RTS#/CTS# are parked, the RTS/diode MCLR experiment is rejected, and the next gate is one manually reset zero-write rehearsal. |
| Combined service adapter | Preserved as the protected J3/J5/PICkit option if P0 partial-power or logic-margin tests fail. It remains design-only. |
| Full replacement controller | A substantial tscircuit Rev A engineering source exists, but its last near-complete route is obsolete after safety corrections. The design is paused reference work and is not fabrication-ready. |
| ESP32/Home Assistant | Architecture and safety boundaries are documented; implementation follows reliable service hardware and verified command outcomes. |

[Settings and calibration](docs/api/configuration.md) cover both fuel banks
on four profiles. [Replay ten archived backups](examples/replay_configuration.py)
or [simulate an edit, restore and interrupted recovery](examples/simulate_configuration.py).
Physical configuration writes stay disabled.

[Normal control](docs/api/control.md) covers power and selected heat levels.
Run the [simulator](examples/simulate_control.py) to see delayed and ignored
commands or [replay recorded sessions](examples/replay_control.py). The
high-level API keeps physical execution disabled.

For [factory Checkout](docs/api/checkout.md), run the
[recording example](examples/replay_checkout.py) for diagnostics from saved
traffic or the [synthetic example](examples/simulate_checkout.py) for all 45
rows. [Reading stove telemetry](docs/api/telemetry.md) covers heat selections,
operating states and alarm indications.

The detailed evidence and open-gate ledger is in
[`docs/STATUS.md`](docs/STATUS.md). The implementation sequence is in
[`docs/ROADMAP.md`](docs/ROADMAP.md). The latest physical cable evidence is in
the [2026-09-09 isolated-cable report](research/live/2026-09-09-isolated-cable/README.md).

## Preserved downloads

| Release | External archive |
| --- | --- |
| Firmware 2.02 | [Bixby MaxFire 110/115 Firmware 2.02](https://archive.org/details/bixby-maxfire-110-115-firmware-2.02) |
| Firmware 2.06 / BixCheck 5.0.21 | [Service package](https://archive.org/details/bixby-maxfire-110-115-firmware-2.06-bixcheck-5.0.21) |
| Firmware 2.70 / BixCheck 5.5.00 | [Service package](https://archive.org/details/bixby-maxfire-110-115-firmware-2.70-bixcheck-5.5.00) |
| Firmware 2.71 / BixCheck 5.5.01 | [Service package](https://archive.org/details/bixby-maxfire-110-115-firmware-2.71-bixcheck-5.5.01) |

Repository copies, exact provenance, contents, and SHA-256 values are indexed
in [`preservation/MANIFEST.md`](preservation/MANIFEST.md). Recovered vendor
artifacts retain their original rights and are not relicensed by OpenMaxFire.

Have an unlisted BixCheck package, firmware image—especially 2.73—manual,
dealer disc, cable, or controller? Email
[contact@openmaxfire.com](mailto:contact@openmaxfire.com) or open an issue
without publishing private data.

## Quick start

Create an environment and install the project:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
maxfirectl --version
```

The following commands are offline and do not open a serial port:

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

Every ordinary live command requires an explicit port, baud rate, and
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
identity command still prints the observed bytes, returns exit code 6, and
provides contact/project details so new evidence can be preserved safely.
Low-level read and receive-only capture remain available as explicit research
primitives.

## Safety boundaries

- Generic loader APIs and `flash` remain physical-transport locked. The only
  physical prototype paths are the fixture-specific zero-write
  `loader-rehearsal` and the 100-cycle-qualified `bench-flash` command.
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
- [Manual-reset J3 rehearsal/flashing](docs/guides/manual-reset-j3-flashing.md)
- [Minimal J3 cable package](hardware/openmaxfire-j3-service-cable/README.md)
- [Portable service-adapter package](hardware/openmaxfire-service-adapter/README.md)
- [Full-controller checkpoint](hardware/openmaxfire-controller/CURRENT_STATUS.md)

## Development and verification

Run the complete offline suite and repository checks:

```bash
python -m unittest discover -s tests -v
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

CI exercises Python 3.11 and 3.13 across Windows, Linux, and macOS, builds and
installs the wheel, validates every repository JSON/JSONL/CSV/Python/TOML file and
internal Markdown target, verifies archival hashes, and runs the hardware
source gates.

## Repository map

- [`src/openmaxfire/`](src/openmaxfire/) — reusable Python API and CLI
- [`tests/`](tests/README.md) — offline regressions and evidence checks
- [`tools/`](tools/README.md) — deterministic analysis, emulation, and integrity tools
- [`preservation/`](preservation/README.md) — original artifacts, provenance, and hashes
- [`reverse-engineering/`](reverse-engineering/) — generated disassembly and recovered tables
- [`research/`](research/README.md) — physical traffic, measurements, and lab records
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
