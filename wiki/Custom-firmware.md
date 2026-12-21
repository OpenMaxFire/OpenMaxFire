# Can OMF-BL v1.0 run custom firmware?

> [!CAUTION]
> **Stove safety and release of claims.** Connecting to or changing a pellet stove can cause fire, carbon monoxide poisoning, electric shock, serious injury, death, or property damage. Read the [safety guidance](../SAFETY.md) and [release of claims](../RELEASE_TERMS.md) before using OpenMaxFire software, firmware, or bootloaders with a stove.

**Yes, in the emulator.** The prototype bootloader for the MaxFire 110/115 has no list of permitted firmware versions. A custom program can pass its checks, start and then hang. A successful update tells you that the program matches the supplied checksum. It cannot tell you who wrote the code or whether it will control the stove correctly.

**OMF-CFW** names the custom application. Earlier plans reserved the name for a future controller program. The later private v1.2 preview is based on 2.71 and runs with OMF-BL v1.2. Its [two matching J5 readbacks](../docs/app/preview-bench-20261220.md#two-installs-of-the-same-custom-application) establish storage on the spare. Automatic reconnection failed both times. Neither trial tested this application on v1.0. See the [patch and loader history](../docs/preservation/custom-firmware.md). No public custom application is available.


## What does each layer check?

| Layer | What it checks |
| --- | --- |
| Stock file selector on the computer | Compares the chosen image to known release files and hashes. A renamed or edited file can fail here. |
| Offline OMF-BL v1.0 encoder | Expects 7,808 words, each 14 bits wide, and one of two recognized four-word startup sequences. These jump to `1800` or `1825`. |
| OMF-BL v1.0 on the PIC | Checks request integrity, address order, word width, readback and the final application CRC. It has no digital signature or release check. |
| OpenMaxFire controls and diagnostics | Depend on the running application's commands, telemetry and [settings format](Data-formats.md). A custom program can change all three. |

## What happened with a bad image?

Both experimental builds gave the same results in the [simulator](Simulator-results.md).

- **Wrong checksum.** Each build rejected six transfers whose individual packets were valid but whose complete contents disagreed with the supplied CRC. Recovery remained available after reset.
- **Wrong code, matching checksum.** Both accepted a mixture of versions, a padded incomplete image and a program stuck in a loop. The loop ran again on cold restart. A full simulated resend of the known 2.70 image restored startup.
- **Custom entry point.** A test program using a different startup sequence ran on the simulated PIC. The normal computer encoder had rejected that sequence.

## Can the spare-test tool install my file?

No. The separate **Bench write** diagnostic only sends fixed idle programs. Stock can replace the first four application words alone or cover all 7,808 words with a test pattern. OMF-BL v1.0 always receives a complete idle image. Each case leaves the spare unable to run the stove application. The diagnostic never replaces the [bootloader](Bootloaders.md).

## Sources

- [Custom, incompatible and corrupted image tests](../research/bootloader/stress/custom/README.md)
- [Offline encoder and accepted startup words](../tools/omf_protocol.py)
- [Disposable spare diagnostic](../docs/guides/disposable-spare-write-test.md)
- [OpenMaxFire client support](../docs/app/README.md)

---

[All guides](Home.md)  /  **Bootloaders**  /  Previous • [OMF-BL v1.0](OMF1.md)  /  Next • [Patches and recovery](Patches-and-recovery.md)
