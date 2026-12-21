# Why a J3 update can finish with unverified settings

A MaxFire 110/115 can start the requested application and still have its previous settings. The version reply identifies the application. The EEPROM comparison checks what it stored. A cold start tests whether the application accepts those settings. A missed reply by itself cannot tell whether a write took effect.

**The last completed stage matters.** The stock bootloader accepts settings prepared by the host before it exits. OMF-BL preserves EEPROM during its program transfer. For that path, the host must talk to the running application to finish a layout change. On J5 the host can prepare the settings as part of the complete image. The same application read problem therefore has different consequences on each route.

This chapter covers development tests and recorded observations. It describes no additional hardware runs. See the [Service build record](service-builds.md), [PIC model](../reverse-engineering/pic-emulation.md) and [physical results for the later FTDI trials][pass-two]. The public application and these private development builds have different capabilities.

## Identify the failed stage

| Last reliable observation | What may still be on the chip | Evidence from the detached Model 115 |
| --- | --- | --- |
| Program matched, source scan failed | The new program can coexist with the old, internally valid layout. | On 0.16.7, 2.02 → 2.70 stopped after missing ARA0 and then AR2C. All 8,192 program words matched. No settings write was sent. The 57 EEPROM differences were consistent with the original format 04. |
| All data changes read back, checksum action logged | The new data can coexist with the old checksum. | On [0.16.6][dec19] the same direction changed 55 bytes. The independent comparison matched the other 8,451 locations. Only the old checksum pair remained. |
| Intermediate comparison failed | Some or all data changes may be present. Checksum work may never have begun. | In [0.17.0 pass.3][pass-two], the OMF route stored two planned changes before the scan stopped. J5 reconciliation later corrected the two checksum bytes logically. |
| All blocks acknowledged, application check stopped | The intended image may already be complete. | Both stock FTDI trials on pass.2 stopped after 27 or 29 settings bytes during verification. Later independent comparisons and cold checks passed. The two original Service attempts still count as incomplete. |

A read-only comparison can resolve some uncertainty. It cannot make a contradictory answer disappear. A later successful recovery is a separate operation.

## Why a nearly perfect byte count can hide a bad connection

A full comparison in these studies used **268 addressed replies**. Six identify the application, 256 cover EEPROM and six check identity again. Telemetry can continue while an addressed reply is absent. A reply naming the wrong address fails even when its value looks plausible.

| Record | Matching settings reads | Completed scans | What the selection shows |
| --- | ---: | ---: | --- |
| Earlier public archive review | 2,816 / 2,816 | No comparable scan denominator | Across 79 logs, 11,819 of 11,911 total read attempts found a matching address in their request window. All 92 gaps concerned other requests. Matching an address alone does not validate its value. |
| 0.16.7 follow-up on 2.70 with format 04 | 1,178 / 1,186 | 2 / 10 | All 72 identity queries matched. Seven settings requests saw telemetry alone. One request for AR57 produced AR77. |
| Later [post-update 2.70 study][serial] | 1,415 / 1,420 | 3 / 8 | Three wrong addresses and two missing answers stopped five scans early. The three wrong values matched the addresses actually returned in the independent J5 comparison. |

These samples have different stopping rules and can overlap other selections. Do not pool them or extrapolate a field failure rate. The 0.16.7 study tried fixed waits, telemetry-relative timing and a changed address order. A separate 42-second passive observation was silent even though directed identity requests worked later. Silence alone does not establish reset state. Correct replies arrived within 24.047 ms of the host transmit record. The AR77 line arrived after 10.547 ms and carried the value at the other address. No earlier AR77 request appeared in that session. The seven missing answers remained absent through the extra observation period. Waiting longer cannot correct a prompt but wrong answer.

## What the receiver experiments explain

The application keeps incoming characters in 29 slots. The foreground reader uses a producer position and an unread count to find the next character. A receive interrupt can change both between those two observations. In the model the reader sometimes combines the old count with the new position. It can then consume a digit twice or select a position beyond the queue.

### Same four characters, three different results

The first 2.70 timing experiment delivered all four characters of AR57. Only the modeled start time moved. These are relative **instruction cycles** in a selected timer state, with queue slots numbered 0–28. They do not specify a host delay.

| Start | Slots selected by stock | Result |
| ---: | --- | --- |
| 440 | 27, 29, 0, 1 | The second selection read the count instead of a character. No answer within 65,000 cycles. |
| 456 | 27, 28, 1, 1 | The final digit was consumed twice. The reply named AR77. |
| 466 | 27, 28, 0, 1 | The reply named AR57. |

