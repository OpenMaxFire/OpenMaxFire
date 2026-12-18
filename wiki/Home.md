# Bixby MaxFire 110 and 115

I put these guides together while working on my own MaxFire 115. You can use them to find a connector, read the lights or see how the controller works on the **110 and 115**.

![OpenMaxFire Software for the MaxFire 110 and 115. Live readings, diagnostics and simulation.](../docs/openmaxfire.svg)

**[Get OpenMaxFire](Getting-started.md)** · [Explore the app](OpenMaxFire.md) · [Find a BixCheck feature](BixCheck.md) · [Record and replay](Logging.md)

I’m building OpenMaxFire as a cross-platform replacement for BixCheck. You can monitor temperatures and fan speeds, check fault lights and replay a saved session on **Windows, macOS or Linux**. Use the desktop app, browser dashboard or terminal. Real stove connections are read-only. Try the heat and power controls in the simulator, even without a stove.

| I want to… | Start here |
| --- | --- |
| Identify a loose plug | **[What plugs in where?](Connector-directory.md)** · [Main board photo](Main-board.md) · [Small board photo](Auxiliary-board.md) |
| Decode flashing lights | **[All 13 light patterns](Fault-lights.md)** · [The fan turns but light 6 flashes](Unexpected-shutdown.md#airflow-and-the-exhaust-fan) |
| Find out why it stopped | [Troubleshoot by symptom](Troubleshooting.md) · [No ignition](Starting-problems.md) · [Normal cooldown](Normal-cycle.md) |
| Check a firmware change | [Identify firmware](Firmware.md) · [Compare data formats](Data-formats.md) · [Settings after an update](Upgrades-and-migration.md) |
| Try OpenMaxFire without a stove | [Install and run the simulator](Getting-started.md) · [Find a BixCheck feature](BixCheck.md) |
| Find the original instructions | [Model 115 manual](../preservation/original/manuals/7346103.pdf) · [Wiring diagram, Figure 37](../preservation/original/manuals/7346103.pdf#page=33) |

> **Before inspection** let normal shutdown finish, allow the stove to cool completely and unplug it. A connector number only identifies a socket on a particular board. Main J5 and auxiliary J5 have very different jobs. For smoke, overheating or a CO alarm, [start here](Troubleshooting.md#smoke-or-overheating).
>
> **Modifications are at your own risk.** To the extent permitted by law, OpenMaxFire is not responsible or liable for stove damage, a bricked controller, malfunctions, fire, injury or property damage caused by tampering or modifications.

**Don’t see your firmware?** I’m still missing some Bixby releases, including 2.73. Email [contact@openmaxfire.com](mailto:contact@openmaxfire.com) or [open a GitHub issue](https://github.com/OpenMaxFire/OpenMaxFire/issues/new?template=preservation_lead.yml) with your model and version to [request support](Contribute.md#report-unsupported-firmware).

![OpenMaxFire Bootloader v1 for the MaxFire 110 and 115. Experimental prototype.](../docs/omf1.svg)

**[Meet the OpenMaxFire Bootloader](OMF1.md)** · [Compare with stock](Bootloaders.md) · [Try the offline demo](OMF1.md#try-it-without-a-stove)

Flashing means replacing the program that runs your stove. I built **OMF1** because I couldn’t get the factory bootloader to update my stove reliably. It gives the computer longer to connect and checks the whole program before starting it. In simulation, it stayed ready for a fresh copy after every update I interrupted. I still need to verify a full update on a real board.

## Browse the guides

| Section | Topics |
| --- | --- |
| **The MaxFire** | [Identify your model](Identify-your-stove.md) · [Parts and airflow](Inside-the-stove.md) · [Panel controls](Using-the-panel.md) · [A normal cycle](Normal-cycle.md) · [Cleaning schedule](Maintenance.md) |
| **Hardware** | [What plugs in where?](Connector-directory.md) · [Main board](Main-board.md) · [Auxiliary board](Auxiliary-board.md) · [Ribbons and switches](Panel-and-harnesses.md) · [J3 and J5](J3-and-J5.md) |
| **Troubleshooting** | [Start with a symptom](Troubleshooting.md) · [Fault lights](Fault-lights.md) · [No power, fuel or flame](Starting-problems.md) · [Unexpected stops](Unexpected-shutdown.md) · [Serial problems](Connection-problems.md) · [After an update](After-an-update.md) |
| **Bixby software** | [Firmware versions](Firmware.md) · [Memory and startup](Memory-and-startup.md) · [Operating states](Operating-states.md) · [BixCheck versions](BixCheck.md) |
| **Settings and backups** | [Formats 04, 05 and 07](Data-formats.md) · [EEPROM map](Settings-map.md) · [Will my settings carry over?](Upgrades-and-migration.md) · [Calibration](Calibration.md) · [Backup and restore](Backups-and-restore.md) |
| **Signals and diagnostics** | [Read a recording](Signals.md) · [Telemetry fields](Telemetry-fields.md) · [Serial messages](Serial-protocol.md) · [Control examples](Commands.md) · [Factory Checkout](Checkout.md) · [Flue monitor](Flue-monitor.md) |
| **Bootloaders** | [OpenMaxFire Bootloader v1](OMF1.md) · [Compare loaders](Bootloaders.md) · [Stock loader](Stock-loader.md) · [Custom firmware](Custom-firmware.md) · [Patches and recovery](Patches-and-recovery.md) |
| **OpenMaxFire** | [Choose an interface](OpenMaxFire.md) · [Install the app](Getting-started.md) · [Terminal guide](Command-line.md) · [Python API](Python-API.md) · [Logs and replay](Logging.md) · [Hardware projects](Project-hardware.md) |
| **Research and records** | [Bench results](Bench-results.md) · [Simulator results](Simulator-results.md) · [Evidence guide](Evidence.md) · [Manuals and downloads](Archive.md) · [Help fill gaps](Contribute.md) · [Glossary](Glossary.md) |

## About these guides

I maintain OpenMaxFire independently. In the [evidence guide](Evidence.md), I explain how to tell factory instructions, saved recordings, owner reports and simulations apart. Use the [technical library](../docs/README.md) for original analyses and the [preservation manifest](../preservation/MANIFEST.md) for exact files and hashes.
