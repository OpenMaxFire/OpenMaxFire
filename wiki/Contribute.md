# Help identify a part or preserve a missing release

## Report unsupported firmware

**Other Bixby releases exist.** For example, I’ve found references to 2.73, but I don’t have a verified copy. If your version or build is missing, email [contact@openmaxfire.com](mailto:contact@openmaxfire.com) or [open a GitHub issue](https://github.com/OpenMaxFire/OpenMaxFire/issues/new?template=preservation_lead.yml). Either route lets me investigate the release and consider adding support.

Tell me the **stove model and exact version** if you know them. Include the build, data format and where you saw the version if available. A label or an old installer is a useful lead. You can report it without opening the stove, reading a chip or uploading a file.

GitHub issues are public. Leave out serial numbers and personal details. If you have original media or a controller backup, describe it first so I can arrange a private review. Keep the original intact and avoid selecting a nearby [firmware profile](Firmware.md).

## Report a part or symptom

Search the [project issues](https://github.com/OpenMaxFire/OpenMaxFire/issues) for an existing report. Include the exact model and revision if you know them. You can copy the form below.

```text
Question or symptom
Model and board part number
Firmware and stored format, if already known
What you observed, in order
Light numbers that flashed together
What changed just beforehand
Photo or recording reference and date
What remains uncertain
```

## What would answer an open question?

| Open question | Useful existing evidence |
| --- | --- |
| Does a label refer to the same connection on my board? | Whole-board view, readable part number, connector and destination. Include which side is facing the camera. |
| What are J16 and J17 on this revision? | A revision-matched service drawing or existing harness photos showing both ends. A housing alone cannot settle it. |
| What was the unused gray lead on the PICkit cable? | The exact lead model and a photograph showing its connector position. Color alone is inconclusive. |
| Was a write independently verified? | Saved programmer output, device type, file hash, regions checked and readback comparison. Record entry, transfer, verification and restart separately. |
| Is 2.73 preserved? | Original release media, vendor notes, archived filenames and hashes. A version displayed on one panel cannot reconstruct the software. |

## Keep a safe, useful record

Use existing photos or recordings. Do not energize a loose board, create a fault, repeat a risky test or disconnect an operating stove to collect evidence. If a board is already available for inspection, it must be cold, unplugged and safe to access.

Keep the original privately. Share a copy stripped of owner details, location metadata, usernames, serial numbers and local paths. A complete EEPROM image may include a controller identity. Describe proprietary files and their origin before sharing copies publicly.

[Evidence labels](Evidence.md) · [Unresolved research](../docs/STATUS.md) · [Preservation rules](../preservation/README.md)

---

[All guides](Home.md)  /  **Research and records**  /  Previous • [Manuals and downloads](Archive.md)  /  Next • [Glossary](Glossary.md)
