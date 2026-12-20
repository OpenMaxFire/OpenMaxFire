# Firmware 2.02 · Format 04

All **58 named fuel settings** changed a calculation in the original PIC instruction model. The two fuel banks have the same structure. Several functions with their own settings in later releases already exist here as fixed values or branches. A downgrade cannot preserve every later adjustment.

## Where each setting goes

Addresses are hexadecimal. Program references are PIC word addresses. Counts and constants below are decimal. See [all 58 fields](fields.csv) for the entry and stop points, bases, fallback values and selected outputs. Each row sweeps one byte across 0–255, with the others fixed. No conversion to seconds, RPM or a safe calibration is implied.

| Fuel A | Fuel B | What the code does |
| --- | --- | --- |
| A30–A37 | A4D–A54 | At `06DD` the current level selects an exhaust fan base of 63, 74, 84, 95, 106, 116, 127 or 132. Direct scaling and trim produce the target at RAM 33. |
| A38–A3F | A55–A5C | At `1C35` the level selects a feed-off base of 2844, 2314, 1953, 1643, 1398, 1216, 882 or 652. Inverse scaling adjusts the interval passed to `075D`. |
| A40–A47 | A5D–A64 | At `0D04` the current level selects a raw increment. `0D19–0D1C` adds it to RAM 39/3A, low byte first with carry. The fallback is 29 at every level. |
| A48 | A65 | Startup fan. The table used at `14B6` contains 100, 105, 110, 115, 120, 125 and 125. |
| A49 | A66 | Startup feed. The table at `0081` supplies 100, 650, 1300 and 1800. At `154A` flags in RAM 4E can select a separate calculation. The 43 branch reads the first operating feed entry instead. |
| A4A | A67 | Ash-dump fan at `1702` uses a fixed base of 95. |
| A4B | A68 | Ash-dump feed at `1D51` then `173D` uses 1216, 652 and 1216 in sequence. |
| A4C | A69 | Startup interval. The same byte affects both the thermal response and the longer startup timeout, including the igniter-off decision. |

The caller uses RAM 4C bits 0–2 for level indices 0–7. RAM 50 bit 2 selects A when set. Otherwise `04B8` adds 29 for B. All tested adjustment reads execute the EEPROM read instruction at `04C8`. Clearing the configuration-valid bit at RAM 7E bit 0 skipped the read and used the base in each primary test. The 58 values are distinct named fields. Locations A6A–AFF remain unassigned by this audit.

## What changed between releases

**Thermostat and ash priority.** At `1CA9–1CD0`, the requested level comes from RAM 5C. The thermostat flag at RAM 4C bit 3 selects **level 1**. An ash request takes priority and targets **level 4**, or enters the ash sequence when that level has already been reached outside ramping. At 60,000 accumulated counts the code subtracts 60,000 and sets the ash request. These paths make no EEPROM read. The 5,120 cases cover both banks, all current/requested levels, both flags, ramping and five accumulator values around the boundary. The thermostat flag can also come from a temperature condition at `0BDA–0BEA`.

**Ash time.** At `1719–173C`, phase indices 0 and 1 advance at elapsed counts of 360 and 720. These are phase boundaries, not the full ash cycle length. The 24 cases include both sides of each boundary.

**Convection.** At `0901–0945`, a thermocouple reading below 20 gives zero or holds the previous command depending on RAM 50 bit 3. Above 130 the output is 100. In between, the code scales by the integer factor 98 described below, caps at 100 and applies a minimum of 30 in startup, operating and ramping. Operating and ramping use the larger of the reading and RAM 6A. The 8,192 cases cover every reading, all eight state families, both hold conditions and two inputs for RAM 6A. This branch uses no EEPROM endpoints.

**Igniter timing.** With RAM 2D bit 7 set, the comparison at `1A96` checks whether RAM 56 exceeds RAM 59 plus 35. When the threshold is first crossed, the cutoff equals the elapsed count plus the scaled 720 or 1260 interval. Otherwise the unlatched path through `1ADE` adds 756 to a scaled base of 2880 or 3420 plus a cold correction. The correction, applied **before** scaling, is `36 × max(0, 10 − RAM[58])`. In both pairs RAM 2D bit 2 selects the first number when set. The 96 checks follow the cutoff comparison to a conditional call of `02FC`, which clears the igniter flag and requests both channels off. An independent igniter-time adjustment was not observed on this path. The result does not establish equivalence to later separate controls.

## Arithmetic and limits

The functions in [audit.py](audit.py) transcribe the integer arithmetic separately from PIC execution. The primary sweep compared outputs at every byte value with the calculation. The setup fixes RAM 44/45, the latched feed-on count, at 360 and uses index zero for the startup and ash tables. [Additional probes](conditions.py) cover alternative callers, indices and carry handling. [Output checks](outputs.py) follow six sample settings per field through the fan or feed register update in 240 cases.

- **Direct scaling** at `0511` uses the integer shift-and-add routine at `04D2` twice, first with the EEPROM byte and then with 164. It resembles multiplication by a percentage. Input shifts, intermediate shifts and an 8-bit rounding accumulator affect the exact result. For example, the startup base 720 becomes 359 at 50, 720 at 100 and 1441 at 200. The fan path at `056A` caps this at 255 before trim. At level 1, a base of 63 with a setting of 100 yields 61 before trim. For the tested input at RAM 2E of 128 and RAM A1 of 20, the final command is the lesser of 255 and `floor(7x/10) + floor(128x/427)` with other overrides clear.
- **Inverse scaling** at `13AF` starts from `floor(65535 / max(1, setting))` and combines the base with the feed-on count. It reduces the factor, applies integer corrections and saturation, scales again by 100, shifts right twice and subtracts the feed-on count with a floor of zero. At level 1 the resulting off interval was 6,052 at 50, 2,845 at 100 and 1,239 at 200. **Zero behaves like one on this path.** A zero setting is not an off command.

## Reproduction

From the repository root set `audit_dir` to the directory containing this document. The repository's archived 2.02 PICkit image is required. The tests use synthetic EEPROM bytes, bypass boot validation by setting the fragment's validity bit and never access a device.

```sh
export PYTHONPATH=src:tests:.
python3 -B "$audit_dir/audit.py"
python3 -B "$audit_dir/conditions.py"
python3 -B "$audit_dir/outputs.py"
```

Expected results are 14,848 individual field cases, 58 fallback checks, [13,672 conditional cases](conditions.csv) and [336 output cases](outputs.csv). Each script regenerates its corresponding CSV. The replay starts at bounded instruction fragments. No combination count establishes full reachability, live calibration, physical timing, restart policy or the absence of other uses in unexecuted paths.