Across 51 deliberately chosen starts, stock gave 28 correct answers, 15 substitutions and eight silences. The early snapshot experiment produced 51 correct answers with intact input. Deliberately omitting a digit still reproduced the substitution on both versions. A simultaneous queue flush exposed another weakness in the early candidate. This is why a single successful timing sweep did not settle the investigation.

A second test advanced the queue with 14 earlier requests rather than forcing its starting slot. The paced control also checked all 14 replies. The comparison below changed only the slot selected in emulator memory, using an independent read cursor with no modeled cost.

| Application and settings | Warmup | Correct | Silent | Wrong address | Correct with cursor |
| --- | --- | ---: | ---: | ---: | ---: |
| 2.70, 04 | Queue | 0 | 21 | 21 | 42 / 42 |
| 2.70, 04 | Paced | 0 | 21 | 0 | 21 / 21 |
| 2.70, 07 | Queue | 3 | 18 | 0 | 21 / 21 |
| 2.71, 07 | Queue | 3 | 18 | 0 | 21 / 21 |

The requests included AR57, ARA0 and AR2C. The addresses identify EEPROM positions using hexadecimal notation. The paced case reproduced silence. The wrong-address examples came from the other warmup. All four characters reached the modeled receiver in each trial. The effect survived a change of layout and occurred in separate controls without a loader handoff. None of this reveals the characters present at the physical PIC pins.

### Checks that ruled out simple workarounds

- **Dummy read.** The second request worked in all 64 selected pairs. Six first replies were missing or wrong. Two other pairs looked correct despite an internal duplicated slot.
- **Changing the order.** With four characters per request and no extra or missing input, a run of 29 commands visits every start slot. An arithmetic check over 1,997,056 placements found a rotated comparison could move repeated addresses by eight or 17 slots. It cannot eliminate a vulnerable phase. Real queue positions were never observed.
- **Changing the spacing.** A second stop bit removed the errors in one selected sweep. Moving the phase restored them. In another stream model all 24 interrupted requests recovered at one gap, while a shorter gap produced 16 missing and eight wrong replies. A digit left out of a command can be supplied inadvertently by the start of the next one.
- **Receiver correctness in isolation.** An abstract receiver passed 103,936 complete schedules and 6,496 interrupt and recovery controls. It rejected 29,696 single omissions, 37,120 cancellations and 480 invalid digits under a trusted end-of-request assumption. A valid substituted digit can defeat that assumption. This exercise did not execute PIC instructions.

### Later bounded receiver study

The stock.2 simulator review compared the same selected cases on two application revisions. Format 04 on these applications was a deliberate mismatched input. Each row includes 309 placements across request, queue, timer and prior-input variations.

| Revision and layout | Stock correct | Stock wrong | Stock silent | Experimental model correct |
| --- | ---: | ---: | ---: | ---: |
| 2.70, 04 | 228 | 51 | 30 | 309 |
| 2.70, 07 | 304 | 0 | 5 | 309 |
| 2.71, 04 | 285 | 24 | 0 | 309 |
| 2.71, 07 | 304 | 0 | 5 | 309 |
| **Total** | **1,121** | **75** | **40** | **1,236** |

In a separate deliberate interrupt test, stock 2.70 gave 2,313 correct and 36 wrong replies in 2,349 placements. Nine reproduced the selected substitutions. A guard produced 1,569 correct answers in 1,569 placements on a different instruction path.

Separate queue tests found 361 incorrect stock selections in 9,922 ordinary interrupt placements **per revision**. The experimental reader agreed with its reference in 92,568 arrival and 138,852 flush placements across both revisions. The paths and sample sizes differ. In 2,892 continuity cases the next request completed exactly once, even though 1,380 preceding requests were abandoned.

The guard also matched 512 EEPROM and 12 identity reads on synthetic layout 07 across 2.70 and 2.71. The following request recovered after 2,702 malformed or interrupted inputs. A separate bounded variant matched 160 controls with concurrent telemetry.

A negative control forced a persistent simulated UART overrun. Both stock and experimental models missed the following read on both revisions. Clearing the modeled latch recovered it. A stressed pending character took up to 303 instruction cycles to drain in the sample. No worst-case timing bound was measured. This symbolic experiment and the assembled [custom firmware studies](loader-lab.md) used different logic. Their results are not interchangeable.

