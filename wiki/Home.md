# Bixby MaxFire 110 and 115

> [!CAUTION]
> **Stove safety and release of claims.** Connecting to or changing a pellet stove can cause fire, carbon monoxide poisoning, electric shock, serious injury, death, or property damage. Read the [safety guidance](../SAFETY.md) and [release of claims](../RELEASE_TERMS.md) before using OpenMaxFire software, firmware, or bootloaders with a stove.

Find a connector, identify a fault light or see how the controller works. These guides cover the **Bixby MaxFire 110 and 115**.

![OpenMaxFire Software for the MaxFire 110 and 115. Live readings, diagnostics and simulation.](../docs/openmaxfire.svg)

**[Get OpenMaxFire](Getting-started.md)** · [Explore the app](OpenMaxFire.md) · [Find a BixCheck feature](BixCheck.md) · [Record and replay](Logging.md)

OpenMaxFire is an open-source alternative to BixCheck for **Windows, macOS and Linux**. Monitor temperatures and fan speeds, check fault lights and replay saved sessions from the desktop app, browser dashboard or terminal. The public 0.14.0 app uses read-only stove connections. Try the heat and power controls in the simulator without connecting a stove.

| I want to… | Start here |
| --- | --- |
| Identify a loose plug | **[What plugs in where?](Connector-directory.md)** · [Main board photo](Main-board.md) · [Small board photo](Auxiliary-board.md) |
| Decode flashing lights | **[All 13 light patterns](Fault-lights.md)** · [The fan turns but light 6 flashes](Unexpected-shutdown.md#airflow-and-the-exhaust-fan) |
| Find out why it stopped | [Troubleshoot by symptom](Troubleshooting.md) · [No ignition](Starting-problems.md) · [Normal cooldown](Normal-cycle.md) |
| Check a firmware change | [Identify firmware](Firmware.md) · [Compare data formats](Data-formats.md) · [Settings after an update](Upgrades-and-migration.md) |
| Interpret an update message | **[Did anything get written?](Update-results.md)** · [Which file do I have?](Firmware-files.md) · [Where did 24 settings go?](Settings-conversion.md) |
| Compare releases and tests | **[What has actually been tested?](Test-results.md)** · [Software, loader and patch versions](Development-versions.md) · [Preview menus](Preview-workflows.md) · [How the simulator works](Using-the-simulator.md) |
| Try OpenMaxFire without a stove | [Install and run the simulator](Getting-started.md) · [Find a BixCheck feature](BixCheck.md) |
| Find the original instructions | [Model 115 manual](../preservation/original/manuals/7346103.pdf) · [Wiring diagram, Figure 37](../preservation/original/manuals/7346103.pdf#page=33) |

> **Before inspection** let normal shutdown finish, allow the stove to cool completely and unplug it. A connector number only identifies a socket on a particular board. Main J5 and auxiliary J5 have very different jobs. For smoke, overheating or a CO alarm, [start here](Troubleshooting.md#smoke-or-overheating).

**Don’t see your firmware?** Some Bixby releases, including 2.73, are missing from the archive. Email [contact@openmaxfire.com](mailto:contact@openmaxfire.com) or [open a GitHub issue](https://github.com/OpenMaxFire/OpenMaxFire/issues/new?template=preservation_lead.yml) with your model and version to [request support](Contribute.md#report-unsupported-firmware).

![OMF-BL v1.0, the OpenMaxFire bootloader for the MaxFire 110 and 115. Experimental prototype.](../docs/omf1.svg)

**[Meet OMF-BL v1.0](OMF1.md)** · [Compare with stock](Bootloaders.md) · [Try the offline demo](OMF1.md#try-it-without-a-stove)

Flashing replaces the program that runs the stove. The factory bootloader gives the computer about a fifth of a second to connect. The OpenMaxFire bootloader extends that window to about 1.7 seconds after checking a valid program. In simulation, it waited for a fresh copy after every interrupted update. The [bench results](Bench-results.md) cover later physical transfers and settings checks on a detached spare.

## Browse the guides

| Section | Topics |
| --- | --- |
| **The MaxFire** | [Identify your model](Identify-your-stove.md) · [Parts and airflow](Inside-the-stove.md) · [Panel controls](Using-the-panel.md) · [A normal cycle](Normal-cycle.md) · [Cleaning schedule](Maintenance.md) |
| **Hardware** | [What plugs in where?](Connector-directory.md) · [Main board](Main-board.md) · [Inside the 9067-0604](Board-study.md) · [Auxiliary board](Auxiliary-board.md) · [Ribbons and switches](Panel-and-harnesses.md) · [J3 and J5](J3-and-J5.md) |
| **Troubleshooting** | [Start with a symptom](Troubleshooting.md) · [Fault lights](Fault-lights.md) · [No power, fuel or flame](Starting-problems.md) · [Unexpected stops](Unexpected-shutdown.md) · [Serial problems](Connection-problems.md) · [After an update](After-an-update.md) |
| **Bixby software** | [Firmware versions](Firmware.md) · [Memory and startup](Memory-and-startup.md) · [Operating states](Operating-states.md) · [BixCheck versions](BixCheck.md) |
| **Settings and backups** | [Formats 04, 05 and 07](Data-formats.md) · [EEPROM map](Settings-map.md) · [Will my settings carry over?](Upgrades-and-migration.md) · [Calibration](Calibration.md) · [Backup and restore](Backups-and-restore.md) |
| **Signals and diagnostics** | [Read a recording](Signals.md) · [Telemetry fields](Telemetry-fields.md) · [Serial messages](Serial-protocol.md) · [Control examples](Commands.md) · [Factory Checkout](Checkout.md) · [Flue monitor](Flue-monitor.md) |
| **Bootloaders** | [OMF-BL v1.0](OMF1.md) · [Compare loaders](Bootloaders.md) · [Stock loader](Stock-loader.md) · [Custom firmware and OMF-CFW](Custom-firmware.md) · [Patches and recovery](Patches-and-recovery.md) |
| **OpenMaxFire** | [Choose an interface](OpenMaxFire.md) · [Install the app](Getting-started.md) · [Terminal guide](Command-line.md) · [Python API](Python-API.md) · [Logs and replay](Logging.md) · [Hardware projects](Project-hardware.md) |
| **Research and records** | [Bench results](Bench-results.md) · [Simulator results](Simulator-results.md) · [Evidence guide](Evidence.md) · [Manuals and downloads](Archive.md) · [Help fill gaps](Contribute.md) · [Glossary](Glossary.md) |

## About these guides

OpenMaxFire is an independent project. The [evidence guide](Evidence.md) explains how to distinguish factory instructions, recorded observations, owner reports and simulations. The [testing library](../docs/research-record/README.md) covers application tests, emulated PIC instructions, bench comparisons and open questions. The [technical library](../docs/README.md) contains detailed analyses. The [preservation manifest](../preservation/MANIFEST.md) lists the original files and their hashes.
