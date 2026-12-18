# J3 write test on a disposable spare

**This is a real, destructive write when run with a serial port. The spare
will no longer start the stove application.** Use it only to answer one
question on a cold, isolated MaxFire 110/115 bench with all loads removed.
Will this loader accept a write, and does an independent readback
confirm the intended change?

> **Stove modifications are at your own risk.** To the extent permitted by law,
> OpenMaxFire is not responsible or liable for malfunctions, a bricked controller,
> stove damage, fire, injury or property damage caused by tampering or
> modifications. [Safety guidance](../../SAFETY.md).
>
> [Report unsupported firmware by email or GitHub issue](../../SUPPORT.md#report-unsupported-firmware).

For a firmware update, use the separate [stock application
procedure](manual-reset-j3-flashing.md). A successful idle test does not
make the spare eligible for use in an appliance.

## Choose the operation

| Goal | Tool | What happens |
| --- | --- | --- |
| Check entry and return without writing | `maxfirectl loader-rehearsal` | Exits the stock loader and checks the running application |
| Install a supported factory update | `maxfirectl bench-flash` | Checks the application, saves its data, rehearses once in this session and requests separate write confirmation |
| Test one stock write on a disposable chip | `tools.bench_write_test --loader stock` | Replaces the four relocated startup words with a loop. It leaves the application body in place but unreachable on normal boot |
| Test a full stock transfer | `tools.bench_write_test --loader stock --full` | Installs the idle loop first, then overwrites the rest of the application with a test pattern. All 7,808 application words are covered in 489 blocks |
| Test OMF-BL v1.0 on a disposable chip | `tools.bench_write_test --loader omf1` | Replaces the entire logical application with a fixed idle image and commits its CRC. OMF-BL v1.0 cannot commit one test row alone |

The idle tests need **no rehearsal, prior qualification file, working
application, recognized application version or calibration data**. They
accept no arbitrary firmware, raw command or target address. They never
install a bootloader. Select the known installed loader. A blank PIC, an
unknown loader and the MaxFire 120/UBB PIC18 are outside this protocol.
The short loader replies cannot authenticate the chip, board or firmware.

## Scope of permission for a local test

When the operator designates any spare as expendable and requests a real
test, select a labeled spare and record which one is in the fixture.
There is no required count of spares, successful runs or recovery attempts.
A stock test defaults to one startup row. Choose `--full` for a sustained
transfer. Either can be the first test. OMF-BL v1.0 always writes the entire
application. This consent does not extend to the original chip or to
running the stove. Confirm the physical setup and protocol for this session.

## Check the bench before opening a port

- Identify one physically labeled expendable PIC16F877A. Never use the
  original preservation chip. The software cannot identify a physical label.
- Use a cold, isolated, load-free bench with a safely powered controller.
  Disconnect igniters, motors, heaters, fans and all other actuator loads.
  Do not use an installed stove or a board connected to mains for this test.
- Use the [isolated manual-reset J3 setup](manual-reset-j3-flashing.md#1-cable-required-by-this-guide).
  No J5 or programmer connection during J3 use. Keep the FTDI control wires
  disconnected. J3-3 supplies the target side of the isolator. Never feed
  power into the controller through J3. A voltage reading alone cannot prove
  isolation or electrical suitability.
- If the chip contents matter, stop. The test performs no backup and offers
  no rollback. For independent proof, save a complete before-read with the
  chip removed and a [separate programmer](pickit3-firmware-preservation.md).
  Capture the after-read the same way. Never clear code protection to read it.

## Run from a current source checkout

Use Python 3.11+ with the package installed. On a local checkout, update
the source and reinstall with `python -m pip install -e .` if needed.
The portable app does not include this tool. Review the options offline.

```sh
python -m tools.bench_write_test --help
```

The following is a template for a **physical stock write**. Replace the
placeholders with the actual port, spare label, new session directory and
fresh voltage measurement. Add `--full` for a full stock test. For a
spare already running OMF-BL v1.0, select
`omf1` only if overwriting the entire application is intended.

```text
python -m tools.bench_write_test --loader stock --port PORT --spare-id LABEL --session-dir NEW_DIRECTORY --j3-pin3-voltage MEASURED_VOLTS --confirm-isolated-load-free-bench
```

The operator confirms the label, loader and destructive effect at the
terminal before releasing manual reset. A matching response starts the
write immediately. No second loader entry is needed. Only silent identify
probes repeat. Buffered input, a wrong reply or a failed write stops the
session. No automatic retries of programming commands are made.

## Understand the result

- `traffic.jsonl` records byte traffic. A TX entry records intent and does
  not prove delivery.
- `result.json` starts in `before_write`. A stop before programming is
  `no_write`. Before the first destructive frame, the tool persists
  `restore_required`. Treat an interrupted or uncertain write as incomplete.
- `acknowledged_restore_required` means the loader replied as expected.
  Stock must return both E7 and E4 for each block and E4 for exit. OMF-BL v1.0 must
  confirm every next address and return DONE. The idle loop produces no
  normal stove telemetry. The spare remains out of service.
- Run the independent comparison offline. Use the same loader selection
  and include `--full` only if you used it for the stock write.

```sh
python -m tools.verify_bench_readback --loader stock --before before.hex --after after.hex
```

This checks the resident loader and reset vector, expected program words,
EEPROM, configuration and IDs. An unchanged dump is inconclusive. A correct
readback confirms the expected memory change. The spare still cannot run
the stove application.
To reuse the chip, restore a known-good complete image externally and verify
it independently. Keep the diagnostic spare labeled and out of any stove.

## What was tested

Run `python -m tools.verify_bench_write_emulator` without a serial device.
The instruction emulator tested one relocated row and a full transfer
of 1,952 rows separately on both stock 2.02 and 2.06. It also exercised
1,954 row commits on OMF-BL v1.0 including its validity record. Each
test matched all 8,192 expected program words, preserved all 256
EEPROM bytes, entered the idle loop after handoff and cold reset, and
answered identification on a subsequent reset. Physical timing, outputs
and power behavior are unverified.
