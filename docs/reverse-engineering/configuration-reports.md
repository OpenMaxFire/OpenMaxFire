# BixCheck configuration reports

**The Monitor writer and the LoadReport reader use different layouts.** BixCheck 5.5 saves a row per scalar adjustment. All three readers search for grouped rows. OpenMaxFire can compare either layout with an EEPROM image in memory. No report supplies the complete 256 bytes required for restoration.

| BixCheck | Paired profile | Monitor save | Grouped LoadReport input | Settings missing from grouped input |
| --- | --- | --- | --- | --- |
| 5.0.21 | `fw206-format05` | No separate Monitor writer found | 70 of 71 | Fuel B thermostat A9A |
| 5.5.00 | `fw270-format07` | 82 of 82 | 70 of 82 | Both thermostats, six lean-burn values and four checkbox states |
| 5.5.01 | `fw271-format07` | 82 of 82 | 70 of 82 | Same as 5.5.00 |

The grouped export has an OpenMaxFire title. Its body follows the vendor reader. The header identifies the intended pairing and lets OpenMaxFire check it on import. No historical 5.0.21 Monitor save file was available to establish a native title. Firmware 2.02 has no pairing in this set.

## Factory Checkout limitation

The Factory Checkout writer has a separate layout. In all three archived
programs its “Fan Speed Adjustments B” row requests the same A68 and A69
values as the A row. The report cannot confirm Fuel B points A98 and A99.
See the [Windows replay and report comparison](../../reverse-engineering/eeprom/references/bixcheck/README.md).
These observations do not change the Monitor or grouped parser.

## Offline use

Given an existing `ConfigurationImage` and its exact `ControllerProfile`, the default layout is `"monitor"` for the two 5.5 builds and `"loader"` for 5.0.21. This layout name only refers to loading a text report into a form. It has no connection to flashing.

```python
from datetime import datetime
from openmaxfire import (
    compare_configuration_report, format_configuration_report,
    parse_configuration_report, read_configuration_report, write_configuration_report,
)

stamp = datetime(2025, 9, 12, 4, 5, 6)
text = format_configuration_report(image, profile, run_date=stamp)
report = parse_configuration_report(text, profile=profile)
print(report.omitted_adjustments)
print(compare_configuration_report(report, image, profile))

write_configuration_report("comparison.txt", image, profile, run_date=stamp, layout="loader")
grouped = read_configuration_report("comparison.txt", profile=profile)
print(grouped.to_dict())
```

* Comparison returns differences as `name -> (report value, image value)`. It covers the three identity strings, represented adjustments and the stored checksum if present. An empty result means those observations agree. Swapping two unused bytes can preserve both the sum and every printed value.
* `reported_values` holds vendor numbers and checkbox states. **Do not pass these numbers to an editor.** In particular, a reported lean-burn threshold of 4 can correspond to a displayed 3%. The parser returns no image or write plan. `is_lossless` is always false. Keep a full JSON EEPROM backup separately.
* Export requires a checksum-valid image with matching format and, if recorded, matching source profile. The supplied local wall time is printed to seconds. Monitor `com_port` defaults to 0 for offline use. It is a title field only. Existing files require explicit `overwrite=True`.
* Parsing accepts printable ASCII up to 4 KiB, uniform CRLF or LF, and an optional final newline. The row order, spelling, spacing, widths, bank count, signed ranges and flag tokens are checked. Unknown titles, inconsistent profile metadata, duplicates, truncation and trailing content are rejected. A grouped section beginning at `Serial Number: ` needs an explicit profile because the fields alone cannot identify it. Its run date and checksum remain unknown.
* The checksum printed in an external file is an observation. Its value cannot be authenticated or recalculated from the supplied subset. The full image is required for independent integrity checks.

## Monitor layout

