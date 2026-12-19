# Local validation · 18 December 2026

This 0.16.5 development build starts disconnected. Use Python 3.11 or newer.
Run `python3 OpenMaxFire.pyz image desktop` to inspect a backup without a
programmer. For a local browser use `python3 OpenMaxFire.pyz gui` and
choose **Image builder**. Keep backups private.

## Physical evidence

One unloaded Bixby MaxFire 115 main board, PCB 9067-0604, held a designated
spare PIC16F877A. The owner confirmed isolated low-voltage DC, no mains at
the board, no loads and programmer output off. No tests ran on the earlier
mains setup. The original 2.02 PIC was excluded. No voltage magnitude,
current, isolation measurement, wiring photograph or calibration was
obtained in this run. Successful detection does not resolve the
earlier power-load hypothesis.

* **J5.** Debian, IPE 6.20, PIC16Fxxx_DFP 1.6.156, PICkit 3 Midrange
  01.56.09. IPECMD reported target voltage present and silicon revision 8.
  Three independent full exports and a fourth pre-write read matched.
  No supply cycle occurred between reads. Record order varied. The HEX
  exports omitted read-only device ID, so the log supplies that evidence.
* **Before.** The installed program matched the factory 2.06 application
  and the local H1 derivative of OMF-BL v1.0. The original raw export
  SHA-256 was `553c3e2c90e284bb23c1bee51a3f8c477a7e5a8951f1f2061a678f5ae46c2334`.
  Only the original spare's own backup may serve as its H1 fallback via
  external IPE. Integrated Restore requires a catalog loader.
* **Upgrade.** The file builder produced a complete target from this backup.
  SHA-256 was `581b73bec470cf0423902b9eddfcf9c2ca842fd8933f2aa422eb9ddb7e8388b3`.
  Exactly 277 resident words changed. The local Python programmer requested
  one full program and verification with tool power off. IPE reported
  erase, program and verify success. A separate IPE process read the target
  back. The builder and a second Intel HEX decoder agreed on 8,192 words,
  256 EEPROM bytes, four 000F IDs and configuration 3F32. The application
  CRC-32 stayed EB25A180, the format stayed 05 and the checksum stayed 7068.
  Independent export SHA-256 was
  `4da05feb909d383ac994cd2c3de4e33cfb25d5edc196899145f00a32f15a2745`.
* **J3.** The target-powered isolated cable used an FTDI TTL-232R-5V-WE,
  exclusive 9,600 baud 8N1 with flow control off and DTR/RTS inactive.
  The two adapters remained attached for sequential checks. After a separate
  PICkit read with reset release, the first application CR00 timed out.
  A later connection saw T and DW frames, two matching 2.06 / 05 / 21
  identities and all 256 EEPROM bytes. The first loader exchange on a
  different reset contained `00 0A B1 4A FF FF`. The host stopped on
  unexpected bytes. On a new reset after a passive listen, the exact
  `B1 4A FF FF` reply and two complete 16,384-byte J3 reads matched v1.1
  and the J5 program. No write was sent during those probes.

* **Same-version transfer.** The v1.1 service sent 2.06 over J3 in
  1,952 ordered rows. A separate decoder checked all 1,957 requests,
  acknowledgements, the commit reply, timing and both full program streams.
  Host elapsed time was 97.49 seconds. No EEPROM writes were requested.
  Independent J5 matched all memory. The source and target were identical,
  so the comparison alone cannot prove that cells changed. CR00 timed
  out 28 seconds after transfer. After another J5 read with reset release
  and 33 seconds of listening, 268 read-only requests confirmed the two
  identities and 256 settings bytes. An initial 00 0A fragment is logged
  separately. Autonomous application handoff on that first run is unresolved.

