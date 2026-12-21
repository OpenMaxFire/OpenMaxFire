# Diagnosing J3 failures from recorded evidence

An open serial port, a bootloader response, a verified program and accepted
settings are four different observations. Record the last **completed**
stage and keep the first error. An apparently similar timeout has occurred
at every one of these boundaries.

[Bench results](qualification.md) · [Image identity](image-identity.md) ·
[December preview records](../app/preview-bench-20261220.md) ·
[Isolated J3 interface](../hardware/j3-interface.md)

## The August failures and what changed

The [session reconstruction](../reverse-engineering/physical-flash-session-forensics.md)
and [Downloader analysis](../reverse-engineering/bixcheck-downloader-protocol.md)
explain why the early failed attempts and December successes can coexist.

| August observation | What survives scrutiny |
| --- | --- |
| 21 sessions, 18 traffic logs, 13,879 probes, 13 identification replies, ten exits | The ten exits were rehearsals with no program data. Multiple probes around one reset share a window. There is no per-reset success rate here. |
| Sessions 003–005 logged 12 first-block attempts, three sum acceptances, no completion | Logging preceded transmission. There is evidence of receipt for at least three. The effect of every attempt cannot be inferred. |
| Later PICkit read found three changed relocated startup words | The low-byte-first encoding explains those changes. The resident, settings, IDs and configuration survived. All 24 archived settings backups agreed. This explains failure to start the application. The earlier missing completion reply remains unexplained. |
| Session 006 restored application communication externally | No saved independent whole-chip comparison of that restoration survives. |
| Corrected senders in 007 and 008 | Neither got to program data. In 008 a series of 5,000 probes included a recorded gap of about 255 ms. That exceeds the modeled first-byte window of about 200 ms at 10 MHz. Actual alignment to reset was unmeasured. |

The stock resident accepts **PIC word addresses** and up to 16 program
words per block, high byte first. Its eight-bit payload sum excludes the
header. Exchanging bytes can leave the sum unchanged. Even a local
success response cannot establish that the intended addresses changed.
The [stock loader study](../reverse-engineering/bootloader.md) also
explains why the old software-reset interpretation is unreliable.

BixCheck groups supplied words from a sparse update. Its reconstructed
retry loop can transmit a 31st copy without checking the result. The
later Service stock route selects the expected history and supplies
all 7,808 logical words in 489 program requests, including a separate
four-word entry. The host then supplies changed settings, with the layout
marker and checksum last when those change, before requesting exit.
An uncertain block stops the transaction. There is no automatic replay.

The stock loader runs at 9,600 baud even when the application uses 19,200.
A request sent to the wrong endpoint or outside the window can yield a
silent port. BixCheck's optional software command is absent in 2.02 and
can leave later applications in an interrupt-disabled loop. Program
entry, application reads and post-startup settings changes have different
timing and failure modes.

### Limits shown by software tests

In the 0.16.8 stock acknowledgement study, the host stopped on all 4,996
detectable injected faults. In another 500 controls the genuine reply
was withheld and a matching, correctly timed old reply substituted. All
500 were accepted. The wire protocol has no sequence identifier to
distinguish those cases. These are selected synthetic faults on one
transition. They give no estimate of how often a physical fault occurs.

The 2.02 startup studies also depend on the external events supplied to
the PIC model. A modeled delay or periodic event is a test input. The
host clock cannot prove the phase of a physical interrupt or the timing
of a byte inside the UART.

## A program can be correct while the settings are wrong

On December 19, private build 0.16.6 used OMF-BL v1.1 to move from 2.02
to 2.70. The 1,952 program rows completed. Application identity first
returned about 31.7 seconds after the first probe. The separate
application-side operation changed 55 data bytes, with the format marker
last. Each immediate read passed. The host logged one checksum request
(`CW0100`). J5 subsequently matched all program words, IDs, configuration
and 254 settings bytes outside the checksum. **Both checksum bytes were
still the old pair.** The total was 8,451 of 8,453 matching locations.

The host log cannot distinguish loss before receipt, an incomplete
command, decoding failure or failure to execute. A later 0.16.7 attempt
stopped during source verification before settings writes. The two
failures need different explanations. No universal checksum constant
can replace computing the sum from the actual target data.

### Does command spacing explain the stale checksum?

Two successful migrations and one failed migration used the same checksum
request. Host times are aligned to its transmit log entry. Negative
offsets precede that entry. The first follow-up in the failed trial was
an identity check. The others went directly to the first checksum byte.

| Application transition | Verified data changes | Last format reply ended at | First follow-up at | First settings status sample at |
| --- | ---: | ---: | ---: | ---: |
| 2.06 → 2.70, passed | 11 | −30.2 µs | +255.754 ms | +4,401.550 ms |
| 2.71 → 2.06, passed | 11 | −66.6 µs | +255.766 ms | +2,029.652 ms |
| 2.02 → 2.70, failed | 55 | −43.4 µs | +255.790 ms | +385.772 ms |

The two 2.70 attempts shared their last 23 requests. The last ten data
writes aligned to within 0.332 ms. The successful attempt had the
shorter final turnaround. Both independent full images agreed everywhere
except the two checksum bytes. Simple host spacing and a stale first
read cannot explain that difference. The log timestamps reflect software
calls and buffered input. There is no wire-level timing measurement.

