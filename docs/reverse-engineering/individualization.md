# QuickCal, Individualize and Format

**QuickCal edits three separate forms. Format can erase the whole EEPROM.**
The two BixCheck 5.5 builds schedule a zero pass across all 256 bytes on
Format. That pass includes spare bytes and bits with no corresponding
control on the form. BixCheck 5.0.21 goes directly to bank initialization.

The [offline API](../../src/openmaxfire/individualization.py) previews the
forms independently and reports the scope of Format. There is no format
executor, identity write plan or automatically assembled replacement image.
The findings below describe host code. They do not establish what survives
a physical write, a power failure or a reboot.

## Reproduce an archived identity

From the repository root with OpenMaxFire installed, the following uses the
[2.06 backup](../../research/live/2026-09-09-isolated-cable/eeprom-01.json)
as a baseline for all three previews.

```python
import json
from pathlib import Path

from openmaxfire import ConfigurationImage, PROFILES_BY_KEY
from openmaxfire.individualization import preview_quickcal, quickcal_settings

path = Path("research/live/2026-09-09-isolated-cable/eeprom-01.json")
image = ConfigurationImage.from_backup_document(json.loads(path.read_text(encoding="utf8")))
profile = PROFILES_BY_KEY["fw206-format05"]
forms = preview_quickcal(image, profile, quickcal_settings(model=0), production_date="08282026")

assert forms.individualization.changes == ()
assert forms.individualization.serial_number == "Unknown"
print(forms.individualization.warnings)
print(forms.fuel_a.labels, forms.fuel_b.labels)
print(forms.format_impact.to_dict())
```

The stored identity is exactly `Unknown\0`, `08282026` and
`Bixby Model 115\0`. A matching preview confirms the text and padding
conventions in that capture. I can't tell who created those values from the capture.
An earlier [2.02 read](live-fw202-format04.md) returned serial
`2060` and date `01102007` from appliance 5215 manufactured in December
2005. Keep the nameplate, controller contents and proposed identity separate.

## What each button does

