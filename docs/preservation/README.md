# Bixby firmware and service archives

Choose a controller family before comparing releases. The [preservation
manifest](../../preservation/MANIFEST.md) lists the source material and
[provenance](../../preservation/PROVENANCE.md) records how each copy was obtained.

| Controller | Firmware and service software | OpenMaxFire scope |
| --- | --- | --- |
| MaxFire 110/115 with PIC16F877A | 2.02, 2.06, 2.70 and 2.71, with BixCheck 5.x where available | [Four application profiles](../api/verification.md) and offline bootloader simulations |
| MaxFire 120 and UBB with control board assembly 2051936 and PIC18F4620 | 3.01 with BixCheck 6.1.00 | Historical preservation only |

> **Stove modifications are at your own risk.** To the extent permitted by law,
> OpenMaxFire is not responsible or liable for malfunctions, a bricked controller,
> stove damage, fire, injury or property damage caused by tampering or
> modifications. [Safety guidance](../../SAFETY.md).
>
> **Unsupported firmware?** OpenMaxFire lacks copies of some Bixby releases. Email
> [contact@openmaxfire.com](mailto:contact@openmaxfire.com) or
> [open a GitHub issue](https://github.com/OpenMaxFire/OpenMaxFire/issues/new?template=preservation_lead.yml)
> to [request support](../../SUPPORT.md#report-unsupported-firmware).

## MaxFire 120 and UBB release 3.01

[Internet Archive item](https://archive.org/details/bixby-maxfire-120-ubb-firmware-3.01-bixcheck-6.1.00)
· [Original vendor ZIP](../../preservation/original/vendor-packages/BixbyUBB_03010000_And_Manual.zip)
· [Member sizes and SHA-256 hashes](../../reverse-engineering/firmware/package-inventory.json)

Bixby released software part **2051952**, version **03.01.00.00**, on October 16, 2007.
The release notes specify MaxFire stoves starting at serial number 9800 and all
UBB stoves, subject to the **2051936 control board** requirement. The notes
and utility refer to the MaxFire 120 and UBB. The Bixby catalog lists a later
posting date of February 17, 2008.

The ZIP contains BixCheck 6.1.00, the 6.x guide (2052116 Rev. A), release notes,
separate Downloader and PICkit images, the Tiny Bootloader utility and its
PIC18 bootloader image. Its software, connectors and service procedures cannot
be transferred to a 110/115 controller. Keep these files out of the 2.x image
selector and the PIC16 emulator.

### Source and integrity

The [iBurnCorn post](https://web.archive.org/web/20130211172005/http://www.iburncorn.com/new-forum/20-bixby-energy-systems/17274-download-sight)
led to the [Bixby wiki](https://web.archive.org/web/20130201003543/http://forum.iburncorn.com/wiki/index.php/Bixby)
and entry 5 of the [vendor catalog](https://web.archive.org/web/20090531164526/http://www.bixbyenergy.com/downloads/).
The [March 25](https://web.archive.org/web/20090325164006id_/http://www.bixbyenergy.com/downloads/index.php?file=5&sort=1)
and [May 25](https://web.archive.org/web/20090525184453/http://www.bixbyenergy.com/downloads/index.php?file=5&sort=1)
2009 captures produced the same 1,984,079 bytes. Both cataloged Wayback
digests matched the original ZIP. All seven member CRCs passed.

| Member | Intel HEX records including EOF | Distinct data bytes |
| --- | ---: | ---: |
| Bixby_03010000_Downloader.hex | 1,780 | 28,406 |
| Bixby_03010000_PICkit.hex | 4,167 | 66,582 |
| tinybld18F4620_20MHz_19200.hex | 18 | 214 |

All record checksums passed. The Downloader file carries a PIC18F4620
annotation. At file offset `0x48BA0`, BixCheck contains a hexadecimal text
copy of that file. Replacing CRLF with LF **in memory for comparison only**
produces an exact match. The package bytes remain unchanged. No vendor
program was run during the checks.

### Why BixCheck 6.1.00 stays separate

The 6.1.00 release adds current and line frequency readings, expanded
Checkout diagnostics and a built-in downloader. Its control protocol differs
from the [BixCheck 5.x target](../bixcheck/feature-parity.md#compatibility-boundary).
Each of the four 2.x applications consumed all four bytes of every test
request in the emulator. Each returned the expected 2.x replies below and
sent no bytes for `KR08`, `JR02` or `KR0B` within 100,000 instructions per
request. These are application tests with synthetic EEPROM, including the
2.02 Off-state fixture at first dispatch. No physical connection was used.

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
The [OpenMaxFire bootloader](../../firmware/openmaxfire/README.md) is a separate
emulator prototype. **Neither partial archive is a complete recovery image.**

## Verification

From the repository root, run `bash tools/verify_archive.sh` to check the
preserved files and the extracted stock loader. The
[package inventory](../../reverse-engineering/firmware/package-inventory.json)
also covers each member of the four vendor packages. The
[project license](../../LICENSE) excludes original third-party materials.
Consult the [preservation policy](../../preservation/README.md)
and [safety notes](../../SAFETY.md) before using this research.
