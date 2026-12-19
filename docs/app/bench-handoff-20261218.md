# OpenMaxFire 0.16.5 bench handoff

**18 December 2026 · MaxFire 115 · main PCB 9067-0604 · spare PIC16F877A, revision 8**

The spare finished on stock application **2.06 / 05 / 21 with OMF-BL v1.1**.
The final external read matched the earlier complete 2.06/v1.1 read byte for
byte. The running application answered two identity sequences and returned
all 256 original EEPROM bytes. The last action was a read-only input check.
The operator controlled power. Neither adapter had an open test session when
the run ended. Reconfirm the present setup before any hardware access.

## Paste into the next chat

> Continue from the OpenMaxFire/OpenMaxFire branch
> `codex/omf-0.16.5-bench-20261218`. Read this handoff, the validation
> report, SAFETY.md and the service guide first. Preserve the original
> 2.02 PIC and every archive. The spare was restored to factory application
> 2.06 / 05 / 21 with OMF-BL v1.1. The original stock loader has a separate
> protocol and remains unqualified. Start offline with discovery disabled.
> The next physical task is an operator-supervised true cold boot without
> a loader probe, then a read-only investigation of intermittent J3
> replies. Do not retry the failed 2.02 → 2.70 migration or change firmware
> as part of that investigation. Verify the fixture and the operator's
> current authorization before any physical action.

## What was demonstrated

| Operation | Observed result |
| --- | --- |
| J5 identification and preservation | Three separately launched reads agreed by address. No supply cycle between them. The original spare held 2.06 plus the H1 derivative of v1.0. |
| J5 loader replacement | One complete, target-specific image changed 277 resident words. The application, startup, EEPROM, IDs and configuration stayed intact. |
| J3 2.06 → 2.06 | Complete transfer and independent J5 match. Application communication required a separate reset release. The identical final image alone cannot establish cell changes. |
| J3 2.06 → 2.70 | One ambiguous HELLO ended before BEGIN. A fresh session passed the transfer, settings migration, separate running-app check and full J5 comparison. |
| J3 2.70 → 2.71 | Full chip matched. Later application scans missed replies. A separate bounded scan with one repeated ARFE verified all 256 bytes. |
| J3 2.71 → 2.06 | Exact return using this spare's saved 05 settings. The separate J5 export also matched the earlier 2.06 export byte for byte. |
| J5 2.06 → 2.02 | Installed matching 04 settings. No response to CR00 at about 40.5 seconds. Another connection on the same boot succeeded at about 90 seconds. Earliest readiness is unknown. Both J3 loader reads matched J5 after a separate reset. |
| J3 2.02 → 2.70 | **Incomplete.** Full program matched. AR04 received no matching reply in 128 frames during the old settings scan. Zero AW or CW commands. J5 found the old 04 EEPROM intact, 57 bytes different from the planned 07 layout. |
| J5 Restore | Saved the mismatched state, then restored the earlier verified full 2.06/v1.1 backup. All 8,453 writable addresses matched. Another J5 release read and 268 read-only J3 responses verified the final state. |

All five serial transfers that reached BEGIN used **OMF-BL v1.1**.
Each completed 1,952 data rows and 1,957 total transfer requests. Four
ended with complete matches. The same-version case and 2.71 required
follow-up checks. Acknowledgement of a program cannot verify its settings.

## Recovery reference and evidence

| Artifact on this spare | SHA-256 |
| --- | --- |
| Original H1 read | `553c3e2c90e284bb23c1bee51a3f8c477a7e5a8951f1f2061a678f5ae46c2334` |
| Reviewed 2.06/v1.1 full target | `581b73bec470cf0423902b9eddfcf9c2ca842fd8933f2aa422eb9ddb7e8388b3` |
| Earlier and final independent 2.06/v1.1 exports | `4da05feb909d383ac994cd2c3de4e33cfb25d5edc196899145f00a32f15a2745` |

Intel HEX record order can change the file hash. Compare decoded
addresses with the file builder. The raw backups and captures are private.
The hashes identify the files and cannot reconstruct them. Never install
a donor, a simulation fixture or the partial loader HEX.

- [Experiment details and repeatable procedure](validation-20261218.md)
- [Session chronology and failure analysis](../../research/hardware-validation/2026-12-18/README.md)
- [Offline file workflow](image-cli.md) · [Service and recovery](service.md) · [Programmer](programmer.md) · [J3](j3-service.md)
- [Safety](../../SAFETY.md) · [Build and verification](../../BUILD.txt)

