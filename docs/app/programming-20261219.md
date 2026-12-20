# MaxFire 115 physical programming · December 19–20, 2026

**A stock owner still needs J5.** J3 carried the new application
and settings through the original bootloader. The tested Service
workflow required a fresh full PICkit backup for authorization.
An FTDI cable alone cannot complete this workflow.

These are private development builds tested on one detached,
unloaded controller with a designated spare and no appliance
peripherals. They leave the public app and its restrictions unchanged.
The results do not establish safe operation of an installed stove.

See the [preliminary qualification](qualification-20261219.md),
[route matrix](qualification-matrix-20261219.md) and
[earlier stock and custom findings](https://github.com/OpenMaxFire/OpenMaxFire/pull/5).
The following counts exclude earlier transfers and simulations.

## Physical results

| Route | Writes attempted | Program completed | Service transfer completed | Immediate J5 match | Post-cycle J5 match | Cold accepted | First cold scan passed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Stock J3 | 7 | 7 | 7 | 7 | 7 | 7 | 5 |
| OMF-BL v1.0 J3 | 5 | 5 | 3 | 3 | 3 | 3 | 3 |
| OMF-BL v1.1 J3 | 8 | 8 | 3 | 4 | 4 | 4 | 3 |
| J5 | 16 | 16 | 16 | 16 | 16 | 16 | 9 |
| Total | 36 | 36 | 29 | 30 | 30 | 30 | 20 |

One attempt means one dispatched programming operation, including
a genuine reinstall. Each failed settings stage follows a committed
program. The difference between Service completion and exact storage
is one v1.1 final scan failure. Its independent checks passed.
Of 49 acceptance scans, 19 failed. These included
16 timeouts, 2 invalid frames and one wrong-address
reply. Incomplete images were held without a cold test.
No partial scan counted as a pass.

Of 11 automatic layout changes, 4 completed the full workflow
and 5 stored the intended settings and passed cold acceptance.
Same-layout transfers, restores and saved-settings corrections are
excluded from those conversion counts. All 6 mismatched images
were preserved and recovered through J5 with new plans. These included
2 same-version settings corrections and 4 full backup restores.
The 16 programmer operations comprised 3 firmware plans,
4 bootloader plans, one complete image plan and 8 full restores.
The count of recoveries includes only actions addressing an actual
mismatch. Returning to the starting image is a separate restore.

A separate audit matched the program contents after all 36 attempts.
It checked 333 serial and programmer sessions without finding overlap.
The spare finished on its original stock 2.70 image.

### Readiness on this fixture

| Capability | Finding |
| --- | --- |
| Stock J3 | Seven new passes cover the remaining directions and reinstalls among 2.02, 2.70 and 2.71. Stock 2.06 needs a permitted baseline. |
| J5 | All four Service modes passed. Each logical change involved whole-chip programming. |
| Custom J3 | Six complete transfers in 13 attempts. Seven stopped during startup or settings checks. One of those had correct storage. |
| Backups | Complete J5 backups were usable for recovery. J3 settings export was intermittent. Only v1.1 provided a full J3 program stream. |
| Conversion | Both 04 → 07 and 07 → 04 passed through the stock resident. Automatic 05 crossings remain on hold. |
| Standalone repair | Two saved-settings corrections kept the installed code identical. No EEPROM-only physical workflow was demonstrated. |
| Recovery | Six verified J5 recoveries after live mismatches. No independent J3 rescue claim. |

## Procedure and evidence limits

The owner confirmed an isolated low-voltage DC supply, no mains at the
board, isolated J3, disabled programmer power and a dedicated supply
suitable for unattended cycling. IPE 6.20 identified the intended
device on the PICkit 3. Switch reports establish commanded state only.
There were no independent voltage or current measurements. Each
Service operation used its own reviewed plan and confirmation under
delegated authorization. All production restrictions stayed in place.

1. Match two complete J5 reads from separate sessions to the earlier
   stock 2.70 reference. Preserve this starting backup. Before each
   action, identify the actual source and save a fresh full backup.
   Compare the proposed target with an independent reconstruction
   and check the allowed differences. Never apply a previous plan.
2. Run one supported Service operation. Record transmitted requests,
   progress, responses and any failure. Keep serial and programmer
   activity separate. A missing or contradictory write confirmation
   stops the operation. Do not resend it automatically.
3. After transfer, compare an independent full J5 export. Check the
   physical reset, application, integrity metadata, relocated startup,
   resident, every settings byte, four user IDs and configuration.
   This covers 8,192 program words and 261 other writable locations.
   IPE reported silicon revision separately. The exported files omitted
   the device ID.
4. Preserve any mismatch. Diagnose before allowing a new recovery plan.
   Only an exact stored image with idle interfaces proceeds to a normal
   cycle and another complete J5 comparison with reset release.
5. Start the application on a separate cold cycle with no programmer or
   loader activity during startup. Require matching identities bracketing
   all 256 settings bytes in one uninterrupted session, expected and
   stored format, valid checksum and affirmative settings status. Keep
   alarm indications on the unloaded board separate. A new read-only
   session cannot erase a failed first attempt. No partial scans were
   combined.

## Stock J3

All seven new transfers used the unmodified resident and unpatched stock applications on one designated spare. Service used 0.16.8+stock.6.

| Application change | Program blocks | EEPROM blocks | EEPROM bytes changed | Cold scan that passed |
| --- | ---: | ---: | ---: | ---: |
| 2.70 → 2.70 | 489 | 0 | 0 | 5 |
| 2.70 → 2.71 | 489 | 0 | 0 | 1 |
| 2.71 → 2.02 | 489 | 6 | 35 | 2 |
| 2.02 → 2.02 | 489 | 0 | 0 | 1 |
| 2.02 → 2.71 | 489 | 8 | 39 | 1 |
| 2.71 → 2.71 | 489 | 0 | 0 | 1 |
| 2.71 → 2.70 | 489 | 0 | 0 | 1 |

The host recorded the actual transmissions, all acknowledgments and exit. A separate decoder matched all 3,423 program blocks and 14 settings blocks to the plans. Each transfer covered all 7,808 logical application words. Identification to exit took 31.246 to 31.647 seconds. All three reinstalls sent the entire application.

Independent J5 comparisons matched all 8,453 writable locations immediately and on a fresh read after cycling. Each included the reset vector, relocated entry, application, resident, metadata, four user IDs, configuration and every settings byte. Each accepted cold start used reset release, a separate normal power cycle with no loader probe, two identities surrounding one uninterrupted 256-byte scan and matching settings status. Unloaded alarm indications were evaluated separately.

Five of seven first scans passed. Five of 12 total cold scans stopped at the opening identity without a reply. Four misses followed the first reinstall and one followed the downgrade to 2.02. The first reinstall passed on a later cold start. The downgrade passed in a new session on the same cold start. No missing response was filled in. A separate receive-only observation with the switch reported off recorded unexpected input before the downgrade. The session ended without transmitting. Three new controls were silent before proceeding. These results do not establish reliable timing or a particular electrical cause.

The downgrade retained 58 fields and dropped 24. Returning to 2.71 used 24 target defaults. Every byte matched the plan and the checksum was correct. Six settings bytes differed from the earlier 2.71 state. A version round trip cannot replace a full backup.

The earlier stock transfers cover two additional directions, 2.02 → 2.70 and 2.70 → 2.02. Together the two studies cover all nine ordered pairs among 2.02, 2.70 and 2.71. Only one physical controller was tested. This does not qualify an FTDI-only workflow or operation of an installed stove.

## What the four J5 modes proved

All programmer operations used PICkit 3 with target power disabled.
These are selected examples. The mode describes the requested change. IPE programmed a complete
image even when the intended difference was confined to settings.

| Service operation | Physical comparison |
| --- | --- |
| Firmware only | Stock 2.70 → 2.02. The stock resident stayed intact. The 35 changed settings bytes matched the plan. Two same-version corrections recovered mismatched settings. |
| Bootloader only | On 2.02, stock → OMF-BL v1.1 changed only the resident and integrity region. The logical application, reset, relocated entry, settings, configuration and IDs matched. |
| Full image | 2.70 with v1.1 → 2.71 with v1.0. The body, one relocated startup word, integrity record and resident changed as predicted. All 256 settings bytes stayed identical. |
| Backup restore | After an incomplete settings update, Service accepted a full restore from this spare. It matched the earlier cold-verified 2.70 with v1.1, including all settings. |

### Backups and entry

The original and v1.0 loaders have no supported full-program readback
over J3. For v1.1, the 2.02 application exported its settings. After
reset release, a generic identification session encountered buffered
startup input. Another settings session timed out at its first identity
request. A fresh capture with the dedicated v1.1 startup check then
paired the complete settings with two matching 8,192-word J3 reads.
Both streams and all settings matched the separate J5 export. The
program streams exclude settings, configuration and IDs.

Both custom loaders passed a 2.06 reinstall with the original layout. A separate full
backup of the same spare established that baseline. The first cold
identity on restore stopped on malformed input. A new session
passed the complete scan. The application then exported all 256
settings bytes in an independent 274-request capture. This matched
the J5 backup. The original format 05 backup and its checksum were
preserved without inventing a field value.

One v1.0 launch ended at identification because the bench coordinator
missed the host readiness signal. The supply switch remained off.
All 101 requests were probes. No program or settings data were sent.
Fresh J5 reads confirmed unchanged storage. A new plan and a bounded
wait for the ready signal allowed the reinstall to proceed.

The receive-only check before the v1.0 2.06 reinstall recorded two
unexpected bytes while the switch reported off. Three further
receive-only sessions were silent. The first check ended before
the loader was armed or any byte was transmitted. A similar
observation preceded one stock transfer. The records cannot distinguish
a buffered fragment from traffic during shutdown or another cause.

## Programmer and custom-loader sequence

Rows follow the seven stock transfers in order. Each build name
is the suffix of the private 0.16.8 version. The settings column
counts intended differences from the actual source. A number in
the last column identifies the first complete passing session.
Held means the independent read did not match the expected image.
A final read gap retains independent storage and cold evidence only.

| Build | Route | From | To | Planned settings bytes changed | Result | Cold session |
| --- | --- | --- | --- | ---: | --- | ---: |
| stock.6 | J5 firmware | 2.70 Stock | 2.02 Stock | 35 | Pass | 2 |
| stock.6 | J5 bootloader | 2.02 Stock | 2.02 v1.1 | 0 | Pass | 2 |
| stock.6 | J3 | 2.02 v1.1 | 2.70 v1.1 | 39 | Final read gap | 1 |
| stock.6 | J3 | 2.70 v1.1 | 2.02 v1.1 | 35 | Settings failed | Held |
| stock.6 | J5 settings repair | 2.02 v1.1 | 2.02 v1.1 | 39 | Pass | 1 |
| stock.7 | J3 | 2.02 v1.1 | 2.70 v1.1 | 39 | Settings failed | Held |
| stock.7 | J5 restore | 2.70 v1.1 | 2.70 v1.1 | 29 | Pass | 1 |
| stock.7 | J5 image | 2.70 v1.1 | 2.71 v1.0 | 0 | Pass | 1 |
| stock.7 | J3 | 2.71 v1.0 | 2.71 v1.0 | 0 | Pass | 1 |
| stock.8.1 | J3 | 2.71 v1.0 | 2.02 v1.0 | 35 | Settings failed | Held |
| stock.8.1 | J5 restore | 2.02 v1.0 | 2.02 Stock | 2 | Pass | 1 |
| stock.8.1 | J5 bootloader | 2.02 Stock | 2.02 v1.0 | 0 | Pass | 1 |
| stock.8.1 | J5 restore | 2.02 v1.0 | 2.06 v1.1 | 57 | Pass | 2 |
| stock.8.3 | J3 | 2.06 v1.1 | 2.06 v1.1 | 0 | Pass | 1 |
| stock.8.3 | J5 bootloader | 2.06 v1.1 | 2.06 v1.0 | 0 | Pass | 1 |
| stock.8.3 | J3 | 2.06 v1.0 | 2.06 v1.0 | 0 | Pass | 1 |
| stock.8.3 | J5 restore | 2.06 v1.0 | 2.02 v1.0 | 57 | Pass | 1 |
| stock.8.3 | J3 | 2.02 v1.0 | 2.71 v1.0 | 39 | Settings failed | Held |
| stock.8.3 | J5 settings repair | 2.71 v1.0 | 2.71 v1.0 | 35 | Pass | 3 |
| stock.8.3 | J3 | 2.71 v1.0 | 2.02 v1.0 | 35 | Pass | 1 |
| stock.8.3 | J5 restore | 2.02 v1.0 | 2.02 v1.1 | 4 | Pass | 1 |
| stock.8.3 | J3 | 2.02 v1.1 | 2.70 v1.1 | 39 | Settings failed | Held |
| stock.8.3 | J5 restore | 2.70 v1.1 | 2.70 v1.1 | 2 | Pass | 7 |
| stock.8.3 | J3 | 2.70 v1.1 | 2.71 v1.1 | 0 | Pass | 2 |
| stock.8.3 | J3 | 2.71 v1.1 | 2.70 v1.1 | 0 | Pass | 1 |
| stock.8.3 | J3 | 2.70 v1.1 | 2.02 v1.1 | 35 | Settings failed | Held |
| stock.8.3 | J5 restore | 2.02 v1.1 | 2.02 v1.0 | 2 | Pass | 2 |
| stock.8.3 | J5 bootloader | 2.02 v1.0 | 2.02 Stock | 0 | Pass | 2 |
| stock.8.3 | J5 restore | 2.02 Stock | 2.70 Stock | 35 | Pass | 1 |

## Why the earlier migration matters

The v1.1 run of 2.02 → 2.70 exercised the previously failing transition
using stock.6. Compared with the old 2.02 source, ten bytes in the unused
format 04 tail differed. The expected checksum came from this particular
image. Earlier checksums cannot substitute for a new calculation.

The loader acknowledged all 1,952 rows. The preflight and post-commit
8,192-word J3 streams matched their respective J5 images. The first
source scan lost a response after 51 bytes. A new scan matched all 256.
Service changed 37 bytes, writing the format last. It verified all staged
bytes with the old checksum still present, then calculated and stored
both checksum bytes. All 39 writes had immediate matching reads.

The final scan stopped after 234 bytes. The two failed requests each
reached the 24-frame limit with 15 telemetry and nine display frames
and no addressed answer. An independent strict replay also flagged
unsolicited and batched messages during startup. They provide no evidence
of fresh settings reads. Service had used its single read recovery on the
source check. The failed receipt stands. No write was replayed.

Once serial activity ended, Service Detect through J5 matched all 8,453
locations. A separate post-cycle comparison also matched. These results
separate a correct stored conversion from an incomplete in-session check.

## Downgrade and settings repair

On the v1.1 downgrade from 2.70 to 2.02 all 1,952 program rows,
commit and both complete program streams matched. None of 16
readiness requests returned the expected reply. The application
sent telemetry and display traffic beginning about 43.3 seconds
into the capture. A different controller message was also present.
No settings write was attempted. This is a failed migration.

An independent J5 read found the exact planned program with all
256 original format 07 settings still present. That left 35 bytes
different from the conversion plan. The checksum was valid for 07.
A full backup preserved the mismatch. The incompatible state did
not qualify for cold acceptance. It was never used for operation.

Service diagnosed the layout conflict separately from an unknown
program or an invalid checksum. The recovery used a fresh backup
and a new J5 same-version firmware plan with the earlier verified
2.02 settings from this spare. The firmware, resident, IDs and
configuration matched the earlier known-good state before repair.
The saved format 04 settings agreed with both a J3 capture and
an independent full read. The plan replaced 39 settings bytes.
The four extra differences versus the interrupted conversion were
in the unused tail, outside format 04 checksum coverage.

The PICkit programmed a complete image. Only EEPROM contents
changed logically. This was a same-version correction with saved
settings. It provides no evidence of EEPROM-only programming or
automatic recovery by J3. The original failed transfer remains
separate from the J5 recovery.

## Second v1.1 upgrade with stock.7

After the verified 2.02 recovery the preflight and preview matched
the earlier 2.02 → 2.70 case exactly. The loader committed the
expected program. A missing source reply after 137 bytes triggered
a new complete source scan. The first ten settings writes verified.
The eleventh had no recorded echo. The following read returned the
requested address with the old value. Service stopped without a
repeat, format change or checksum update. The new final verification
code was never reached.

The independent full read found the planned program, exactly the
first ten settings changes and 29 remaining differences. The original
checksum was invalid for the partial settings. The previous write
was about 96.4 ms earlier. Verification followed about 82.7 ms after
the command. Both intervals occur in successful traffic. The readback
establishes that the new value was absent. Neither the failed receipt
nor its timing identifies where the command was lost.

Service preserved the failed state and restricted the next operation
to full J5 restore. Two new reads agreed with the failure. The chosen
backup predated the failed downgrade and exactly matched the earlier
cold-verified 2.70 image. This external restore is separate from the
failed migration. The 2.02 origin and all intermediate backups survive.

## 2.71 to 2.02 on OMF-BL v1.0

With stock.8.1 the application link was quiet for 60.053 seconds.
A single request received the expected response. Both the complete
source and intermediate scans passed, each with two identities.
All 33 data changes echoed and had matching immediate reads.
A display message and an incomplete two-byte telemetry prefix arrived
after the final intermediate identity. The host refused to start
the checksum writes. No checksum command was transmitted. It is
unknown whether the message would have completed.

The independent J5 export matched the staged image, including the
two original checksum bytes. Only those bytes differed from the
preview. This is a failed migration. The earlier 0.16.6 incident
also left an old checksum but involved a different command path.
The fresh 2.02 backup chosen for full J5 recovery came from this
spare before a verified stock reinstall. Its EEPROM matched the
planned conversion byte for byte. It also restored the stock resident
and associated metadata.

### 2.02 to 2.71 with v1.0 and stock.8.3

The program committed. An application source scan stopped after 219
bytes. Its complete restart stopped after 66. Both requests hit the
24-frame limit without the requested answer. No settings write was
sent. J5 found all the original format 04 bytes intact and 39 differences
from the planned format 07 conversion. The checksum was valid for 04.

Service preserved this state and accepted a new J5 same-version
firmware plan using the earlier verified 2.71 settings. They differed
from the conversion target at six bytes including the checksum.
Restoring the prior settings changed 35 bytes and left all program
words, IDs and configuration intact. This deliberately returned the
spare to its known 2.71 state. The J3 upgrade did not complete.

### Second v1.0 downgrade

The new 2.71 → 2.02 test on stock.8.3 used the exact earlier source
contents and target. The first readiness request after a 60.056 s
quiet interval got a reply. The full source, staged and final scans
passed. All 33 data changes and both host-calculated checksum changes
had fresh matching reads. Both independent programmer reads matched,
and cold acceptance passed on the first scan. The strict wire audit
passed. No split message required the new wait in this physical run.
Only offline cases demonstrate that branch.

After the earlier 2.71 settings recovery, two cold sessions missed
replies and the third passed all 268 checks. Three separate settings
export attempts timed out twice and stopped once on an unexpected
frame. None produced an archive. The complete J5 backup remained
available. A passing comparison is not a successful export.

## Third 2.02 to 2.70 trial on v1.1

Stock.8.3 committed all 1,952 rows and read the program back through
J3. The source check needed a fresh scan. After 37 verified changes,
including the layout byte, the second identity request opening the
intermediate check received no addressed reply. The host stopped
after 80 telemetry and 48 display messages over 12.37 seconds.
It sent neither checksum command.

The interval after the previous response was 25.165 ms, within the
25.099 to 25.355 ms range observed in 12 successful controls.
Replaying the 544 requests and 5,183 incoming chunks reproduced the
stop. This does not isolate a receiver fault or support a simple
increase in command spacing.

The independent J5 read confirmed exactly the 37 staged changes.
Only the two unchanged checksum bytes differed from the plan.
Two more reads agreed. Service permitted a full restore only.
The selected backup from this spare matched the intended 2.70
image at every location. The failed J3 session retains no migration
credit even if the J5 restore achieves the same end state.

The restore matched immediately and after cycling. Five missing
replies and one wrong-address reply stopped six independent cold
scans across three starts. Every one of those sessions had already
passed its opening identity. A seventh session passed all 268
requests, including the status check from ambient telemetry.
The failures occurred with the same complete image that passed first
time after two earlier operations. Both scan orders had failures.

## Same-layout v1.1 transfers

On stock.8.3 the 2.70 → 2.71 upgrade and 2.71 → 2.70 downgrade
completed with 1,952 rows each. The preflight and post-commit
program reads matched, as did both independent J5 comparisons.
Both transfers preserved all 256 settings bytes without any settings
writes. The return matched the exact source. The first 2.71 cold
scan lost one reply. A new session passed. The 2.70 cold scan
passed on the first attempt. These results separate application
transfer with unchanged settings from a cross-layout migration.

## Retesting the v1.1 downgrade

For the new 2.70 → 2.02 test, the full backup's file representation
differed from the earlier source. Two independent decoders found the
same 8,453 values. The records were in a different order. The settings
and the two target previews were byte-identical.

With stock.8.3 the first readiness query after 60.054 seconds received
a reply. The source check stopped after 249 bytes, then restarted
and passed. All 33 data changes echoed and verified. During the
intermediate scan a request after 54 bytes received 15 telemetry
and nine display messages without the expected result. The host
stopped before writing either checksum byte.

The full J5 export confirmed the complete intended program and
all 33 changes with the old checksum. Only two settings bytes
differed from the target. The earlier startup failure did not recur,
but the migration still failed. The selected full recovery image
was the same spare's cold-verified 2.02 with v1.0. All 256 of its
settings bytes matched the intended conversion.

Replay on the same portable build matched 652 outgoing requests
and 5,702 receive chunks. The earlier v1.0 case had an unfinished
periodic message. This v1.1 stop followed complete messages with
no addressed answer. A wait for the rest of a split message would
not resolve this failure.

After the restore, both independent exports matched. Malformed input
at the first identity stopped the first cold comparison. A new session
passed the entire check. Seven additional offline fault controls
stopped as expected. No host timing result identifies the physical
cause of the missing replies.

## Return to stock

A J5 bootloader-only plan returned 2.02 from v1.0 to stock.
The 374 changed resident words and four changed integrity words
were the only differences. Both J5 comparisons matched. One
missing settings reply stopped the first cold comparison. A
new session passed all 268 requests. The restored image agreed
with the earlier verified stock 2.02 on this spare.

A separate full backup restore returned the spare to its exact
starting stock 2.70 with format 07. The immediate and post-cycle
comparisons matched both original reads at every writable location.
The first cold scan passed all 268 requests with valid settings
status. Both interfaces were idle and the dedicated switch reported
off at close. No active write remained.

## Host changes and offline evidence

The stock application, stock resident and settings catalog were
unchanged. The private diagnostic revision after stock.6 keeps layout
and checksum warnings visible after pairing. A failed recapture now
clears stale success information. Seven of nine new checks failed
before the change. All nine passed after it.

Stock.7 gives the final cross-format verification its own single
read-only restart after a clean missing reply. It abandons the partial
scan and requires new identity checks surrounding all 256 bytes.
No write or immediate write check can be repeated. A missing staged
reply still stops before checksum storage. The original failed attempt
and the new pass have separate records.

| Offline check | Result |
| --- | --- |
| Stock.7 discovery | 1,278 passed initially. Ten optional tests skipped and one packaging check failed because versioned guides were absent. With guides and the isolated local test harness, those 11 passed. All 1,289 distinct cases have passing evidence. |
| Packaged host | 166 focused tests, 20 virtual serial source checks and seven migration scenarios passed. |
| Final read gaps | 2,560 modeled cases covered every offset on ten ordered cross-layout pairs after a separate source gap. No extra write. |
| Independent negative controls | 804 rejected across the 268 requests of a renewed session. The tests changed a value, dropped a reply or supplied a match followed by a contradiction. |
| Replay of the incomplete final scan | All 924 outgoing commands and 7,784 incoming chunks reproduced. Silence, late queued data and a second gap failed. Only a synthetic fresh, complete scan succeeded. |

The counts overlap. An exactly matching stale reply delivered while
the genuine response is lost remains indistinguishable on this
protocol. These tests do not establish a hardware cause.

### Format 05

The original BixCheck 5.0.21 numeric lookup and display update
processed 70 of 71 adjustment entries, omitting the Fuel B thermostat
entry at A9A. The original calculator included that byte in the
checksum. In the 2.06 emulator all 256 substitutions with a
corresponding checksum passed the validation flags. The 255 changes
that retained the old checksum failed. The unchanged control passed.
This resolves checksum coverage. The sentinel's operating meaning
and a transferable calibration remain unknown. The six automatic 05 conversions
remain on hold. All field counts here refer to the tested mapping.
Revalidate any revised map against the preserved original settings.

### 2.02 startup

The downgrade exposed an application that produced display and
telemetry traffic without answering early requests. Waiting for
passive traffic alone could leave a working 2.02 untested. Eight
short model runs emitted no unsolicited bytes. The private stock.8.1
host listens for 60 seconds after opening the application link and
then sends a single bounded readiness query. It still requires a new
identity, full source scan and immediate read after each settings
change. Telemetry cannot establish identity. The stock resident
uses its original, separate protocol.

The initial stock.8 candidate mishandled unfinished ambient input at
four boundaries in simulation. A blocked write could count as an
attempt and an incomplete terminal fragment could survive a read-only
comparison. Stock.8.1 stopped all four cases. The independent offline
review passed 1,456 checks and 11 additional transport counter cases.
In eight accelerated PIC trials six answered all 269 queries. Two
format 04 trials missed the first query. All four starting with format
07 answered. Model timing has no direct conversion to bench seconds.

### Bounded handling of a split periodic message

The 2.02 application trace contained 33 earlier partial reads that
completed as valid telemetry or display lines. An earlier identical
prefix resolved after 6.71 ms. The last prefix had no recorded suffix.

Stock.8.2 waits only for a periodic message already in progress at an
idle settings boundary. For each prefix the limits are 50 milliseconds,
64 polls and 255 bytes. The entire line must validate, followed by a
quiet snapshot before the next command. Malformed, unresolved and
unexpected addressed input prevents progress. The earlier receipt
still fails replay. All 333 valid boundary cases and 999 rejection
cases passed offline. On a virtual port a 16 ms continuation passed.
Missing, 65 ms and register-contaminated continuations prevented both
checksum commands. None of these exercises reconstructs unrecorded
traffic on the physical device.

### Source identity on 2.70 and 2.71

For changing settings after a custom transfer to format 07, an
offline check found that an extra contradictory controller
response could precede a correct identity or arrive during an EEPROM
scan without preventing a settings update. Stock.7, stock.8.1 and stock.8.2
allowed writes in 22 of 24 injected cases per build. Stock.8.3
stopped all 24. A separate sweep blocked all 1,072 injected source
contradictions before any write and 32 staged contradictions before
checksum changes. The recorded failures replayed with exactly the
same requests. These guards cannot recover a dropped write.

### Reproducing the software checks

Use the corresponding private Source package and Python 3.13.5 with
the packaged development dependencies. Keep discovery separate from
physical interfaces. The public branch contains documentation only.
See the [prior command set](qualification-20261219.md) for the longer
catalog, loader and settings checks.

```sh
export PYTHONPATH=src:tests:.
python3 -B -m tools.build_service_catalog --check
python3 -B -m unittest -v test_service_repair_status test_settings_target_restart test_settings_handoff test_settings_queue
python3 -B -m unittest -v test_settings_startup_202 test_settings_ambient_202 test_settings_identity
OPENMAXFIRE_J3_PIC_TESTS=1 python3 -B -m unittest discover -s tests -v
```

On stock.8.1, 1,302 of 1,312 discovered tests passed and ten optional
interface tests were skipped. The portable build passed 189 focused
checks, 20 virtual serial comparisons and four additional timed
pseudo-terminal scenarios. Clean rebuilds reproduced the application
and source archives. Bench traces, hardware fixtures, development
code and device images remain private.

Stock.8.3 passed 1,321 of 1,331 discovered tests with ten optional
interface skips. The packaging checks passed 135 source tests.
The portable build passed 208 focused tests and 20 virtual serial
comparisons. Ten additional pseudo-terminal trials produced the
expected results. Counts overlap.

## Remaining limits

- Investigate intermittent application communication with independent
  readback. Keep missing requests, rejected data and unconfirmed writes
  separate. Never count a later good scan as the failed attempt.
- Keep patched application installation and software-requested
  recovery in simulation. These builds permit neither action on the
  physical controller. No destructive interruption was induced.
- A responding loader cannot establish recoverability. Preserve unknown
  code. Retain the original controller-specific image for exact recovery.
- Recheck the EEPROM interpretation as tracing advances. Location,
  checksum coverage and safe operating values require different evidence.
  This bench did not exercise appliance outputs, sensors or combustion.
