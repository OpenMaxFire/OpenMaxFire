# MaxFire 115 qualification matrix · December 19, 2026

See the [qualification report](qualification-20261219.md) for builds, acceptance rules and sources.
Rows are the installed application. Columns are the requested application.
Moving right upgrades, moving left downgrades, and the diagonal reinstalls.

**Current hardware coverage is limited to one stock 2.70 spare.** Two
independent initial reads matched. The running application exported its
settings and Service saved full J5 backups. All three stock targets in
the 2.70 row other than 2.06 reached preview. No write was attempted.
Each write needs a fresh backup and exact plan confirmation. Every
crossing into or out of 2.06 also needs the format 05 review below.
No live grant carries over from an earlier trial.

## Stock J3 with original resident and unmodified application

| From / to | 2.02 | 2.06 | 2.70 | 2.71 |
| --- | --- | --- | --- | --- |
| **2.02** | Model | Model 05 | Prior ×2 | Model |
| **2.06** | Model 05 | Model | Model 05 | Model 05 |
| **2.70** | Prior ×1 | Model 05 | Model | Model |
| **2.71** | Model | Model 05 | Model | Model |

All 16 passed in simulation. **Prior** also passed complete physical
comparison and cold acceptance on one spare with stock.1. Both prior
directions used a full PICkit backup. The other 14 have no equivalent
hardware result. The 05 label applies to the six crossings only.

The ordered model exercise started from the last archived stock 2.70
image. Each leg used the preceding modeled result, a fresh virtual backup
and the original resident. All four reinstalls sent 489 program blocks
each. No settings writes were needed on those four legs. A matching
readback without a recorded transfer cannot establish a reinstall.

| Modeled leg | Settings bytes changed | Settings blocks |
| --- | ---: | ---: |
| 2.70 → 2.70 | 0 | 0 |
| 2.70 → 2.71 | 0 | 0 |
| 2.71 → 2.71 | 0 | 0 |
| 2.71 → 2.02 | 35 | 6 |
| 2.02 → 2.02 | 0 | 0 |
| 2.02 → 2.71 | 39 | 8 |
| 2.71 → 2.70 | 0 | 0 |
| 2.70 → 2.06 | 4 | 3 |
| 2.06 → 2.06 | 0 | 0 |
| 2.06 → 2.02 | 35 | 6 |
| 2.02 → 2.06 | 35 | 6 |
| 2.06 → 2.71 | 4 | 3 |
| 2.71 → 2.06 | 4 | 3 |
| 2.06 → 2.70 | 8 | 4 |

The 14 legs sent 6,846 application blocks and 39 settings blocks for
164 changed bytes. The first return to 2.70 after going through 2.02 and
2.71 differed from the start at six settings bytes. The final return
happened to match all starting settings. A round trip cannot replace a
backup. Startup timing on 2.02 required a modeled peripheral event for
continuous reads.

## J5 with a full backup

| From / to | 2.02 | 2.06 | 2.70 | 2.71 |
| --- | --- | --- | --- | --- |
| **2.02** | All | All 05 | All | All |
| **2.06** | All 05 | All | All 05 | All 05 |
| **2.70** | All | All 05 | All | All |
| **2.71** | All | All 05 | All | All |

**All** means simulated firmware-only coverage with each of the stock,
OMF-BL v1.0 and v1.1 residents. The programmer process was replaced with
a memory model. A physical programmer can erase and rewrite the entire
chip even for a logical one-region change.

| J5 Service mode | Coverage and required comparison |
| --- | --- |
| Bootloader only | All nine source and destination resident pairs per application, including unchanged selections. Compare logical application and settings after accounting for reset, relocation and integrity metadata. |
| Firmware only | Keep resident code. Check body, relocated startup, version-specific integrity record and settings. |
| Full image | Check all nine resident combinations across all 16 application pairs. Select a catalog or recognized supplied application. A Downloader payload, application extract or resident extract alone is insufficient for a complete device. |
| Restore | Reopen a verified full backup from the same synthetic controller in a different state. Check the exact saved image, including all unused settings bytes. |
| Current hardware | From stock 2.70, full backups and read-only plans covered all four Service modes. The separate settings export agreed with J5. No mode received new physical write credit. |
| Physical history | Earlier full-image installation of stock 2.02 and earlier OMF restoration provide separate evidence. There is no complete physical J5 matrix. |

## Custom J3 with an unmodified application

Each cell shows **OMF-BL v1.0 / v1.1**. **M** means simulation only.
**P** adds previous v1.1 storage evidence with earlier software.
**F** adds previous failed v1.1 settings attempts. Every cell passed
the offline application matrix with each loader. The same six 05
crossings remain on hold. Neither the historical checks nor the model
qualify a current custom-loader upgrade.