The [BixCheck guide, pages 8 and 10–11](../../preservation/original/manuals/1394047.pdf#page=8)
describes the Monitor workflow. The three builds agree on the
[control order and text widths](../../reverse-engineering/bixcheck/5.5.01/data-elements.csv#L10-L39).
The event handlers distinguish Individualize, Calculate Fuel A, Calculate
Fuel B, submitting a single field, and Format.

* **Model selection** sets the fan curve every time. Model index 0 selects
  Bixby Model 115 with the high output fan. Index 1 selects Bixby Model 110
  with the regular fan. Unset controls default to low altitude, corn for A,
  Wood - Rich for B and the regular wheel. `quickcal_settings(model=...)`
  uses these defaults. Optional indices describe subsequent radio choices.
* **Individualize** populates the serial, date and model controls. It keeps
  the serial text if present and substitutes `Unknown` for an empty box.
  `GetCompressedDate` formats local month, day and year with
  `%0.2d%0.2d%0.4d`. The model text comes from the selected model record.
* **Calculate Fuel A** and **Calculate Fuel B** each invoke the
  [fuel calculator](calibration-calculator.md) with their own bank index.
  Altitude and fan curve are shared. The fuel radios have separate
  zero-based indices. Choice 2 means 2% ash Biomass in 5.0.21 and 5.5.00,
  and Wheat in 5.5.01. QuickCal uses wheel 0 because the layout has no
  visible wheel control. The alternate wheel remains a separate
  [arithmetic experiment](calculator-validation.md).
* **Submitting an identity field** uses a cleared fixed-size text buffer.
  Serial occupies A03–A0A, date A0B–A12 and model A13–A22. Spare bytes
  A23–A2F are outside all three controls. The preview projects the changed
  fields and a hypothetical checksum. It never submits a field.

OpenMaxFire requires a valid baseline checksum and an exact paired profile.
A raw image alone cannot distinguish 2.70 from 2.71, both format 07.
Backups with source metadata must match the supplied profile. The unpaired
2.02 build and BixCheck 6.x are outside this workflow.

Omit `production_date` to skip identity entirely. For a standalone
`preview_individualization`, supply a calendar date or eight MMDDYYYY
digits explicitly. The preview never uses the current clock. Without an
override, it treats trailing NUL, FF and spaces as padding in the stored
serial. It requires 1–8 printable ASCII characters for an override and
warns about placeholders or differences from populated fields. Invalid
stored text requires an explicit replacement for inspection. Each diff
and checksum belongs to its own preview against the original image.

## Format evidence

BixCheck asks for confirmation. The 5.5 handlers also check four setup
flags for Readback, Individualize and both calculations. A warning can be
overridden. The phase dispatcher indexes its jump table by mode divided
by 100. Format starts at mode 100, so the second entry is decisive.

| BixCheck | Table VA | Phase 1 VA | Zero pass | Bank A and B initialization calls |
| --- | --- | --- | --- | --- |
| 5.0.21 | 440BA8 | 41766E | None observed | 41768D, 4176A3 |
| 5.5.00 | 444934 | 41967E | 41967E–4196D6 | 4196F7, 419707 |
| 5.5.01 | 445934 | 41999E | 41999E–4199F6 | 419A17, 419A27 |

An isolated Unicorn x86 run of phase 1 and `Bixby110Initialize` confirmed
the branch and loop counts. Each EXE matched its [archived SHA-256](../../tools/analyze_bixcheck.py).
Only these two code ranges were mapped with their original instructions.
All I/O, timing and widget calls were replaced by return stubs. With distinct
synthetic widget handles and the paired format byte, execution started at
table entry 1 and stopped immediately after the second initialization call.

| Build | Zero requests observed at stub | Subsequent format requests at A02 | Simulated control indices | Stop VA |
| --- | --- | --- | --- | --- |
| 5.0.21 | 0 | 05 twice | 0–69 | 4176A8 |
| 5.5.00 | 256 in ascending order | 07 twice | 0–81 | 41970C |
| 5.5.01 | 256 in ascending order | 07 twice | 0–81 | 419A2C |

* [5.0.21 initialization](../../reverse-engineering/bixcheck/5.0.21/write-ui-core.asm#L585)
  at 4136E0 starts at row 0 or 35 and processes three groups of eight and
  eleven scalar controls per bank. Row 70 at A9A is outside these loops.
  The archived image has FF there. Its meaning remains unresolved.
* [5.5.00](../../reverse-engineering/bixcheck/5.5.00/write-ui-core.asm#L871)
  at 4152C0 and [5.5.01](../../reverse-engineering/bixcheck/5.5.01/write-ui-core.asm#L916)
  at 4155D0 each process 41 controls per bank, including two flags that
  share a byte. Both builds first queue zeros for A00 through AFF.
* Later dispatch slots 3, 5 and 7 schedule serial, date and model
  submission. Slots 9 and 13 cover checksum recalculation and Readback.
  The final contents of every byte have yet to be verified.

`preview_format_impact` reports nonzero bits outside the checksum,
format, three text fields and represented fuel controls. For instance,
A6E = A7 in a 5.5 image yields A4 in the report because only the two low
bits have controls. For 5.0.21 this report describes gaps in coverage.
Only the 5.5 paths have evidence of full clearing. A zero or empty report
does not establish that formatting is safe.

## Tracing the original builds

These are hexadecimal virtual addresses in the archived Windows executables.
The links cover the saved QuickCal excerpts. The larger dialog handlers
can be inspected with `objdump -d -C -M intel` on each original EXE.

| BixCheck | QuickCal setup | Model 110 / 115 branches | Date call / formatter | Tune A / B calls | Field submission | Format confirmation |
| --- | --- | --- | --- | --- | --- | --- |
| [5.0.21](../../reverse-engineering/bixcheck/5.0.21/write-ui-core.asm#L900) | 414620 | 417AC3 / 4191E1 | 416AF3 / 4082C0 | 416BF0 / 416C43 | 417396–41742A | 4174B5 |
| [5.5.00](../../reverse-engineering/bixcheck/5.5.00/write-ui-core.asm#L1239) | 4162E0 | 419D9C / 41BA02 | 4189F3 / 4084C0 | 418AF7 / 418B51 | 4191BD–419280 | 41B642 |
| [5.5.01](../../reverse-engineering/bixcheck/5.5.01/write-ui-core.asm#L1284) | 416600 | 41A0BC / 41BDC0 | 418D13 / 4084C0 | 418E17 / 418E71 | 4194DD–4195A0 | 41B9FE |

The [regressions](../../tests/test_individualization.py) compare the
defaults with all three extracted control tables, check the archived 2.06
identity, and exercise malformed inputs and preservation of unrelated bits.
The remaining checks need original UI captures and before/after readbacks
from recoverable hardware, especially for format 07.
