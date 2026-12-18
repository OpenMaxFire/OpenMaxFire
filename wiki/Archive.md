# Manuals, photos and original software

**Start with the board family.** A file bearing the Bixby name can be for a different processor, a different settings layout or a different programming tool.

## At the stove

- [Model 115 owner manual, 2020866 Rev. A](../preservation/original/manuals/7346103.pdf) · [Readable summary](../docs/manuals/maxfire-owner-manual-2020866-rev-a.md). Use the printed page numbers for fault charts on pp. 29–30 and wiring Figure 37 on p. 31. The PDF includes two front pages.
- [Installed photographs](../docs/hardware/installed-controller-photographs.md) · [Controller front and back](../docs/hardware/bare-controller-photographs.md) · [Photo and connector lookup](Connector-directory.md).
- [Related 9067-0404 drawing](../preservation/original/diagrams/maxfire-mother-board-pinout.jpg). The photographed board is 9067-0604. See [differences and unknowns](Main-board.md).
- [BixCheck service manual](../preservation/original/manuals/1394047.pdf) · [Which features correspond to which version?](BixCheck.md)

## Preserved software

This list covers the copies OpenMaxFire has recovered. Other Bixby releases exist. If you find an unlisted version, [email support](mailto:contact@openmaxfire.com) or [open a GitHub issue](https://github.com/OpenMaxFire/OpenMaxFire/issues/new?template=preservation_lead.yml) so we can investigate. [What to include](Contribute.md#report-unsupported-firmware).

| Family | Internet Archive copy | What is preserved |
| --- | --- | --- |
| 110 / 115 | [2.02](https://archive.org/details/bixby-maxfire-110-115-firmware-2.02) | Original-controller read. No paired 5.x installer established. |
| 110 / 115 | [2.06 and BixCheck 5.0.21](https://archive.org/details/bixby-maxfire-110-115-firmware-2.06-bixcheck-5.0.21) | Vendor package with separate PICkit and Downloader files. |
| 110 / 115 | [2.70 and BixCheck 5.5.00](https://archive.org/details/bixby-maxfire-110-115-firmware-2.70-bixcheck-5.5.00) | The PC software contains an embedded application update. |
| 110 / 115 | [2.71 and BixCheck 5.5.01](https://archive.org/details/bixby-maxfire-110-115-firmware-2.71-bixcheck-5.5.01) | Later format 07 release. |
| 110 / 115 | [Stock bootloader](https://archive.org/details/bixby-maxfire-110-115-stock-bootloader) | Extracted regions for comparison. **Incomplete chip image.** |
| 120 / UBB | [3.01 and BixCheck 6.1.00](https://archive.org/details/bixby-maxfire-120-ubb-firmware-3.01-bixcheck-6.1.00) | Separate PIC18F4620 family, assembly 2051936. [Version notes](../docs/preservation/README.md). |

## Verify a file

Use the [manifest](../preservation/MANIFEST.md) to match the exact file and SHA-256. A ZIP and a file extracted from it have different hashes. Check [provenance](../preservation/PROVENANCE.md) before treating a derived image as a factory release. An exact file match does not certify suitability for a stove.

For the current project use [OpenMaxFire downloads](../downloads/README.md). The original vendor files retain their original rights. Read [which images include settings](Upgrades-and-migration.md) before comparing them.

---

[All guides](Home.md)  /  **Research and records**  /  Previous • [Evidence guide](Evidence.md)  /  Next • [Help fill gaps](Contribute.md)