* **2.06 to 2.70 over J3.** The first attempt stopped on extra bytes in
  the HELLO reply. The recorded single request contained no BEGIN or
  data. Fresh exports confirmed the unchanged 2.06 image. A separate
  startup check and new transfer then verified the exact loader, pre-read,
  1,952 acknowledged rows, commit and the full 2.70 program. The host
  recorded 97.49 seconds from the first transfer frame through readback.
  At 19,200 baud the readiness phase included unsolicited CR1100 and delayed
  CR0000 lines. The host treated neither as a settings check. CR00 succeeded
  about 31.7 seconds after its first request. The settings step confirmed
  2.70 / 07 / 02 with the original format 05 still stored, then read all
  old bytes, wrote 11 changed fields including A02 last, and requested
  checksum recalculation. Exactly 13 bytes changed. A new connection
  verified the two identities and all 256 final bytes. The independent J5
  export matched the complete intended image, including the v1.1 loader,
  format 07 and checksum F8E7. This was a bench conversion with 70 retained,
  12 defaulted and one dropped setting. It establishes no calibration.

* **2.70 to 2.71 over J3.** The separate startup check captured `00 0A`
  before transmission and a clean v1.1 identification after the quiet
  interval. The transfer took 97.51 seconds. A separate decoder checked
  1,957 requests, all 1,952 acknowledgements for data rows, CRC-32
  0E1050BF and both complete program streams. J5 confirmed the full
  target, including all 256 unchanged settings bytes. On its first
  connection the running application reported 2.71 / 07 / 00. It returned
  the correct bytes from A00 through A24. AR25 timed out after 128 frames
  while telemetry continued for 15 seconds. No program retry was made.
  A separate reset and a slower scan reproduced that timeout. When sent
  first, AR25 worked. Another scan saw `AR0b30` in response to `ARAB`.
  The wrong address was rejected. A final diagnostic scan used 25 ms
  pacing and a 24-frame bound. It repeated only ARFE, then confirmed
  both identities, all 256 bytes and checksum F8E7. The reason for the
  intermittent missed responses remains open.
  The diagnostic allowed three gaps, one extra read per address.
  The packaged service limits this to one extra read in the entire
  unchanged 2.71 check after a paired J3 backup. The integrated change
  was tested with memory transports. The diagnostic was the physical test.

* **2.71 to 2.06 over J3.** The service used the settings backup from
  this spare's earlier 2.06 session. An independent decoder verified
  all 1,957 requests and both program streams in 97.48 seconds. CR00 was
  accepted after 31.96 seconds. The application restored 11 fields,
  recalculated the checksum and returned all 256 expected bytes. A
  second connection confirmed the two identities and the whole EEPROM.
  The independent J5 export matched the pre-upgrade v1.1 baseline at
  every address. The host recorded a DW0300 telemetry line split across
  the AR6E request. Its own addressed response arrived separately.

* **2.02 on the unloaded board.** A complete, spare-specific J5 image
  used the known 5215 2.02 application with v1.1 and matching format 04.
  The conversion retained 58 fields, dropped 13 and changed 47 bytes.
  Target SHA-256 was
  `a24ad4979e048e603520d5fbb21f6a09be83ffb8b3d3decfe5e0aa5b23703af6`.
  A new J5 export matched every address. After release without a loader
  probe, the host saw just `00 0A` before a CR00 timeout at 40.5 seconds.
  A separate connection on the same boot answered at about 90 seconds.
  Two identities reported 2.02 / 04 / 00. All 256 EEPROM bytes matched
  with checksum 77BA. The interval between probes was unsampled. This
  rules out a universal failure to communicate on an unloaded board.
  It does not establish the minimum startup time or cause of the delay.
  After another reset v1.1 answered both probes and returned two complete
  8,192-word streams matching the separate J5 export.

* **Inputs.** Two read-only 2.02 samples returned CR02 F7 and CR06 07.
  The decoder reports firebox door open, ash drawer open and thermostat
  open. T08 alternated between 00 and 38. The later firmware profiles
  use different telemetry. On 2.06, 2.70 and 2.71 the initial captures
  showed T13 28, including bit 08 for a door warning and an unresolved
  bit 20. Most T09 samples decoded as Cooldown. These are controller
  reports. No direct sensor measurements, loads or switch simulations
  were involved.

