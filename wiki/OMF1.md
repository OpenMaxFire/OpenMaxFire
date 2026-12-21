# OpenMaxFire Bootloader (OMF-BL v1.0)

> [!CAUTION]
> **Stove safety and release of claims.** Connecting to or changing a pellet stove can cause fire, carbon monoxide poisoning, electric shock, serious injury, death, or property damage. Read the [safety guidance](../SAFETY.md) and [release of claims](../RELEASE_TERMS.md) before using OpenMaxFire software, firmware, or bootloaders with a stove.

**If a firmware update stops halfway through, OMF-BL v1.0 lets the computer start the transfer again.** This prototype is for the Bixby MaxFire 110 and 115. The offline demo shows how recovery works without connecting a stove.

[Why change the bootloader?](#why-change-the-bootloader) · [How recovery works](#what-if-the-power-goes-out) · [Try the demo](#try-it-without-a-stove) · [Test results](#how-far-did-the-tests-get)

## What does a bootloader do?

Two programs share a chip inside the stove. The **bootloader** runs first when the controller powers up. It gives a computer a brief chance to send an update. The **main program** then takes over and manages fuel, fans, heat and shutdown. Replacing that main program is called *flashing*.

OMF-BL v1.0 replaces just the startup program. It fits in the same [reserved space](Memory-and-startup.md) as the factory loader, leaving the same amount of memory for the stove’s main program.

## Why change the bootloader?

The [factory bootloader](Stock-loader.md) gives the computer roughly **a fifth of a second** to connect through J3. That short window made it difficult to start an update consistently during early bench tests.

The first flashing tool also sent each pair of bytes in reverse order. The factory checksum missed the swap. In **12 attempts** to send the first block, the bootloader accepted it three times but never confirmed a completed write. A separate PICkit programmer [restored the controller](Bench-results.md#earlier-records-with-saved-evidence).

The flashing tool now sends the bytes in the correct order. OMF-BL v1.0 adds checks on the controller itself. It reads back each block after writing it and checks the entire program before allowing it to run. After checking a valid program, the bootloader gives the computer about **1.7 seconds** to connect. Both timing figures are estimates.

## What if the power goes out?

In a [simulated update from 2.02 to 2.06](../docs/reverse-engineering/bootloader.md#what-happens-during-a-failed-transfer), the transfer stopped after only part of the old program had been overwritten. The two bootloaders handled the interruption differently.

| On the next startup | What happened |
| --- | --- |
| Factory bootloader | It tried to start a mixture of the two versions. |
| OMF-BL v1.0 | It saw the update was unfinished and waited for the computer to send the program again. |

**That waiting state is recovery mode.** With OMF-BL v1.0 intact, the computer can start over from the beginning through J3. There’s no automatic rollback to the old version and no resume halfway through the file. Once a complete copy passes the checks, the loader can start it.

## Can I install it today?

**Keep the factory loader for everyday use.** In the [later v1.0 series](../docs/preservation/qualification.md#custom-loader-and-programmer-evidence), all five J3 operations stored the intended program. Three passed complete image and cold checks. The public 0.14.0 app has no firmware installer.

- **First installation or repair** requires an external programmer such as a PICkit. The [published HEX file](../firmware/openmaxfire/README.md) contains just part of the chip. **Do not program it as a complete image.**
- **Later updates** depend on a working bootloader already on the chip. OMF-BL v1.0 listens through [J3](J3-and-J5.md) at startup. It cannot take over while the stove is running. Never interrupt operation or cooldown to attempt an update.


## Try it without a stove

Download and extract the [project source](https://github.com/OpenMaxFire/OpenMaxFire/archive/refs/heads/main.zip). Open a terminal in the folder containing `pyproject.toml`. With Python 3.11 or newer, run the command for your computer.

| System | Command |
| --- | --- |
| Windows | `py -3 -m tools.verify_omf_loader --demo` |
| macOS or Linux | `python3 -m tools.verify_omf_loader --demo` |

The demo runs the bootloader in a simulated controller. It rejects damaged data, accepts a good first piece and simulates losing power. Look for **“Reentered recovery after simulated power loss”** at the end. The demo stops there and never opens a serial port.

## Who checks the program?

Both the computer and the controller check the update. The computer supplies the program and a number calculated from its contents, called a CRC-32. The controller chip (PIC16F877A) calculates that number independently from what it actually stored. The two must match. OMF-BL v1.0 uses its own J3 protocol at 9,600 baud. BixCheck Downloader cannot speak it.

Older reports call this bootloader `OMF1`. The command-line value `omf1` and the protocol’s `OMF1BOOT` message payload are unchanged.

| Stage | What the loader does |
| --- | --- |
| First data row | Clears the validity record and checks that the change took effect before writing the application. Identifying or arming the loader alone leaves the old record intact. |
| Transfer | Checks the request CRC and next expected address. Writes one four-word row and reads it back. A failed write check ends the transfer. |
| Commit | Rereads all 7,808 words, including the four startup words. If the CRC matches, it writes and checks the validity record last. |
| Reset | Checks the record and whole application again. A valid image gets an update window of about 1.68 seconds after the scan at 10 MHz. An invalid image stays in recovery. |

Even if all 1,952 rows arrived, recovery requires a full resend if the final check and commit never happened. A missing final reply leaves the outcome uncertain. The check covers the main program. It cannot tell whether that program suits the stove, convert saved settings or verify calibration. See [custom firmware](Custom-firmware.md) and [settings after an update](Upgrades-and-migration.md).

## How far did the tests get?

The emulator tests covered seven program layouts across **2.02, 2.06, 2.70 and 2.71**. Two came from full chip reads. Five reconstructed what older upgrades left behind.

| OMF-BL v1.0 alone, in the emulator | Observation |
| --- | --- |
| 49 starting and target combinations | All seven layouts could update to each of the seven targets. |
| 95,648 interruptions | The loader answered after every simulated reset between completed writes, including the last write before commit. |
| 588 full retries at selected interruption points | Every retry matched all 8,192 program words and reached the main program immediately and after a restart. |

The [combined study](Simulator-results.md) also tested a smaller experimental build. That’s why its totals are twice as large. Across both builds, 14 simulated installations preserved the application and settings. All 14 tests that erased the loader lost J3 recovery.

In a separate damage test, eight partly erased loaders gave every expected reply yet missed application entry after reset. The full chip needs independent verification after installation.

The reset tests model cuts **between** completed writes. They cannot predict a voltage collapse inside a physical write. See [simulator limits](Simulator-results.md) for the 2.02 timer workaround and [custom applications](Custom-firmware.md) for why a correct CRC can still leave an unusable stove.

## Sources

- [OMF-BL v1.0 assembly, protocol and timing](../firmware/openmaxfire/README.md)
- [Two-build stress test summary](../research/bootloader/README.md)
- [All source and destination pairs](../research/bootloader/stress/Update-matrix.csv)
- [First installation and damaged loaders](../research/bootloader/stress/install/README.md)

---

[All guides](Home.md)  /  **Bootloaders**  /  Previous • [Stock loader](Stock-loader.md)  /  Next • [Custom firmware](Custom-firmware.md)
