# Bixby firmware and service archives

The MaxFire 110 and 115 use the PIC16F877A. The archive covers [four application
profiles](../api/verification.md). The [manifest](../../preservation/MANIFEST.md)
lists the original files and [provenance](../../preservation/PROVENANCE.md)
records how each copy was obtained.

| Firmware | BixCheck | What the archive contains |
| --- | --- | --- |
| 2.02 | No verified pairing | A read from the original controller |
| 2.06 | 5.0.21 | Vendor package with separate Downloader and PICkit images |
| 2.70 | 5.5.00 | BixCheck executable with an embedded update |
| 2.71 | 5.5.01 | BixCheck executable with an embedded update |

> **Stove modifications are at your own risk.** To the extent permitted by law,
> OpenMaxFire is not responsible or liable for malfunctions, a bricked controller,
> stove damage, fire, injury or property damage caused by tampering or
> modifications. [Safety guidance](../../SAFETY.md).
>
> **Unsupported firmware?** Some Bixby releases are missing from the archive. Email
> [contact@openmaxfire.com](mailto:contact@openmaxfire.com) or
> [open a GitHub issue](https://github.com/OpenMaxFire/OpenMaxFire/issues/new?template=preservation_lead.yml)
> to [request support](../../SUPPORT.md#report-unsupported-firmware).

## Factory service documents

The [MaxFire repair-kit archive entry](../manuals/maxfire-repair-kit-instructions.md)
indexes the factory packet and standalone igniter sheets. See the
[manuals and downloads index](../../wiki/Archive.md) for the owner manual and
other documents.

## Identity checks

Each of the four applications produced the following replies in the PIC
emulator using synthetic EEPROM. The 2.02 test supplied an Off state at
first dispatch. The last two releases gave identical answers to these
three requests. Use the [full controller identity](../../wiki/Firmware.md)
to distinguish them.

| 2.x application | CR08 | AR02 | CR0B |
| --- | --- | --- | --- |
| 2.02 | CR0804 | AR0204 | CR0b02 |
| 2.06 | CR0805 | AR0205 | CR0b02 |
| 2.70 | CR0807 | AR0207 | CR0b02 |
| 2.71 | CR0807 | AR0207 | CR0b02 |

## MaxFire 110/115 stock bootloader

[Internet Archive item](https://archive.org/details/bixby-maxfire-110-115-stock-bootloader)
· [Extraction manifest](../../reverse-engineering/firmware/stock-bootloader/manifest.json)
· [Member checksums](../../reverse-engineering/firmware/stock-bootloader/SHA256SUMS)

The 2.02 owner read and factory 2.06 PICkit image match in the 384-word
loader reservation and the separate four-word reset vector. The reservation
includes four application startup words that can change with a different
release. Bixby's bootloader version remains unknown.

The 5,721-byte public ZIP contains the five files in the extraction folder.
Its SHA-256 is `2a784d9ef5263b64305e028bf80142ade3073da4a83cc3b7fb6aadbeac7d745e`.
The [OpenMaxFire bootloader (OMF-BL v1.0)](../../firmware/openmaxfire/README.md) is a separate
emulator prototype. **Neither partial archive is a complete recovery image.**

## Verification

From the repository root, run `bash tools/verify_archive.sh` to check the
preserved files and the extracted stock loader. The
[package inventory](../../reverse-engineering/firmware/package-inventory.json)
also covers each member of the three vendor packages. The
[project license](../../LICENSE) excludes original third-party materials.
Consult the [preservation policy](../../preservation/README.md)
and [safety notes](../../SAFETY.md) before using this research.
