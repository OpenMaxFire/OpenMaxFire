# Original BixCheck comparison at 790f559

Start with [the five-page audit](OpenMaxFire-audit.pdf), then use [the workbook](OpenMaxFire-BixCheck-audit.xlsx) to filter by version, status and next test. The CSVs contain the same detail without formatting. The [subsequent milestones](../README.md) cover the heat-level correction, diagnostics, control, settings and application work.

## Evidence index

- [Connection and identity](Connection-audit.md) covers the protocol, serial behavior, replay tests, fallback profile labels and late replies.
- [Telemetry and alarms](Telemetry-audit.md) covers [94 host display records](Telemetry-fields.csv), physical producer evidence, the two heat levels and sample coherence.
- [Control](Control-audit.md) distinguishes panel operations, selected level, state, physical observations and emulator behavior. Firmware servicing remains deferred.
- [Factory Checkout](Checkout-audit.md) covers [all 45 procedures](Checkout.csv), distinguishing input checks, operator observations and isolated actuator workflows.
- [Configuration](Configuration-audit.md) covers [319 table records](Configuration-fields.csv) including the repeated adjustment fields, settings selectors and identification records.
- [Workflows](Workflows-audit.md) covers logging, file formats, reports, help and application boundaries. The [60 other entries](Other-fields.csv) account for all remaining extracted data-element records.
- [Feature comparisons](Features.csv) and [verification queue](Verification.csv) are a proposed breakdown of work. The list of 53 features groups related operations. It is not a vendor-defined count or completion score.

## Baseline and limitations

The [source snapshot](https://github.com/OpenMaxFire/OpenMaxFire/tree/790f559ac69a4141ee83ef8b9a28e220e04ef336) supplies the code, historical sessions and licensed vendor files. No Windows GUI or physical equipment was used. The three EXEs were examined statically. The PIC runs executed instructions in a limited emulator. The Python simulator tests library behavior. Saved captures document earlier observations. None is a substitute for physically checking an unobserved effect. In particular, no assessed actuator test, calibration change or firmware update is authorized by this report.

A repeat run of `tools/analyze_bixcheck.py` used the three vendor packages in an isolated directory. GNU objdump 2.44 reproduced all 47 generated outputs byte for byte. See [the 47 hashes](vendor-analysis.csv). The existing README and two supplemental 5.5.01 string lists are outside that generator. Extracted artifacts span 149, 160 and 164 data-element rows. There are also 46 Checkout entries per binary with 45 reachable. The two 5.5.x builds share format 07 but differ in available displays and fuel data. Records counted across releases overlap. No audit claim rests on counting functions or strings alone.

The complete [338-test log](offline-suite.txt) uses Linux Python 3.12.14. Smaller test counts in appendices refer to subsets of the same suite. Additional checks were run separately against the candidate. They characterize its behavior and can intentionally fail or produce different outputs after fixes.

## Reproducible checks

The four scripts below capture behavior at the **original** revision. The
current API is different. Running them against a newer checkout can produce
different answers or exceptions. For the historical comparison, keep this
directory accessible and use a separate checkout of the audited revision.
Start from the current repository root on Linux or macOS.

```sh
REVIEW="$PWD/docs/reviews/baseline"
git worktree add --detach ../openmaxfire-790f559 790f559
cd ../openmaxfire-790f559
export PYTHONPATH=src:.
python -B -m unittest discover -s tests -v
python -B "$REVIEW/verify_api.py"
python -B "$REVIEW/heat_levels.py"
python -B "$REVIEW/Telemetry-checks.py"
python -B "$REVIEW/Configuration-checks.py"
```

| Script | Preserved output | Scope |
| --- | --- | --- |
| verify_api.py | [results.txt](results.txt) | EXE fingerprints, five read-only replays, four simulated sessions, Checkout and connection edge cases |
| heat_levels.py | [heat-level-results.txt](heat-level-results.txt) | Independent PIC selection and state inputs, bounded level adjustments, sender slots, 2.02 traffic history |
| Telemetry-checks.py | [telemetry-results.txt](telemetry-results.txt) | Vendor data and assembly checks, longer cooldown replay, field freshness, LED events, trim math |
| Configuration-checks.py | [configuration-results.txt](configuration-results.txt) | Table identity, conversion tests, simulated changes and restoration, historical image checks |

The heat-level script uses selection bytes 00–07. The separate control review also varied 80–87. Both used independent state and selection inputs. Synthetic level pairs are deliberate test cases and give no real-world error frequency. The archived 2.02 trace has no sample separating On and Up. The cleanest evidence there is the Down transition.
