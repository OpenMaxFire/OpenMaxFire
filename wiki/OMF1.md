# How does OMF1 recover from an interrupted update?

**It marks the application incomplete before changing it.** On reset, an intact OMF1 loader waits for a fresh transfer if it cannot verify the program. It has no copy of the old version to restore.

OpenMaxFire v1 is a PIC16F877A prototype for the MaxFire 110/115. Its custom J3 protocol runs at 9,600 baud. BixCheck Downloader cannot use it. The [bench report](Bench-results.md) describes entry, while the recovery results below come from emulation.

> **Modifications are at your own risk.** To the extent permitted by law, OpenMaxFire is not responsible or liable for stove damage, a bricked controller, malfunctions, fire, injury or property damage caused by tampering or modifications. [Read the safety guidance](../SAFETY.md).

## Who checks the program?

The computer supplies the image and its expected CRC-32, a checksum for detecting corruption. The PIC runs its own checks.

| Stage | What the loader does |
| --- | --- |
| First data row | Clears the validity record and checks that the change took effect before writing the application. Identifying or arming the loader alone leaves the old record intact. |
| Transfer | Checks the request CRC and next expected address. Writes one four-word row and reads it back. A failed write check ends the transfer. |
| Commit | Rereads all 7,808 words, including the four startup words. If the CRC matches, it writes and checks the validity record last. |
| Reset | Checks the record and whole application again. A valid image gets an update window of about 1.68 seconds after the scan at 10 MHz. An invalid image stays in recovery. |

Recovery requires a **full resend from the first row**, even after all 1,952 rows arrived if the commit never happened. A missing final reply leaves the outcome uncertain. EEPROM settings, calibration and the loader itself fall outside the application CRC. See [after an update](After-an-update.md).

## How far did the tests get?

The team tested seven program layouts covering 2.02, 2.06, 2.70 and 2.71. Two came from full chip reads. Five reconstructed what older upgrades left behind. The [v1 and experimental builds](Patches-and-recovery.md) each covered 49 source and destination pairs.

| Combined emulator results | Observation |
| --- | --- |
| 191,296 resets between rows and before commit | Every interrupted image still answered identification. |
| 1,176 complete resends from selected interruption points | Every result matched all 8,192 program words and reached the application immediately and after reset. |
| 14 first installs with the resident code intact | All preserved the existing application and archived EEPROM. |
| 14 fault tests with the resident code erased | J3 could no longer recover the chip. External restoration was needed. |

In a separate damage test, eight partly erased loaders gave every expected reply yet missed application entry after reset. The full chip needs independent verification after installation.

The reset tests model cuts **between** completed writes. They cannot predict a voltage collapse inside a physical write. See [simulator limits](Simulator-results.md) for the 2.02 timer workaround and [custom applications](Custom-firmware.md) for why a correct CRC can still leave an unusable stove.

## Sources

- [OMF1 assembly, protocol and timing](../firmware/openmaxfire/README.md)
- [Two-build stress test summary](../research/bootloader/README.md)
- [All source and destination pairs](../research/bootloader/stress/Update-matrix.csv)
- [First installation and damaged loaders](../research/bootloader/stress/install/README.md)

---

[All guides](Home.md)  /  **Bootloaders**  /  Previous • [Stock loader](Stock-loader.md)  /  Next • [Custom firmware](Custom-firmware.md)
