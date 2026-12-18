# OpenMaxFire API verification at the 0.11 development milestone

**Ready to develop the BixCheck replacement with recordings and simulation.** Physical operation remains a separate test milestone. Firmware flashing was excluded.

Local branch `api/offline-verification`, commit `e38ac54`. The wheel retains the project's 0.11.0 development version.

## What passed

| Check | Result |
| --- | --- |
| Installed wheel on Linux | Python 3.11.18, 3.12.14, 3.13.5. All 530 non-flashing tests and 20 example runs passed on each version. No skips. |
| Public API coverage | 246 of 246 inventoried functions, methods and properties reached. 1,990 of 2,128 statements in those definitions executed on Python 3.12. |
| Serial I/O | Nine Linux virtual-port tests using pySerial 3.5. Includes split replies, full readback, reconnect, changed identities, timeouts and disconnection. |
| Recorded traffic | 79 recordings and 36,735 parsed frames. Five isolated NUL lines and two partial hexadecimal lines were rejected. 28 logs lack exact identity. |
| Configuration | 11 complete EEPROM transfers matched the archived backups byte for byte. 70,230 valid edit cases passed. 3,080 invalid inputs were rejected. |
| Calibration | All 28,080 displayed values matched the three BixCheck 5.x calculators across 720 cases, including synthetic inputs. |
| Firmware emulation | Every editable field changed and restored on all four profiles. 2.02 required batched readback. |
| Checkout | 45 rows on every profile. Synthetic observations gave 45 passes on each paired controller. On 2.02, 31 passed and 14 remain indeterminate. |

The lower test count compared with Priority 5 reflects a narrower, non-flashing suite. Its tests include checks that the ordinary API refuses prohibited commands. No firmware was programmed.

## What changed

The public API now supplies a diagnostic report, available operations, link state, selectable log fields and an exportable replay summary. New checks prevent an old buffered reply from confirming a later poll, a changed controller from inheriting another controller's backup label and inconsistent evidence from producing a false pass.

## Remaining evidence

Native Windows and macOS runs are pending. The CI matrix covers all three operating systems and all three Python versions. A virtual port cannot establish electrical behavior, installed-stove timing, actuator response or recovery after real power loss. High-level physical writes stay disabled. The 2.02 calculator and 14 Checkout decisions remain unpaired. Its continuous emulated readback is unresolved. The 2.06 Fuel B thermostat field stays read-only, and the convection display units remain unconfirmed.

## Evidence tables

- [Method coverage](Method-coverage.csv) and [totals](Coverage.txt) count entry
  points and statements in the audited definitions. Line numbers belong to
  this snapshot. Reaching a function once does not cover every branch.
- [Recording inventory](Captures.csv) and [replay totals](Capture-checks.txt)
  give repository-relative paths, identity, malformed records and complete
  backup matches. A blank profile means there was insufficient identity evidence.
- [Field sweep](Field-checks.txt), [calculator check](Calculator-checks.txt)
  and [PIC emulation](PIC-checks.txt) cover distinct levels of settings testing.
  Use [the calculator study](../../reverse-engineering/calculator-validation.md)
  for details of the independent reference.
- The [review history](../README.md) links earlier profile and control results.
  Use [the current verification guide](../../api/verification.md) for commands
  that exercise the present checkout.
