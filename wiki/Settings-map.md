# Where are my settings stored?

**Read the [data format](Data-formats.md) before interpreting an address.** On MaxFire 110/115 firmware 2.02, `A40` holds the level 1 ash increment for Fuel A. On 2.06, 2.70 and 2.71 it holds the level 1 fan setting for Fuel A. Copying a number to the same address can change its meaning.

[Why some entries have no measured effect](../docs/research-record/settings-lab.md#the-eleven-exceptions) · [What a downgrade can lose](Settings-conversion.md)

## How to read the map

The first `A` means an EEPROM location. The next two characters are a hexadecimal address from `00` through `FF`. Fuel A and Fuel B are two separate groups of settings called banks. They have their own values for all eight heat levels. Choosing a bank to inspect leaves the fuel switch alone.

| Setting | 04 · Fuel A | 04 · Fuel B | 05 and 07 · Fuel A | 05 and 07 · Fuel B |
| --- | --- | --- | --- | --- |
| Fan, levels 1–8 | A30–A37 | A4D–A54 | A40–A47 | A70–A77 |
| Feed, levels 1–8 | A38–A3F | A55–A5C | A48–A4F | A78–A7F |
| Ash increment, levels 1–8 | A40–A47 | A5D–A64 | A50–A57 | A80–A87 |
| Startup fan and feed | A48–A49 | A65–A66 | A58–A59 | A88–A89 |
| Startup time factor | A4C | A69 | A5A | A8A |
| Ash dump fan and feed | A4A–A4B | A67–A68 | A60–A61 | A90–A91 |

Each range includes both ends. The first address in each eight-value row is level 1. For example, on format 07 Fuel B fan level 4 is at `A73`, three places after `A70`.

## What changed?

- **04** has 29 settings per bank. PIC instruction traces identify the locations. The safe operating ranges and a matching BixCheck editor remain unknown. Locations A6A–AFF are unassigned in this map.
- **05** adds igniter timing, ash dump controls and convection temperature points. Of 71 named settings, 70 support simulator edits. The remaining entry, Fuel B thermostat at A9A, reads `FF` on the archived 2.06 controller. It is the last checksum input. The [firmware study](../docs/preservation/settings-map.md#format-05-thermostat-interpretation) found no operating lookup or requirement that it contain FF. The 07 thermostat at the same address is active.
- **07** includes thermostat levels at A6A and A9A, lean-burn values at A6B–A6D and A9B–A9D, and two flags per bank. At A6E and A9E, bit 0 selects trim mode and bit 1 stores the disable-auto-restart option. **Do not rely on it to prevent restart.** It had no effect at the two tested restart decisions. The other six bits stay intact. Sharing those two bytes lets 82 settings fit in 80 bytes.

## What else is in a backup?

| Address | Contents |
| --- | --- |
| A00–A01 | Checksum, high byte first |
| A02 | Saved format |
| A03–A0A | Stored serial number |
| A0B–A12 | Stored production date |
| A13–A22 | Stored model name |
| A23–A2F | Reserved identity area |

Preserve all 256 bytes, including gaps. A location without a known name may still affect the checksum. Stored identity can differ from the stove's nameplate if the controller was replaced or reprogrammed.

## See A40 in the simulator

```sh
openmaxfire --profile 2.02 settings --bank A --filter ash_increment
openmaxfire --profile 2.06 settings --bank A --filter fan
```

Check the **Address** column in the first row of each result. These commands use separate simulated controllers. The displayed values are examples only.

## Evidence

[Format 04 address traces](../docs/reverse-engineering/configuration04.md) · [All field definitions](../src/openmaxfire/configuration.py) · [Editing limits](../docs/api/configuration.md) · [Stored identity examples](../docs/reverse-engineering/individualization.md)

---

[All guides](Home.md)  /  **Settings and backups**  /  Previous • [Formats 04, 05 and 07](Data-formats.md)  /  Next • [Will my settings carry over?](Upgrades-and-migration.md)
