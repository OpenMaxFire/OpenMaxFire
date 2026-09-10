# Low-level service layer

Snapshot date: 2026-09-10

This is the CLI-facing guide to the register-level service primitives. The
authoritative separation of the reusable Python package from the CLI, future
GUI, and Home Assistant clients is defined in the
[Python API roadmap](../api/README.md).

OpenMaxFire 0.11 retains the register-level foundation beneath Monitor,
Checkout, configuration, and future GUI workflows. Generic writes remain
research primitives: the four remote-button bytes and one narrowly scoped 2.06
checksum-repair command have physical evidence, but arbitrary A/C/D writes
remain unqualified. Generic firmware-loader access is blocked; the only
physical-loader candidate is the separately documented P0 manual-reset
cold-bench workflow.

## Capability boundary

| Primitive | Python API | CLI | Evidence and boundary |
| --- | --- | --- | --- |
| A/C/D read | `query_register()` | `read --unit A/C/D` | C and A reads live-validated; D framing static only |
| Send-only A/C/D read | `read_register()` | — | Offline-tested transport primitive |
| Send-only A/C/D write | `write_register()` | `write --unit A/C/D` | Offline-tested; transmission is never reported as success |
| Write plus fresh readback | `write_register_verified()` | `write --verify` | Offline-tested; verifies only the addressed byte |
| Exact-request exchange | `exchange_raw()` | `raw` | Outgoing bytes must be one complete A/C/D request; response is uninterpreted |
| Ordered register plan | `execute_transaction()` | `transaction` | Validated, fail-fast, optional per-write readback |
| Controller/EEPROM backup | `identify()` / `read_eeprom()` | `backup` | Live-validated read-only workflow |
| Firmware-loader state machine | `flashing` plus fixture-specific `manual_flash` | `flash --plan-only`, `loader-rehearsal`, `bench-flash` | Generic/raw loader bytes stay blocked. The P0 command retains one handle, requires manual reset, makes rehearsal structurally incapable of `E3`, and requires an intact 100-cycle evidence corpus before the prototype writer can arm |
| PIC program-memory dump | — | — | No J3 read command has been discovered |

The same serial transport can carry all currently known BixCheck traffic, but
the ASCII register protocol and the firmware loader are different state
machines. A generic byte sender is not a safe substitute for a downloader.

## Generic register reads

All three reconstructed addressed units can be selected:

```bash
maxfirectl \
  --port /dev/ttyUSB0 \
  --baud 9600 \
  read 0x02 \
  --unit C \
  --i-understand-unverified-io
```

Use `--unit A` for internal EEPROM and `--unit D` only for research. Host-side
D-space meanings remain unresolved even though the framing is implemented.

## Generic register writes

The live command requires both acknowledgement flags:

```bash
maxfirectl \
  --port /dev/ttyUSB0 \
  --baud 9600 \
  write 0x6B 0x40 \
  --unit A \
  --verify \
  --settle-delay 0.10 \
  --i-understand-unverified-io \
  --i-understand-this-can-change-stove-state
```

Without `--verify`, the tool reports only that the six request bytes were
transmitted. With `--verify`, it sends a fresh read request for the same unit
and address and compares the returned byte. The response matcher requires an
actual `R` frame, so a possible `W` echo cannot be mistaken for readback.

Matching readback proves only that one byte reads as requested. It does not
prove that a motor moved, an igniter energized, a calibration is safe, or a
command-style C register produced the intended physical action.

## Exact-request exchange

Raw mode appends no terminator and assigns no meaning to received bytes, but
the outgoing payload must decode as exactly one complete A/C/D register
request. Arbitrary and fragmented byte streams are disabled:

```bash
maxfirectl \
  --port /dev/ttyUSB0 \
  --baud 9600 \
  raw --hex "43 52 30 30" \
  --read-for 1.0 \
  --json \
  --i-understand-unverified-io \
  --i-understand-this-can-change-stove-state
```

`--ascii CR00` produces the same four transmitted bytes. The keyed `CW0FC4`
entry request and every known binary loader marker (`E3`, `E4`, `E5`, `E7`,
`E8`, `EA`, `EB`, and `ED`) are refused before the serial port is opened. The
guard reserves the complete `CW0F` reset-register family and known boundary
fragments as well as catching same-stream splits, blocking complete and common
split attempts through ordinary calls. They belong only in the dedicated loader
implementation with exact image/wire authentication, expected
acknowledgements, bounded retries, recovery, and post-flash verification.
These public API/CLI checks close the generic command path across separate
client/CLI invocations. Arbitrary Python code that deliberately calls
`Transport.write()` directly is outside the public API safety boundary.

## Transaction plans

Transactions make multi-step research reproducible without embedding serial
logic in shell scripts. A plan contains only `read`, `write`, and `delay`
operations:

```json
{
  "schema": "openmaxfire.transaction.v1",
  "description": "example offline plan",
  "operations": [
    {"op": "read", "unit": "C", "address": "0x02"},
    {"op": "delay", "seconds": 0.25},
    {
      "op": "write",
      "unit": "A",
      "address": "0x6B",
      "value": "0x40",
      "verify": true,
      "settle_delay": 0.10
    }
  ]
}
```

Validate and canonicalize a plan without opening a serial port:

```bash
maxfirectl transaction examples/read-only-register-plan.json --dry-run
```

Live execution requires `--port`, `--baud`, and the normal live-I/O
acknowledgement. A plan containing a write additionally requires
`--i-understand-this-can-change-stove-state`. Execution stops immediately when
a requested readback does not match. `CW0FC4` is rejected during plan loading.
Exact TX/RX traffic can be preserved with the global `--traffic-log` option.

## What this enables

Once the remaining register meanings and safe sequences are verified, the
high-level features can all call this layer rather than implementing their own
serial behavior:

- Monitor and diagnostics: named reads and telemetry subscriptions.
- Normal control: guarded commands followed by state readback.
- Configuration: diff, backup, ordered writes, checksum, and full verification.
- Checkout: bounded test transactions with operator confirmation and automatic
  actuator-off cleanup.
- GUI: the same API and transaction receipts presented as buttons and reports.

## Work still required

1. Live-validate one deliberately selected, reversible write on suitable
   hardware and preserve its complete traffic/readback record.
2. Determine which C writes are readable state, command latches, timed actions,
   or actuator controls; same-address readback is not universally meaningful.
3. Resolve D-space host semantics and remaining format-04 telemetry fields.
4. Build EEPROM diff/restore above transactions with controller/data-format
   compatibility, checksum ordering, pre-write backup, and final verification.
5. Build Checkout profiles with actuator timeouts, cleanup, interlocks, and
   durable reports.
6. Keep the authenticated loader planner, exact-type simulator, and named P0
   manual-reset workflow separate from normal register traffic.
7. Prove ordinary communication on P0, then run one zero-write rehearsal,
   100/100 consecutive evidence-preserving rehearsals, and one complete
   expendable-target program/PICkit readback. Do not generalize the executor or
   approve production use from that single prototype result.

The generic layer therefore closes the software-mechanics gap for register
traffic. It does not close the protocol-meaning, physical-safety, or firmware-
recovery gaps.