## Software delivered with this branch

1. **Offline images.** The shared API, desktop, browser and CLI can inspect,
   preserve and compare complete backups, preview changes and export a
   reversible image. Unknown files can be preserved. Incomplete dumps
   cannot become installation images.
2. **Separate installation.** Image creation works without MPLAB. The
   programmer takes a fresh backup, checks the reviewed plan and compares
   an independent full read after programming. A loader-only change can
   physically rewrite the entire chip.
3. **Recovery.** The v1.0 source is archived beside v1.1. The latter adds
   J3 program readback. The offline PIC model covers damaged transfers,
   interruptions and recovery. No physical fault injection occurred.
4. **J3.** The host distinguishes stock and OMF protocols, validates
   migration plans and reports settings mismatches separately. One
   bounded repeat of a missing read applies only to the paired, unchanged
   2.71 settings check. It cannot repeat a write or migration.
5. **Programmers.** The replaceable adapter reports missing target voltage
   separately from USB problems. Linux IPECMD runs from its installation
   directory. External power is the default. The isolated, removed-chip
   socket option never activates as an automatic retry.
6. **Custom firmware.** Patch detection, transfer and recovery tests
   remained in simulation. No custom application was installed.

## Publication checks

This branch integrates the local kit with the full repository at
`4ce4cb7`. It retains the historical inputs and the earlier 0.14.0
download. Start with [BUILD.txt](../../BUILD.txt) for offline commands.

- On Debian, all 1,065 repository tests passed with the browser, Tk and
  optional PIC simulations enabled. A local test guard blocked hardware discovery.
  The full checkout supplied historical fixtures omitted from the smaller
  source kit. For an offline rerun, disconnect physical interfaces and use
  a desktop display, Tk, Playwright, Chromium and the BUILD.txt dependencies.

  ```sh
  export PYTHONPATH=src:.:tests
  export OPENMAXFIRE_BROWSER_TESTS=1 OPENMAXFIRE_TK_TESTS=1 OPENMAXFIRE_J3_PIC_TESTS=1
  python3 -m unittest discover -s tests -v
  python3 tools/check_repository.py
  bash tools/verify_archive.sh
  ```

- Two builds produced the same [portable ZIP](../../downloads/OpenMaxFire-0.16.5-bench.zip).
  SHA-256 `f83050d1ac66a629e9047a5ebd05622fcd1b636023e11384b846f271dcd7b83a`.
- The packaged app opened its file window disconnected and passed 17
  offline CLI calls. Replaying eight saved comparisons against the packaged
  app gave eight matches. It rejected the mixed state and located all 57
  EEPROM differences. Replaying saved files adds no new hardware trials.
- The archive check verified 286 entries. A separate local manifest
  verified 1,674 private evidence files. Only the sanitized timeline
  and findings from the new hardware run are public.

## Next experiments

1. **Establish a cold-boot baseline.** A PICkit release from reset is the only restart method demonstrated in this run. On the isolated, unloaded spare, have the operator control the power cycle. Keep the programmer idle and the loader silent. Record the supply, setpoint, current, first valid reply, version, fault flags and complete settings. Capture an independent J5 read in a separate session.
2. **Investigate missing replies without writing.** Start with saved traces. Distinguish a missing answer, a response to another address and unsolicited telemetry split across a host transmission. On a qualified fixture compare read order and spacing one factor at a time. Preserve timestamps and every failure. Do not infer a bad cell from a timeout. AR25 answered when queried first. ARAB once received AR0b30.
3. **Resolve the model finding.** Compare startup without a probe and after HELLO. In the PIC model the v1.1 path changed the initial ADC trace on four application versions. The 2.06 ADCON0 write changed from 81 to A9. The effect on the physical board remains unknown. Keep patches and interruption tests in simulation.
4. **Keep the protocols separate.** Physical stock-loader writes and repeatability across independent power cycles remain open. The 2.02 startup observation does not authorize a different timeout policy for writes. Preserve all existing production locks.

Use only the designated spare on verified isolated low-voltage DC, no
mains at the board, no stove loads, no safety-switch simulation and no
programmer output on an externally powered target. De-energize the setup
and disconnect USB before changing connections. A qualified fixture
may retain both cables. Use one interface at a time. The PICkit can
hold reset. Electrical isolation was operator-reported. There was no
independent supply voltage or current measurement in this run.
