# What does calibration change?

**Calibration prepares settings for a particular controller, stove and fuel.** QuickCal calculates values for two fuel banks. Individualize prepares the stored identity. Format initializes settings and can erase the entire EEPROM. Keep a [full backup](Backups-and-restore.md) before considering any of these operations.

## Match the calculator to your controller

The recovered MaxFire 110/115 [BixCheck](BixCheck.md) programs use the same fuel selector position for different fuels. Check the label and firmware version together.

| Firmware | BixCheck | Third fuel choice | Settings calculated per bank |
| --- | --- | --- | ---: |
| 2.02 | No confirmed pairing | Unknown | Unknown |
| 2.06 | 5.0.21 | 2% ash biomass | 35 |
| 2.70 | 5.5.00 | 2% ash biomass | 41 |
| 2.71 | 5.5.01 | Wheat | 41 |

**Why it matters.** Moving from 2.70 to 2.71 keeps [format 07](Data-formats.md). Choosing the same third radio button in the newer calculator would give you a wheat preset. A shared format alone cannot select a calculator.

## What the buttons do

| Tool | What it prepares | What OpenMaxFire can do |
| --- | --- | --- |
| QuickCal | Model, altitude, fan curve and fuel choices | Preview the identity and two independent fuel calculations from the same original settings. |
| Calculate Fuel A or B | Fan, feed, ash and other settings for the selected bank | Compare individual values and apply selected fuel changes in the simulator. |
| Individualize | Serial number, production date and model text | Preview the changed text and checksum on a copy. Real identity writes are disabled. |
| Format | Initialization of both banks and the layout marker | Show what could be lost and rehearse on a disposable simulated copy. No live Format command exists. |

In the recovered programs, selecting Model 115 sets the high-output fan curve and Model 110 sets the regular curve. These are software defaults. Confirm the actual hardware separately. QuickCal uses the regular feed wheel. The alternate beveled-wheel calculation remains experimental.

> **Format can destroy information.** In isolated execution of BixCheck 5.5.00 and 5.5.01, both programs requested zeroing all 256 bytes before setting up the two banks. That includes reserved data absent from the form. The 5.0.21 routine went straight to bank initialization. These observations describe the vendor software. They cannot predict what survives an interrupted write on a stove.

## Try a preview without a stove

In [OpenMaxFire](OpenMaxFire.md), choose **Fuel presets** or run the following simulator command.

```sh
openmaxfire --profile 2.71 calibration --bank both --fuel-a wheat --fuel-b wood-rich
```

The output identifies BixCheck 5.5.01 and puts Fuel A and Fuel B side by side. Check that the headings show Wheat and Wood - Rich. This preview leaves both banks unchanged.

An independent emulator comparison matched **28,080 displayed values across 720 cases**. That tests the calculator arithmetic. The results do not establish safe operating values or confirm every selector choice is available in the original interface. A mismatch after an update needs [a separate settings review](Upgrades-and-migration.md).

## How much do the labels tell me?

The [settings audit](../docs/reverse-engineering/eeprom.md) compares what BixCheck calls a setting with what each firmware reads. The two 5.5 programs allow the same lean-burn fields. At one matched test point the controllers calculated different thresholds. Matching the displayed percentages is insufficient to establish matching behavior.

## Evidence

[QuickCal, Individualize and Format](../docs/reverse-engineering/individualization.md) · [Fuel choices by version](../docs/reverse-engineering/calibration-calculator.md) · [Calculator validation](../docs/reverse-engineering/calculator-validation.md) · [Simulator implementation](../src/openmaxfire/app/settings.py)

---

[All guides](Home.md)  /  **Settings and backups**  /  Previous • [Will my settings carry over?](Upgrades-and-migration.md)  /  Next • [Backup and restore](Backups-and-restore.md)
