# How Service learned to verify an update

These private OpenMaxFire 0.15–0.17 builds targeted Bixby MaxFire 110/115 controllers. The physical comparison series used **one detached Model 115 spare**. See the [public app](../app/README.md) for released functionality and [safety guidance](../../SAFETY.md) for the limits of bench work.

A controller can contain the correct program and still have the previous settings. It can also contain **the entire intended image** and fail to answer the next question. The 0.17 Pass Two trials recorded both outcomes in the same series.

| Pass Two route | Dispatched | Program matched | Whole image matched | Service completed |
| --- | ---: | ---: | ---: | ---: |
| Stock J3, pass.2 | 2 | 2 | 2 | 0 |
| Stock J3, pass.5 | 2 | 2 | 2 | 2 |
| OMF-BL v1.2 J3, pass.2 through pass.5 | 4 | 4 | 0 | 0 |
| PICkit 3 on main-board J5 | 9 | 9 | 9 | 9 |
| **Total** | **17** | **17** | **13** | **11** |

Each row follows the same operations through successive checks. A recovery has its own result. The two earlier stock checks stopped after reading 27 and 29 settings bytes. Later cold checks passed. The four OMF transfers installed 2.70 over 2.06 but the running application never completed the host's full 05 → 07 transaction in those sessions. [Pass Two bench report](https://github.com/OpenMaxFire/OpenMaxFire/blob/e1b4de35002725b14d55766659f5b29580fd0398/docs/app/pass-two-20261220.md)

## What a backup can establish

| Source | Contents and limits |
| --- | --- |
| Running stock application on J3 | A complete scan can save 256 EEPROM bytes. A firmware version reply cannot identify the exact program history. |
| OMF-BL v1.1 or v1.2 program export on J3 | All 8,192 program words including the resident. Pairing brings in a separate running-application settings capture. Configuration and user IDs remain outside this export. |
| Complete PICkit read through main-board J5 | 8,192 program words, 256 EEPROM bytes, four user IDs and one configuration word. Comparisons count 8,453 logical locations. A full restore needs a verified original from the same controller. |
| Catalog, example, reconstructed Downloader or standalone loader extract | A reference can identify code or supply an application for a supported plan. It cannot establish which settings, IDs or configuration were on that particular board. |

The stock resident can **write settings and internally check the bytes it just wrote**. It has no general command for reading out the original program or settings. This explains why a successful FTDI-only upgrade and a complete stock backup require different evidence. See the [stock resident](../reverse-engineering/bootloader.md) and [Downloader protocol](../reverse-engineering/bixcheck-downloader-protocol.md).

## 0.15 and 0.16.0 · From a simulator to separate operations

- **0.15.0.** The Linux preview report records 938 passes. The groups were 833 application and other regressions, 41 firmware and manual-transfer tests, 11 serial and PIC instruction tests, and 53 Service, image, conversion and mocked programmer tests. A separate portable check matched 98 files outside the checkout. The instruction model transferred 2.71 through both residents and an idle custom program through OMF1. Interrupting the custom transfer halfway left the modeled resident in recovery. A complete resend and return to stock succeeded. A damaged image with an intact resident could be a recovery target but could not supply trusted original code.
- **0.15.1.** Simulation became opt-in. Automatic format conversion was selected by default on both routes. The stock resident received prepared settings before exit. OMF-BL retained EEPROM during transfer, leaving the host to reconnect to the application. In one saved emulator run, 2.71 started with 2.02 settings, the host recorded 79 field writes and compared all 256 bytes. A separate modeled 2.02 reinstall committed 1,952 rows and reached application entry. Neither case measured physical startup.
- **0.16.0.** Service separated Firmware Only, Bootloader Only, Firmware and Bootloader, and Restore Backup. Firmware Only was available on J3, including any associated settings conversion. Changing the loader or restoring a full backup required J5. The choice describes the logical change. Even a loader-only J5 plan rebuilt a full image with the application and EEPROM preserved. A final 22-case group covered program export, logging, backup pairing, declined reviews, interface choices and restore. The export tests refused full restore from a program-only file.

The original 16-pair settings experiment used simulated 07 settings and an Off fixture for 2.02. The 0.15.0 guide required a matching target settings archive for physical cross-format work. Subsequent computed defaults changed what could be planned. They did not recover absent calibration.

## 0.16.1–0.16.5 · What went wrong with PICkit access

