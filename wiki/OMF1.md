# OpenMaxFire Bootloader v1

**If a firmware update stops halfway through, you should get another chance to finish the job.** That’s why we built the OpenMaxFire Bootloader, or **OMF1**, for the Bixby MaxFire 110 and 115. It’s a prototype that you can try in a simulator today.

[What went wrong](#why-we-built-it) · [How recovery works](#what-if-the-power-goes-out) · [Try the demo](#try-it-without-a-stove) · [Test results](#how-far-did-the-tests-get)

## What does a bootloader do?

Two programs share a chip inside the stove. The **bootloader** runs first when the controller powers up. It gives a computer a brief chance to send an update. The **main program** then takes over and manages fuel, fans, heat and shutdown. Replacing that main program is called *flashing*.

OMF1 replaces just the startup program. It fits in the same [reserved space](Memory-and-startup.md) as the factory loader, leaving the same amount of memory for the stove’s main program.

## Why we built it

Our first attempts to flash through the stove’s J3 service port were cumbersome and unreliable. The [factory loader](Stock-loader.md) gave the computer roughly **a fifth of a second** to connect. Even when we got in, we couldn’t reliably finish the first part of the update.

We also found a bug in our early computer software. It sent pairs of bytes in reverse order, and the factory error check missed the swap. Across **12 attempts** to send the first block, we got three acceptance replies and zero confirmations that the write finished. We used a separate PICkit programmer to [restore the controller](Bench-results.md#earlier-records-with-saved-evidence).

We fixed the computer bug. We also wanted the controller itself to catch incomplete updates. OMF1 gives the computer about **1.7 seconds** to connect after checking a valid program. It checks each piece as it writes it, then checks the entire program before allowing it to run. Both timing figures are estimates.

## What if the power goes out?

Imagine updating from 2.02 to 2.06. The controller has overwritten part of the old program when the update stops. We [simulated that exact interruption](../docs/reverse-engineering/bootloader.md#what-happens-during-a-failed-transfer) with both loaders.

| On the next startup | What happened |
| --- | --- |
| Factory bootloader | It tried to start a mixture of the two versions. |
| OpenMaxFire Bootloader | It saw the update was unfinished and waited for the computer to send the program again. |

**That waiting state is recovery mode.** With OMF1 intact, the computer can start over from the beginning through J3. There’s no automatic rollback to the old version and no resume halfway through the file. Once a complete copy passes the checks, OMF1 can start it.

## Can I install it today?

**Keep the factory loader for everyday use.** OMF1 is a working prototype for testing. The owner [reported reaching OMF1 on a real board](Bench-results.md). We still need to verify a full update through J3, check what the chip stored and confirm that the stove program starts. The current OpenMaxFire app has no firmware installer.

- **First installation or repair** requires an external programmer such as a PICkit. The [published HEX file](../firmware/openmaxfire/README.md) contains just part of the chip. **Do not program it as a complete image.**
- **Later updates** depend on a working bootloader already on the chip. OMF1 listens through [J3](J3-and-J5.md) at startup. It cannot take over while the stove is running. Never interrupt operation or cooldown to attempt an update.

> **Modifications are at your own risk.** To the extent permitted by law, OpenMaxFire is not responsible or liable for stove damage, a bricked controller, malfunctions, fire, injury or property damage caused by tampering or modifications. [Read the safety guidance](../SAFETY.md).

## Try it without a stove

Download and extract the [project source](https://github.com/OpenMaxFire/OpenMaxFire/archive/refs/heads/main.zip). Open a terminal in the folder containing `pyproject.toml`. With Python 3.11 or newer, run the command for your computer.

| System | Command |
| --- | --- |
| Windows | `py -3 -m tools.verify_omf_loader --demo` |
| macOS or Linux | `python3 -m tools.verify_omf_loader --demo` |

The demo runs the bootloader in a simulated controller. It rejects damaged data, accepts a good first piece and simulates losing power. Look for **“Reentered recovery after simulated power loss”** at the end. The demo stops there and never opens a serial port.

## Who checks the program?

Both the computer and the controller check the update. The computer supplies the program and a number calculated from its contents, called a CRC-32. The controller chip (PIC16F877A) calculates that number independently from what it actually stored. The two must match. OMF1 uses its own J3 protocol at 9,600 baud. BixCheck Downloader cannot speak it.

| Stage | What the loader does |
| --- | --- |
| First data row | Clears the validity record and checks that the change took effect before writing the application. Identifying or arming the loader alone leaves the old record intact. |
| Transfer | Checks the request CRC and next expected address. Writes one four-word row and reads it back. A failed write check ends the transfer. |
| Commit | Rereads all 7,808 words, including the four startup words. If the CRC matches, it writes and checks the validity record last. |
| Reset | Checks the record and whole application again. A valid image gets an update window of about 1.68 seconds after the scan at 10 MHz. An invalid image stays in recovery. |

Even if all 1,952 rows arrived, recovery requires a full resend if the final check and commit never happened. A missing final reply leaves the outcome uncertain. The check covers the main program. It cannot tell whether that program suits the stove, convert saved settings or verify calibration. See [custom firmware](Custom-firmware.md) and [settings after an update](Upgrades-and-migration.md).

## How far did the tests get?

The team tested seven program layouts covering **2.02, 2.06, 2.70 and 2.71**. Two came from full chip reads. Five reconstructed what older upgrades left behind.

| OMF1 v1 alone, in the emulator | Observation |
| --- | --- |
| 49 starting and target combinations | All seven layouts could update to each of the seven targets. |
| 95,648 interruptions | The loader answered after every simulated reset between completed writes, including the last write before commit. |
| 588 full retries at selected interruption points | Every retry matched all 8,192 program words and reached the main program immediately and after a restart. |

The [combined study](Simulator-results.md) also tested a smaller experimental build. That’s why its totals are twice as large. Across both builds, 14 simulated installations preserved the application and settings. All 14 tests that erased the loader lost J3 recovery.

In a separate damage test, eight partly erased loaders gave every expected reply yet missed application entry after reset. The full chip needs independent verification after installation.

The reset tests model cuts **between** completed writes. They cannot predict a voltage collapse inside a physical write. See [simulator limits](Simulator-results.md) for the 2.02 timer workaround and [custom applications](Custom-firmware.md) for why a correct CRC can still leave an unusable stove.

## Sources

- [OMF1 assembly, protocol and timing](../firmware/openmaxfire/README.md)
- [Two-build stress test summary](../research/bootloader/README.md)
- [All source and destination pairs](../research/bootloader/stress/Update-matrix.csv)
- [First installation and damaged loaders](../research/bootloader/stress/install/README.md)

---

[All guides](Home.md)  /  **Bootloaders**  /  Previous • [Stock loader](Stock-loader.md)  /  Next • [Custom firmware](Custom-firmware.md)
