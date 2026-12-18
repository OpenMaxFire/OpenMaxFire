# OpenMaxFire normal control audit

> Historical findings at `790f559`. See the [later fixes and verification](../README.md) before interpreting a gap as current.

[OpenMaxFire 790f559](https://github.com/OpenMaxFire/OpenMaxFire/tree/790f559) · Python 0.11.0 candidate · Offline analysis only

**The biggest gap is how the API reads the selected heat level.** The four button codes match all three BixCheck versions. The Python planner can still propose extra presses because it uses the operating level as the target. High-level physical execution remains blocked.

## Current and selected levels

The [BixCheck manual, page 14](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/preservation/original/manuals/1394047.pdf#page=14) distinguishes operating level from the front-panel setting. All three Windows clients display separate values. The table entries marked C00 are computed displays. Reading CR00 cannot verify a level change.

| Firmware and format | State | Operating level source | Selected level source | Evidence |
| --- | --- | --- | --- | --- |
| 2.02 · 04 | T0C | T0A mirrors the low three bits of T0C | T0B | PIC code and one startup capture with a single up/down sequence. No matching BixCheck release preserved. |
| 2.06 · 05 | T09 | T09 low three bits | T14 low three bits | BixCheck 5.0.21, firmware and emulator. Live 2.06 captures show startup, cooldown and Off. |
| 2.70 · 07 | T09 | T09 low three bits | T14 low three bits | BixCheck 5.5.00, firmware and emulator. No paired physical level changes in this checkout. |
| 2.71 · 07 | T09 | T09 low three bits | T14 low three bits | BixCheck 5.5.01, firmware and emulator. No paired physical level changes in this checkout. |

Add one to each zero-based level code for the 1–8 display. **Interpret the operating level only where the phase supports it.** During startup, the same bits encode a substate. During ramping, distinguish the ramp destination from actual heat output and the selected setting. Preserve raw values, phase, thermostat status and independent sample times. An older value or an absent sample must remain distinguishable from a fresh one.

### A reproducible discrepancy

For a synthetic operating snapshot with `T09=43` and `T14=05`, all three later BixCheck display paths yield current 4 and target 6. [Python](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/models.py#L301-L358) reports 4 and 4, with 6 stored separately as `flag_mode`. Asking for level 6 produces a blocked plan with two UP operations. On 2.02, `T0A=00 T0B=01 T0C=30` yields no selected level in [the current decoder](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/models.py#L383-L399), although the selected code is present during Prefill.

- For each later firmware, the emulator varied RAM `4C=40–47` and `5D=80–87` independently in clones after a 250,000-instruction boot with synthetic EEPROM. [Forced producer calls](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/tools/pic14_emulator.py#L1151-L1215) emitted the expected T09 and T14 in all 384 frames. For **56 of 64 synthetic pairs per firmware**, Python's target differed from the selected value. Planning the already-selected level proposed extra operations in those same cases. This tests independent encoding. It does not estimate how often these combinations occur on a stove.
- A separate test entered each later firmware’s UP/DOWN calculation directly with the eight possible selections and both directions. All 48 cases incremented or decremented the selection with limits at 1 and 8. The experiment skips serial dispatch, debounce and timing. It cannot establish whether a physical press was accepted.

### A useful physical replay on firmware 2.02

The replay assembled complete lines from incoming fragments in the [August 23 raw audit](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/research/live/2026-08-23-fw202-control-faults/validation/traffic.jsonl). Each row groups received samples between the recorded transmissions. The numbers in parentheses are file line numbers.

| Interval | T0A | T0B | T0C | Samples per field |
| --- | --- | --- | --- | ---: |
| Before ON (3820) | 00 | 00 | 20 Off | 14 |
| Between ON and UP (3821) | — | — | — | 0 |
| After UP, before DOWN (6796) | 00 | 01 | 30 Prefill | 11 |
| After DOWN, before OFF (7970) | 00 | 00 | 30 Prefill | 5 |
| After OFF | 00 | 00 | 20 Off | 1 |

DOWN is the clearest evidence. The selected value changed from 2 to 1 while Prefill remained unchanged. No sample separates ON from UP. The [operator report](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/research/live/2026-08-23-fw202-control-faults/README.md#L21-L39) supports both actions. These receive times do not establish response latency, full-range operation or reliable unattended control.

## Vendor comparison and evidence trail

The static review verified [the archived hashes](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/README.md) and inspected the three EXEs with GNU objdump without running them. In each `Bixby110Dialog`, the four paths load the matching remote-button record, call `writereg` for C register 0E and call `TimeDelay` with argument 25. The review found no immediate outcome check in those handlers and no dedicated absolute-level command.

| Version | OFF / ON / UP / DOWN call addresses in hexadecimal | Current / target display lookup |
| --- | --- | --- |
| 5.0.21 | 418B94 / 418BF9 / 418C54 / 418CB9 | [Dispatch](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.0.21/telemetry-core.asm#L751-L760) · [display updates](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.0.21/telemetry-core.asm#L1980-L2052) |
| 5.5.00 | 41AEFA / 41AD7D / 41ADDD / 41AE3D | [Dispatch](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.5.00/telemetry-core.asm#L875-L886) · [display updates](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.5.00/telemetry-core.asm#L2237-L2339) |
| 5.5.01 | 41B21A / 41B09D / 41B0FD / 41B15D | [Dispatch](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.5.01/telemetry-core.asm#L881-L892) · [display updates](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.5.01/telemetry-core.asm#L1745-L1846) |

The [telemetry records](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.5.01/data-elements.csv#L141-L151) identify display indexes 9 and 10. Index 11 is T09 and index 19 is T14, labeled Flag status. Following the address comparisons to the field updates reveals which display each fills. The edit-control array starts at offset `144` in the first two builds and `14C` in 5.5.01. Indexes 9 and 10 are therefore `168/16C` and `170/174` respectively.

| PIC disassembly | UP/DOWN logic and selected RAM byte | State and selection producer words |
| --- | --- | --- |
| [2.02](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/firmware/2.02/disassembly/Bixby_0202_260827_PICkit_portable_disassembly.asm#L321-L350) | 0137–0156 · RAM 5C | [0E00 → T0A, 0E23 → T0B, 0E46 → T0C](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/firmware/2.02/disassembly/Bixby_0202_260827_PICkit_portable_disassembly.asm#L3589-L3666) |
| [2.06](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/firmware/2.06/disassembly/Bixby_02060021_PICkit_portable_disassembly.asm#L273-L302) | 0107–0124 · RAM 5D | 0D6C → T09, 0DD9 → T14 |
| [2.70](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/firmware/2.70/disassembly/Bixby_0270_070206_portable_disassembly.asm#L247-L276) | 00ED–010A · RAM 5D | 0E34 → T09, 0E9D → T14 |
| [2.71](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/firmware/2.71/disassembly/Bixby_0271_080315_portable_disassembly.asm#L247-L276) | 00ED–010A · RAM 5D | 0E1A → T09, 0E83 → T14 |

## Public Python behavior and remaining work

| Feature | Current behavior | Acceptance test to add |
| --- | --- | --- |
| [Capabilities](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/profiles.py#L201-L220) | `session.capabilities.state(Capability.NORMAL_CONTROL)` is experimental for all four profiles. High-level execution with writes is simulator-only. | Keep support for reading, planning, transmitting and verifying distinct in every profile. |
| [Four buttons](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/client.py#L507-L514) | `MaxFireClient.remote_button()` sends OFF `CW0E11`, ON `CW0E12`, UP `CW0E14`, DOWN `CW0E18`. The low-level call returns a transmission receipt. The [CLI](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/cli.py#L1015-L1018) checks identity and prints the request. | Retain evidence of transmission separately from controller acceptance. Test an ignored request and a disconnect after transmission. |
| [Planning](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/control.py#L96-L161) | `plan_control("set_level", …)` synthesizes relative presses. A stale Prefill snapshot returns `already_satisfied=True` for ON in a reproduced case. | Require fresh action-specific data even for a no-op. Test stale, missing, conflicting or mismatched data, boundaries and the 4/6 example above. |
| [Execution](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/services.py#L327-L428) | `execute_control()` checks authorization and door/drawer inputs for non-OFF writes. It claims one rate window per plan, sends the full sequence and polls once. UP/DOWN accept any change in the expected direction. | Simulate each step separately. Require one fresh change of exactly one level before replanning. Stop on uncertainty, an unexpected change or lost communication. |
| [Verification](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/tools/live_validation_session.py#L670-L775) | The guided harness requires two distinct post-OFF state samples in Off or Cooldown. The high-level simulator check uses overall snapshot freshness and requires Off. | Separate shutdown accepted, cooling and fully Off. Use [per-field timestamps](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/monitor.py#L160-L173), handle buffered frames, and distinguish no evidence from rejection. |

Replay [2.02 startup silence](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/research/live/2026-08-30-fw202-compatibility/README.md#L25-L57) and [2.06 cleanup](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/research/live/2026-08-30-fw206-compatibility/live-qualification/README.md#L24-L61). On 2.02 an OFF sent 0.729 seconds after ON had no observed effect. On 2.06 the ON press was physical. The first remote OFF was followed by continued Prefill. After a second OFF, the next recorded state was Cooldown, followed much later by Off. Neither capture establishes an automatic retry policy.

**Verification performed** — 71 existing tests passed across control, protocol, services, monitor, live validation, simulator, models and profiles. The new comparisons above were one-off offline checks. No repository changes or stove access. Physical confirmation across levels, ramping, thermostat changes, startup silence and shutdown remains open for each profile.

## Firmware servicing · deferred inventory

BixCheck includes firmware download. OpenMaxFire retains offline planning and a restricted bench prototype. A prior emulator check found the documented software reset path loops at `1137 / 122C / 1206` in 2.06 / 2.70 / 2.71 before the claimed jump. External reset behavior remains unresolved. No servicing work is required for normal-control parity.
