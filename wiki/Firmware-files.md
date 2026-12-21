# Which firmware file do I have?

**Two files can both say “2.02” and serve different purposes.** A complete controller backup, a Downloader update and a saved settings file are different records. Keep the originals with their source and date.

| File or record | What is inside | What is missing |
| --- | --- | --- |
| Original archived 2.02 programmer read | A snapshot from the preserved controller | Proof that it belongs to your controller |
| Reconstructed 2.02 Downloader HEX | The 7,808 logical application words, checked against the preserved code | Bootloader, settings, configuration and IDs |
| Bootloader extract | A small part of program memory for comparison and study | The rest of the working application and the controller's settings |
| J3 settings backup | All 256 settings bytes when the read is complete | Program memory, configuration and IDs |
| J3 program export on a capable OMF loader | All 8,192 program words, including the resident | EEPROM, configuration and IDs |
| Full J5 backup of the actual controller | Program, EEPROM, IDs and configuration in the complete tested exports | Evidence that a later write succeeded. That needs another comparison. |

## Why does the preview reject an archive image?

“Simulated or archived reference images cannot be restored to hardware” means the file was identified as a reference. **Restore Controller** expects a verified original from that controller. A file named for the correct firmware can still hold someone else's calibration. In the private preview, **Firmware Only** handles supported application files and preserves the selected loader. Changing the filename does not change the contents.

## Why not add a stock reader through J3?

A test reader returned 18 complete program streams in the emulator. The first unavoidable change happened before the first read. Even the smaller change replaced an original instruction. Two controllers that differed only there gave identical results afterward. A reconstruction can fill the gap from a known sample, but that would erase exactly the difference an archivist wants to discover.

**Have an unlisted version?** Preserve the original and [report the model and version](Contribute.md#report-unsupported-firmware). Keep backups and identifiers private. No authenticated 2.73 image was available for these tests.

[Original archive](Archive.md) · [Stock experiments](../docs/research-record/stock-lab.md) · [File provenance](../docs/preservation/archive-review.md) · [All guides](Home.md)