| From / to | 2.02 | 2.06 | 2.70 | 2.71 |
| --- | --- | --- | --- | --- |
| **2.02** | M / M | M / M | M / F | M / M |
| **2.06** | M / M | M / P | M / P | M / M |
| **2.70** | M / M | M / M | M / M | M / P |
| **2.71** | M / M | M / P | M / M | M / M |

The earlier v1.1 evidence includes a 2.06 reinstall. The first
2.06 → 2.70 attempt stopped at identification before application
transmission. A separate attempt stored the expected image. The
2.02 → 2.70 failures occurred after program transfer. Two attempts
stopped during source scans before settings writes. One wrote the fields
but left both checksum bytes stale. The current host-calculated method
still needs physical proof. The older H1 derivative is a separate build.

## Settings compatibility

Cells give **retained / defaulted / dropped** field counts. The byte
coverage column includes the format byte and excludes the two stored
checksum bytes. The full comparison always includes all 256 bytes.

| Source | Checksum coverage | To 2.02 | To 2.06 | To 2.70 | To 2.71 |
| --- | ---: | --- | --- | --- | --- |
| 2.02 / 04 | 104 | 58 / 0 / 0 | 58 / 13 / 0 | 58 / 24 / 0 | 58 / 24 / 0 |
| 2.06 / 05 | 153 | 58 / 0 / 13 | 71 / 0 / 0 | 70 / 12 / 1 | 70 / 12 / 1 |
| 2.70 / 07 | 254 | 58 / 0 / 24 | 70 / 1 / 12 | 82 / 0 / 0 | 82 / 0 / 0 |
| 2.71 / 07 | 254 | 58 / 0 / 24 | 70 / 1 / 12 | 82 / 0 / 0 | 82 / 0 / 0 |

The six same-layout pairs preserve all bytes on valid inputs. Entering
07 from an older layout selects different lean-burn defaults for 2.70
and 2.71. The reference checks covered both fuel banks, fan and feed
levels, ash, startup, thermostat, lean burn, trim, automatic restart,
identity, spare bits and unassigned bytes. Field locations and encoding
tests do not establish safe operating values.

**Format 05 Fuel B thermostat.** BixCheck 5.0.21 names the field at
A9A but omits it in its calculator. Factory and archived samples share
a sentinel. The examined 2.06 Fuel B routine did not read that field
in 1,024 trials covering 256 possible values and four branch conditions.
Other uses and the sentinel's meaning remain unresolved. A 05 → 07
conversion drops it and uses the target default even when the old value
looks plausible. Entry to 05 uses the archived representation. The
legacy value stays in the unused tail on a downgrade to 04. Preserve
the original and independently verify calibration before any crossing.

The saved 2.06 settings matched the factory sample byte for byte. They
supply no independent calibration. A second emulator study of 17 code
fragments recorded 68 of 71 editor addresses in 76 probes. The Fuel B
thermostat address was absent. A further 80 checks of 2.70 and 2.71
showed a conditional read and arithmetic use of the selected value.
The later behavior does not establish its meaning on 2.06.

## Diagnosis, repair and recovery

| Starting condition | Supported response and evidence |
| --- | --- |
| Correct layout and valid data | Keep unchanged. No repair or reinstall credit for an unchanged preview. |
| Recognized program, valid older or newer layout | Diagnose separately. J3 refused the replacement. A J5 same-version firmware plan with verified saved target settings corrected the modeled layout by rewriting a complete image. |
| Unknown settings layout | Preserve and investigate. A saved, independently justified target was required in the modeled J5 cases. The source has no applicable checksum rule. |
| Stale checksum, interrupted conversion or unexplained field changes | With a known layout and invalid checksum, Service allows only a verified matching full J5 restore. A new checksum cannot validate unknown fields. Offline journal recovery applies only to known write prefixes. |
| Valid same-controller settings file | Offline comparison and simulation are supported. No standalone live EEPROM-only application action was qualified. A full restore remains a separate operation. |
| Foreign identity, invalid model, bad checksum, truncated backup or incompatible target | Reject before transmission. Matching identity and plausible ranges alone cannot prove calibration provenance. |
| Unknown code, including possible 2.73 | Preserve only. An answering loader provides insufficient evidence for an overwrite. |
| Lost reply or exit confirmation | Stop. A subsequent exact full read can establish storage only. Acknowledge transfer uncertainty separately and require a fresh plan. |
| Interrupted programmer restore | Model results depend on retained program, identity and checksum. Unknown programs or missing identity prevent Service restore. Keep the original backup for separately reviewed external recovery. |
