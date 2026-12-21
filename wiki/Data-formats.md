# Which settings format do I have?

**Compare the format the firmware expects with the format stored on the controller.** The MaxFire 110 and 115 store settings in 256 bytes of memory called EEPROM. The *data format* tells the firmware [where each setting lives](Settings-map.md). The saved bytes survive a power cycle.

[Where did my 24 settings go?](Settings-conversion.md) · [Which tool performs conversion?](Upgrades-and-migration.md#where-conversion-happens)

| Firmware | Expected format | Paired BixCheck | Named fuel settings | Checksum covers |
| --- | --- | --- | ---: | --- |
| 2.02 | 04 | No confirmed match | 58 | A02–A69 |
| 2.06 | 05 | 5.0.21 | 71 | A02–A9A |
| 2.70 | 07 | 5.5.00 | 82 | A02–AFF |
| 2.71 | 07 | 5.5.01 | 82 | A02–AFF |

These pairings cover the recovered PIC16F877A [firmware](Firmware.md). Other releases exist. If yours is missing, [report it by email or GitHub issue](Contribute.md#report-unsupported-firmware) before choosing a settings layout.

The [EEPROM guide](../docs/preservation/settings-map.md) accounts for all 293 named entries, including eleven with limited or unobserved effects. Look up a setting [by name](../docs/preservation/field-crosswalk.csv) or [by address](../docs/preservation/address-crosswalk.csv). BixCheck 5.0.21 presents 70 of the 71 named entries. OpenMaxFire keeps the remaining entry read-only.

## Read a pair of answers

Look for two replies in a saved capture, or try the example below in the [OpenMaxFire simulator](OpenMaxFire.md).

| Question | Request | Example reply | Meaning |
| --- | --- | --- | --- |
| What layout does the running program expect? | `CR08` | `CR0807` | The firmware expects 07. |
| What layout does the saved data claim? | `AR02` | `AR0205` | The EEPROM still says 05. |

The final two digits carry the answer. In this example, **stop before changing settings or running the stove**. Keep the backup and the two replies together. See [what changes during an upgrade](Upgrades-and-migration.md).

For comparison, try these two read-only commands with OpenMaxFire installed. Both use the default simulated connection for the selected profile.

```sh
openmaxfire --profile 2.71 read CR08
openmaxfire --profile 2.71 read AR02
```

Both answers should be `0x07`. The [signals guide](Signals.md) explains how to read the rest of a capture.

## Three checks that answer different questions

1. **Layout.** BixCheck Checkout test 3 expects a nonzero `CR08` value matching `AR02`. On a mismatch, the OpenMaxFire settings screen withholds field names and calibration choices to avoid decoding bytes under the wrong layout.
2. **Checksum.** Checkout test 2 compares the two stored checksum bytes with a calculation across the range in the table. A zero checksum fails. BixCheck chooses the range from the running firmware. OpenMaxFire's saved-image check uses the stored format and reports a profile mismatch separately. A file can pass its own checksum while still being unsuitable for the board.
3. **Identity.** Versions 2.70 and 2.71 both say 07. Their [fuel calculators](Calibration.md) and [lean-burn calculations](../reverse-engineering/eeprom/fw07/README.md) differ. Keep the exact firmware identity with every [backup](Backups-and-restore.md).

## Evidence

[Settings and checksum ranges](../docs/api/configuration.md) · [BixCheck verification logic](../docs/reverse-engineering/checkout-passive.md) · [App behavior](../src/openmaxfire/app/settings.py) · [Configuration validation](../src/openmaxfire/configuration.py)

---

[All guides](Home.md)  /  **Settings and backups**  /  Next • [EEPROM map](Settings-map.md)