## What changed on the computer

### Changing a format without accepting the wrong settings

The [original checksum investigation][dec19] found that the old checksum persisted even though the host recorded a request to recalculate it. The host cannot distinguish between a lost request and a request the application failed to process.

The 0.16.6 register model exercised 1,079 fault cases. At every one of 256 possible source and final addresses, a single missing reply triggered a complete recheck. Persistent loss stopped progress. All 55 missing immediate readbacks stopped at the affected change. No uncertain settings write was repeated.

The later 0.16.7 OMF cross-format host compared all 254 planned data bytes against the intermediate image, with the previous checksum still in place. It calculated the new sum, compared it with the plan, verified each changed checksum byte and required another complete read. In the register model all 1,365 cases produced the expected outcomes with zero unexpected writes. These included every intermediate gap, all 57 immediate readback gaps, failed persistence, partial checksum storage and zero, one or two changed checksum bytes. A mock independent comparison with the old checksum revoked the apparent success.

The PIC instruction experiment began **after** the modeled program installation. It used reconstructed source and target settings. The first four cases below ran on two distinct 2.70 program histories.

| 2.02 → 2.70 target | Source AR04 reply | Requests before reset | Settings writes | Result |
| --- | --- | ---: | ---: | --- |
| Saved 07 | Present | 918 | 57 | Matched after fresh reset |
| Saved 07 | First missing | 929 | 57 | Rescan, matched after fresh reset |
| Saved 07 | Both missing | 22 | 0 | Stopped with original settings |
| Automatic 07 | First missing | 905 | 45 | Matched its own plan after fresh reset |

Across the full 13 cases, 11 completions passed the fresh-reset scan and two stopped before any write. On the reference case, internal validation flags remained clear during the running session and became set after reset. Internal flags, serial telemetry and an independent storage read are separate observations. Automatic conversion differed from the saved target at 14 bytes in the upgrade example and 11 in the 07 → 05 downgrade. Neither a valid checksum nor a byte-perfect transfer of the plan establishes correct calibration.

### A missing reply and a conflicting reply need different treatment

| Host study | Before | After and remaining limit |
| --- | --- | --- |
| 0.16.7 fragment review | The earlier candidate reported verified storage incorrectly in 12 of 49 split-line scenarios. | Zero false verifications in the same 49. Six late partial replies that would have matched also stopped. Replaying the original 2,733-event migration still stopped at AR2C. |
| Additional boundary checks | Partial prefixes, control replies and waiting values could cross from one request to another. | All 1,029 split conflicts and 1,337 wrong-address cases stopped. All 57 conflicting immediate duplicates stopped and 57 matching controls passed. No incorrect final-memory approval occurred in 2,331 queue cases. |
| 0.16.8 stock.1 → stock.2 | Only 12 of 20 Linux virtual serial checks behaved as expected. A wrong or malformed line followed by the correct line could pass. | 20 of 20 expected outcomes across four versions. Clean and split telemetry controls passed. Conflict and silence controls stopped. |
| stock.6 | Eighteen telemetry split points and a byte-at-a-time control could stop a standalone source check. | All 19 complete, valid continuations passed with unchanged request counts. The reader bounded the wait at 50 ms, 64 further snapshots and 255 bytes. A missing or invalid suffix still failed. |
| stock.7 | A missing final reply could prevent confirmation after the planned writes. | The replay preserved 924 requests and 7,784 input chunks. Only a fully simulated replacement scan completed verification. Silence, a late register reply or a second gap still stopped. |
| stock.8.1 and stock.8.2 | Early 2.02 probes and split periodic frames could end verification. A recorded staged check had 33 changes but neither checksum write. | Changing the startup schedule did not recover the missing reply in replay. Of 1,332 synthetic boundary cases, 333 completed and 999 correctly refused. Simulated continuations could complete the checksum phase. The missing physical suffix remains unknown. |
| stock.8.3 | In 22 of 24 modeled conflicts the prior host reported success despite conflicting control traffic. | All 24 stopped before a write. A separate sweep stopped 1,072 source conflicts before writes and 32 intermediate conflicts before the checksum. Two clean controls completed. |
| [0.16.9][stock169] | Of 49 historic scan replays, 30 completed, 16 had a missing reply, two had malformed input and one had a wrong address. | All 16 missing-reply cases recovered with fully modeled clean continuations. All 32 silence or conflict controls stopped. The 1,024 single-gap controls used read-only comparisons. |

