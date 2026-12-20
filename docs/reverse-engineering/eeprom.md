# What does each MaxFire setting actually change?

The four recovered applications use **three layouts**. Each has 256 bytes of settings memory. A BixCheck label tells you what the editor calls a value. To learn what the stove does with it, the audit followed the application instructions that choose an address, read the value and use it in a calculation or decision.

**282 of the 293 named entries changed a measured result.** The [instruction and caller audit](../../reverse-engineering/eeprom/references/README.md) accounts for the remaining 11. Seven are stored and checksummed without an operating lookup. Four are restart flags whose values cannot change the two restart decisions. The 293 entries count both fuel banks and count each firmware separately. These tests used stock instructions with simulated inputs. They do not establish safe settings or physical stove behavior.

[Look up an address](../../reverse-engineering/eeprom/addresses.csv) · [Find a setting](../../reverse-engineering/eeprom/settings.csv) · [See the 11 exceptions](../../reverse-engineering/eeprom/exceptions.csv) · [Compare upgrades](../../reverse-engineering/eeprom/conversions/README.md)

## Choose a firmware

| Firmware | Layout | Named entries | Control path read the byte | Measured local effect | Detailed evidence |
| --- | --- | ---: | ---: | ---: | --- |
| 2.02 | 04 | 58 | 58 | 58 | [Levels, fixed behavior and trim](../../reverse-engineering/eeprom/fw04/README.md) |
| 2.06 | 05 | 71 | 68 | 68 | [Selectors, timing and arithmetic](../../reverse-engineering/eeprom/fw05/README.md) |
| 2.70 | 07 | 82 | 80 | 78 | [Options, thermostat and lean burn](../../reverse-engineering/eeprom/fw07/README.md) |
| 2.71 | 07 | 82 | 80 | 78 | [Changes since 2.70](../../reverse-engineering/eeprom/fw07/README.md) |

The last two columns count named entries. Two options share each bank's flag byte in 07. A checksum pass and a service read can touch an address without using it as a control input. Neither counts as a control read here.

## Which settings are unused?

| Setting | Versions | What it means |
| --- | --- | --- |
| Startup time A5A and A8A | 2.06, 2.70 and 2.71 | Six entries. BixCheck can edit them. The stock application never selects them for control. Both timing paths use the neighboring igniter field. |
| Fuel B thermostat A9A | 2.06 only | One entry. The checksum includes it. No operating lookup selects it. Both later releases do use it. |
| Disable automatic restart, bit 1 of A6E and A9E | 2.70 and 2.71 | Four entries. The application reads the options byte. The restart decision is the same either way. Bit 0 still affects trim. |

These classifications cover normal execution of the four recovered images. All eleven values are still readable through service commands. Preserve them. The same location can have a different job on another version.

## Three findings that change how to read the editor

### Why does 2.06 show a thermostat name in the data?

The 5.0.21 data table names Fuel B thermostat heat level at A9A. [Replaying the original editor](../../reverse-engineering/eeprom/bixcheck/README.md) produced only 35 controls per bank. The last row never appeared in the normal Fuel Monitor or bank initialization. The calculator also skips it.

In 2.06, an active thermostat request takes the target to level 1 in the tested path. Ash handling takes priority. The result stayed the same for every A9A value. In 2.70 and 2.71 the corresponding branch reads A6A for Fuel A or A9A for Fuel B and uses it. [Compare the exact input cases](../../reverse-engineering/eeprom/core/README.md).

**Preserve A9A in 05.** It affects the checksum. A9A is the final checksum input. Each possible value gave a different checksum, and the first byte beyond it, A9B, had no effect. [Nineteen simulated starts](../../reverse-engineering/eeprom/references/format05/README.md) showed that FF is not required for acceptance. The vendor’s choice of FF and independent calibration remain open. Preserve the original backup instead of interpreting FF as a thermostat level.

### Which timer did the program read?