* **2.02 to 2.70 over J3 stopped at the settings check.** The modeled
  update had passed with this spare's saved format 07 settings. On the
  board, all 1,952 rows were acknowledged. Both complete program streams,
  the commit and CRC-32 9DDFE25C passed. The running 2.70 application
  reported 07 / 02 and returned A00 through A03, including the old
  layout 04. AR04 received 128 unrelated frames in 12.18 seconds without
  a matching reply. No AW or CW request was sent. A new independent J5
  read showed the precise 2.70 program with the previous 256 format 04
  bytes, checksum 77BA. All 57 differences from the intended target were
  in EEPROM. This transition failed. No block or settings write was retried.

* **External recovery passed.** Fresh J5 reads confirmed that mixed
  state. Service saved it and used **Restore** with this spare's full
  2.06 / 05 / v1.1 read. The restore changed 7,383 program words and 47
  EEPROM bytes. The same resident loader, IDs and configuration were
  preserved. The independent read matched all 8,453 writable addresses
  and the SHA-256 of the earlier 2.06 v1.1 read.
  One more full read with reset release matched too. The final J3
  session captured `00 0A` before the first request. The separate
  decoder then confirmed 268 read-only responses, including both
  2.06 / 05 / 21 identities and all 256 original settings bytes.
  Two input samples again returned CR02 F7 and CR06 07.

A PICkit reset release does not establish a power-off cold boot.
This run cannot qualify combustion, attached loads, sensor operation,
power-loss recovery or general reliability. No physical stock-loader
transfer, custom patch, destructive fault injection or H1 reinstall was
performed. The tested J3 transfers used OMF-BL v1.1 with stock applications.

**Next physical test.** On the same qualified fixture, power-cycle the
restored spare under operator supervision with the programmer idle.
Time the first application reply without a loader probe, verify the
settings and compare a new J5 read. Investigate intermittent application
read loss with read-only traces before repeating a layout change.

### Startup finding

Run `python3 -m tools.compare_loader_startup --clear-2c --hello`
with the source paths from BUILD.txt to reproduce the model comparison.

In the zero-initialized PIC model the v1.1 loader left RAM 2C at 25 hex
for 2.06. For 2.02, 2.70 and 2.71 the values were A4, DF and 10.
Stock 2.06 read it at PC 031F. The first ADCON0 write at 0328 became A9
instead of 81 for stock or H1. Sending HELLO masked the difference.
The first 100,000 application instructions also showed ADC trace
differences on 2.02, 2.70 and 2.71. One simulated extra clear of 2C
restored the ADC trace for all four versions, with and without HELLO.
An early branch still used FF instead of 00 from RAM 70 or 71. No physical
ADC measurement or firmware patch was made. Keep this combination on an
unloaded bench. Check startup both with and without a loader probe.

## Repeat on a qualified fixture

1. Read the safety and service guides first. Use an isolated socket for
   a removed spare or a qualified isolated low-voltage fixture. Disconnect
   all power and USB before wiring changes. Leave all appliance loads
   disconnected. One program must own the interfaces. J3 traffic must
   stop before using J5. Closing a port provides no electrical isolation.
2. Use a powered target with PICkit power off for the external arrangement.
   Record the power source, voltage and current separately. In IPE use
   PIC16F877A and PICkit 3. On Debian run IPECMD from its installation
   directory. Save separate full reads with `-GF<absolute-path>`. Compare
   decoded addresses and values. Preserve all differing files and stop if
   contents disagree.
3. Preserve the original and preview a loader-only change. Review the target
   and restore path. Program only a complete, target-specific reviewed HEX.
   The integrated programmer re-reads first, requests one full program and
   verify, then opens a new read process. Stop on any ambiguity. Compare a
   separately exported read again after a power cycle when available.
