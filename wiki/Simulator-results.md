# What did the simulator actually prove?

**If the OpenMaxFire loader remains intact, the emulated controller can recover from an interrupted application transfer.** The strongest counterexample is a damaged loader. A PC can receive plausible replies while the stove still fails to start.

For the warming and cooling display, see [how the app simulator works](Using-the-simulator.md). The early loader experiments below used a PIC instruction model. [Later studies](../docs/research-record/loader-lab.md) also examined v1.1 readback, v1.2 startup and lamps, and the combined custom application.

## What was tested

The code ran against seven starting layouts. Two came from full images, original 2.02 and factory 2.06. The other five reconstruct later updates over those two histories. The same release number can hide different old words in gaps.

**Looking for the numbers on the home page?** [OMF-BL v1.0](OMF1.md#how-far-did-the-tests-get) accounts for 95,648 recovery replies and 588 complete retries. The totals below include a second experimental build. You can [run a short recovery demo](OMF1.md#try-it-without-a-stove) with no hardware.

| Experiment | Result in the model |
| --- | --- |
| First installation | All 14 normal conversions across both builds preserved the application and settings. Erasing the resident code eliminated J3 recovery. Eight partial failures gave apparently correct replies but missed application startup. |
| Interrupted update | Seven sources × seven targets × two loader builds × 1,952 row boundaries gave **191,296** reset cases. All answered a new identification request. |
| Full retry | Twelve sampled retries per pairing and build gave **1,176** completed transfers. The program matched and reached application entry twice. These were selected retries, not 191,296 complete reloads. |
| Wrong but intact program | Both builds accepted a deliberately looping test. A fresh full transfer restored the test image. A valid CRC does not make software compatible. |
| Persistent write fault | The loader could still reply. Retries failed until the model’s fault was removed. |
| Original stock loader | In a simulated 2.02 to 2.06 interruption the stock loader entered a partially updated program. The OpenMaxFire prototype stayed in recovery at the same interruption. |

## Five additional disposable-spare cases

The diagnostic sent its actual planned packets to emulated chips. Stock 2.02 and 2.06 each received a one-row test and a full pattern. OMF-BL v1.0 received one full idle image. All five matched **8,192 program words**, left all **256 EEPROM bytes** unchanged, entered the idle loop after reset and identified again on another reset.

## The 2.02 asterisk

The program reached the application entry point. For later application queries, the Python test had to set the state to Off after reaching the first state dispatcher because its timer model could not reproduce the whole startup. That limits conclusions about an unattended boot. The intervention was outside the loader handoff.

The later [continuous 2.02 study](../docs/research-record/stock-lab.md#what-changed-the-202-emulator-result) completed three scans without seeding Off. It supplied two synthetic timing inputs. Earlier seeded runs retain their original limitation.

## What remains unknown

The chip model can interrupt a completed row. A physical power failure can occur *during* an erase or programming pulse. Power rails, real serial timing, chip wear, output behavior and safe combustion remain separate questions. See [bench notes](Bench-results.md) and [the difference between OMF-BL v1.0 and the smaller test build](Patches-and-recovery.md).

## Reproduce the small test

From a source checkout with OpenMaxFire installed, run `python -m tools.verify_bench_write_emulator`. This runs entirely offline. The larger studies have separate reproduction instructions below.

[Stress report and data](../research/bootloader/README.md) · [Stock comparison](../docs/reverse-engineering/bootloader.md) · [2.02 fixture](../firmware/openmaxfire/README.md) · [Disposable test code](../tools/verify_bench_write_emulator.py)

---

[All guides](Home.md)  /  **Research and records**  /  Previous • [Bench results](Bench-results.md)  /  Next • [Evidence guide](Evidence.md)
