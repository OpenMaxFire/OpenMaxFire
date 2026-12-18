# Bootloader research

The MaxFire 110/115 PIC16F877A can run the
[original Bixby loader](../../docs/reverse-engineering/bootloader.md)
or the [OMF-BL v1.0 prototype](../../firmware/openmaxfire/README.md).
These reports describe offline experiments. **Do not flash individual
extracts, connect a PICkit to an installed stove or treat the simulations
as a hardware release.** See the [safety policy](../../SAFETY.md).

| Start here | Contents |
| --- | --- |
| [Engineering audit](audit/OpenMaxFire-Bootloader-Audit.pdf) · [Reproduce](audit/README.md) | Historical session totals, corrected stock transfers, memory layout, boot checks, settings, handoff and timing |
| [Stress report](stress/OpenMaxFire-Bootloader-Stress-Test.pdf) · [Reproduce](stress/README.md) | Interrupted installs, data corruption, interrupted updates, repeated failures and recovery |
| [Update matrix](stress/Update-matrix.csv) · [Detailed results](stress/matrix/matrix-results.json) | Every pairing of seven source and target layouts for both experimental builds |
| [First installation](stress/install/README.md) · [Custom images](stress/custom/README.md) | Failure cases with an incomplete resident loader, wrong images and a deliberately hung application |

## Which build was tested

The original build, labeled `v1` or `OMF1` in the archived results, is
**OMF-BL v1.0**. It uses 376 instructions plus eight words for validity
and relocated startup. The separate 375-instruction study clears three RAM
bytes on handoff and distinguishes recovery from a valid image in its status
reply. Its [test fixture](audit/recovery_trials.py) builds a temporary variant.
The OMF-BL v1.0 source and host codec retain the original reply format. Both versions
use the same 384-word reservation and separate four-word reset stub.
Neither includes a physical installer or an application-triggered reset.

The two original PICkit reads cover 2.02 and factory 2.06. Five derived
layouts predict the gaps left by sparse updates to 2.06, 2.70 and 2.71.
Even two chips showing the same version can have different program words.
These results apply only to the MaxFire 110/115 PIC16F877A layouts tested.

## Recovery depends on what failed

- **First installation.** All 14 simulated conversions retained the application
  and archived EEPROM. With the resident code erased, J3 could no longer
  answer. Eight partially damaged loaders gave every expected reply but
  missed application entry on restart. Verify the full chip independently.
- **Application update over J3.** The large matrix restarted after each of
  1,952 data rows in 49 directions per build. All 191,296 resets answered
  identification. Twelve full resends per pairing and build, 1,176 in all,
  matched every program word and reached application entry twice. The
  earlier audit's 13,664 resets per build used only one source. These are
  overlapping experiments and should not be added together.
- **Wrong application.** A valid checksum can describe the wrong code, an
  incompatible release or a hung application. Both loaders accepted a
  deliberately looping program. A reset and full resend restored 2.70.
  There is no automatic rollback. Use a known-good image and verify settings.
- **Persistent write failure.** Recovery remained available, but every retry
  failed until the simulated fault was removed. A responding loader cannot
  repair a faulty chip.

The C model treats a physical write as a discrete event and flags writes
outside the allowed program range. This does not establish hardware write
protection. It usually stops at application entry. The Python fixture provides
the Off state for 2.02 after handoff because CCP1 timing is incomplete.
[Settings checks](stress/other/handoff-results.json) show that correct version
replies can coexist with an older or newer EEPROM format. Real voltage loss
within an erase cycle, isolation, startup outputs and combustion remain
outside this model.

## Quick verification

From the checkout root with Python 3.11 or newer and the package installed or
`src` on the Python path, check the recorded hashes, all CSV and JSON update
pairs and the three reset handlers. The short demonstration reruns one
interrupted transfer without a vendor image.

```sh
export PYTHONPATH=src:.
python research/bootloader/verify_evidence.py
python -m tools.verify_omf_loader --demo
```

The two subdirectories preserve their original evidence bundles, including
[the audit inventory](audit/SHA256SUMS) and
[the stress inventory](stress/SHA256SUMS). The documented full reruns use
Linux, Python 3.12, gpasm 1.5.2, a C99 compiler, the archived firmware inputs
and assertions enabled. Use `AUDIT="$PWD/research/bootloader/audit"` and
`STRESS="$PWD/research/bootloader/stress"` in place of the extracted-directory
placeholders. Each `checkout-inputs.sha256` records the versions of selected
source files at test time. When those files change, record a fresh run
separately rather than overwriting old observations.
