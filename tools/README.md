# Developer and research tools

These scripts support reproducible analysis and offline testing. User-facing
controller behavior belongs in the `openmaxfire` package and its separate CLI.

| Tool | Purpose | Hardware I/O |
| --- | --- | --- |
| [`bench_write_test.py`](../docs/guides/disposable-spare-write-test.md) | **Destructive** fixed idle program on a labeled spare | Real isolated J3 after operator confirmation |
| `verify_bench_readback.py` | Compare two complete PICkit images with the expected idle test | None |
| `verify_bench_write_emulator.py` | Verify stock and OMF-BL v1.0 idle programs, cold restart and reentry | None |
| `analyze_bixcheck.py` | Deterministically recover symbols, tables, call graphs, and focused assembly from preserved BixCheck executables | None |
| `firmware_pipeline.py` | Extract, authenticate, map, compare, and disassemble preserved PIC16F877A firmware | None |
| `pic14_emulator.py` | Experimental instruction/peripheral harness for controlled execution of all four preserved application generations and the resident loader identify path | None |
| `analyze_bixby_hex.sh` | Legacy convenience wrapper for firmware inspection | None |
| `virtual_serial_lab.py` | Local synthetic serial endpoint and demo | Synthetic only |
| `offline_flash_test.py` | Run a serial-free zero-write rehearsal or complete authenticated firmware transition against the deterministic simulator; the current 2.06→2.70 test case covers all 481 blocks | None; rejects serial-port arguments and cannot construct a physical transport |
| `experimental_read_only_monitor.py` | Historical research monitor retained for comparison; current behavior is in the package/CLI | Serial reads only when explicitly run |
| `live_validation_session.py` | Guided, timestamped controller validation with exact traffic, repeated identities, EEPROM integrity, physical-input correlation, and separately gated remote-control evidence; OFF cleanup requires two distinct post-command T09/T0C samples proving Off/Cooldown | Read-only by default; optional remote buttons require explicit gates |
| `pickit_preservation.py` | Compare repeated PIC16F877A read exports or original/clone readbacks by program, EEPROM, User IDs, configuration, code protection, and SHA-256 | None; parses HEX files only |
| `compose_pickit_image.py` | Apply resident-loader address/remap rules over a complete PICkit base and generate deterministic post-J3/pre-calibration full-chip predictions | None; reads and writes HEX files only |
| `build_pickit_recovery_image.py` | Retired, analysis-only constructor for the unqualified 2.06-program/format-04-data hybrid; emits explicit do-not-program metadata and requires an acknowledgement flag | None; reads/writes HEX files only and cannot access a programmer |
| `analyze_flash_sessions.py` | Deterministic loader-frame counts, E3 byte-order checks, EEPROM hashes, journal/result summaries, and per-log EA timing from preserved flash sessions | None; opens session evidence and firmware references read-only |
| `build_app.py` | [Package a wheel as a portable app](../downloads/README.md) with assets, license notices and example data | None |
| `verify_api.py` | Check the non-flashing workflows and public examples | Simulators, replay and virtual ports only |
| `extract_stock_bootloader.py` | [Compare and preserve the resident stock regions](../docs/reverse-engineering/bootloader.md) | None |
| `verify_omf_loader.py`, `omf_sweep.py`, `omf_fast.c` | [Run the prototype](../firmware/openmaxfire/README.md) in the Python and C interpreters | None |
| `check_repository.py` | Validate worktree text/data structure, Python/TOML syntax, internal links, privacy-sensitive paths, package versioning, and preservation hashes | None |
| `check_wiki.py` | [Validate the Wiki, reproduce the firmware size table and prepare a local publication copy](../docs/wiki-maintenance.md) | None |
| `verify_archive.sh` | Verify preserved and derived archive hashes and inventory | None |

`build_pickit_recovery_image.py` is not a recovery-image generator. Its hybrid
combines 2.06 code with serial 5215's format-04 data even though 2.06 expects
format 05 and vendor calibration/Format. The historical
`Bixby_02060021_PICkit_controller-preserved_recovery.hex` and its original
manifest are superseded forensic artifacts: do not import or program them. For
serial 5215, the conservative recovery source is the exact complete 2.02 image
named and hash-pinned in the emergency-recovery guide.

Run deterministic project regeneration from the repository root:

```bash
python tools/analyze_bixcheck.py --repo-root .
python tools/firmware_pipeline.py project --repo-root .
python tools/pic14_emulator.py project --repo-root .
PYTHONPATH=src python tools/compose_pickit_image.py project --repo-root .
python tools/check_repository.py
bash tools/verify_archive.sh
```

Authenticate three independently exported original-chip reads without opening
a programmer connection:

```bash
PYTHONPATH=src python tools/pickit_preservation.py \
  read-01.hex read-02.hex read-03.hex \
  --output original-read-manifest.json
```

See the [PICkit 3 read-only preservation procedure](../docs/guides/pickit3-firmware-preservation.md)
before handling the original firmware-2.02 chip.

Summarize every preserved rehearsal/loader traffic log without opening a
serial port or changing the evidence:

```bash
python3 tools/analyze_flash_sessions.py --repo-root .
```

The JSON report counts loader records only in their expected direction,
classifies each `E3` payload against the session's hash-matched firmware image,
groups raw 256-byte EEPROM hashes, and reports monotonic `EA` probe gaps for
each log.
