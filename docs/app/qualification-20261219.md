# MaxFire 115 qualification · December 19, 2026

**Can an owner update stock firmware with just an FTDI cable? No.** The
stock resident can receive both application and settings over J3.
The tested Service workflow also needs a current, complete J5 backup
from the same controller. A separate programmer read verifies storage.
The [route and settings tables](qualification-matrix-20261219.md) list
every ordered application pair.

This review covers private development builds. The public checkout,
its permissions and its flashing restrictions remain unchanged. The work
does not establish safe operation in an installed stove.

## Evidence boundary

| Evidence | Attempts and outcome |
| --- | --- |
| Current physical qualification | 0 boards tested, 0 programmer or serial sessions, 0 writes, 0 cycles. The switch reported off. Board voltage and installed contents remain unconfirmed. |
| Earlier physical stock J3, 0.16.8+stock.1 | One unloaded spare. Three transfers, three full immediate comparisons, three post-cycle comparisons and three eventual cold acceptances. Two of 16 distinct pairs. |
| First cold scan after each stock transfer | One of three passed. Both upgrades needed a new cold start for uninterrupted first-scan evidence. |
| All eight earlier 2.70 scans after the upgrades | Three completed. Two stopped for missing replies and three for wrong addresses. The original failures remain in the record. |
| Current offline checks, 0.16.8+stock.2 | Both supplied archives and all 27 review files verified. All 111 packaged application files matched the source. The combined patch was applied once to the matching stock.1 tree. |
| Private corrections, 0.16.8+stock.3 through stock.5 | Test builds only. No physical validation. Stock binaries and catalog unchanged. |

The operator confirmed isolated low-voltage DC only at the board,
unattended power suitability and both leads connected. This resolves
the earlier conflicting descriptions of the power source for this run.
Both adapters were visible and idle. A read-only check of the mapped
switch reported off. No switch command was issued.

The remaining physical checks include current identification of the
designated spare, absence of appliance loads, the isolated serial path,
dedicated supply connection and disabled programmer power. The IPE 6.20
PICkit profile stores a voltage value. The earlier external-sense command
did not request target power. An enabled flag in a separate profile
belongs to another programmer. None of these observations measures the
present output. The serial and programmer interfaces stayed closed.
There are no fresh starting or final reads and no restore was attempted.