An old matching reply arriving in place of a missing genuine one can still look valid. The protocol has no transaction identifier. Rejecting contradictions improves the quality of a success report. It does not ensure delivery.

## From the model to the FTDI trials

In 0.17.0 pass.1 all 16 modeled stock version pairs matched all 8,192 program words and 256 settings bytes. A separate settings-only run covered ten directed layout changes and seven additional histories. The 17 repairs made 358 EEPROM writes with 358 internal checks and **zero program writes**. Reset after byte eight of a 16-byte settings block left eight committed bytes, no completion and an invalid checksum. A rejected frame wrote nothing. The sequence was not atomic.

The base model completed both application scans in 12 of 16 transfers and 14 of 17 repairs. All seven limitations involved a 2.02 destination. The separate timing fixture completed 14 cold scans by exercising those seven cases at two accelerated timer scales with a periodic external interrupt. Three negative controls retained the failure. See the [stock timing and acknowledgement controls](stock-lab.md). This demonstrates sensitivity to the modeled peripheral inputs. It does not establish what an unloaded board requires to start.

Linux pseudoterminals exercised the production serial adapters without a USB device. A 2.06 → 2.71 transfer sent 7,808 logical program words. A standalone stale-layout repair on 2.71 sent none. The peer compared the program and all 256 settings bytes in each trial.

| Later development build | Change tested | Selected regression result |
| --- | --- | --- |
| pass.2 | Separate source close, power-off prompt, cancellation and loader entry. | 18 checks passed. Cancellation preceded any loader traffic. |
| pass.3 | Allow up to three complete source restarts for clean gaps on the v1.2 migration path. | 73 checks passed, including successive misses and exhaustion. |
| pass.4 | Allow up to two complete intermediate rechecks after verified writes and before checksum work. | 150 checks passed. A changed byte or incomplete frame still stopped. |
| pass.5 | Separate the 2.70 read cadence from write settling. | 152 checks passed. A missing AR48 followed by AR00 in response to AR50 still stopped before a settings write. |

These selections overlap. The [hardware record][pass-two] documents successful stock FTDI upgrades and downgrades in the final build. The four OMF-BL v1.2 programs also matched, but **zero of four subsequent host migrations completed** in that trial. The receiver race is a credible explanation for specific symptoms. A synchronized observation of input and output at the PIC would distinguish intact commands from delivery loss or a return-path error. The saved host records alone cannot do that.

## Evidence index

The following names identify saved development records for maintainers. The private fixtures, captures and controller images are excluded. These results are historical and were not rerun during documentation.

| Study | Records |
| --- | --- |
| 0.16.6 and 0.16.7 | Versioned offline validation reports, `archived-captures.json`, `settings-faults.json`, `faults-final.json`, `pic.json` and `pic-default.json`. |
| Receiver and host candidates | 0.16.7 J3 handoff, Local Continuation and Offline Review, `kit-matrix.json`, `final-matrix.json`, `read_pair_results.json` and `receiver-stats.json`. |
| Independent receiver checks | 0.16.8 stock.2 review, `VALIDATION.md`, four `model-2.*` logs, `order.log`, receiver audit and virtual serial results. |
| Later host behavior | Versioned offline validation reports from stock.6 to stock.8.3, [0.16.9 comparisons][stock169], `ftdi-pic.json`, `stale-settings-pic.json`, `ftdi-202-timing.json`, `ftdi-pty.json` and pass.2–pass.5 checks. |
| Bench and timeline | [Checksum study][dec19], [serial evidence review][serial] and [Pass Two outcomes][pass-two]. The private transfer and read studies overlap some of these summaries. |

[dec19]: https://github.com/OpenMaxFire/OpenMaxFire/blob/47f378ba82f7f4211c92d38688ce3fed58688d71/docs/app/validation-20261219.md
[serial]: https://github.com/OpenMaxFire/OpenMaxFire/blob/7acec1b78fb56cb4b835a86fc4db268bbcdf3316/docs/preservation/serial-evidence.md
[stock169]: https://github.com/OpenMaxFire/OpenMaxFire/blob/3086743cd1e03707dda51d369c95360f5c5405e6/docs/app/stock-qualification-20261220.md
[pass-two]: https://github.com/OpenMaxFire/OpenMaxFire/blob/e1b4de35002725b14d55766659f5b29580fd0398/docs/app/pass-two-20261220.md
