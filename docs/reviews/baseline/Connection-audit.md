# Session, identification and serial protocol audit

> Historical findings at `790f559`. See the [later fixes and verification](../README.md) before interpreting a gap as current.

This compares the Windows programs' application serial paths with the reusable Python library at [790f559](https://github.com/OpenMaxFire/OpenMaxFire/tree/790f559). All probe results came from in-memory simulations or replay. See [verify_api.py](verify_api.py) and [its output](results.txt). Firmware servicing is separate.

## Coverage and intended pairing

| BixCheck | Intended application | Normal serial options | Vendor evidence |
| --- | --- | --- | --- |
| 5.0.21 | 2.06 / 05 | 9,600 | [Port routine](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.0.21/protocol-core.asm#L558-L606), scan at line 647, request builder at 1271 |
| 5.5.00 | 2.70 / 07 | 9,600 and 19,200 | [Port routine](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.5.00/protocol-core.asm#L705-L790), scan at 838, request builder at 1572 |
| 5.5.01 | 2.71 / 07 | 9,600 and 19,200 | [Port routine](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.5.01/protocol-core.asm#L705-L790), scan at 838, request builder at 1572 |

The host's two rates on 5.5.x describe what it can select. The archived 2.70 and 2.71 application profiles specify 19,200. Python also has a separate 2.02/04 profile at 9,600. No matching 2.02 BixCheck executable was recovered. The hardware record concerns a single stove, with controller firmware changed over time. It does not establish equivalent results on Model 110 or other boards.

## Working layers

- [Transport](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/transport.py#L77-L179) enumerates ports, checks options, requests inactive control lines and checks that all bytes were accepted by the driver. Enumeration is passive. Detection opens a port and issues read requests. A driver can change control lines on open. Verify port ownership, cancellation and reopening separately on each host and cable.
- [Discovery](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/discovery.py#L100-L187) distinguishes an exact match, unsupported reply and no response. The individual attempt records retain error type and details. A no-response summary may include port or setup errors, so display the cause. In the in-memory test, automatic connection opened two handles sequentially at 9,600 and three at 19,200 including the failed rate probe. Discovery closes its test client and the owning session identifies a second time. A session's audit does not include the earlier probe. Verify USB reconnect and wrong-baud behavior separately.
- [Identity](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/client.py#L327-L372) uses CR00, CR08 and CR0B–CR0E. Exact profile selection checks the probe, format and all four version bytes. 2.73 and unknown combinations receive explicit unsupported decisions. A successful identity does not imply every service is available. Serial, date and model are stored in the EEPROM image. Preserve these separately from physical nameplate information.
- [Framing](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/protocol.py#L137-L260) handles uppercase read/write requests, incoming mixed-case hex digits, CR/LF, leading control bytes, addressed A/C/D lines, T values and `M/I` status. [The client](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/client.py#L255-L325) matches the read operation, address and unit, tolerating a partial opening line and other messages. The raw exchange is intentionally constrained to known grammar. Transactions offer ordered operations and optional byte comparisons. Command and status registers can have different meanings despite sharing an address.
- [ControllerSession](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/session.py#L121-L315) owns the client and connects monitoring, configuration reads and service functions. Only the polling path explicitly forwards interleaved frames to its MonitorState. Reads during discovery, configuration and one-off register calls can consume unsolicited telemetry without updating that state. An audit can still retain the bytes. Centralize incoming observation dispatch before promising uninterrupted monitoring.

## Replayed evidence

The read-only replay fixture required every outgoing request to exactly equal the next request in a saved capture and returned only the bytes associated with that request. It checked that each capture was consumed completely. The two monitor runs used MaxFireClient with a monitor callback. The backups used ControllerSession with a capture transport. This tests parsing and alignment, without modeling USB or serial timing.

| Historical capture under research/live | Compared result |
| --- | --- |
| 2026-08-30-fw202-compatibility/captures/cold-off-baseline-traffic.jsonl | 120 matched C-register reads, 92 interleaved telemetry frames, 2.02/04 |
| 2026-09-09-isolated-cable/initial-monitor-traffic.jsonl | 150 matched reads and 110 telemetry frames, 2.06/05 |
| 2026-08-30-fw202-compatibility/captures/baseline-backup-traffic.jsonl | Six identity requests plus 256 EEPROM reads reproduced the archived valid 2.02 backup |
| 2026-09-09-isolated-cable/eeprom-01-traffic.jsonl and eeprom-02-traffic.jsonl | Each 262-request sequence reproduced its archived valid 2.06 backup. Both images match. |

Together those are 1,056 matched requests across five files. All were previously captured from OpenMaxFire. No equivalent paired BixCheck and OpenMaxFire recordings were available for timing comparisons. See the separate telemetry appendix for the longer cooldown replay.

## Findings and regression criteria

1. **Provisional identity leaks into the display.** With only CR08=07, [MonitorState](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/monitor.py#L175-L201) chooses a representative profile for decoding. Both firmware version and profile key then read 2.71, even after a lone minor-version read says 70. The complete 2.70 identity corrects it. Retain layout inference with a separate confidence marker. Leave firmware identity unknown until complete, and test conflicting or changing identities. Normal session construction still checks exact identity.
2. **Read silence and an overall deadline are different.** A register read can consume an unlimited number of nonmatching frames by default. The in-memory probe accepted 512 unrelated lines before the matching response. The optional explicit frame limit stopped the same fixture. A per-read timeout may never occur under a continuous stream. Add an overall deadline and test cancellation, quiet gaps, late matches and high telemetry rates. Preserve the ability to receive many legitimate frames.
3. **A late answer can look fresh.** After a simulated timeout, a response from the earlier read of the same address followed by a different response satisfies the next query with the first value. The protocol lacks a transaction identifier. Bound resynchronization after loss and require consistent post-action observations before reporting a verified outcome. This is an ambiguity illustrated with synthetic data.
4. **Capability labels need context.** [Profiles](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/profiles.py#L204-L289) treat 2.06 reads as experimental and describe offline evidence despite the later physical reads. Retain conservative permissions. Update provenance at function level. Distinguish evidence, profile recognition, authorized execution and simulator availability.
5. **A single Boolean cannot describe a session.** Preserve the exact profile, source, port, transport errors, current state of each requested operation and observation times. Reconnects should start a new sample history. Verify against additional controllers at both application rates on Windows, Linux and macOS. This audit used Linux only.
