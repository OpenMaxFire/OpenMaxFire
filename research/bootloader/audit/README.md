# OpenMaxFire bootloader audit
## Offline evidence for the MaxFire 110/115

Start with the eight-page PDF. The recommendation is to continue offline development and preserve the original chip. This kit contains no installable firmware, PICkit readback, raw serial transcript or live updater. It includes scripts for an existing, complete OpenMaxFire development checkout. No test sends data to a device.

### What to look at

| Files | Purpose |
| --- | --- |
| session-counts.json | Aggregate of the archived sessions. E3 means an attempted transmission. Only E7 proves receipt of a checksum-accepted packet. All ten final E4 replies accompanied no-write handoffs. |
| stock_trials.py and stock-results.json | Simulate five adjacent, forward stock updates using the corrected encoder. Every source is matched to the project index. Compare all program and EEPROM locations, then check application entry. |
| verified.json and regression.txt | Rebuild of the existing v1, seven Python tests of complete targets, C interpreter matrix and interruption checks, and the separate 35-test baseline suite. The rebuild report matched firmware/openmaxfire/verification.json byte for byte. |
| recovery_trials.py and status-study.json | Exercise an incomplete backup, same-application conversion on both base images, interrupted transfers, identification after missing terminal replies, and an isolated assembly study. The status probe records the terminal reply but queries state as a client would if it missed that reply. |
| study_sweep.py and study-verified.json | Rerun the Python and C verification matrix against the temporary study. The test harness expects 52 hex only for recovery and retains 49 hex for a valid application. |
| study_faults.py and study-faults.txt | Rerun seven blank-image fault and timing tests on the temporary study. These tests always expect a recovery reply because none completes an application. |
| format_trials.py and format-results.json | Use the archived pre-calibration data. Compare the application's required format (CR08) with the byte actually stored (AR02). The normal matrix uses synthetic, already-matched EEPROM. |
| adc_handoff.py and adc-results.txt | Compare the first analog converter register writes in three otherwise matched 2.71 starts. Initial general-purpose memory is zero in this experiment. Actual power-up RAM is unspecified. |
| timing.py and timing-results.txt | Estimate the v1 startup window with a nominal 10 MHz clock. Wire-time lower bounds use ten bits per byte at 9,600 baud and exclude all write and host delays. |
| checkout-inputs.sha256 and SHA256SUMS | Fingerprint selected checkout inputs separately from this evidence package. |

### Interpretation

The 49 program comparisons include both directions and identical-version replays across seven layouts. Only two layouts are full original reads. The remaining five reconstruct words inherited across sparse vendor downloads. Success does not qualify a downgrade or a settings migration. The C interpreter stops at entry. The Python fixture supplies Off on 2.02 after handoff to work around an unmodeled CCP1 event.

The comparison simulates a reset after 64 accepted stock blocks or 256 accepted OpenMaxFire rows. Both cover 1,024 logical words. The experiment observes application entry or continued recovery. It does not run the interrupted stock application past entry. The broader sweep restarts a second interpreter after each completed application row. It cannot model voltage collapse during the programming pulse.

The temporary study is disposable. It changes the identification response in recovery, clears three RAM bytes at handoff and shortens two loops and an address setup. It uses a test-only decoder. There is no version negotiation or hardware qualification. The regular checkout remains unchanged. A valid status identifies a bootable image under the loader's CRC check. It does not identify which image is present. A lost final reply still requires the PC to verify the running application and settings.

### Reproduce on Linux

Use the full development checkout from this audit, including the v1 prototype, emulator tools, preserved firmware corpus, derived images and archived sessions. A public checkout alone may lack these inputs. The recorded environment used Python 3.12.14, gpasm 1.5.2 and GCC 14.2.0 with a C99 compiler called cc. Keep Python assertions enabled. Run each command from the checkout root with the scripts together in their extracted directory. Replace the example path with the actual absolute directory.

```sh
export AUDIT=/absolute/path/to/extracted/evidence
export PYTHONPATH=src:.
export PYTHONDONTWRITEBYTECODE=1
(cd "$AUDIT" && sha256sum -c SHA256SUMS)
sha256sum -c "$AUDIT/checkout-inputs.sha256"
OUT=$(mktemp -d)
python -m tools.verify_omf_loader --rebuild --engine both --jobs 3 --report "$OUT/verified.json"
cmp "$OUT/verified.json" "$AUDIT/verified.json"
python -m unittest tests.test_omf_images tests.test_omf_loader tests.test_omf_protocol tests.test_omf_timing tests.test_pic14_flash tests.test_preservation tests.test_stock_bootloader -v
python "$AUDIT/stock_trials.py" > "$OUT/stock-results.json"
python "$AUDIT/recovery_trials.py" > "$OUT/status-study.json"
python "$AUDIT/study_sweep.py" > "$OUT/study-verified.json"
python "$AUDIT/study_faults.py" > "$OUT/study-faults.txt"
python "$AUDIT/format_trials.py" > "$OUT/format-results.json"
python "$AUDIT/adc_handoff.py" > "$OUT/adc-results.txt"
python "$AUDIT/timing.py" > "$OUT/timing-results.txt"
for f in stock-results.json status-study.json study-verified.json format-results.json adc-results.txt timing-results.txt
do
    cmp "$OUT/$f" "$AUDIT/$f"
done
python tools/analyze_flash_sessions.py --repo-root . > "$OUT/sessions.json"
```

The last command generates a detailed local file that includes historical paths and records. The evidence kit retains only counts. Compare the scope session count, number of logs, protocol counts, E3 byte order, backup count and number of distinct EEPROM digests. Wall-clock test runtimes can vary. The assembler study creates temporary inputs and a partial build in a disposable directory. It never creates a complete programmable image.

### Reference material in the checkout

- firmware/openmaxfire/README.md
- docs/reverse-engineering/physical-flash-session-forensics.md
- docs/guides/pickit3-firmware-preservation.md
- docs/guides/pickit3-emergency-recovery.md
- docs/guides/j3-flasher-qualification.md
- docs/hardware/j3-loader-entry-fixture.md

The stock hardware qualification plan requires three independent complete programmer reads, including three reads after programming each spare. The two-file test demonstrates a weakness in the comparison function. It does not replace that qualification plan. The physical testing gate remains closed.
