# Custom, incompatible and damaged application experiments

The two simulated loaders made the same decision for each application. Both accepted firmware that could never start the stove software. The strongest example entered a fixed loop at the application entry point. The emulator observed that loop after the initial handoff and after a cold restart. A fresh reset followed by a full resend of the known 2.70 layout restored the exact program and a working handoff. Neither version fell back on its own.

## Results per build

| Experiment | Finding |
| --- | --- |
| Three harmless custom programs | Each assigned a unique value to a RAM byte and entered an idle loop. The interpreter observed both the value and the expected idle address after update and cold reset. |
| Eight other images with a matching CRC | Both builds committed the entry loop, an application truncated and padded to size, an erased body with startup instructions, a wrong release, a different history of the same release, a mixture of releases, an image with a one-word change and a mislabeled 2.71 image. |
| Six transfers with an incorrect final CRC | Both builds rejected all six, stayed in recovery across reset and answered identification. These transfers had valid packet checksums but sent the intended image checksum with different contents. |
| Twelve interruptions of custom images | We reset at 1, 2, 256, 976, 1,951 and 1,952 completed rows in both the first harmless snippet and the looping application. The last of these stops after the final data row and before commit. All twelve remained in recovery. |
| Recovery | We tested 29 full resends of the 5215 history of 2.70 per loader. All 8,192 program words matched after each resend. The loader reached the intended entry immediately and after another cold restart. |

Two custom examples used entry formats accepted by the normal offline codec. The third used another entry point in a synthetic emulator-only exchange. The normal codec rejected this startup. The simulated PIC accepted it. A CRC establishes agreement with the supplied bytes. It cannot establish which version or controller the operator intended.

## Host-side checks

The archived catalog validated only the genuine 2.71 file among 17 test inputs. Ten failed generic parsing. Six parsed but failed authentication against the original catalog, including a modified file with a fresh line checksum. The parser also silently ignored a lone high byte and a record missing its initial colon. Each became an empty program. Treat successful parsing as an intermediate step. Check completeness, target identity and hashes before permitting an update.

Ten malformed logical inputs failed the offline OMF codec. The stock image selector rejected a fictional release (9.99) and a request for 2.02 on the factory 2.06 base. The label “unsupported_but_unchanged_271” in results.json means that a genuine 2.71 image was presented as 2.06. All 17 synthetic image scenarios per loader failed the corresponding claimed 5215 stock identity check. We tested their behavior separately in memory, bypassing the stock selector in the test fixture. The device sees no host file name or release label.

## Scope

Only program memory and a simulated processor were tested. The snippet observations used an instrumented temporary build of the project's C interpreter with an extra stop at the alternative entry address and a 64-step observer for the four tiny examples. All other handoffs stop at application entry. Only those four snippets executed application logic. The test verified no EEPROM behavior, burner operation, timing under physical power loss, or behavior of arbitrary native code after handoff. Its conclusions are limited to these inputs and the modeled instruction set. A physical application that can write its own flash presents risks outside this experiment. The two known 2.70 and 2.71 histories are reconstructed from sparse vendor upgrades.

For a bootable image whose application hangs, the rescue run began with a fresh reset and an immediately queued sender. Physical entry timing is untested. The tests use an in-memory input queue, skip all service hardware, and leave no complete firmware artifacts.

## Reproduction

Use the OpenMaxFire source tree and preserved inputs from the audit, Python 3.12, gpasm 1.5.2, a C99 compiler on Linux and Python assertions enabled. Run from the source root. Include the prior audit directory containing recovery_trials.py and stock_trials.py on the module path. The first script supplies study_source() for the disposable version. The script prints deterministic JSON.

```sh
export PYTHONPATH="src:.:$AUDIT"
export PYTHONDONTWRITEBYTECODE=1
python "$CUSTOM/custom.py" > "$OUT/custom-results.json"
cmp "$OUT/custom-results.json" "$CUSTOM/results.json"
```

Set AUDIT to the directory containing the two helper scripts, CUSTOM to this directory and OUT to a temporary results directory. All test data is synthetic or sourced from the local preserved checkout. The test creates temporary compiler outputs and temporary catalog input copies. No port, programmer or hardware is opened.