4. For this fixture a **separate** IPE read with `-OL` requested release
   from reset. Wait for the programmer to finish. With no loader traffic,
   allow time for the application to start. Check the exact identity, all
   EEPROM bytes, telemetry and any fault indicators separately. Do not
   infer a missing sensor or failed boot from silence alone.
   If 2.02 is silent at 40 seconds, try a separate read-only identity
   check at about 90 seconds on that same boot. This diagnostic uses a
   longer interval than automatic post-commit readiness polling. An
   unverified migration must stay unverified until independently checked.
5. For a new loader window, stop serial traffic first. After reset release
   and IPE exit, use exclusive J3. Observe startup input before the probe.
   Require an exact reply and quiet framing. Keep any extra bytes as
   evidence. With v1.1 take two matching reads and compare with J5. Pair
   settings from the same running app separately.
6. Start with the same application and layout. Review a fresh plan and keep
   the same target. Verify the pre-write program, every response, the full
   post-commit program, the running application and the independent J5
   read. Save the logs. Missing final acknowledgement or any discrepancy
   requires a new read and diagnosis before any further write.
7. For the return trip choose the **saved settings** for the exact original
   application and controller. In the tested offline 07 to 05 case, default
   field conversion left 11 bytes different from the original. Supplying
   the matching saved settings restored all 256. Preserve both backups.

## Independent offline checks

Run the commands in BUILD.txt from the extracted source. Use a new private
output directory each time.

1. **Files.** The 2.02 test-only v1.0 to v1.1 change replaced 362 resident
   words. All other regions matched, including startup and all 256 settings
   bytes. The independent check covered 8,192 words, reset, CRC 9AA4CE86,
   IDs and configuration. Restore matched every decoded address. Damaged,
   truncated and partial images were rejected. Fixture outputs stay offline.
2. **Installation.** Native, browser and CLI tests exercised disconnected
   file actions, missing IPE, stale plans and separate readback comparison.
3. **Recovery.** Both rebuilt OMF loaders passed 49 application transitions
   each in the C PIC model, 13,664 reboot probes per build, 128 single-bit
   faults, 393 address errors, 63 corrupt boots and seven failed CRCs per
   build. Each recovered after 15 truncated prefixes. A lost final reply
   remained unverified. Stock could start a mixed image after interruption.
   A complete 489-block resend restored the modeled program.
4. **J3.** A host simulation exercised all 48 ordered source/target and
   loader combinations across 2.02, 2.06, 2.70 and 2.71. The simulation can
   inspect virtual memory even when a protocol lacks readback. Stock and
   v1.0 still require external comparison. Invalid or unavailable EEPROM
   cannot authorize format migration. Additional PIC14 tests used the old
   EEPROM with the new application. Four cold and four uninterrupted loader
   handoffs verified 2.06 to 2.70, 2.70 to 2.71 and two return strategies.
5. **Programmer.** Tests distinguish VDD problems, USB denial and conflicting
   power modes. Failed serial closes block programmer access. The default
   never enables tool power. No replacement hardware was built.
6. **Custom firmware.** Patch v1 stayed in simulation. Seven layouts, 49
   transitions, 56 interruption and resend cases, corruption checks and
   the off-and-cool boundary were exercised. The model uses a CCP1 startup
   assumption for 2.02. No conclusion about a bare 2.02 board follows.

The unmodified 2.02 emulator stalled in the CCP1-dependent startup
region with both the old 05 and matching 04 EEPROM. After applying the
documented Off-state assumption to a model only, a continuous session
stalled on request 166. A separate calculation using cloned 32-byte
reads reproduced the intended migration. That test covers the conversion
math only. No corresponding workaround was used on a real PIC.

The extracted source kit used for the original run lacks 16 inputs needed by selected historical tests. These include
a derived PICkit manifest and five images, preservation metadata, stock
archives and extracts, and three EEPROM captures. The initial run reported
six missing-file errors. In a separate private copy the 19 affected tests
passed with hash-checked local inputs. The complete repository already has the historical inputs. The new raw
bench captures and controller backups stay private.
