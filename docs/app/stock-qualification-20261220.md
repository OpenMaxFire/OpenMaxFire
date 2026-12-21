# Stock J3 and settings qualification, 20 December 2026

This report covers a private 0.16.9 host build and one detached Model 115 controller with a designated spare. It extends the [earlier physical study](https://github.com/OpenMaxFire/OpenMaxFire/blob/ca4c15a33f568b798b5451190af10cfe73ef5b9a/docs/app/programming-20261219.md) in [PR #6](https://github.com/OpenMaxFire/OpenMaxFire/pull/6) using the [EEPROM evidence](https://github.com/OpenMaxFire/OpenMaxFire/blob/4a00bab46719b27f1fc3ea4b9c0a20b7718c26a7/docs/reverse-engineering/eeprom.md) in [PR #7](https://github.com/OpenMaxFire/OpenMaxFire/pull/7). It leaves those dated reports intact. The build and controller records remain private.

## What the bench establishes

The fixture used an isolated low-voltage supply on a bare board, isolated J3 and a PICkit 3 on J5 with target power disabled. No appliance loads were connected. The operator confirmed the fixture. Switch feedback records reported power state. It cannot establish rail voltage or current. The programmer reported target voltage present. The serial and programmer sessions ran sequentially. Two independent opening reads matched the previously verified stock 2.70 state.

Service required a fresh J5 backup, an eligible catalog application, the original stock resident and a new confirmation for each operation. A separate implementation checked each plan against the actual source history before dispatch using earlier conversion logic and an independent image decoder. The host sent the application and any settings differences through the resident. The observer compared the transmitted blocks with the planned image, including order, acknowledgments and exit. A complete transfer required 489 application blocks covering 7,808 logical words. There were no application-side settings writes in this series.

Immediate and post-cycle J5 comparisons each covered 8,192 physical program words, all 256 EEPROM bytes, four user ID words and configuration. Checks included reset, the relocated entry, body, resident and metadata. The read-only device ID was checked separately through the programmer. A further cold start used no loader probe or programmer activity during startup. The acceptance test required the application identity before and after one complete uninterrupted settings scan, exact bytes, compatible layout, correct checksum and the available application status indication. Missing peripheral indications on the unloaded board are recorded separately. A programmer reset alone cannot establish cold acceptance.

No result establishes physical calibration, safe installed operation, compatibility with every loader history, or a population success rate.

## Physical results

Across the dated studies, **16 of 16 ordered stock pairs** have passed on one spare. Nine are from earlier builds. In the new series 7 of 8 programming attempts completed and passed both full-image comparisons and a separate cold check. The initial 2.06 reinstall failed. Of 9 confirmed Service submissions, 1 stopped at the power guard without sending programming data. One additional preview ended during a pause without an attempted write. No J5 programming or rescue was needed in this series. The last full read after a power cycle matched both opening captures byte for byte. The dedicated switch reported off at closeout with both interfaces idle.

| From ↓ / to → | 2.02 | 2.06 | 2.70 | 2.71 |
| --- | --- | --- | --- | --- |
| 2.02 | Prior pass | New pass | Prior pass | Prior pass |
| 2.06 | New pass | Pass after failure | New pass | New pass |
| 2.70 | Prior pass | New pass | Prior pass | Prior pass |
| 2.71 | Prior pass | New pass | Prior pass | Prior pass |

A pass requires an actual transfer. The successful 0.16.9+stock.1 reinstall sent every program block despite identical source and target images. Cold scan counts include fresh, separate read sessions after a failure. They do not count power cycles.

| Build | Direction | Program blocks acknowledged | Settings blocks / bytes | Full reads matched | Cold scans | Outcome |
| --- | --- | --- | --- | --- | --- | --- |
| 0.16.9 | 2.70 → 2.06 | 489 | 3 / 4 | 2 of 2 | 2 | Pass |
| 0.16.9 | 2.06 → 2.06 | 9 | 0 / 0 | 2 of 2 | 2 | Transfer failed, storage unchanged |
| 0.16.9+stock.1 | 2.06 → 2.06 | 489 | 0 / 0 | 2 of 2 | 1 | Pass |
| 0.16.9+stock.1 | 2.06 → 2.02 | 489 | 6 / 35 | 2 of 2 | 2 | Pass |
| 0.16.9+stock.1 | 2.02 → 2.06 | 489 | 6 / 35 | 2 of 2 | 1 | Pass |
| 0.16.9+stock.1 | 2.06 → 2.71 | 489 | 4 / 8 | 2 of 2 | 3 | Pass |
| 0.16.9+stock.1 | 2.71 → 2.06 | 489 | 3 / 4 | 2 of 2 | 1 | Pass |
| 0.16.9+stock.1 | 2.06 → 2.70 | 489 | 4 / 8 | 2 of 2 | 1 | Pass |

The version transitions involve three distinct settings layouts. Each successful cross-layout transfer used the calculated destination checksum and verified all 256 resulting bytes. On this input the round trip from 2.06 through 2.02 and back returned to the earlier image exactly. This does not establish general reversibility.

## Communication measurements

Among successful transfers, 4 of 7 passed the first cold scan. Including both cold scan sessions after the failed reinstall, 8 of 13 strict cold scan sessions passed. Five strict scans stopped at a missing settings reply, two on 2.06, one on 2.02 and two on 2.71. No partial scan contributed to a subsequent pass.

The table below counts additional read-only trials separately from cold acceptance. Each column concerns whole operations, including any initial connection failure. A recovered pass required an automatic retry inside the same operation. A new session counts as a new attempt.

| Operation | Firmware | Attempts | No retry needed | Automatic recovery | Stopped |
| --- | --- | --- | --- | --- | --- |
| J3 settings backup | 2.02 | 1 | 1 | 0 | 0 |
| J3 settings backup | 2.06 | 2 | 2 | 0 | 0 |
| J3 settings backup | 2.70 | 3 | 1 | 1 | 1 |
| J3 settings backup | 2.71 | 1 | 1 | 0 | 0 |
| J3 settings backup | All | 7 | 5 | 1 | 1 |
| Reference check | 2.02 | 1 | 1 | 0 | 0 |
| Reference check | 2.06 | 2 | 2 | 0 | 0 |
| Reference check | 2.70 | 4 | 1 | 1 | 2 |
| Reference check | 2.71 | 2 | 1 | 1 | 0 |
| Reference check | All | 9 | 5 | 2 | 2 |

The first 2.70 backup session stopped at opening identity and saved no backup. A new connection lost one reply after 60 settings bytes. Automatic recovery captured a fresh complete pass, reopened the saved file and matched the independent read. A separate 2.70 reference check stopped on malformed input at opening identity. These observations do not establish a dependable first-attempt success rate.

One 2.71 reference check recovered a missing identity reply. A 2.70 check recovered an initial identity gap, then stopped on a wrong address during the scan. A separate 2.70 check recovered a missing reply after 44 settings bytes by rechecking identity, serial, format and checksum before reading the missing byte and the remainder. This comparison took 286 requests and remained marked as interrupted. Across all 16 additional trials, ten passed without retries, three passed with automatic recovery and three stopped.

## First reinstall failure and correction

The first 2.06 reinstall under 0.16.9 sent ten application blocks. The resident acknowledged nine. No response reached the host for block ten at program word 0x0084. Service stopped immediately, with no repeat, EEPROM request or exit. The ten transmitted packets matched the corresponding packets of the prior success. The interval from acknowledgment nine to the next request was about 0.09 ms, within the historical range.

The new J5 image matched both the original and planned contents. This proves storage only. An identical image cannot show whether the controller rewrote a word. The independent post-cycle read matched again. The first application scan missed a response. A fresh session matched all settings and both identities. The failed transfer remains a failure.

The loader answered the first probe about 10 ms after transmission, approximately 662 ms before the switch reported on. All eleven earlier successful transfers in the timing comparison required 29 to 52 probes. The host spacing between the ninth acknowledgment and the tenth request ranged from 0.083 to 0.198 ms in those successes. The switch timestamp is an observation from a separate system. It cannot establish the rail waveform, explain the early response, or establish that the application read issue caused a lost loader acknowledgment.

The 0.16.9+stock.1 build added an optional native check after identification and before the first data packet. The fixture rejects identification before a current power request and waits for the dedicated switch to report on. It refuses missing or late confirmation. The loader link checks for extraneous input again before sending data. The check can only veto a new transfer. No power controller is built into the portable app.

The instruction model completed a full stock transfer after a nominal 1.5-second pause following identification. A physical identification and exit control sent no programming blocks. The new confirmed attempt used a longer off interval, a fresh backup, an independently checked plan and a new confirmation. All 489 application blocks and exit were acknowledged, with zero EEPROM writes. Both independent storage comparisons and the first cold scan matched. Two timing changes were made together, so the successful attempt cannot isolate the original cause.

During the 2.71 to 2.06 case the switch confirmation reached the fixture about 2.6 seconds after loader identification, beyond the 1.5-second limit. The new check refused to proceed. The independent trace contains only identification traffic. No programming request or exit was sent. A separate full J5 read verified the unchanged source. A new backup and separately confirmed plan passed with the same limit. This is a physical refusal followed by a separate operation, with no automatic write retry.

## What changed in the settings interpretation

A complete map covers 293 named field instances and 1,024 byte positions across the four firmware versions. Of those fields, 282 have a demonstrated local effect. All eleven exceptions participate in accounting.

| Firmware | Format | Named | Local effect | Exceptions |
| --- | --- | ---: | ---: | --- |
| 2.02 | 04 | 58 | 58 | None |
| 2.06 | 05 | 71 | 68 | Two startup times and the Fuel B thermostat slot |
| 2.70 | 07 | 82 | 78 | Two startup times and two ineffective restart flags |
| 2.71 | 07 | 82 | 78 | Two startup times and two ineffective restart flags |

- A5A and A8A retain their startup-time values in 05 and 07. They still contribute to the checksum. Before returning to 04, where the values can affect operation, the bench compared both with an earlier 2.02 capture from the same spare.
- In 05, A9A is the last checksum input. The instruction evidence found no operating lookup or requirement for FF as a condition of checksum acceptance. The archived 05 default was used only for a new 05 slot. A crossing to 07 uses the destination thermostat default. A same-layout transfer preserves the original byte. This resolves the earlier hold on testing 05 crossings for the verified fixture.
- A6E.1 and A9E.1 in 07 are preserved independently of adjacent bits. Reading them does not establish effective restart inhibition. The two 07 releases also have different lean-burn calculations and defaults. A valid 07 image remains byte-identical across them. No automatic recalibration occurs.
- Both fuel banks use their own field definitions. The BixCheck Factory Checkout display that repeats Fuel A convection values for Fuel B is unsuitable as an independent Fuel B reference. On 2.02, a settings echo can disagree with storage.

### Conversion results

Each cell gives retained / initialized from target defaults / absent from the destination layout. A setting absent from the new layout remains available in the original backup. Original locations can be reused, inactive or outside the new checksum span. Those cases need individual byte comparisons.

| From ↓ / to → | 2.02 | 2.06 | 2.70 | 2.71 |
| --- | --- | --- | --- | --- |
| 2.02 | 58/0/0 | 58/13/0 | 58/24/0 | 58/24/0 |
| 2.06 | 58/0/13 | 71/0/0 | 70/12/1 | 70/12/1 |
| 2.70 | 58/0/24 | 70/1/12 | 82/0/0 | 82/0/0 |
| 2.71 | 58/0/24 | 70/1/12 | 82/0/0 | 82/0/0 |

The separate editing sweep covered 292 writable fields in 70,230 accepted cases. Format 05 A9A was accounted for separately in conversion and preservation tests. It remains outside the editable controls.

The counts match the [conversion evidence](https://github.com/OpenMaxFire/OpenMaxFire/blob/4a00bab46719b27f1fc3ea4b9c0a20b7718c26a7/reverse-engineering/eeprom/conversions/README.md). The offline exercise compared all 256 bytes per result, including identity, spare bits and locations after the checksum span. Among 64 ordered two-step routes, 28 showed a difference from the direct path on at least one input. Keep the complete original backup for exact restoration after a downgrade. A map of all storage locations does not establish safe operating ranges.

The two physical 2.06 images produced by downgrades from 2.70 and 2.71 differed at six positions. The four previous lean-burn values remained in A6B, A6C, A9B and A9C. All four are unnamed in format 05. A6B and A6C still fall inside its checksum span, while A9B and A9C do not. The other two differences were the stored checksum. A single reference checksum per firmware version would reject at least one valid outcome.

## Reading and recovering settings

For read-only operations the new shared reader accepts a budget of zero to five recoveries. Zero remains the default. The separate recovery trials used a budget of three. A missing reply can trigger a delay starting at 50 ms and doubling up to 800 ms. A wrong address, an unexplained duplicate, a contradiction or a malformed active reply stops the operation. Display and telemetry traffic do not satisfy an addressed request.

A new backup must contain an uninterrupted full pass with matching opening and closing identities. Earlier partial observations can expose a contradiction but cannot fill a gap. For a comparison with a known complete reference, the host can instead check the six identity registers, checksum, layout and serial bytes, then request the missing byte again. An interrupted comparison remains marked as such. Reconnection starts a new pass. Paired comparisons stop at the first anomaly. Recovery applies inside the supported read operation. Initial connection failures can still require a new session.

| Scenario | Supported response | Evidence |
| --- | --- | --- |
| Valid layout, expected bytes | No repair indicated. Keep the original backup. | J3 settings exports reopened against complete J5 reads |
| Recognized code, wrong layout, valid source checksum | Diagnose the mismatch and review an earlier verified same-controller target backup. Service can preserve the logical firmware using a same-version J5 correction. The programmer can rewrite the whole chip. | Two previous physical saved-settings corrections in PR #6. New preview checks are offline. |
| Stale checksum, uncertain partial data or damaged source | Preserve a fresh full read. Invalid checksum requires a verified full J5 restore. A matching checksum alone cannot establish the field values. | Historical failures and modeled states. No intentional live corruption. |
| Missing acknowledgment | Stop without a repeat. Inspect the entire chip independently and retain the original failure even if storage matches. | Observed during the first 2.06 reinstall |
| Incomplete settings transaction | Reopen the journal and reconcile a fresh complete capture. The narrow correction path requires the intended program, unchanged valid previous settings and an earlier independently verified exact target backup. | File and simulator tests. The journal cannot restart a physical write. |
| Unknown firmware or mismatched identity | Preserve only. No recovery grant from an old journal or a settings export. | Negative controls |

A stock J3 transfer can change firmware and settings through the original resident. The stock protocol has no established full-program readback or sufficient identification of arbitrary installed code. A running application can export settings through the isolated serial cable. That export has no firmware, configuration or user IDs. Service still needs the fresh J5 backup to authorize programming. Independent J5 checks also serve a separate qualification purpose. **An FTDI cable alone cannot complete a supported stock upgrade today.**

The stock resident, stock applications and custom loader binaries remain unchanged. This pass does not qualify custom J3 migration, general EEPROM-only physical repair, unattended retries or recovery after arbitrary damage.

## Readiness by feature

| Capability | Evidence and boundary |
| --- | --- |
| Stock J3 upgrade and downgrade | Physical directions in the matrix above, all on the same spare. Service required a J5 backup. Qualification also required independent storage checks and a cold scan. |
| Stock J3 reinstall | Four physical targets across studies. The first 2.06 attempt lost a reply. A later guarded operation completed. Only the latter qualifies. |
| FTDI-only | Read-only settings use on the qualified isolated fixture. A supported stock update with no full J5 backup remains blocked. |
| J3 settings backup | Physically matched against J5 on four versions. Automatic read recovery observed. A failed opening handshake can still require a new session. |
| J5 settings and controller backup | Fresh full captures and reopened settings exports, including every tail byte. No J5 programming in this pass. |
| Format 04 | 58 settings covered. The 04 ↔ 05 crossings now have physical evidence alongside the earlier 04 ↔ 07 cases. |
| Format 05 | 71 settings covered, including the inactive startup values and the checksum-only slot. A9A is not transferable as an active thermostat setting. |
| Format 07 | 82 settings per version covered. Treat operating calculations separately from storage compatibility. |
| Inactive, ineffective and bit fields | All eleven exceptions accounted for. Full-byte compares on physical plans. Mask and boundary sweeps were offline. |
| Standalone repair | Two previous same-version J5 corrections used saved settings. The logical correction can rewrite the full device. No new live fault was created. |
| Read retries | Physical automatic recovery observed. A missing write acknowledgment never triggers a retransmission. |
| Resumption | Persistent private journals, fresh-read comparison and a restrictive saved-settings preview. Continuation tested in a disposable model only. |
| Recovery | Six historical J5 recoveries. The new failed reinstall required readback and requalification with unchanged storage. No new live rescue or stock J3-only recovery claim. |

Priority follow-up is independent testing on another qualified spare, measuring supply and reset timing in a separately supervised setup, and distinguishing application communication gaps from loader acknowledgments. The single board cannot establish a reliable end-user success rate.

## Offline verification and limits

The private 0.16.9 build passed 1,415 distinct regression tests. Its stock.1 revision passed 1,420. For the latter, 1,410 passed in the grouped run. All ten optional browser and desktop cases passed with their display dependencies enabled. The 295 portable checks overlap that suite. Twenty separate virtual serial cases passed. An intermediate packaging suffix failed the existing CLI version test and was replaced with the supported local build suffix. No test expectation changed.

| Exercise | Observation | Evidence type |
| --- | --- | --- |
| Stock transfers | All 16 pairs matched in the PIC instruction model | Synthetic settings, no physical timing |
| Field accounting | 4,128 reports, 1,259 actions in the sixteen example ledgers, 6,144 flag patterns, 1,024 thermostat probes | Overlapping offline exercises |
| Missing read at each offset | 1,024 of 1,024 reference comparisons recovered with no writes | Synthetic single gaps |
| Historic strict scan replay | 30 clean, 16 missing, two malformed and one wrong-address reply across 49 recordings | Original event order without original timing |
| Missing-reply continuations | All 16 recovered with a clean modeled suffix. All 32 silence or contradiction controls stopped | Synthetic continuations only |
| Journal comparison against historical images | 30 exact, two with unchanged settings after a program change, one partial and three with stale checksums | 36 prior operations, no new transfers |
| Interrupted transaction recovery | Six disposable-model continuations reached the exact intended bytes. Saved settings plans passed on all ten directed cross-layout examples | Simulation only |

These categories overlap. The gap checks cover communication behavior. They cannot establish the physical cause of missing replies. A matching stale answer arriving in place of the only genuine response is indistinguishable at the protocol level.

### Reproduction

Use the corresponding private source package with Python 3.13, pyserial 3.5, the project emulator dependencies and gputils. Run offline from its root. The public documentation branch contains no application distribution or controller recordings.

```sh
export PYTHONPATH=src:tests:.
python3 -B -m tools.build_service_catalog --check
python3 -B -m tools.verify_stock_conversion
python3 -B -m tools.verify_stock_eeprom
python3 -B -m tools.verify_stock_matrix --jobs 3
python3 -B -m tools.verify_stock_202_timing
python3 -B -m tools.verify_stock_ack_faults
python3 -B -m tools.verify_settings_accounting
python3 -B -m tools.verify_settings_fields
python3 -B -m tools.verify_settings_faults
python3 -B -m tools.verify_j3_matrix
python3 -B -m tools.verify_j5_migrations
python3 -B tools/pty_checks.py
OPENMAXFIRE_J3_PIC_TESTS=1 python3 -B -m unittest discover -s tests
OPENMAXFIRE_BROWSER_TESTS=1 OPENMAXFIRE_TK_TESTS=1 xvfb-run -a python3 -B -m unittest test_service_web test_desktop_logs
```

The last command requires a working Chromium, Playwright and Tk environment. See the [public field inventory](https://github.com/OpenMaxFire/OpenMaxFire/blob/4a00bab46719b27f1fc3ea4b9c0a20b7718c26a7/reverse-engineering/eeprom/README.md) for the reference-generation steps. Replay of the private recordings requires the original evidence.

In an additional stock response fault sweep on 0.16.9, 4,996 detectable faults stopped without a repeated or extra programming request. All 500 exact replay controls were indistinguishable from the anticipated acknowledgment. That limit supports retaining independent full storage checks.