In both 5.5 builds, `bixby110control::GenerateReport(char*)` starts at VA `40F870`. See the preserved [5.5.00](../../reverse-engineering/bixcheck/5.5.00/logging-core.asm#L7) and [5.5.01](../../reverse-engineering/bixcheck/5.5.01/logging-core.asm#L7) assembly.

* `40F9D2–40FDE5` writes the window title, local run date, four hexadecimal version bytes CR0B–CR0E, stored A00–A01 checksum, format CR08, serial A03, production date A0B and model A13. Identity strings stop at the first NUL or 8, 8 and 16 bytes respectively. The image supplies the identity and stored checksum. The paired profile supplies the controller registers.
* `40FDF3–4101FC` writes a blank line before each bank, then eight fan, eight feed and eight ash values. The first field follows the colon as ` %3d`. Subsequent fields use `, %3d`. Each row ends in CRLF.
* `410201–410442` looks up labels by address in the adjustment table. Numeric rows call `getUnit0Data` at `409CB0`. Type 1 returns a raw unsigned byte and type 2 a signed byte. The latter applies to A6C, A6D, A9C and A9D. The width of three is a minimum, so −128 occupies four characters. Type 10 calls the form's `IsChecked` and prints `Checked` or `Unchecked`. OpenMaxFire projects masks 1 and 2 of A6E and A9E from the supplied image. A vendor form with pending checkbox edits could differ from EEPROM.

## What the three readers actually load

| BixCheck | LoadReport VA | Numeric edit array offset | Bank stride, in controls |
| --- | --- | --- | --- |
| [5.0.21](../../reverse-engineering/bixcheck/5.0.21/logging-core.asm#L370) | `413800` | `474` | 35 |
| [5.5.00](../../reverse-engineering/bixcheck/5.5.00/logging-core.asm#L1144) | `415440` | `4D4` | 41 |
| [5.5.01](../../reverse-engineering/bixcheck/5.5.01/logging-core.asm#L1180) | `415750` | `4E4` | 41 |

The readers seek three identity labels, then six labels for each bank. They copy three characters per number and advance by five. The actual destinations come from the edit indices and the original `Bixby110AdjustmentData` records. One surprising label is `Ash Dump Adjustments`, which lands on startup and igniter timing.

| Literal prefix for bank A | Edit indices | EEPROM addresses in edit order |
| --- | --- | --- |
| `Fan Levels  A: ` | 0–7 | A40–A47 |
| `Feed Levels A: ` | 8–15 | A48–A4F |
| `Ash Levels  A: ` | 16–23 | A50–A57 |
| `Startup Adjustments  A: ` | 24–25 | A58–A59 |
| `Ash Dump Adjustments A: ` | 26–27 | A5A–A5B |
| `Other Adjustments    A: ` | 28–34 | A60–A64, A68–A69 |

Bank B adds `0x30` to each address and the version-specific stride to the edit index. In 5.5.01 the identity searches are at `4157EA–415991`, the numeric groups at `4159AA–415F60`, and the B stride at `415F90`. Factory Checkout has its own writer. Its four startup, five ash-dump and two fan-speed values per bank differ from these groups. Checkout reports are outside this parser.

## Verification and limits

The [regression tests](../../tests/test_configuration_report.py) read the original ZIP members, check their SHA-256 digests and compare every adjustment with the PE records at `.data + 0x4CE0` with stride 88. The tests also use a recorded 2.06 backup with A9A equal to 255, check the two Monitor byte digests, and exercise malformed text, file bounds, checksum and profile mismatches.

For an independent check, the isolated x86 routines ran in Unicorn 2.1.4 with in-memory Windows file and edit-control callbacks. The vendor applications were never launched. The generator used the test's `sample()` image, profile CR08 and CR0B–CR0E, COM 3, Friday September 12 2025 at 04:05:06, and checked control indices 39 and 81. The vendor `FormatTime`, `getUnit0Data`, `getCmdData` and `getCMDbuf` routines ran with the generator. Local callbacks supplied string formatting, string operations, the clock, checkbox state and file calls. Concatenating the captured `WriteFile` buffers produced 1,425 bytes for each 5.5 build, matching the Python exports byte for byte. Repeating with the twelfth of each month in 2025 gave 24 matching exports across the two hosts.

Each original `LoadReport` and its `strsearch` and `strsearchtail` helpers then read the matching 820-byte grouped example from memory. All three filled the expected 70 numeric and three identity controls. This establishes the field positions for that sample. Normal tests use the saved Monitor digests and static tables without an emulator. Native Windows dialogs, legacy files from the field, non-ASCII identities, unsaved form state and physical persistence remain unverified.
