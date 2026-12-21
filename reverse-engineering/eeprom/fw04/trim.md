# Format 04 · How trim changes the result

The stored setting is only one input. The 2.02 firmware also applies the separate fan and feed trim inputs at RAM 2E and 2F. For example, the level 1 fan setting 100 produces a value of 61 before trim in this model. Depending on trim, the tested output command varied from 42 to 78. Nothing changed in EEPROM.

| Field at setting 100 | Before trim | Trim 0 | Trim 64 | Trim 128 | Trim 192 | Trim 255 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Level 1 exhaust fan target | 61 | 42 | 51 | 60 | 69 | 78 |
| Level 1 feed-off countdown | 2,845 | 4,882 | 3,834 | 3,135 | 2,785 | 2,375 |

Results are raw digital values. Trim inputs are synthetic bytes, with no mapping assumed to physical knob positions.

- **Fan.** With the selected temperature input at RAM A1 equal to 20 and alternate output overrides clear, `060C–0691` gives the smaller of 255 and `floor(x × 7 / 10) + floor(x × trim / 427)`. The output reaches RAM 33 through `05D1`.
- **Feed.** The interval set by `075D` is an input to the later event at `07A6`. The fragment through `0800–08AF` adds 650 to that interval, computes an integer reciprocal and adjusts it with the trim input. It subtracts the latched feed-on count (360 here) from the resulting period. The interval at RAM 3D/3E reaches the countdown at RAM 71/72. Larger trim values generally shorten that countdown in these examples. The exact shift and division rules are in [trimmed_interval](trim.py).

[The complete results](trim.csv) cover 40 fields, three EEPROM settings and five trim values, **600 checks**. The feed probe preserves RAM from the first fragment and enters the feed-off event independently. It does not reproduce the gap between events, asynchronous updates or live operation. This supplies evidence for separate fan and feed trim arithmetic in 2.02. It does not identify a selectable ratio/ash mode.

Run `python3 -B "$audit_dir/trim.py"` with the same environment as the [field audit](README.md). This regenerates `trim.csv`.
