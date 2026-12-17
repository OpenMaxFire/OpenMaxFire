# BixCheck fuel calculator

The [offline calculator](../../src/openmaxfire/calibration.py) reproduces
the values BixCheck puts in a single fuel form. All **720** combinations
of three builds, two banks and 120 selector states matched isolated x86
emulation. This verifies host arithmetic only. Some selector states may
be unreachable from QuickCal. None of these values have been validated
as operating settings on a stove.

| Firmware / format | BixCheck source | Tune VA | Fuel index 2 | Fields per bank | Lean threshold, fan, feed |
| --- | --- | --- | --- | --- | --- |
| 2.06 / 05 | [5.0.21](../../reverse-engineering/bixcheck/5.0.21/write-ui-core.asm#L7) | 412F20 | 2% ash Biomass | 35 | Absent |
| 2.70 / 07 | [5.5.00](../../reverse-engineering/bixcheck/5.5.00/write-ui-core.asm#L225) | 4149C0 | 2% ash Biomass | 41 | 25, −10, 20 |
| 2.71 / 07 | [5.5.01](../../reverse-engineering/bixcheck/5.5.01/write-ui-core.asm#L225) | 414C50 | Wheat | 41 | 35, 0, 20 |

## Previewing an existing image

Use an exact controller profile. Format 07 alone cannot distinguish the
two calculators. A raw image without source metadata relies on the
caller's profile selection. The API rejects a bad checksum, mismatched
format, conflicting source profile or unpaired firmware such as 2.02.

```python
from openmaxfire.calibration import (
    CalibrationSelection, calculate_fuel_preset, calibration_choices,
)

# image is an existing ConfigurationImage, profile its ControllerProfile.
choices = calibration_choices(profile)
selection = CalibrationSelection.defaults("B")
preview = calculate_fuel_preset(image, profile, "B", selection)
print(preview.labels, preview.values, preview.changes)
```

`preview.configuration` is a separate in-memory result when bytes change.
The API recomputes the raw checksum, preserves the other bank and keeps
unrelated bits, including bits 2–7 at A6E or A9E. Identical displayed
values retain their original encoding under `ConfigurationImage.with_edits`.
The diff includes checksum bytes. No write commands are generated.

## Selector evidence

The `*_settings` records in each build's
[`data-elements.csv`](../../reverse-engineering/bixcheck/5.5.01/data-elements.csv)
give the zero-based order. Fuel B's second group of five radio buttons
uses the same local indices as A.

| Selector | Order | Default with other controls unset |
| --- | --- | --- |
| Model | 115, 110 | 115 |
| Altitude | Low, medium, high | Low |
| Fuel | Corn, 5% ash Biomass, build-specific index 2, Wood - Lean, Wood - Rich | Corn for A, Wood - Rich for B |
| Fan curve | High output, regular | High output for 115, regular for 110 on model selection |
| Feed wheel | Regular 4.0 ci, beveled 5.3 ci | Regular |

In 5.5.01 the model handlers at 41A181 and 41BE91 choose the fan. The
tuning function itself reads each selector independently at 414C7D–414D6D
and uses the last checked option. With no fan checked it falls back to
index 0. The B fuel fallback adds four at 415134.

**Wheel caveat.** All three tuning functions check the regular wheel
before polling both entries (41301B, 414ABB, 414D4B). In 5.5.01 the
widget routine at 422A50 sends a single BM_SETCHECK. The main dialog
has wheel event handling at 418FDC and 41A1EB, but the QuickCal layout
at 416600 has no matching wheel controls. Wheel index 1 exercises the
arithmetic under a simulated prechecked second entry. Its availability
in a stock user interface is unconfirmed. The single-bank calculator
accepts this input and flags it in the exported preview. The
[two-bank QuickCal preview](../../src/openmaxfire/individualization.py)
always uses wheel 0.

## Arithmetic and field destinations

The four [coefficient tables](../../reverse-engineering/bixcheck/5.5.01/combustion-adjustments.csv)
start at 439460, 4394A0, 4394E0, 439560 in 5.0.21 and 43C460, 43C4A0,
43C4E0, 43C560 in both later builds. Each active option occupies 24
bytes, with eight fan, eight feed and eight ash-increment percentages.
Only the third fuel record changes across builds, at fuel offsets 48–71.
Unused zero padding is excluded.

For each level the product of the four percentages is divided by
1,000,000 with unsigned truncation. A leading factor of 100 cancels the
first division by 100 in the x86 implementation. Corn then multiplies
Model 110 feed by 80/100 or Model 115 ash increment by 100/125 with a
second truncation. The result is capped at 255. In 5.5.01 the three
loops begin at 414E00, 414EF0 and 415000. No combination in the
preserved tables reaches the cap.

The remaining rows use a jump table keyed by A-bank offsets in both
banks (4404AC, 444060, 445060). Startup and ash-dump fan/feed use the
first altitude and fuel levels and the last fan and wheel levels. The
latter two are constant within each group. The scalar overrides include
the following rules.

- Wheat multiplies the truncated startup and dump fans by 100/80 and
  dump feed by 140/120. It sets dump heat to 0 instead of the usual 4
  (4155B2, 415550, 41550A).
- Rich wood selects fan 80 or 114 by curve for startup and dump, feed
  150 for startup and 85 for dump, and 75% startup and igniter times.
  Lean wood changes only the igniter time to 75% among those time settings.
- Startup, igniter and dump times otherwise use 100%. The 5% ash biomass
  option halves the 100% dump target. Convection TC points are 50 and 170.
- 5.0.21 ends at row 34 (413553). Its B-only thermostat row A9A remains
  untouched. Both 5.5 builds end at row 40 (415004, 4152CB), set the
  thermostat level to 1, supply the three lean percentages above and
  clear both checkbox fields. These percentages are display values.
  [The protocol codec](../../src/openmaxfire/protocol.py) handles the
  different raw byte encodings.

## Reproducibility

The [independent validation](calculator-validation.md) explains how
to reproduce the x86 comparison of all 28,080 form outputs. The
[image tests](../../tests/test_calibration.py) additionally compare
field addresses, bit masks and labels with each build's extracted
tables. Normal tests require neither a vendor installation nor an
emulator.
