# Cross-platform service tool

This reference is for **maxfirectl**, the lower-level research client.
For everyday controls, simulated Checkout, the native desktop and the
browser dashboard, use the [openmaxfire application](../app/README.md).
Its physical serial connections are read-only. The commands below have
their own safety gates.

The original service-tool foundation was tested offline and observed on
serial 5215's firmware 2.02/data-format 04 controller at
9,600 baud. The preserved captures include remote OFF, ON, UP and DOWN bytes.
These observations do not qualify high-level physical control. Version 0.11
added one exact-identity compatibility policy, fail-closed command preflights,
authenticated J3 planning, passive post-handoff readiness, derived PICkit
composition, and exact-simulator rehearsal/write executors. Failed
2026-08-29/30 physical attempts exposed a byte-order defect and nondeterministic
loader entry. The corrected frame was never sent. The historical physical
bare-FTDI path is retired. A separate experimental command path now exists only
for the target-powered ADuM1201 P0 cable with manual target reset. The
[September bench evidence](../../research/live/2026-09-09-isolated-cable/README.md)
shows ordinary communication, monitoring and EEPROM backup. That session
included no loader traffic.

Firmware work is not part of the generic live-I/O gate below. `flash` remains
offline planning only, while `loader-rehearsal` and `bench-flash` are the named
P0 exception and have their own stronger interlocks. Read both the
[guarded J3 firmware-flashing guide](../guides/safe-j3-firmware-flashing.md)
and the [P0 operating procedure](../guides/manual-reset-j3-flashing.md). There
is no physical J3-recovery override.

`maxfirectl` uses one Python codebase on Windows, Linux, and macOS. The protocol,
identity, backup, and safety logic does not contain OS-specific port assumptions.
Only the serial-device name changes:

| Platform | Typical port | Intended support |
| --- | --- | --- |
| Windows | `COM3` | First-class |
| Linux | `/dev/ttyUSB0` or `/dev/ttyACM0` | First-class |
| macOS | `/dev/cu.usbserial-*` or `/dev/cu.usbmodem-*` | Best effort pending broader host/hardware validation |

The Unix pseudo-terminal virtual lab remains a Linux/macOS development aid. Its
protocol model and tests are importable on Windows, but Windows does not provide
the PTY endpoint used by that optional tool.

## Install from source

Python 3.11 or newer is required.

Linux/macOS:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e .
```

The source installation includes both console entry points. The
[portable application ZIP](../app/README.md) needs Python, bundles pySerial
and omits the separate maxfirectl entry point.

## Cable-only discovery

`ports` enumerates serial devices without opening them and does not require the
live-I/O acknowledgement:

```bash
maxfirectl ports
maxfirectl ports --json
```

Run it before and after attaching only the computer end of the received cable.
The output retains available USB VID/PID, serial number, manufacturer, product,
hardware ID, and physical location. Save both results with photographs of every
cable marking.

## Safety gate

Every generic register/monitor command that opens a serial port requires all
three of:

- an explicit port;
- an explicit baud rate;
- `--i-understand-unverified-io` after the subcommand.

This is deliberate. Opening a serial device can transition DTR/RTS even when
the program never transmits a payload. The `capture` command is receive-only,
but it is **not** an electrically passive substitute for a protected meter or
logic analyzer.

Since the September 9 cable investigation, the transport constructs the serial
object without a port, requests RTS/DTR inactive, then opens the device. This
prevents the library from deliberately leaving the FTDI RTS# reset branch
asserted by default, but it cannot guarantee glitch-free USB or driver behavior.
Keep an unqualified J5-1 reset branch disconnected for monitoring. Traffic logs
record requested states, not measured voltages. See the
[bench evidence and limitations](../../research/live/2026-09-09-isolated-cable/README.md).

Do not use the commands below until the received cable and J3 electrical
interface have been inspected and proven suitable.

The two P0 loader commands do not accept this generic acknowledgement. They
instead require a new session directory, measured J3-3 voltage, cable identity,
the complete cold-bench hardware checklist, and per-reset typed confirmation.
`bench-flash` runs one fresh zero-write rehearsal on the same serial connection.
It checks the raw loader exchange, application return, identity and unchanged
EEPROM before asking for permission to program. No separate `loader-rehearsal`
session is required. If you supply `--qualification`, the tool also checks
that earlier evidence against the current setup. The fresh rehearsal still runs.

## Timestamped traffic capture

This opens the selected serial device, transmits nothing, reads for ten seconds,
and records exact received chunks with UTC and monotonic timestamps:

Windows:

```powershell
maxfirectl --port COM3 --baud 9600 capture `
  --duration 10 --output cable-idle.jsonl `
  --i-understand-unverified-io
```

Linux/macOS:

```bash
maxfirectl --port /dev/ttyUSB0 --baud 9600 capture \
  --duration 10 --output cable-idle.jsonl \
  --i-understand-unverified-io
```

Capture files use schema `openmaxfire.serial-capture.v1`. The first JSON Lines
record contains the OS, Python version, port, baud, timeout, and serial format.
Each following record contains direction, exact hex, printable representation,
byte count, UTC time, and monotonic nanoseconds. Existing files are not replaced
unless `--overwrite` is supplied.

## Read-only identification

`identify` sends only `CR00`, `CR08`, and `CR0B` through `CR0E`, in that order.
It waits 100 ms between requests by default and ignores interleaved telemetry
while waiting for the matching addressed reply. Matching continues until the
transport timeout by default and resynchronizes after a partial opening line;
the live format-04 controller can emit more than 16 frames before a valid reply.

```bash
maxfirectl --port COM3 --baud 9600 \
  --traffic-log identify-traffic.jsonl \
  identify --json --i-understand-unverified-io