| Firmware | What the timing tests found |
| --- | --- |
| 2.02 | A4C or A69 scales the startup intervals and can change the igniter cutoff decision. |
| 2.06, 2.70, 2.71 | Both tested timing calculations selected A5B or A8B, labelled igniter time. Changing the adjacent startup-time byte A5A or A8A alone had no measured effect. |

This is why copying a percentage with the same name to a later layout cannot guarantee the same startup behavior. The evidence supports the two specific calculations tested. The separate code review traced all stock operating address selectors. None selected A5A or A8A in the three later builds. Those addresses must be interpreted separately on 2.02.

### Can I rely on the disable-auto-restart checkbox?

**Do not rely on the checkbox to prevent a restart.** In both 07 builds, A6E and A9E combine two settings. Bit 0 selected different trim paths. Bit 1 is labelled *Disable automatic restart*. At two candidate decisions the firmware reduces the byte to zero or one and then masks that result with 2. Either value gives zero. Every possible byte reached the same destination. The intermediate zero test takes one extra instruction cycle when the byte is nonzero. See the [flag traces](../../reverse-engineering/eeprom/references/format07/README.md). The experiment did not test an actual stove restart. Keep the original flags and preserve bits 2–7.

## What changes when I switch versions?

- **A shared address can change meaning.** A40 is a Fuel A ash increment on 2.02 and a Fuel A fan adjustment on 2.06 and later.
- **A feature can exist without a field.** The 2.02 ash sequence uses a fixed level 4 target and a threshold of 60,000 accumulator counts in the tested path. Later versions expose separate adjustments. A count is an internal quantity.
- **A shared format can hide a behavior change.** A 2.70 → 2.71 same-layout copy retains settings byte for byte. The two applications scale a lean-burn input differently. A matched synthetic example yielded threshold values of 0 and 8 and different decisions. The BixCheck calculator defaults also differ.
- **A dropped setting can leave data behind.** In the 07 → 04 model, 58 entries carry over. Of the 24 dropped entries, six locations acquire different jobs and 18 entries survive only as inactive bits in 16 bytes. Going back to 07 initializes all 24. Keep the original full backup for an exact restore.

The [conversion study](../../reverse-engineering/eeprom/conversions/README.md) covers 16 ordered pairs and 64 two-step routes. Moving from 2.02 through 2.06 before either 07 release added no information in those examples. Moving through 2.70 before 2.71 could change four lean-burn defaults. The six cross-layout routes involving 05 still need independent review. A matching file comparison does not qualify a hardware migration.

## Can the Factory Checkout report verify both banks?

All three archived BixCheck programs requested Fuel A’s convection points twice, even for the Factory Checkout line labelled Fuel B. Use a complete settings backup to check A98 and A99. [The report replay](../../reverse-engineering/eeprom/references/bixcheck/README.md) also explains why a visible checkbox can disagree with stored settings.

## What counts as a successful save?

A running 2.02 application can echo the requested value when a simulated memory cell stays unchanged. Later releases read the cell before replying. All four applications have separate operations for changing settings, saving the checksum and checking it. The periodic recheck can flag a mismatch without correcting it. A previously valid status can persist immediately after an edit.

A complete comparison needs the settings image itself. The checksum excludes the last 150 bytes of 04 and 101 bytes of 05. Every byte after the stored checksum participates on 07. [Storage evidence and reply tests](../../reverse-engineering/eeprom/storage/README.md) explain the difference.

## How far does the evidence go?

The [byte map](../../reverse-engineering/eeprom/addresses.csv) assigns a category to every position, including the gaps. **Unassigned** means no verified purpose in this map. It never gives permission to reuse a byte. The test suite does not prove that every execution path, operator input or peripheral event has been reached. A constant output can also reflect a clamp or a branch condition.

See the [reproduction guide](../../reverse-engineering/eeprom/README.md) for the source images, local results and searchable offline explorer. See [the owner guide](../../wiki/Settings-map.md) for bank addresses, [the API](../api/configuration.md) for editor rules and [safety guidance](../../SAFETY.md) before considering changes. If you have a missing firmware or original BixCheck release, [report the version](../../SUPPORT.md#report-unsupported-firmware) without posting the controller backup.
