# Does a firmware update convert my settings?

**Starting a different firmware does not, by itself, translate the settings.** The MaxFire 110/115 keeps program instructions and EEPROM settings in separate memory. A new application can respond correctly while the settings still follow the old layout.

> **Modifications are at your own risk.** To the extent permitted by law, OpenMaxFire is not responsible or liable for stove damage, a bricked controller, malfunctions, fire, injury or property damage caused by tampering or modifications. [Read the safety guidance](../SAFETY.md).

## What the emulator showed

In five offline trials, the PIC emulator started a target application with the original saved settings. Each application reported its expected version. All 256 EEPROM bytes remained unchanged in every trial.

| Original firmware | Target firmware | Expected by target · CR08 | Still stored · AR02 | Outcome |
| --- | --- | --- | --- | --- |
| 2.02 | 2.06 | 05 | 04 | Mismatch |
| 2.02 | 2.70 | 07 | 04 | Mismatch |
| 2.02 | 2.71 | 07 | 04 | Mismatch |
| 2.06 | 2.70 | 07 | 05 | Mismatch |
| 2.06 | 2.71 | 07 | 05 | Mismatch |

The rows describe starting images and target applications. They do not establish a working physical upgrade route.

**Example.** After the simulated 2.06 to 2.70 change, the reply `CR0C70` identified the new minor version. The firmware asked for format 07 (`CR0807`) while the settings said 05 (`AR0205`). A checksum repair cannot supply missing thermostat or lean-burn settings. Changing the format marker alone also leaves every other byte in place. See the [settings map](Settings-map.md).

## Why did a downgrade drop 24 settings?

Each 07 fuel bank has 41 named settings. Format 04 has 29. That leaves 12 per bank, or 24 in total, with no corresponding field. In the offline conversion model, six locations acquire new jobs. Another 18 settings survive only as inactive data in 16 bytes beyond A69. The reverse conversion supplies defaults for all 24. Keep your original backup if you want the original values back.

A shared layout also matters. Going directly from 2.02 to 2.71 and going via 2.70 can produce four different lean-burn defaults. Compare the [offline conversion tables](../reverse-engineering/eeprom/conversions/README.md) before treating two backups as equivalent.

## Which updates does the public workflow recognize?

The experimental stock J3 workflow recognizes only adjacent forward transitions. Separate electrical, recovery and verification requirements still apply.

| Transition | Settings consequence |
| --- | --- |
| 2.02 → 2.06 | Layout changes from 04 to 05. A target-specific configuration and calibration plan is needed. |
| 2.06 → 2.70 | Layout changes from 05 to 07. Preserving EEPROM leaves a mismatch. |
| 2.70 → 2.71 | Layout stays 07. The calculator and firmware profile change. Calibration review is still required. This pair was outside the five mismatch trials above. |

The normal bench workflow blocks skipped versions, same-version rewrites and downgrades. A partial firmware file can leave newer program words in place during a downgrade. A simulator result for a combination does not authorize that combination on hardware.

## What does each tool preserve?

- **Application updates through J3.** The stock workflow and OpenMaxFire prototype preserve EEPROM. The host checks the target identity and compares the EEPROM with its previous contents. A verified transfer can still report **calibration required**.
- **Full PICkit images.** A full programmer image may contain replacement EEPROM, configuration and identity data. The image contents and the programmer operation determine what changes. A donor image can carry another stove's settings.
- **Offline image tools.** The PICkit image composer predicts program memory after a J3 transfer using the original EEPROM. The retired hybrid-image tool is for historical analysis only. Neither translates settings between layouts.

## If the values disagree

Keep the stove out of operation. Save the [full backup](Backups-and-restore.md), the firmware identity and both [format replies](Data-formats.md). The standard preflight preserves a raw backup before blocking an existing format or checksum mismatch. OpenMaxFire has no general live settings converter. A qualified service technician should review the correct configuration and [calibration](Calibration.md) for the target before operation. For a missing startup or an incomplete transfer, see [After an update](After-an-update.md) and [Bootloaders](Bootloaders.md).

## Evidence

[Five trial results](../research/bootloader/audit/format-results.json) · [Trial method](../research/bootloader/audit/format_trials.py) · [Transition and verification rules](../src/openmaxfire/flashing.py) · [Image tools](../tools/README.md) · [Bootloader limits](../firmware/openmaxfire/README.md)

---

[All guides](Home.md)  /  **Settings and backups**  /  Previous • [EEPROM map](Settings-map.md)  /  Next • [Calibration](Calibration.md)