```

The known static pairings are:

| Firmware | CR08 | CR0B | CR0C | CR0D | CR0E | Intended baud |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2.02 (live-observed) | `04` | `02` | `02` | `00` | `00` | 9,600 |
| 2.06 | `05` | `02` | `06` | `00` | `21` | 9,600 |
| 2.70 | `07` | `02` | `70` | `00` | `02` | 19,200 |
| 2.71 | `07` | `02` | `71` | `00` | `00` | 19,200 |

An unrecognized combination is reported and then refused rather than forced
into one of these versions. Firmware 2.73 and all other unknown exact
identities include the project contact and URL in the refusal.

## One-byte reads

Controller byte:

```bash
maxfirectl --port COM3 --baud 9600 read 0x02 \
  --unit C --i-understand-unverified-io
```

EEPROM byte:

```bash
maxfirectl --port COM3 --baud 9600 read 0x03 \
  --unit A --i-understand-unverified-io
```

`--unit D` remains available for low-level research with an explicit warning
that host-originated D-space semantics are unresolved.

## Complete EEPROM backup

The backup workflow first runs the read-only identity sequence, then reads every
byte from `AR00` through `ARFF` with the configured inter-request delay:

```bash
maxfirectl --port COM3 --baud 9600 \
  --traffic-log backup-traffic.jsonl \
  backup --output serial-5215-eeprom.json \
  --i-understand-unverified-io
```

The backup uses schema `openmaxfire.eeprom-backup.v1` and contains:

- all 256 bytes individually and as one lossless hex string;
- controller identity and data format;
- decoded serial-number, production-date, and model fields;
- stored and independently calculated BixCheck checksums;
- an explicit controller/EEPROM format comparison;
- connection metadata and the static/live evidence boundary.

Existing backup and traffic files are never silently replaced. `--overwrite`
and `--overwrite-traffic-log` must be supplied separately when replacement is
intentional.

## Continuous read-only monitor

The monitor cycles through CR00-CR0E and retains
every valid interleaved telemetry/status frame observed while it waits for each
matching reply. It never sends `CW`, `AW`, `DW`, or loader bytes. The software
path is covered by unit tests and preserved firmware-2.02 captures; the
continuous polling loop still needs one cold/off live validation.

For serial 5215, a bounded first run is:

```bash
maxfirectl \
  --port /dev/ttyUSB0 \
  --baud 9600 \
  --timeout 1.0 \
  --request-delay 0.50 \
  --traffic-log fw202-monitor-raw.jsonl \
  monitor \
  --cycles 1 \
  --output fw202-monitor-snapshots.jsonl \
  --i-understand-unverified-io
```

After that bounded cycle is reviewed, replace `--cycles 1` with `--duration 60`
for a one-minute run. Omitting both limits runs until Ctrl-C. `--json` emits the
same machine-readable snapshot objects to standard output; otherwise the CLI
prints compact human-readable status lines.

Snapshots preserve all latest CR and T bytes, adjacent telemetry words,
per-frame counts, last-observed time, age, and a configurable stale threshold.
For firmware 2.02/format 04, the exact recovered application proves T0C is the
state-family source and T09 is unrelated RAM 0x2D. The monitor therefore
decodes `operating_state` from T0C while retaining T09 under explicit non-state
raw compatibility fields. Later formats continue to decode their state from
T09.

Format-04 fault indicators are temporal. The monitor accumulates nonzero T08
bits across an eight-second observed-stream window so a snapshot taken while a
physical fault lamp is dark still reports the active light and recognized
factory pattern. Later formats retain BixCheck's T13 Alarm status as raw data;
they do not use the format-04 T08 decoder.

## Offline capture replay

`replay` never opens a serial port and does not require the live-I/O acknowledgement:

```bash
maxfirectl replay \
  research/live/2026-08-22-fw202-format04/captures/\
fw202-identify-ash-drawer-open-long.jsonl \
  --json
```

The replay engine reconstructs frames across arbitrary RX chunk boundaries,
ignores TX events, resynchronizes after malformed/partial opening lines, and
reports parsed-frame, malformed-line, received-byte, and trailing-byte counts.
Use `--output final-snapshot.json` to save the final decoded state without
altering the original capture.

## Most low-level writes remain unvalidated

The generic layer supports A/C/D writes, optional fresh readback, and validated
register transaction plans. The former arbitrary exact-byte raw exchange is
now restricted to one complete A/C/D request with an uninterpreted response
window. State-changing commands require a second
state-change acknowledgement. Remote front-panel writes are now live-validated
on firmware 2.02. A separate, narrow 2.06 checksum repair is recorded in the
[low-level guide](low-level-service-layer.md). Other arbitrary writes remain
unqualified. The read-only
monitor, backup, identify, capture, and replay workflows still never emit a
write. The keyed `CW0FC4` entry request and every known binary loader marker
(`E3`, `E4`, `E5`, `E7`, `E8`, `EA`, `EB`, and `ED`) are blocked from raw and
transaction mode. The client reserves the full `CW0F` reset-register family,
known boundary fragments, and same-stream splits. See
[Low-level service layer](low-level-service-layer.md).

## Cross-platform verification

The [test workflow](../../.github/workflows/cross-platform-tests.yml) runs
the offline suite on Windows, Ubuntu and macOS with Python 3.11, 3.12 and
3.13. The suite
covers request/response parsing, interleaved telemetry,
identity ordering, A-space reads, backup integrity, port normalization, traffic
recording, real-firmware emulation, and loader separation. Live-derived
regressions cover a partial first line, 32 interleaved telemetry frames, and
four preserved format-04 door/drawer/thermostat replay cases. A preserved
flashing-light-8 capture additionally verifies temporal fault retention when
the final instantaneous `T08` sample is zero. Archive integrity is verified
separately on Linux.
