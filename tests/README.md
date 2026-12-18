# Test suite

Browser tests need permission to bind a temporary localhost port.
Native tests need Tk and an available display. Set `OPENMAXFIRE_TK_TESTS=1`
to include the optional desktop log tests. Check skips before claiming
coverage. The [long bootloader sweeps](../research/bootloader/README.md)
are separate from ordinary unit tests.

The suite is intentionally split by responsibility while remaining runnable
with the standard library's `unittest` discovery after the editable install
described in the root README. From an otherwise uninstalled source checkout,
set `PYTHONPATH=src` explicitly:

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

| Group | Files | Purpose |
| --- | --- | --- |
| Service app | `test_app_*.py`, `test_desktop*.py` | Terminal, browser loopback, desktop, controls, settings, telemetry, files and diagnostics |
| Bootloader experiments | `test_omf_*.py`, `test_stock_bootloader.py`, `test_pic14_flash.py` | Images, frame checks, recovery, timing and flash semantics |
| Protocol and transport | `test_protocol.py`, `test_transport.py`, `test_runtime_safety.py`, `test_client.py`, `test_transactions.py` | Exact bytes, full-write enforcement, exclusive handles, durable recording, sleep/termination guards, parsing, timeouts, matching, and generic A/C/D behavior |
| Controller API | `test_profiles.py`, `test_compatibility.py`, `test_discovery.py`, `test_models.py`, `test_monitor.py`, `test_session.py`, `test_errors.py` | Exact profiles and compatibility decisions, detection, typed state, replay, owned sessions, and the public error taxonomy |
| Service domains | `test_control.py`, `test_configuration.py`, `test_checkout.py`, `test_services.py`, `test_backup.py` | Plans, interlocks, workflows, cleanup, backups, and structured results |
| Disposable spare diagnostic | `test_bench_write_test.py`, `test_bench_readback.py` | Scripted J3 handshakes, aborts, fixed idle programs and whole-chip comparisons. No real device access. |
| Firmware laboratory | `test_firmware.py`, `test_firmware_catalog.py`, `test_loader.py`, `test_flashing.py`, `test_manual_flash.py`, `test_flash_audit_safety.py`, `test_preservation.py`, `test_pickit_composition.py`, `test_pickit_recovery_builder.py`, `test_simulator.py`, `test_offline_flash_tool.py` | Intel HEX, preserved corpus, loader rows/replies/retries/handoff, exact rescue authentication, manual-reset zero-write isolation, fresh in-session evidence revalidation and optional prior-log checks, complete 2.02→2.06 and current 2.06→2.70 one-handle prototype simulations, recovery-state lifecycle, audit failures, dump authentication, deterministic PICkit composition, and serial-free simulation |
| Deterministic analysis | `test_bixcheck_analysis.py`, `test_firmware_pipeline.py`, `test_pic14_emulator.py`, `test_flash_session_analyzer.py` | Reproducible executable/firmware analysis, PIC14 emulation, and raw-session forensic counts |
| Live-validation harness | `test_live_validation_tool.py` | Offline workflow, evidence files, conservative expectations, and overwrite refusal |
| CLI adapter | `test_cli.py`, `test_cli_flash_safety_lock.py` | Presentation-layer argument, compatibility, and physical-loader safety gates without redefining controller semantics |
| Repository hygiene and evidence | `test_repository_hygiene.py`, `test_isolated_cable_evidence.py` | Complete worktree structure, parseability, privacy paths, links, package versioning, archive hashes, and the immutable September 9 cable evidence manifest |

The cross-platform workflow requires Python 3.11 and 3.13 results under Linux
and Windows and runs macOS as a best-effort compatibility check. Tests that
require the preserved firmware corpus run when those artifacts are present in
the checkout.