| Revision | Finding and change | Saved offline checks |
| --- | --- | --- |
| .1 | A Tk drop-down could own a grab without a matching Python widget. The timer now checked for a grab without resolving that widget. Added IPECMD discovery and desktop selection. | GUI group 53 passed, 3 skipped. Browser group 3 passed. |
| .2 | Added IPE 6.20 installation guidance and a recheck after installation. | GUI 69 passed. Browser group 33 passed. |
| .3 | This build checked for IPE before all app modes, including simulation. Folder selection, persistence and cancellation preceded launch. | An initial desktop launcher assertion failed. Final desktop group 74 passed and CLI/web group 33 passed. |
| .4 | Linux could list the USB device yet the IPE shell launcher could fail before opening it. The child process needed the install directory to resolve its relative configuration. The fix kept image files in separate private storage and limited diagnostic output. | 59 verification checks and 58 ZIP checks passed. |
| .5 | Missing target voltage was a separate IPE report after the launcher worked. The tool-power option was scoped to a removed chip in a programming socket and reset on a new connection. | 60 focused, 34 web-group and 71 packaged checks passed. |

These groups overlap. They verify the application's response to simulated process and device behavior. USB visibility, launcher success, target detection and the first successful read are four different checkpoints. The records establish no measured voltage, board load or cause of the earlier detection problem. The later PICkit reset-release issue belongs to the [0.18 preview history](preview-history.md).

## 0.16.6–0.16.9 · Migration, diagnosis and recovery

| Build | Change and evidence |
| --- | --- |
| 0.16.6 | A source scan could restart after a missed read. A register model checked 1,079 injected outcomes. All 48 in-memory transfer combinations passed. A separate 1,085-case discovery run had one repository check error from missing links to the validation page that was missing during this run. The page exists in the results archive. The saved run still counts as an error. |
| 0.16.7 | The host checked staged bytes and calculated the checksum itself for OMF layout changes. Of 13 reconstructed PIC cases, 11 completed and passed another scan after reset. Two repeated losses stopped before any settings write. The release log lists 1,116 cases including six skips. |
| 0.16.8 | The file converter shared Service's planner. Mocked J5 and in-memory J3 each covered 48 combinations, four sources × four targets × three residents. Mixed-state J5 tests restored full 2.02 and 2.70 backups and accepted a verified target settings file. Contradictory files, implicit conversion from mismatched settings and failed readback were rejected. Discovery recorded 1,176 passes and 16 skips. |
| stock.2–stock.5 | Host work separated a complete scan from a plausible response. Backup capture rejected contradictory or trailing replies. J5 cross-checked detection against the backup. An uncertain OMF transfer could retain a pending independent comparison. Conflicting PICkit or device identification overruled a success line. |
| stock.6 and diagnostic build | Split telemetry received a bounded completion check. A layout mismatch and a bad checksum could be displayed together, including on paired backups. A failed recapture cleared the current success indication while preserving the earlier archive. Seven of nine new diagnostic checks failed before that correction. All nine then passed. |
| stock.7–stock.8.3 | Verification after an OMF transfer gained separate handling for a lost final read, a slow 2.02 startup, split periodic lines and conflicting 07 identity replies. The earlier host had continued with writes in 22 of 24 injected identity conflicts. The corrected build stopped all 24 before writing. |
| 0.16.9 and stock.1 | The journal distinguished unchanged settings, an ordered prefix, a stale checksum and unexplained differences. A fresh whole-device observation could support a new recovery plan. A new optional native veto could stop premature stock entry before data. The two builds passed 1,415 and 1,420 distinct checks respectively. |

See the [serial evidence](serial-lab.md) for the difference between missing, contradictory and delayed replies. A clean replacement scan does not give permission to send an uncertain write again.

### Stock.1 and the four kinds of comparison

The records here belong to **0.16.8+stock.1**. The later 0.16.9+stock.1 introduced the native veto.

