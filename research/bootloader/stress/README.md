# OpenMaxFire bootloader stress tests

Start with the five-page PDF. The CSV gives the source, destination and outcome for each build. No firmware, PICkit exports or installable images are included. The test code runs on an existing local checkout with the preserved inputs. It never opens a serial port or connects to a programmer.

## Reading the results

- **Initial install** in install/ replaces the resident code and validity record in memory. The external-programming fault models are deliberately separate from normal updates. See install/README.md, including the inconclusive partial loader tests.
- **Interruptions** in matrix/ replay every direction on all seven layouts on both builds. A second emulator checks cold recovery after each complete data row, including the last before commit. Twelve checkpoints per pairing and build also get complete replays, all program words compared, immediate handoff and a second cold start. The trace digest hashes intermediate simulated flash states in order as native little-endian 16-bit words. The digest enables run comparison without distributing the underlying firmware.
- **Custom and damaged files** in custom/ exercise the stock file validator, generic parser, host layout checks and simulated device separately. See custom/README.md. Its AUDIT directory is support/ in this archive.
- **Writes** in other/write-results.json cover transient and persistent physical write models, an ignored final response and flash transitions within selected first, interior, last and commit requests. Each transition was replayed up to the instruction where program memory changes. No reset within an individual electrical pulse was modeled.
- **Link** in other/link-results.json covers malformed requests, dropped acknowledgments, duplicate rows, repeated aborts and cold starts with varying initial RAM. The C interpreter uses a queue, without physical cable or baud timing. The phase named hello allows the valid-image scan to finish before sending a packet. Counting includes deliberate truncations down to zero bytes. Repetition and fault cases are tests, not statistically independent failure-rate samples.
- **Post-write damage** in other/damage-results.json covers incorrect markers, stale application checksums, changed words after a successful install and mixed partial data with a cleared marker. Each damaged state had to stay in recovery and answer without writing.
- **Cross-check** in other/handoff-results.json transfers an image, cuts it off, fully recovers it in C and cold boots the recovered memory in Python. The Python test supplies the original EEPROM separately from an archived source. It checks status, firmware identity and the actual stored format. In two controls the format matched. Twelve cases intentionally retained an incompatible format. A return to application entry is not a safe-to-operate verdict.
- **Regression** in other/regression.txt records the 35 baseline tests run separately.

V1 is the existing 376-instruction resident build. The 375-instruction study derives from it using support/recovery_trials.py. It reports recovery distinctly and clears shared memory on exit. Both have eight reserved words for the validity record and startup. No production code was changed. Only the study's test decoder expects the alternate recovery response. The two prior audit helpers live in support/ and do not need to be run separately.

The C model reports a fault for attempted writes into reset or resident code. Every normal matrix case completed without such a fault. This is an assertion in the interpreter, not proof of a physical lock against arbitrary application code. The custom examples are harmless RAM-only programs. Nothing tests arbitrary application self-programming. Only four tiny test programs execute past entry in C. Python uses an Off-state fixture after the 2.02 handoff. No tests certify a running stove or actual brownout behavior.

## Reproduce

Use the full development checkout containing the same bootloader prototype, corpus, session fixtures, emulator and tests. Check the input hashes before comparing results. Tests used Linux x86-64, Python 3.12.14, gpasm 1.5.2 and a C99 compiler named cc. Keep Python assertions enabled. With the extracted package in STRESS, run these commands from the OpenMaxFire checkout. The suite creates a disposable copy of its scripts for regeneration and leaves the archived evidence intact.

```sh
set -eu
export STRESS=/absolute/path/to/extracted/package
(cd "$STRESS" && sha256sum -c SHA256SUMS)
sha256sum -c "$STRESS/checkout-inputs.sha256"
RUN=$(mktemp -d)
cp -R "$STRESS"/{lablib.py,support,install,matrix,custom,other} "$RUN/"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="src:.:$RUN:$RUN/support"
python "$RUN/install/install.py" > "$RUN/install/install.json"
python "$RUN/install/install_interruptions.py" > "$RUN/install/install-interruptions.json"
python "$RUN/install/resident_integrity.py" > "$RUN/install/resident-integrity.json"
python "$RUN/custom/custom.py" > "$RUN/custom/results.json"
python "$RUN/matrix/test_matrix.py" 4
python "$RUN/other/test_writes.py"
python "$RUN/other/test_link.py"
python "$RUN/other/test_damage.py"
python "$RUN/other/test_handoff.py"
for folder in matrix other install custom
do
    for f in "$STRESS/$folder"/*.json
    do
        cmp "$f" "$RUN/$folder/$(basename "$f")"
    done
done
python -m unittest tests.test_omf_images tests.test_omf_loader tests.test_omf_protocol tests.test_omf_timing tests.test_pic14_flash tests.test_preservation tests.test_stock_bootloader -v
```

The example uses Bash. Results are deterministic for these inputs, with wall-clock times excluded. Full assembly and execution checks require the complete project, including the uncommitted v1 prototype and archived layouts.