For the specific 2.70 program, the low four bits of telemetry slot T12
report the latest validation outcome. The failed sample had all four
clear. Replaying the saved prefix with no checksum command produced that
state. Completing the handler with both bytes failing to persist instead
left the format bit set. A subsequent periodic recheck could also set
that bit. Both successes later showed all four bits set. Loss or
misinterpretation of the command fits the observations, but startup
clearing, sample age and other control flow remain possible. T12 is
neither an acknowledgement nor a universal diagnostic across releases.

For OMF cross-format changes the later host compares the intermediate
image, calculates the sum, checks it against the plan and writes only
changed checksum bytes with readback. A final complete comparison is
still needed. Earlier same-layout replacement code can use the
controller's checksum command. The stock resident route places settings
in the transfer itself. **OMF-BL performs no migration.**

## What the receiver study established

| Evidence | Observation | Limit |
| --- | --- | --- |
| Eight post-update scans on 2.70 | 1,415 of 1,420 addressed reads matched. Three returned another address and two had no addressed reply. Only three scans completed. | Scans ended at the first error. Per-request totals conceal the cost of a failed scan. |
| Comparison with independent J5 data | All three wrong values matched the address actually returned and differed from the requested byte. All five failures mapped to predicted starts 26 or 27 in a 29-position ring. | 97 other requests at those starts succeeded. Actual queue position and UART input were unobserved. |
| Timed PIC model | An interrupt during removal of a character could select the wrong digit. 18 of 108 selected cases reproduced a zero high digit. | This accounts for a particular wrong-address pattern. The silent requests remain unexplained. |
| Timing controls | A second stop bit initially removed all 18 errors. Shifting command timing brought the same 18 back. The modeled receiver correction passed both sets of 108. | A timing change can move the vulnerable interval. It does not establish a transport remedy. |
| Separate 25-session review | Eight sessions passed. Of 5,090 settings requests, four of 537 near predicted starts 26–28 and four of 4,553 elsewhere were missing. One first miss occurred at predicted position 9. | A wrap-only explanation fails under this model. Host timing, unobserved input and startup state remain possible contributors. |

A separate analysis of seven read-only batches recorded 60 matching
identity replies. Only two of eight scans finished. Of 999 settings
requests, 993 matched, five returned only telemetry and one returned the
wrong address. In a separate reconstruction of 3,923 requests from
selected captures, none of the eleven missing responses was found later
before reissue. These reviews reuse evidence and have different cutoffs.

In a second timing model, 370 initial starts consumed the four expected
characters. A grid of 2,340 starts varying phase and interrupt latency
produced four silent cases despite intact input. Three selected one
position beyond the ring and one duplicated a character. The in-memory
correction recovered all four and eight neighboring controls. A separate
missing-character control could also reproduce a wrong address. The
physical input stream remains unknown.

The two physical studies in the table use different selections. The
later one includes sessions that ended at identity checks. They should not be pooled.
The [custom receiver](custom-firmware.md#receiver-correction-and-warm-entry)
was assessed separately. A successful installation alone does not resolve
the cause of silence on stock firmware.

## Read recovery and write uncertainty

- Keep unsolicited display and telemetry separate from addressed
  responses. A plausible value at the wrong address is a failure. A later
  correct reply cannot erase a contradiction. A matching stale reply
  arriving only after the request can still defeat host-only checks.
- Record the exact build, phase, accepted bytes and retry allowance.
  For example, the stock.7 OMF policy allowed one clean source gap to
  restart the full scan with fresh identity checks. A final read-only
  cross-format check had its own allowance. An intermediate scan or
  immediate write check stopped on the first miss. A gap in a read-only
  comparison cannot authorize another write.
- The stock.8.3 host work addressed queued and conflicting control replies
  during 2.70/2.71 settings changes. Recorded replay included 924 requests
  and 7,784 input chunks from a migration with an incomplete final scan.
  The 39 original writes remained historical events. Verification did
  not resend them.
- A write echo on 2.02 can occur without a storage change. Conversely a
  missing reply can accompany a completed write. Preserve the intended
  image, determine the actual state independently and reconcile the
  [settings transaction](qualification.md#backup-and-recovery-decisions)
  before considering another operation.

## When the port opens and nothing answers

| Observation | Distinction preserved in the private previews |
| --- | --- |
| Port missing, busy or denied | Opening failed. Attribute no application timeout or loader result. Preview 5 also avoids discarding a working session just to open the same connection again. |
| Port open, no application reply following J5 | Preview 3 requests explicit PICkit reset release on ordinary external reads. Programming holds reset through comparison. A final release read is compared again. Socket power and explicit hold mode follow different rules. Preserve an uncertain release as unknown. |
| USB unplugged from a PICkit still connected to J5 | The programmer can still be connected to reset. See the [December 20 observation](../hardware/j3-interface.md#j3-opens-but-the-controller-stays-silent). Removal and a power cycle preceded recovery. No reset voltage was measured. |
| Input pending before the power-on cue | Preview 6 separates the guided 20-second off interval, a quiet-input check of 400 ms within three seconds and the ten-second identification window. More than 256 pending bytes stops the check. Silence does not establish electrical power state. |
| Transfer acknowledged, subsequent application scan failed | Preview 7 separates required layout from the last complete observation. A read-only verification can be attempted separately. Missing data, a bad checksum and a different valid layout have different meanings. |
| Reconnect task finished | Check whether a session actually opened. Both Preview 11 combined installations matched the complete planned image while their reconnect results were false. |

These are historical diagnostics for a detached, qualified fixture.
The [J5 service guide](../guides/j5-service-safety.md) covers the safety
boundary. No observation here authorizes changing a live connection.
