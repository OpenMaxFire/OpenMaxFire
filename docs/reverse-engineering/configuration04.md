# Firmware 2.02 configuration and the 2.06 thermostat byte

## Format 04

The [2.02 PIC program](../../reverse-engineering/firmware/2.02/disassembly/Bixby_0202_260827_PICkit_portable_annotated.asm)
has **two banks of 29 settings**. None of the three archived BixCheck releases
is a confirmed match. The [Python schema](../../src/openmaxfire/configuration.py)
uses firmware-derived names, prefixed with `fuel_a.` or `fuel_b.`. The numbers
in the address columns are hexadecimal EEPROM locations. The last column
uses PIC program word addresses.

| Field | Fuel A | Fuel B | Address construction |
| --- | --- | --- | --- |
| `fan.level_1` … `level_8` | A30–A37 | A4D–A54 | 06E2–06F7 |
| `feed.level_1` … `level_8` | A38–A3F | A55–A5C | 1C51–1C6E |
| `ash_increment.level_1` … `level_8` | A40–A47 | A5D–A64 | 0D0B–0D18 |
| `startup_fan` | A48 | A65 | 14BB–14CE |
| `startup_feed` | A49 | A66 | 1A6C–1A83 |
| `ash_dump_fan` | A4A | A67 | 1702–1717 |
| `ash_dump_feed` | A4B | A68 | 1D69–1D80 |
| `startup_time_percent` | A4C | A69 | 1AA4–1AD4 and 1531–1537 |

The selector at `0F80–0F82` sets RAM `50.2`, mirrored into `CR02.2` at
`118C–1190`. [Physical switch observations](live-fw202-format04.md)
identify set as corn (A) and clear as wood (B). The reader at `04B8–04D1`
adds `0x1D` to the address in RAM `E0` when the bit is clear. The three
level tables use the low three bits of RAM `4C` as a zero-based index.

- The fan callers scale through `056A` and apply trim at `060C`. The feed
  callers use the inverse scaling routine at `13AF` and set feed timing
  through `075D`. The inverse routine substitutes 1 for 0 at `13BF–13C3`.
  A zero byte therefore cannot be interpreted as a command to stop feeding.
- The [ash accumulator](format04-telemetry.md) at RAM `39/3A` receives
  the increment at `0D19–0D1C`. The [ash dump handler](operating-state-machine.md)
  reaches the corresponding fan calculation via `1D87–1D88`.
- Startup timing uses a fixed-point factor. In the `1AA4` branch, inputs
  0, 50, 100 and 200 scale a 720-count interval to 0, 359, 720 and 1441
  counts respectively. The factor is approximate. These counts have no
  independently verified conversion to seconds here.

The [August 22](../../research/live/2026-08-22-fw202-format04/maxfire-fw202-format04-eeprom.json)
and [August 30](../../research/live/2026-08-30-fw202-compatibility/fw202-format04-baseline-backup.json)
backups match all 256 EEPROM bytes in the archived PICkit image. The PIC
checksum loop at `08B0–08D2` reads A02 through A69 inclusive and produces
`EFCE`. The repeated factory values would hide an index error. The
[regression tests](../../tests/test_configuration04.py) enter each caller with
the configuration-valid bit set and a distinct marker at every address,
then check the exact EEPROM read for both fuels and every level.

**Only offline raw-byte edits are supported.** The range 0–255 describes
storage. These traces do not establish safe operating limits, response on a
running appliance or persistence after a write. A6A–AFF remain unassigned.

## Format 05 and A9A

[BixCheck 5.0.21 adjustment 70](../../reverse-engineering/bixcheck/5.0.21/data-elements.csv)
names A9A as thermostat heat level. The 2.06 PICkit image and September
readbacks [one](../../research/live/2026-09-09-isolated-cable/eeprom-01.json)
and [two](../../research/live/2026-09-09-isolated-cable/eeprom-02.json)
contain `FF` there. The checksum includes A9A at `06FD–0721` and validates
as `7068` on the archived firmware image and `576B` on the September backups.
The [August checksum repair](../../research/live/2026-08-30-fw206-compatibility/checksum-repair)
changed only the checksum from `D168` to `576B`. The cold-boot image
matches both September readbacks byte for byte.

In the [2.06 program](../../reverse-engineering/firmware/2.06/disassembly/Bixby_02060021_PICkit_portable_annotated.asm),
the literal `9A` at `0386` and `03AC` goes to the serial peripheral via
`02FE`. Neither instruction reads EEPROM. The thermostat path through
`092A–092D` and `0894–089A` updates `4C.3`. In an isolated Fuel B replay
of `1C2E–1C4B`, varying A9A across 0, 1, 8 and 255 never changed the target.
With `50.1` clear, setting `4C.3` clears the zero-based target at `7C` to
level 1 without any EEPROM read. With `50.1` set, the override instead
reads A93 through `15F7`.

Other paths remain possible. The meaning of `FF` is unresolved. Format 05
exposes the original byte as read-only, accepts an exact no-op and preserves
it during unrelated edits.

The broader [target selection study](../../reverse-engineering/eeprom/core/README.md)
covered both banks, current levels 1–8, both request states, both ash
override states and every A9A value. Record 70 is also absent from the
[normal 5.0.21 form](../../reverse-engineering/eeprom/bixcheck/README.md).
See the [2.02 scaling and trim tests](../../reverse-engineering/eeprom/fw04/README.md)
for the additional fixed settings and branch conditions.

Reproduce offline from the repository root.

```sh
PYTHONPATH=src python -B -m unittest discover -s tests -p test_configuration04.py -v
```
