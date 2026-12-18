# OpenMaxFire factory Checkout audit

> Historical findings at `790f559`. See the [later fixes and verification](../README.md) before interpreting a gap as current.

[OpenMaxFire 790f559](https://github.com/OpenMaxFire/OpenMaxFire/tree/790f559) · Python API 0.11.0 candidate · BixCheck 5.0.21, 5.5.00 and 5.5.01

**All 45 vendor checks have API entries. Seventeen can evaluate real read-only data, ten currently require operator input the runner doesn't collect, and eighteen involve outputs.** Of those eighteen, twelve have a runnable simulation and six remain blocked even in simulation. Physical actuator execution remains blocked in the Checkout service. This audit used static executable analysis and offline tests only.

## Findings to address first

| Test | What the evidence shows | What to do before relying on it |
| --- | --- | --- |
| **16 · Plate motor stopped** | All three EXEs mark this row checked when C02 bit 0 and C03 bit 1 are **both clear**. Python requires the first bit set and the second clear. With both clear, Python returns FAIL. With only the first set it returns PASS. | Flag this result as unverified. Add all four bit combinations and missing-read cases to the tests. Resolve physical switch polarity and motor state independently before using a pass as evidence of motion stopping. |
| **20–23 · Convection fan** | The vendor selects level codes 1–4 only when the controller's C08 value is at most 3. Above 3 it selects 25, 50, 75 and 100. The Python planner uses 1–4 on formats 04 and 05, and 25–100 on 07. A unit test currently locks in the format-05 discrepancy. | Reconcile the planner, test and protocol references against the host and PIC evidence below. Keep execution blocked. Physical output and timing still need independent confirmation. |
| **40 · Exhaust fan stopped** | 5.0.21 accepts a raw C05 value from 0 to 3. Both 5.5 builds require 0. Python passes 0, 1, 2 and 3 unconditionally. | Record the intended BixCheck compatibility rule in the result and test each boundary, including 4 and missing readings. Do not infer a vendor policy for unpaired firmware just from its version. |
| **26–31 · Trim controls** | All builds evaluate both trim inputs. Python classifies the six rows as manual. The vendor accepts low 0–3, high 252–255, and detent 121–134, inclusive. The archived 2.02 fan center was 120 and feed center 121. | Add read-only evaluation against boundary fixtures and retain the raw value and operator observation. The fan sample falls one count outside the vendor window. Preserve that discrepancy for validation. |

C02, C03 and similar labels identify controller registers in hexadecimal. Thresholds and values in the tables use decimal.

### How these findings were checked

- Parsed the interactive jump tables in all three original executables at virtual addresses `403087`, `403282` and `403357`. The interactive index starts at test 4. Index 12 in the analyzer resolves to `403722`. The two clear bits branch to `40382B` and then `SetChecked`. The other branch calls `SetUnchecked`. Compare [vendor analyzer lines 441–455 and 495–501](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.5.01/checkout-core.asm#L441-L501) and [Python line 172](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/checkout.py#L172).
- The original Checkout dialog stores `getCMDbuf(8)` into offset `0x9A8` at `406A38–406A49` in 5.0.21 and `406AC8–406AD9` in both 5.5 builds. [The sender compares that same field to 3](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.5.01/checkout-core.asm#L106-L129). See [the Python mapping](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/checkout.py#L179-L198), [the existing regression test](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/tests/test_checkout.py#L27-L33) and [the conflicting format-05 instructions](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/docs/protocol/controller-writes.md#L42-L43).
- In fresh emulator runs with synthetic EEPROM, each of the eight convection values above arrived unchanged at PIC RAM `0x29` at handler exit on all four application versions. The 2.02 run required the [repository's seeded first-dispatch fixture](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/tests/test_pic14_emulator.py#L105-L125). A free-running 2.02 attempt missed the handler within 30,000 instructions. In the archived firmware disassembly, the handlers start at `110E / 10A1 / 11A7 / 117D` for 2.02 / 2.06 / 2.70 / 2.71 respectively. A routine adding the value to an accumulator against a 100-count threshold starts at `01BE / 018A / 016E / 016E`. That supports percentage scaling. It does not establish physical fan speed.
- Compare [5.0.21 exhaust-off logic](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.0.21/checkout-core.asm#L658-L666), [5.5.00](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.5.00/checkout-core.asm#L653-L660), [5.5.01](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.5.01/checkout-core.asm#L653-L660) and [Python](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/checkout.py#L220). For both trim controls see the [detent and feed logic](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.5.01/checkout-core.asm#L275-L322), [fan endpoints](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.5.01/checkout-core.asm#L396-L440) and [archived positions](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/docs/reverse-engineering/live-fw202-format04.md#L155-L165).

## Version comparison

Each [5.0.21](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.0.21/checkout-tests.csv), [5.5.00](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.5.00/checkout-tests.csv) and [5.5.01](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.5.01/checkout-tests.csv) table has 3 verification, 34 interactive and 8 automatic reachable entries. A ninth automatic plate-cycle record is dormant in every build. The [record comparisons](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/comparison/checkout-changes.csv) show no changes in labels, instructions, hints or reachability.

| BixCheck | Paired firmware | Checkout behavior |
| --- | --- | --- |
| 5.0.21 | 2.06 · format 05 | Baseline sender and interactive checks. Wider exhaust-off tolerance. |
| 5.5.00 | 2.70 · format 07 | Changed Checkout entry signature, iterative reading, automatic reads and automatic analysis. The exhaust-off threshold tightened. Automatic fan evaluation includes repeated sampling. |
| 5.5.01 | 2.71 · format 07 | All 20 compared Checkout function records match 5.5.00 after normalization. |
| Earlier 2.02 · format 04 | No matching host preserved | API compatibility target. Keep host-derived predictions separate from measured behavior. |

See the [function comparisons](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/comparison/function-changes.csv) and the automatic read paths for [5.0.21](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.0.21/checkout-core.asm#L735-L795) and [5.5.01](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/reverse-engineering/bixcheck/5.5.01/checkout-core.asm#L730-L820). Normalization compares instruction patterns and cannot prove runtime equivalence.

## All 45 tests

The rows cover all three builds unless a difference is stated. **Read** means the read-only runner can return a result. **Manual** means that runner currently returns NOT_RUN. **Sim** means the simulated actuator workflow returns a result with suitable inputs. **Blocked** means even that workflow refuses the test. Physical input evidence covers individual observations, not an end-to-end factory Checkout.

| # | Function | API | Remaining work or verification |
| --- | --- | --- | --- |
| 1 | Communications | Read | A C00 probe checks communication. Confirm the full configuration upload and recovery from failures. |
| 2–3 | Checksum and format | Read | Test 2 uses general validation, so a format mismatch can also fail the checksum row. Separate the two diagnoses. Cover checksum-valid but incompatible images. |
| 4–8 | No button, ON, OFF, UP, DOWN | Read | Match the five C01 states. Earlier 2.02 passive captures cover released, OFF, UP and DOWN. Confirm local ON separately from remote control and test multiple simultaneous keys. |
| 9–10 | Panel LEDs on and off | Sim | Capture operator confirmation and verify the final state after success and interruption. |
| 11–14 | Door and drawer open and closed | Read | Individual transitions captured on 2.02 and 2.06. Test missing, bouncing and stale reads and validate later profiles. |
| 15 | Plate motor running | Blocked | Missing proven cleanup and sequence evidence. |
| 16 | Plate motor stopped | Read, disputed | Resolve the polarity error above. Require fresh paired observations. |
| 17 | Plates in burn position | Manual | Preserve an operator verdict independently of the stop signal. |
| 18–19 | Air pump on and off | Sim | BixCheck uses C03 bit 2 as a cross-check. Python relies on the observer. Include both kinds of evidence and reconcile conflicts. |
| 20–23 | Four convection settings | Sim, disputed | Resolve format selection above. Verify each output and termination separately. |
| 24 | Convection off | Sim | Verify actual stop independently of the request. |
| 25 | Board thermometer | Manual | BixCheck reads signed C04 and displays temperature. Include raw and converted readings plus operator plausibility check. |
| 26–28 | Fan trim low, high and detent | Manual | Add C09 predicates and boundary tests above. |
| 29–31 | Feed trim low, high and detent | Manual | Add C0A predicates and boundary tests above. |
| 32 | Thermocouple connection | Manual | Record visual observation and relevant sensor evidence separately. |
| 33–34 | Thermostat open and closed | Read | C06 bit 2 has live support. Distinguish switch state from actual heat response, especially on format 07. |
| 35 | Power inlet wiring | Manual | Preserve qualified operator observation. Do not infer wiring from software. |
| 36–37 | Wood B and corn A | Read | Python checks C02 bit 2, supported by captures. All three EXEs leave these interactive indices to the operator. Record the source of each verdict. |
| 38–39 | Exhaust full and half | Sim | Raw C05 thresholds agree at ≥120 and 56–72. A single simulated read does not reproduce vendor settling, repeated sampling or timeout handling. |
| 40 | Exhaust stopped | Sim, disputed | Apply the selected host tolerance and verify coast-down and missing data. |
| 41–42 | Left and right timed igniter tests | Blocked | First action incomplete. Both lack proven cleanup. Reconstruct the paired, timed sequence and evidence for each side. |
| 43–44 | Left and right igniter follow-up | Blocked | Model paired C06 result bits and cleanup. The manual's prose duplicates side 2. Its sample report and all three tables identify 43 as side 1 and 44 as side 2. |
| 45 | Feed motor and sensor | Blocked | Raw C07 window 16–104 is represented. Cleanup and real timing/sensor evidence remain incomplete. |

## Reports, workflow and audit checks

The [vendor guide, pp. 21–23](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/preservation/original/manuals/1394047.pdf) describes operator decisions and a permanent report. The [Python report](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/checkout.py#L313-L357) carries profile, checksum, backup digest, test outcomes, observations, messages and optional audit spans. Add operator ID, timestamp and duration, full stove identity, both fuel tables or a durable backup reference, test names, diagnostic hints and result counts. Distinguish operator, sensor and simulated evidence.

- **Completion semantics.** A report covering all 45 IDs can say `complete=True` with 28 tests marked `not_run`. Its `passed` flag is correctly false. Expose separate counts for listed, executed, failed, indeterminate and skipped. Track abort, retry and cancellation explicitly.
- **Offline checks.** All 17 tests in `tests/test_checkout.py` and `tests/test_services.py` passed. Additional in-memory sweeps used all four profiles. Each [read-only runner](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/services.py#L45-L216) evaluated 17 rows and skipped 28. Each [simulated actuator runner](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/services.py#L430-L514) reached 12 rows with a positive observation stub. Rows 38 and 39 failed under default simulated feedback, as expected without fan-speed fixtures. Missing action blocked 41 and 43. Missing cleanup blocked 15, 42, 44 and 45. These are coverage checks, not measured pass rates.
- **Verification order.** First add version-specific fixtures for 16, 20–23 and 40. Next implement the trim and thermometer observations, then the complete report and interruption cases. Keep output tests isolated from normal stove control and disabled for physical operation pending independent validation of each action, stop and failure path.

Additional references include the [read-only and cleanup tests](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/tests/test_services.py), [live inputs](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/docs/STATUS.md#L61-L62), [Checkout classifications](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/checkout.py#L155-L225) and [configuration validation](https://github.com/OpenMaxFire/OpenMaxFire/blob/790f559/src/openmaxfire/configuration.py#L379-L401).