The [original stock record](https://github.com/OpenMaxFire/OpenMaxFire/blob/47f378ba82f7f4211c92d38688ce3fed58688d71/docs/app/stock-j3-20261219.md)
and the [earlier settings investigation](https://github.com/OpenMaxFire/OpenMaxFire/blob/47f378ba82f7f4211c92d38688ce3fed58688d71/docs/app/validation-20261219.md)
are preserved in [PR #5](https://github.com/OpenMaxFire/OpenMaxFire/pull/5).
The [earlier OMF-BL report](https://github.com/OpenMaxFire/OpenMaxFire/blob/63e09ba9968127608708f703141c3530d999980d/docs/app/validation-20261218.md)
covers a different transfer and recovery path.

### Rechecking the earlier stock evidence

All 396 files in the original run manifest and 24 review records verified.
Both stock.2 and stock.5 reproduced each historical target and all 1,486
transmitted programming blocks, including 19 settings blocks. The
application and resident writer did not change. Each target matched the
saved observations before and after a power cycle. The earlier results
therefore apply to the transfer content. They give no hardware credit to
changed backup, error-handling or verification code.

Each comparison covered 8,192 program words, all 256 EEPROM bytes, four
user IDs and the configuration word. Checks separated physical reset,
relocated entry, body, resident and integrity metadata. Archived protection
was off. The exports omitted the read-only device ID, which the tool
reported separately. Firmware identity alone cannot identify a controller.

Independent replay checked both identities around 256 ordered settings
reads on the original baseline and the three accepted cold starts.
All four records had valid settings status. Alarms for missing inputs
were evaluated separately. Twenty incomplete or conflicting controls
failed as expected. The first audit reader mishandled telemetry split
across requests and then lowercase hexadecimal digits. The corrected
reader reassembles unsolicited telemetry and compares hexadecimal digits
case-insensitively. It still rejects missing, repeated and conflicting
addressed responses. No failed scan contributed bytes to a passing one.

## Feature results

| Capability | Strongest evidence | Remaining limit |
| --- | --- | --- |
| Original stock J3 | Two directions previously verified. All 16 ordered pairs passed the stock PIC model and Service simulations. | No other direction or reinstall has full physical evidence. J5 required. |
| J5 | 48 firmware migration cases across three residents with a mocked programmer. Earlier installations and a full restore have independent storage checks. | Current controller, power and post-cycle behavior remain unverified. |
| OMF-BL v1.0 and v1.1 | Each passed 16 application pairs offline. Earlier v1.1 transfers had mixed outcomes. | No complete physical result for the current 04 → 07 host checksum method. |
| Backups | Twenty simulated combinations covered both fuel banks, exports, reopen and reconstruction. | A current same-target physical backup is mandatory. An identical stale reply can evade detection. |
| Conversion | Independent all-byte checks across 16 pairs. Earlier stock hardware covered 04 ↔ 07. | Six format 05 crossings need independent calibration and field review. |
| Standalone settings repair | Offline diagnosis and simulated repair. Same-version J5 firmware plans can logically correct only settings. | No supported live EEPROM-only repair. Whole-chip programming and full restore are separate. |
| Recovery | Prior external restoration, simulated failures and complete resends. | Preserve unknown programs. No general serial rescue or unattended recovery claim. |

### Backup coverage

The running application supplies settings and identity only. Ascending,
rotated and paired comparisons passed on all four profiles. Eight injected
wrong addresses stopped paired verification at the first anomaly. A
comparison produces no backup or write grant. Stock and v1.0 lack full J3
program readback. The v1.1 tests paired a separate settings capture with
two matching 8,192-word reads on each of eight modeled images. Program
readback omits settings, IDs and configuration. The original J5 archive
is needed for full restoration.

J5 settings exports were derived from complete reads. The independent
decoder reconstructed program memory from the logical application and
resident, handling overlapping startup words. Negative cases included
missing, stale, truncated and mismatched inputs. Of 188 checks per build,
stock.2 passed 163 and failed nine. Stock.4 passed 172 with zero failures.
Both had 12 unsupported requests and four inconclusive stale-reply cases.
These totals include guard regressions and simulator-only patch fixtures.

### Transfer and settings checks

- The stock instruction model passed 28 cases over seven source histories.
  A second pass used saved settings from the same spare across 16 ordered
  pairs. The separate chained model exercised the remaining 14 legs.
- Across 84 simulated Service transfers, each resident covered 28 cases.
  The stock path sent 13,692 application and 97 settings blocks. It sent
  changed data before the layout and checksum, then exited. Each OMF
  revision sent 54,656 program rows and kept EEPROM unchanged during
  program transfer. Each then completed 17 application-side layout
  migrations with 34 checksum-byte writes.
- The standalone converter matched 32 complete synthetic images and
  detected all 32 deliberate tail changes. A separate 1,104-case check
  matched the independent byte map. All 720 BixCheck calculator vectors
  passed after installing the optional emulator dependency. The field
  sweep checked 70,230 accepted plans and 3,080 rejected inputs. Three
  historical cross-layout previews with placeholder identity were refused.
- In the PIC model, the saved 0.16.7 mixed state started with the 2.70
  program and old 04 settings. Stock.4 verified the source, wrote 55
  changed fields, verified a complete intermediate scan, computed and
  wrote two checksum bytes and verified the final scan. All 8,453
  locations matched the saved plan. Application status changed to valid
  only after modeled restart. A fresh 268-request check passed. The
  application was already installed in this experiment. No physical
  transfer or new J5 observation occurred.
- The 1,365-case settings fault suite recorded no unexpected writes.
  The host can recover a bounded read gap in some phases. Qualification
  still requires a separate uninterrupted scan. The staged scan and
  immediate write checks must pass without a gap. Source, target and
  intermediate failures are distinct outcomes.

### Failure handling and restoration

The stock host stopped on 4,996 injected faults, with no extra request
after detection. Two clean or fragmented controls passed. At all 500
positions, a byte-identical substitute for a missing acknowledgement
escaped detection. A matching stale application reply with the genuine
reply lost also escaped once on each version. A complete independent
comparison remains essential.

In 47 simulated stock interruption snapshots, the loader answered and
the processor reached an application entry in every case. Ten early or
middle snapshots had unrecognized mixed programs. Full mock backups
remained possible, while Service refused restoration of those unknown
programs. Eleven settings snapshots had invalid checksums. All five
lost-exit snapshots matched storage, with exit confirmation still
unknown. The stock loader offers no separate atomic commit. The model
tests boundaries between stores, without electrical brownout or torn-row
claims.

For each OMF revision the instruction sweep covered 49 source and target
histories, 13,664 row-reset probes, 128 packet bit faults and 63 damaged
boot cases. All 15 truncated prefixes per revision were followed by
successful full model recoveries. A lost commit never triggered an
automatic resend. A service grant, loader response, successful transfer,
matching storage and accepted cold start are separate observations.

The J5 restore study covered 39 synthetic attempts and seven pre-write
refusals. Of 33 unverified attempts, six had exact storage on a separate
read after a lost completion or readback. Six immediate comparisons
matched. In three of those, deliberate later drift outside the old checksum
span was caught by comparing all settings again. Missing identity blocked
restoration. These constructed states do not establish programmer write
order or physical readability after an interruption.

### Private defects and regression evidence

| Initial behavior on stock.2 | Correction checked offline |
| --- | --- |
| Backup accepted an observed contradiction followed by a correct reply in seven tests | Stock.3 applies strict reply checks through the end of the capture. Ordinary monitoring is unchanged. |
| Two J5 settings-backup tests accepted changes since detection | Stock.4 checks against the original detection before accepting the later reads. |
| J3 backup omitted layout warnings in 14 of 174 application tests | Stock.4 separates the application profile from the observed layout. All 174 passed from source and portable application. |
| Five uncertain OMF transfers lost the pending full-image comparison | Stock.4 retains the comparison for full J5-backed plans. A storage match leaves transfer uncertainty and requires a separate startup check. |
| Four explicit contradictory target or programmer reports were accepted alongside success text | Stock.5 rejects conflicting positive identification lines. Silence still cannot establish identity. |

The corrections are private candidates. No write retry, changed
qualification rule, patch approval or modified resident is included.
The 70,794 receiver-queue trials across seven builds reproduced
substitutions. In separate sweeps, versions 2.70 and 2.71 each produced
361 wrong results in 9,922 selected arrival schedules. The selected
schedules cannot predict a field failure rate. The physical cause
remains unknown. No receiver patch was installed.

## Additional Service matrix

A separate mock-adapter matrix completed **1,545 distinct cases in 1,547
attempts**. Two J3 harness setup errors occurred before successful
reruns. One tried to collect system metadata while subprocesses were
disabled. The other was a missing test import. A batch argument error
also stopped the runner before it began any case. These failures were
retained separately. The counts overlap the feature evidence above.

| Stock.2 J5 mode | Cases | Unchanged contents | Changed contents | Distinct application and resident transitions |
| --- | ---: | ---: | ---: | ---: |
| Resident only | 294 | 98 | 196 | 36 |
| Firmware only | 168 | 32 | 136 | 48 |
| Full image | 504 | 32 | 472 | 144 |
| Same-controller restore | 252 | 0 | 252 | 144 |

Each of these 1,218 cases made one mock programming call and compared
all 8,453 locations. Firmware and image cases used both catalog and
selected supplied inputs. The other stock.2 cases were 84 unmodified
J3 transfers and 64 simulator-only patch cases. No physical patch or
application-requested recovery was approved. An independent interpreter
also checked 49 patched-to-patched transfers, seven transfers in each
direction between patched and stock applications, and 56 recoveries by
full resend in simulation.

Stock.4 added 179 checks. All 96 invalid requests stopped before any
serial or programming call. The 44 entry and preservation cases included
eight modeled warm-entry cases with 24 separate sensor refusals. Of 15
OMF fault cases, two stopped before transfer and 13 retained a pending
comparison. Two kept the original program, six left incomplete programs
locked and five stored the intended program with the old settings.
In 24 additional interrupted or misleading restore cases, the program
call never repeated. Twelve images were preservation-only. Three stored
the exact target despite missing confirmation.

The settings study separately compared 62 simulated full restores.
Another 46 same-version J5 firmware rewrites retained every non-EEPROM
location while correcting only settings. Twelve bad-checksum requests
were restricted to full restore. None establishes a standalone physical
settings repair.

## Reproduction

The commands below use the matching private development checkout and
review kit. The public repository alone does not contain those builds.
Use a disposable offline workspace with Python 3.13.5, pySerial 3.5,
Unicorn 2.1.4 for the calculator, gpasm 1.5.2 and a C99 compiler.
The earlier hardware record used MPLAB IPE 6.20 and PICkit 3. No programmer
was invoked for this qualification.

On stock.2 both the source and supplied portable passed 102 focused
tests and 20 virtual serial cases each. The stock.5 portable passed 187
focused tests and all 20 virtual serial cases. A second build reproduced
the same portable archive byte for byte.

Headless discovery with optional PIC tests enabled yielded 1,174 passes
on stock.2 and 1,193 on stock.5, with zero failures. Each recorded 53
individual skips and three skipped class setups covering another 12
tests. The 65 excluded tests require graphical or browser sessions.
Stock.5 discovery ran in four disjoint groups. These are development
suite counts, separate from the public repository checks.

```sh
export PYTHONPATH=src:tests:.
python3 -B -m unittest test_source_freshness test_stock_cold_complete test_client test_settings_addresses test_settings_boundaries test_settings_fragments test_settings_preflight_cli test_source_orders
python3 -B "$REVIEW/pty_checks.py"
python3 -B -m tools.build_service_catalog --check
for check in stock_conversion stock_eeprom stock_202_timing stock_ack_faults j3_matrix j5_migrations migration settings_fields settings_faults configuration calculator
do
    python3 -B -m "tools.verify_$check"
done
python3 -B -m tools.verify_stock_matrix --jobs 4
python3 -B -m tools.verify_pic_settings --full
python3 -B -m tools.verify_pic_settings --catalog-default
python3 -B -m tools.verify_loader_recovery --rebuild --full
python3 -B -m tools.verify_omf_readback --rebuild
python3 -B -m tools.verify_omf_loader --engine python --jobs 2
python3 -B -m tools.verify_omf_patch --jobs 2
python3 -B -m tools.verify_bench_write_emulator
python3 -B -m tools.verify_receiver_queue --full
python3 -B -m tools.verify_receiver_timing --lineage 5215
python3 -B -m tools.verify_receiver_timing --lineage factory
python3 -B -m tools.verify_receiver_application --jobs 2
python3 -B -m tools.verify_receiver_migration --full
OPENMAXFIRE_J3_PIC_TESTS=1 python3 -B -m unittest discover -s tests -v
```

Set REVIEW to the extracted matching review kit. For the portable
checks, place the matching Python application archive before the source
directories on the import path. The private supplemental harnesses use
saved records or synthetic adapters. Counts from overlapping suites
must not be added together as distinct transfers.

## Next evidence needed

1. Requalify the actual fixture and the spare. Obtain two independent
   complete reads in separate sessions, check the backup against the
   expected controller and preserve the reviewed plan before any write.
   Keep the interfaces sequential and programmer power disabled.
2. Prioritize a stock 2.70 reinstall and the untested 07 direction changes
   from that starting state only if the new reads confirm it. Reassess
   each source and any lost settings separately. Hold format 05 crossings
   until their interpretation and calibration are independently supported.
3. Require immediate and post-cycle full comparisons and a separate cold
   start with reset released, no probe, two identities and one complete
   uninterrupted scan. Any uncertain operation needs preservation and
   review before further writes. Never manufacture a failure on the spare.
