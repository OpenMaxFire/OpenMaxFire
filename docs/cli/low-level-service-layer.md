# Low-level service layer

The `maxfirectl` syntax here applies to the research client. For basic
controls, read-only diagnostics and simulator workflows, see the
[openmaxfire application](../app/README.md).

The [API roadmap](../api/README.md) describes the services behind the
command line, native Tk desktop and browser. Generic writes remain
research primitives. The four remote-button bytes and one narrowly scoped
2.06 checksum-repair command have physical evidence. Arbitrary A/C/D writes
remain unqualified. Generic firmware-loader access stays blocked.
The stock P0 manual-reset experiment has its own cold-bench qualification
plan.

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
| Firmware-loader state machine | `flashing` plus fixture-specific `manual_flash` | `flash --plan-only`, `loader-rehearsal`, `bench-flash` | Generic/raw loader bytes stay blocked. The P0 workflow retains one serial handle and requires manual reset. Each `bench-flash` session verifies one fresh rehearsal before arming. The rehearsal cannot send `E3`. Optional prior evidence cannot replace that check. |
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

The application uses shared services for these workflows. The evidence
for each operation depends on the profile and connection type.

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
4. Verify the [configuration workflow](../api/configuration.md) on recoverable
   hardware, including persistence, restoration and interruption handling.
5. Qualify each physical output and cleanup independently of the
   [simulated Checkout reports](../api/checkout.md).
6. Keep the authenticated loader planner, exact-type simulator, and named P0
   manual-reset workflow separate from normal register traffic.
7. Validate the [P0 bench workflow](../guides/manual-reset-j3-flashing.md)
   on a recoverable spare, including its fresh zero-write rehearsal, a
   complete transfer and independent whole-chip PICkit readback. A successful
   bench update alone cannot establish production readiness.

The generic layer therefore closes the software-mechanics gap for register
traffic. It does not close the protocol-meaning, physical-safety, or firmware-
recovery gaps.