1. **Independent file prediction.** Two patterns per pair gave 32 complete 256-byte comparisons. All matched that revision's reference mapping. The later [settings study](settings-lab.md) explains the change in the interpretation of format 05.
2. **Stock instructions in a PIC model.** Seven starting application histories × four destinations gave 28 transfers. Sixteen additional cases used historical settings. All 44 matched their own plans. The model checked the relocated four-word application entry separately from fixed resident code. Configuration and IDs were compared in the plan only.
3. **Settings blocks in isolation.** Seven cases produced 907 EEPROM writes and 907 internal checks with zero program writes. Six histories completed an application scan after handoff and again after reset. The base 2.02 model reached initial dispatch but stalled at the CCP1 wait. A bad block checksum caused no writes. A reset after byte eight of an accepted sixteen-byte block retained eight changes and an invalid settings checksum.
4. **[Host handling of acknowledgements](stock-lab.md#what-an-acknowledgement-can-miss).** A synthetic session had 489 program blocks, ten settings blocks and exit. All 4,996 detectable disturbances stopped the host without another request. In 500 controls, one indistinguishable old acknowledgement arrived alone at the expected time. The host accepted all 500. This reveals a protocol limit. The experiment cannot estimate its frequency on a cable.

A saved destination and a computed destination can disagree even when a transfer matches the plan exactly. The following cells count **bytes different from the older destination backup** in the sixteen historical-input runs. They are specific to those inputs and that planner.

| From ↓ / to → | 2.02 | 2.06 | 2.70 | 2.71 |
| --- | ---: | ---: | ---: | ---: |
| 2.02 | 0 | 14 | 14 | 18 |
| 2.06 | 0 | 0 | 0 | 6 |
| 2.70 | 10 | 11 | 0 | 0 |
| 2.71 | 10 | 11 | 0 | 0 |

For example, the 2.02 → 2.71 run changed 45 bytes across seven blocks. Its final EEPROM matched the plan, yet differed by 18 bytes from the previous 2.71 capture. Four of those differences involved lean-burn values. Same-layout changes between 2.70 and 2.71 preserved existing bytes even though the two calculators can supply different defaults when entering 07.

## The physical series and its denominators

- [First stock series](https://github.com/OpenMaxFire/OpenMaxFire/blob/47f378ba82f7f4211c92d38688ce3fed58688d71/docs/app/stock-j3-20261219.md) recorded three transfers covering two directions between 2.02 and 2.70.
- [Programming and recovery](https://github.com/OpenMaxFire/OpenMaxFire/blob/ca4c15a33f568b798b5451190af10cfe73ef5b9a/docs/app/programming-20261219.md) recorded 36 dispatched operations. All program regions matched, 30 whole images passed independent checks and cold acceptance, and 29 Service operations completed. One v1.1 final scan failed despite correct storage. The 16 J5 operations comprised three firmware, four bootloader, one combined and eight full restores. Six addressed actual mismatches, including two settings corrections.
- [Format 05 crossings](https://github.com/OpenMaxFire/OpenMaxFire/blob/3086743cd1e03707dda51d369c95360f5c5405e6/docs/app/stock-qualification-20261220.md) completed seven of eight programming attempts. A 2.06 reinstall lost confirmation on request ten. Two reads found unchanged memory. Identical source and target contents cannot tell whether that request executed. A separately reviewed reinstall later succeeded.

Counting only stock J3 in those three series yields **17 complete transfers in 18 attempts across 16 distinct version pairs**, including four reinstalls. Those workflows required a fresh J5 backup. The four FTDI-only stock trials in the opening table came later.

## 0.17 · Separating FTDI input from independent verification

Pass.1 recorded 1,513 passes across six Linux test groups. The stock FTDI model compared 16 transfers and 17 settings repairs. No program words changed in the repairs. The base model completed both application scans in 12 transfers and 14 repairs. All seven exceptions targeted 2.02. Separate stimulated timing experiments are covered in the [serial study](serial-lab.md).

Pass.2 added a pause between closing the source session and opening the loader, including cancellation. Pass.3 addressed startup timing and repeated gaps in source reads. Pass.4 required a fresh complete comparison after a gap before checksum. Pass.5 separated 2.70 read cadence from write settling. The affected selections passed 18, 73, 150 and 152 tests respectively. These selections overlap and do not repeat the entire pass.1 suite.

The final physical 2.70 ↔ 2.06 stock trials each saved all 256 settings bytes and recovered one missed read. Neither took a J5 image as Service input. J5 still supplied independent comparisons and recovery. The round trip recovered this spare's EEPROM but selected a different 2.70 program history. A separate full restore returned the exact original. Correct version, correct settings and exact restoration are three distinct claims.

## Evidence key

The [source register](source-register.csv) identifies preserved reports by digest. The private records below identify the source of the offline figures for maintainers with the matching build. The public checkout does not contain the private packages.

- **0.15 through 0.16.5** — Versioned Service guides, 0.15.0 Results, 0.15.1 post-install checks, v1.1 final Service tests and per-build IPE desktop, browser, subprocess and package logs.
- **0.16.6–0.16.9** — Build-specific offline validation and bench handoff pages, release and suite logs, and the stock studies `stock-conversion-0168.md`, `stock-eeprom-0168.md`, `stock-ack-faults-0168.md` and `stock-202-timing-0168.md`. The [combined bench record](https://github.com/OpenMaxFire/OpenMaxFire/blob/7acec1b78fb56cb4b835a86fc4db268bbcdf3316/docs/preservation/qualification.md) indexes the separate physical sessions.
- **0.17** — Pass.1 Results and verification archive, grouped regression logs and each subsequent pass's offline validation report. The physical trial counts come from the Pass Two report linked at the top.

No measurements here establish loaded operation, combustion performance or the suitability of an individual stove's calibration.
