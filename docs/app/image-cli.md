# Build and check a PIC16F877A image offline

The `image` commands work entirely with local files. They never search for
adapters, open ports, invoke MPLAB or grant permission to write a chip.
Use Python 3.11 or later. The examples use the portable application.
From the source folder with dependencies installed, use
`PYTHONPATH=src python3 -m openmaxfire` in place of `python3 OpenMaxFire.pyz`.
Run `image desktop` for the dedicated Tk window or `image --help` for commands.

## Inspect and preserve the original

Start with an independent full Intel HEX read of the intended spare, such as
an MPLAB IPE export. Keep it private and unchanged. Never use a donor
dump, archived factory image, simulator fixture or standalone loader as a
programming file.

```sh
python3 OpenMaxFire.pyz image inspect before.hex
python3 OpenMaxFire.pyz image preserve before.hex
```

Check the application version, loader, reset and relocated startup, EEPROM
format and checksum, file SHA-256 and any blockers. A full file needs all
8,192 program words, four user IDs, configuration and 256 EEPROM bytes.
Unknown and partial files can be preserved. An inspection can succeed even
with export blockers. The input must be a nonempty ASCII file up to 512 KiB.

## Preview a change and export

For a loader-only upgrade to OMF-BL v1.1, review this preview first.

```sh
python3 OpenMaxFire.pyz image preview before.hex --operation bootloader --loader omf11
```

The changes use PIC word addresses. For this operation, check that the
application, relocated startup, reset, EEPROM, IDs and configuration have
zero differences. Review the resulting loader and integrity record. J5
programming can erase and rewrite the entire PIC even for this change.

Use the same source and choices for export. Replace `PREVIEW_ID` with
the exact ID printed by the preview. Changing an input requires a fresh
preview. Keep the new target separate from the original backup.

```sh
python3 OpenMaxFire.pyz image export before.hex --operation bootloader --loader omf11 --preview-id PREVIEW_ID -o target.hex
python3 OpenMaxFire.pyz image inspect target.hex
```

The workspace always receives a verified copy. `-o` writes an additional
copy to a new file and refuses to overwrite an existing file.

| Desired change | Options for both preview and export |
| --- | --- |
| Firmware only | `--operation firmware --version 2.06` |
| Bootloader only | `--operation bootloader --loader omf11` |
| Both | `--operation both --version 2.71 --loader stock` |
| Restore from this same spare | `--operation restore --restore earlier.hex` |

Applications are 2.02, 2.06, 2.70 and 2.71. Loaders are `stock`, `omf1`
(v1.0) and `omf11` (v1.1). For restore, use the current read as the
source and an earlier backup as `--restore`. Settings migration defaults
to on for firmware changes. Review retained, reset and dropped values.
A dash in the before or after column means the value is unavailable.
`--no-migrate` blocks a required layout conversion. Verify calibration
independently before any return to service.

## Earlier H1 bench images

An exact match to the local H1 resident is reported as `omf1-h1`.
It uses the v1.0 wire protocol but has different startup behavior.
The builder accepts H1 as a source for loader-only replacement. H1 is
not a selectable loader or an integrated Restore target. Retain the
spare's own full IPE export separately for external recovery. Before
replacing H1 with v1.1 read [the startup finding](validation-20261218.md).

## Compare a separate readback

After a separately qualified external programming operation, obtain a
fresh full-chip read in a new file. Follow the [programmer precautions](programmer.md).

```sh
python3 OpenMaxFire.pyz image compare target.hex fresh-read.hex --json
```

Compare checks all program words, EEPROM bytes, IDs and configuration.
The silicon ID is checked when available in both inputs. File layout,
line endings and EEPROM padding can differ. Exit status 0 means the
comparison matched. A mismatch or validation error returns a nonzero status.
The same file or a link to it is rejected. A separate copy can still
match, so verify readback provenance separately. File results always
report `hardware_verified: false`. Boot and serial operation remain separate tests.

## Private records and offline tests

Preview, export and comparison include a private `changes.csv` with exact word addresses and values.
Each file action saves original input bytes and a `report.json` under
`~/.openmaxfire/images/`. Put `--directory PRIVATE_FOLDER` before `image`
to choose another workspace. Use `--json` for structured results, including
the report directory. Keep reports, hashes and identifying data private.

Use `--fixture` on each file command for simulation or archive tests. Fixture
exports are marked offline and require an `.offline` suffix for `-o`. Never
program them. To reproduce the 2.02 v1.0 to v1.1 file proof, restore and
damaged-file checks from the source folder, run the following offline tests.

```sh
PYTHONPATH=src:.:tests python3 -m unittest test_image_builder test_image_cli
```
