# Independent fuel calculator validation

The Python previews matched the integer outputs of the three archived
BixCheck 5.x calculators for **720 bank and selector combinations**. The
comparison covers 28,080 displayed values, including two checkboxes per
bank in the 5.5 builds.

| BixCheck and archived instructions | Paired firmware | Entry VA | Code bytes | Values per bank |
| --- | --- | --- | --- | --- |
| [5.0.21](../../reverse-engineering/bixcheck/5.0.21/write-ui-core.asm#L7-L584) | 2.06 | 412F20 | 1,984 | 35 |
| [5.5.00](../../reverse-engineering/bixcheck/5.5.00/write-ui-core.asm#L225-L870) | 2.70 | 4149C0 | 2,304 | 41 |
| [5.5.01](../../reverse-engineering/bixcheck/5.5.01/write-ui-core.asm#L225-L915) | 2.71 | 414C50 | 2,432 | 41 |

## Reproduction

With OpenMaxFire installed, run the [Python regression](../../tests/test_vendor_calculator.py)
from the repository root. It needs only the [saved reference](../../tests/fixtures/vendor-calculator.json).

```sh
python -m unittest discover -s tests -p "test_vendor_calculator.py"
```

To independently regenerate and compare that reference, use a separate
research environment with Unicorn 2.1.4. Add `--json` to print the reference.

```sh
python -m pip install unicorn==2.1.4
python -m tools.verify_calculator
```

The [verifier](../../tools/verify_calculator.py) reads each original ZIP
member into memory and checks its SHA-256 against the
[archived inventory](../../tools/analyze_bixcheck.py). It copies only
`Bixby110TuneAdjustments` into the 32-bit x86 emulator with read-only data
and jump tables. Local stubs supply radio selections, capture the signed
`%d` arguments and edit destinations, record unchecked boxes as zero and
ignore color changes. The Windows applications never start.

Each selector key contains five zero-based digits in this order.

| Model | Altitude | Fuel within bank | Fan curve | Feed wheel |
| --- | --- | --- | --- | --- |
| 0–1 | 0–2 | 0–4 | 0–1 | 0–1 |

The [wheel selection loop](../../reverse-engineering/bixcheck/5.5.01/write-ui-core.asm#L297-L314)
checks wheel 0 before scanning both controls. The stub sets that control
without clearing wheel 1. When both are checked, the last checked index wins.
This tests the arithmetic for each selector combination independently of
which combinations a particular Windows dialog permits.

The verifier checks that each bank writes its own edit indices and that
both banks return equal rows for equal inputs. For each build the reference
stores three full rows and the SHA-256 of all 120 keyed rows serialized as
compact JSON with sorted keys. The Python test orders fields by EEPROM
address and bit mask, compares the samples and digest separately for each
bank, then checks the edited values and checksum in memory.

## What varies by build

* 5.0.21 stops at row 35 in each bank, leaving the extra B thermostat byte
  at `A9A` untouched.
* The 5.5.00 lean-burn defaults are `25, -10, 20` for threshold, fan and
  feed. They become `35, 0, 20` in 5.5.01. Both builds clear both checkboxes.
* For selector `12211`, the third fuel produces startup fan/feed values
  `187, 63` in 5.5.00 and `215, 90` in 5.5.01. The latter uses Wheat.

This evidence covers calculator output only. Physical performance,
configuration writes, BixCheck 6.x and unpaired firmware 2.02 remain outside
the comparison.
