# Research status

Software checkpoint **0.14.0**. The public cable log collection runs through
September 2026. An [undated owner report](../wiki/Bench-results.md#earlier-undated-bench-report) describes
a PICkit 3 read, write and verification through main J5 and entry into both
bootloaders through J3. The board used 120 V AC wall power. No date or raw
logs are available for this session. The report does not establish safe
isolation, a reliable J3 update or an independent readback.

## What an owner can use today

The [app](app/README.md) includes native Tk, local browser and terminal
interfaces. It defaults to simulation. Connected controllers are read-only
in the app. The separate low-level `maxfirectl` utility has different
[restrictions](../SAFETY.md). A successful simulation does not unlock them.

The [MaxFire 110/115 archive](preservation/README.md) covers the supported
firmware versions 2.02, 2.06, 2.70 and 2.71. See the [scope comparison](bixcheck/feature-parity.md).

The checkout-only [spare write diagnostic](guides/disposable-spare-write-test.md)
uses a fixed idle program for the stock loader or OMF-BL v1.0. It is
destructive and requires a matching loader response. Only offline results
are available.

## December 2026 follow-up

The [preservation guide](preservation/README.md#firmware-preservation-guide)
tracks later private experiments separately from this public software
checkpoint. One spare covered all 16 ordered stock pairs under a
J5-backed workflow, with a smaller set of FTDI-only Service trials.
The [December 20 preview record](app/preview-bench-20261220.md) documents
two OMF-CFW v1.2 installations with matching J5 readbacks and failed
automatic reconnections. Cold acceptance remains open for both.
The undated mains-powered report above is a separate observation.

## Development records through Preview 12

The [test record](research-record/README.md) covers the private host,
custom loader, combined 2.71 application and EEPROM conversion trials.
The [result index](research-record/test-records.md) identifies passes,
skips and earlier failures. The 1,810 Preview 12 passing cases describe
software tests. The 99 repeated portable checks are included in that count.
See [outstanding physical evidence](research-record/review-boundaries.md#what-still-needs-evidence)
before comparing this record with a new session.

## Settings research

The [EEPROM audit](reverse-engineering/eeprom.md) indexes 293 named settings
across the four stock applications. Of those, 282 changed a measured result
in the emulator. The [reference audit](../reverse-engineering/eeprom/references/README.md)
accounts for seven fields with no operating lookup and four restart flags
that leave the tested decisions unchanged. The format 05 value at A9A
participates in the checksum. BixCheck skips it and OpenMaxFire keeps it
read-only. The same address holds an active thermostat setting on format 07.
Target calibration and physical restart behavior remain open.

## Bootloader evidence

The [first stock series](app/stock-j3-20261219.md), the
[seven follow-up transfers](app/programming-20261219.md) and the
[format 05 crossings](app/stock-qualification-20261220.md) form the
J5-backed stock matrix. The [Pass Two report](app/pass-two-20261220.md)
records the smaller set of stock plans that proceeded without a J5 file
supplied to Service. It also documents stopped host settings operations
after successful OMF-BL program transfers. See the
[earlier read-only study](app/qualification-20261219.md) and
[coverage by route](app/qualification-matrix-20261219.md) for that fixture's
previews, separate programmer operations and custom loader results.

The [stock loader](reverse-engineering/bootloader.md) and the
[OMF-BL v1.0 prototype](../firmware/openmaxfire/README.md) use different
protocols. Neither provides a supported serial replacement of its own code.
The prototype occupies the existing 384-word reservation and requires a
separate external installation. Its partial HEX lacks the application and
the other device sections. **Do not program that file.**

The [stress study](../research/bootloader/README.md) tested OMF-BL v1.0
and a separate optimized build across 49 source/target pairs each. All 191,296
row-boundary resets answered recovery. All 1,176 sampled complete resends
matched the program and reached application entry twice. Full resident
erasure eliminated J3 recovery. Eight intentionally damaged loaders
reported a successful update but missed the expected entry after restart.
A complete backup, independent full-device readback and restart checks
are separate requirements. A CRC can match an unusable application.

The optimized study addresses startup RAM affecting 2.71 sensor setup
and reports recovery explicitly. It remains separate from OMF-BL v1.0. No test
here establishes safe outputs, verified settings migration or behavior
during a physical programming pulse. No installed-stove flashing path,
running-stove recovery command or panel indication has been released.

OpenMaxFire separates the following kinds of evidence.

- **Vendor-documented**: stated in recovered Bixby documentation.
- **Direct photographic**: visibly established in a preserved photograph of
  serial 5215 or its installed hardware.
- **Statically confirmed**: visible in a preserved executable or firmware image.
- **Emulator-confirmed**: executed from preserved firmware under an explicitly
  incomplete synthetic hardware model.
- **Live-validated**: observed through preserved raw traffic on serial 5215's
  physical controller under the documented test condition.
- **Owner-reported**: observations reported for stove 5215 without independent
  measurement.

## Current API work

The [non-flashing API](api/verification.md) now supports an end-to-end
application workflow on four profiles. Linux verification includes a real
serial driver with a virtual peer and replay of 79 recordings. Native
Windows and macOS runs and installed-stove behavior still need confirmation.

[Configuration](api/configuration.md) now maps 58 settings on 2.02, 71 on
2.06 and 82 each on 2.70 and 2.71. The 2.06 Fuel B thermostat byte remains
read-only. Both fuel calculators matched all 28,080 displayed values in 720
emulated BixCheck 5.x cases. Firmware emulation verified every editable
setting and an exact restore on all four images. The 2.02 readback used
batches from snapshots due to a CCP1 wait. Recovery after interruption has
only been tested in simulation. Physical writes remain disabled.

[Normal control](api/control.md) verifies power transitions and individual
level steps in simulation across all four 2.x profiles. Tests cover all
256 starting and requested selection pairs. The
[archived command windows](reverse-engineering/control-replay.md) separate
an unanswered 2.02 shutdown attempt from the 2.06 Prefill, Cooldown and
eventual Off observations. Physical timing and recovery remain open.

[Factory Checkout](api/checkout.md) now covers all 45 rows in offline
reports. The three paired 5.x builds have full synthetic examples. Firmware
2.02 lacks paired rules for six trim and eight automatic tests. Physical
actuation, timing and cleanup remain unverified.

For [telemetry](api/telemetry.md), the offline sender
tests cover all 256 combinations of running and selected heat across the
four preserved firmware generations. The 2.02 recordings cover selection
changes in Prefill and the 2.06 cooldown recording ends in Off. No preserved
run establishes both levels independently under load. Physical control
remains blocked. Firmware writes are experimental and limited to isolated
bench tests on expendable hardware.

## Executive checkpoint

| Track | Status | Next gate |
| --- | --- | --- |
| Preservation/research | Strong, reproducible corpus; all four preserved firmware generations have external Archive.org items | Recover an authenticated 2.73 image or other missing factory material |
| Python API/CLI | 0.14.0 app and API support simulation, replay and connected reads | More physical read fixtures and evidence-backed semantic coverage |
| Physical control | Exact 2.02 button bytes worked, but high-level execution remains blocked | Prove level changes and bound post-ON UART recovery with machine-verifiable outcomes |
| Physical J3 loader | Generic path remains disabled after the historical block-0 failure. A separate target-powered ADuM1201/manual-reset zero-write command and prototype writer with a single built-in rehearsal are implemented and simulator-tested for the current 2.06-to-2.70 transition | Verify electrical readiness and external recovery, then review the in-session rehearsal and independent readback on expendable hardware |
| Minimal J3 cable | **Physical qualification pending.** P0 is assembled, J3-3 measured 4.95 VDC, isolated 2.06 identity/monitoring and two matching EEPROM backups passed, and FTDI control wires are parked | Characterize partial power and isolation. For an authorized disposable write, collect independent readback |
| Combined service adapter | Preserved protected J3/J5 fallback; design-input package exists | Promote only if P0 electrical/logic gates fail or direct ICSP is required |
| Full replacement controller | Paused engineering reference. [C1 and U608 overlap by 0.53 mm](../hardware/openmaxfire-controller/CURRENT_STATUS.md) in the placement check. Routing and fabrication remain blocked | Resume only after the portable adapter qualifies the shared J3/J5 boundary |

## Established facts

| Area | Finding | Evidence |
| --- | --- | --- |
| Stove | Serial 5215. Reported model is MaxFire 115 | Nameplate photo / owner report |
| Owner manual | Factory installation, operating, and maintenance instructions, document `2020866 REV A`; embedded title identifies Model 115 | Vendor-documented / PDF metadata |
| Thermostat | Rev. A manual: unpowered on/off 24 V thermostat does not start the stove; while running, a call selects the chosen level and no call falls back to level 1 | Vendor-documented; later format-07 behavior still needs live validation |
| Safety interlocks | Door open about one minute causes shutdown; drawer open blocks startup/ash dump and about 20 minutes causes shutdown | Vendor-documented |
| Hopper sensing | Factory wiring diagram shows the hopper over-temperature switch but no hopper-level or hopper-lid sensor | Vendor-documented wiring diagram |
| Controller | Bare-board photographs directly show PCB `9067-0604`, PIC16F877A-I/P, and `10.000` MHz oscillator. The owner report lists December 2005 manufacture and the assembly mark `12/15` | Direct photograph / owner report |
| BixCheck pairing | 5.0.21→2.06/format 05; 5.5.00→2.70/07; 5.5.01→2.71/07 | Vendor package / EXE tables |
| Archived cable identities | The original chip ran 2.02/04. The September 9 isolated-cable session read 2.06/05/21 at 9,600 baud without a firmware update. | Dated live identity captures and the isolated-cable report |
| December stock spare | The two upgrades produced identical 2.70 images, including all 256 EEPROM bytes. The final cold start returned 2.70/07/02. | [Stock Service bench results](app/stock-j3-20261219.md) |
| Spare-chip 2.06 identity | A separately PICkit-programmed controller reports exact firmware 2.06/data format 05/build 21 (`CR0B/CR0C=02/06`, `CR08=05`, `CR0E=21`) | Live read-only J3 capture |
| BixCheck internals | EXEs retain 640/655 COFF function symbols, source-unit names, and fixed tables | Reproducible PE/COFF analysis |
| PC serial | 5.0.21 uses 9,600; 5.5.x selects 9,600 or 19,200; all use 8N1; live 2.02 responds at 9,600 and not 19,200 | `async.cpp` methods plus live capture |
| Firmware | Five images across 2.02/2.06/2.70/2.71 target PIC16F877A and validate as Intel HEX | Deterministic firmware pipeline |
| Recovered 2.02 image | First complete original-chip export: all 8,192 program words, all 256 EEPROM bytes, User IDs, and config `0x3F32`; CP/CPD disabled; additional independent exports pending | Original owner-supplied HEX export plus preservation inspector |
| 2.02 provenance | Dump EEPROM is byte-identical to the independent 2026-08-22 J3 backup; protected loader `0x1E80`-`0x1FFF` is byte-identical to 2.06 PICkit | Deterministic section comparison |
| Firmware identity | CR0B/CR0C constants encode 2.02, 2.06, 2.70, and 2.71 | Cross-version disassembly and live 2.02 reads |
| Requests | Reads are exactly 4 bytes, uppercase, with no terminator; live `CR00` was `43 52 30 30` | `regio()` plus live traffic |
| Responses | Addressed replies are six characters plus LF; firmware emits lowercase hex; live format-04 telemetry uses one-byte `Txxvv` and auxiliary `DWxxyy` lines | BixCheck/firmware paths plus live traffic |
| UART generation | SPBRG changes `0x40`→`0x20`; exact intended PC rates imply a 10 MHz oscillator | Firmware plus BixCheck DCB setup |
| Remote buttons | OFF=`CW0E11`, ON=`CW0E12`, UP=`CW0E14`, DOWN=`CW0E18`; all four produced the expected physical response on firmware 2.02 | BixCheck tables/action paths plus preserved live control traffic and physical observations |
| Telemetry | All 113 periodic producer slots across 2.02/2.06/2.70/2.71 mapped/executed; logical 16-bit fields use adjacent big-endian T slots; 2.71 adds periodic T1E, while 2.06/2.70/2.71 share event T20 | Decoded tables, firmware producers, emulator sender traces, and live 2.06 capture |
| Telemetry conversions | T00 C/F, pot trim, RPM, phase µs, 1/120-second feed values, timer units, and exact T09 display rules recovered | BixCheck update assembly and vendor manual |
| Operating state | Firmware 2.02 emits state RAM 0x4C at T0C; later firmware emits it at T09. Live T0C `20`=Off and `30`=Prefill match exact dispatch families. 2.02 T09 reads unrelated RAM 0x2D and T15 is not a state source | Exact four-version firmware paths plus bounded live Off/Prefill evidence |
| C writes | The synthetic sweep reaches all 63 real handlers and 55 normal exits: CW00-CW0E in 2.02 and CW00-CW0F in 2.06/2.70/2.71. Original 2.02 CW0F falls into NOPs and has no C4 reset handler | Authenticated firmware dispatch plus disposable-clone emulation and 2.02/2.06 regression |
| BixCheck workflows | Generic write lifecycle, logging schema/names, configuration reports, QuickCal/debug/flue/fuel UI construction recovered | Retained symbols, call graph, focused assembly |
| Configuration | Record layout, A-unit ranges, lean-burn transforms, and checksum decoded | All BixCheck EXEs |
| Checkout | 45 reachable tests; identical dormant 46th plate-motor record | Tables plus UI/dispatcher flow |
| Downloader | The early byte-order failure affected three startup words. Later [stock transfers](preservation/qualification.md) used corrected ordering and independent readback. | Preserve uncertain acknowledgements as failures. Expand independent FTDI-only evidence beyond the demonstrated pairs. |
| Emulator | 58 real CR handlers, 63 safe C writes, 113 periodic telemetry slots, and 1,024 A-unit EEPROM reads execute expected bounded paths through real 2.02/2.06/2.70/2.71 code; PICkit emits `EB` for `EA` | Experimental PIC14 harness |
| Physical inputs | Door=CR02.5 (1=open); drawer=CR02.6 (1=open); thermostat=CR06.2 (1=open); fuel=CR02.2 (1=corn); OFF/UP/DOWN=CR01 01/04/08; fan=CR09; feed=CR0A | Static/emulator mapping plus live one-at-a-time cold/off validation |
| 2.06 physical inputs | On checksum-valid 2.06, one-at-a-time door/drawer/corn/thermostat actions changed CR02 `12→32`/`12→52`/`12→16` and CR06 `03→07`, with independent fields stable and all return edges captured | Continuous decoded monitor and exact traffic |
| J10 exhaust sensor | RA4/T0CKI falling-edge count is sampled into RAM 0x34 and returned as CR05. On 2.02 the blower ran as CR05 moved `00`→`0C`. CR05 returned to `00` after OFF | Equivalent four-version producer paths, bounded live 2.02 correlation, BixCheck predicates, and board diagram |
| J9 feeder sensor | RD0 high-then-low wheel cycle is timed while RB1 is active; CR02.4 is current state and CR07 is the scaled interval. 2.02 pre-shifts the latch once; a bounded start/stop changed CR02.4 0→1 and CR07 `1E`→`1F`, then both remained stable for 20 Off cycles. The observed `1F` excludes the `2D` boot initializer and `16` range clamp, proving runtime latch execution | Equivalent four-version paths plus live 2.02 cycle-latch evidence; physical edge polarity, movement per edge, and time unit remain unverified |
| A-unit storage | Firmware reads A00-AFF through PIC16F877A internal data EEPROM registers | Emulator events and bank-aware handler trace |
| J3/cable | J3-1=controller RX/PIC26, J3-2=controller TX/PIC25, and J3-4=target ground. J3-3 traces through about 100 ohms to logic VDD and measured 4.95 VDC to J3-4 on 2026-09-10. P0 wires FTDI orange/yellow through an ADuM1201 and powers its target side from J3-3/J3-4; FTDI red/black stay host-side and green/brown are parked. The separate RTS#/diode-to-J5-1 trial caused resets on port open/close/state changes and is rejected | Corrected continuity/wiring, reported measurement and assembly photographs, prior application traffic, loader evidence, and observed failed reset experiment |
| Board diagram | Online-found MaxFire pinout labels J3 and board subsystems; pictured PCB is 9067-0404 | Preserved image plus visible silkscreen; related-family evidence |
| Factory wiring | Owner-manual page 31 independently labels J3 and the major switches/sensors but gives no J3 pin functions or electrical levels | Vendor-documented; not a J3 electrical pinout |
| Input mux | CR01 button mux recovered; burn-drive switch=CR02.0; fuel selector=CR02.2 (`1`=Fuel A/corn, `0`=Fuel B/wood) | Equivalent 2.02/2.06/2.70/2.71 scanners with version-specific RAM staging, configuration-bank flow, BixCheck predicates, diagram labels |
| Python API | The 0.14.0 package retains the exact-identity policy. Generic loader execution stays simulator-only. A separate manual-reset module adds a structurally zero-write rehearsal and an exact-transport prototype writer gated by one fresh evidence-checked rehearsal, durable recovery state, sleep inhibition, and exact image confirmations | Unit/integration tests simulate one-handle 2.02→2.06 and current 2.06→2.70 lifecycles through all 476/481 blocks, baud handoff, and post-flash verification; the later private stock workflow has a separate transfer record |
| Minimal J3 service/loader cable | P0 is physically assembled: external FTDI, one J3-powered ADuM1201 breakout, J3 only, and manual reset. J3-3 measured 4.95 VDC. Isolated 2.06 identity, ten monitor cycles, and two matching checksum-valid EEPROM backups passed. No optocoupler or J5 branch is fitted | Inspect the verified rehearsal. Repeat testing is optional for reliability studies |
| Combined service adapter | Preserved second option with protected isolated J3 and direct external-PICkit J5 pass-through | Design-input package exists; use if the minimum cable fails partial-power qualification or ICSP is needed |
| Full-controller hardware | The four-layer tscircuit Rev A source implements ESP32-S3, complete J3/FTDI and provisional main-board J5/PICkit service paths, hardware watchdog/latch, thermostat fail-back, protected power, USB, and isolated expansion I/O. Its last two-airwire route predates safety corrections and is obsolete. The track is paused and is not fabrication-ready | Preserve as reference; resume routing and physical qualification only after service hardware closes the shared interface unknowns |
| EEPROM | Three independent A00-AFF reads agree; checksum EFCE matches; format 04, model `Bixby Model 115`, stored serial `2060`, date string `01102007` | Live-validated backup and two raw traffic logs |
| 2.06 EEPROM | Two independent A00-AFF reads agree; format 05 and all vendor calibration/fuel bytes match, but modified identity bytes (`Unknown`, `08282026`) leave stored checksum `D168` unequal to calculated `576B`. `D168` exactly matches the intermediate serial-only edit, proving the date changed after checksum persistence | Live backups, checksum variants, vendor-byte comparison, and real-firmware checksum-path emulation |
| 2.06 checksum repair | One audited `CW0100` changed only A00/A01 `D168`→`576B`; two immediate full reads and one after AC-off/USB-out cold boot were byte-identical and valid. Identity/calibration remained unchanged and monitors had zero timeouts | Exact TX capture, three complete post-write backups, raw-byte diff, and cold-boot validation |
| Format-04 telemetry | ~3.58 s burst cycle; T03 fan trim, T04 feed trim, [T06 exhaust feedback count](reverse-engineering/format04-telemetry.md), T08 flashing-light bitmap with lights 1/4/5/8 live-correlated to `01`/`08`/`10`/`80`, and T0C exact state family plus thermostat bit 08 | Exact 2.02 firmware, live A/B and state captures, control replay, and fault/start captures |
| 2.06 power-up cooldown | T09 changed `10`→`20`, T06/T18 fell to zero, and T04/CR05 tracked the observed fan coast-down. The exact CCP1/Timer1 setup and `0x1518` event threshold yield 877.893 s (~14m38s), matching the live power-up/Off interval | Exact firmware path, raw traffic, decoded monitor, and physical observation |
| 2.06 bounded start/cleanup | Physical ON produced checksum-valid T09=`30` Prefill, T07=`01`, T06=`19`, T18=`5C`, and live exhaust feedback. A first remote OFF was ignored; one retry produced repeated T09=`10` Cooldown. Passive monitoring then captured autonomous Off and fan coast-down; the exact 877.893-second prediction falls inside the preserved transition gap, and later T04/T05/T06/T18/CR05 were all zero with T07/T13 clear | Exact command traffic, decoded before/after captures, raw passive-transition traffic, and physical observation |
| Firmware preservation | Original 2.02 plus the post-J3 full read are preserved. The latter retains EEPROM/User IDs/config and all but three program words. A historical tool constructed a 2.06-program/format-04-data hybrid, but it is explicitly quarantined as unqualified and must not be imported or programmed | Two complete PICkit exports, exact section hashes, J3 audit, and offline tooling |
| Derived PICkit images | Five complete post-J3/pre-calibration predictions are generated from authenticated bases and Downloader sequences; the factory 2.06 Downloader→PICkit relationship reproduces every mapped byte as a golden check | Deterministic loader overlay, Intel HEX round-trip, section invariants, and hashes; physical spare readback comparison pending |
| Fault reporting | Format-04 T08 is an instantaneous flashing-indicator bitmap; the API retains bits across an eight-second observed stream window. Later BixCheck instead exposes T07 display LED, T09 state, and raw T13 Alarm mode | Live 2.02 light-1/light-4/light-5/light-8 captures plus static BixCheck reconstruction |

## Important unresolved items

| Question | Current position | Next evidence |
| --- | --- | --- |
| J3 pin 3 | Passively traced through approximately 100 ohms to PIC VDD and measured 4.95 VDC relative to J3-4 on the current controller. It now powers only the P0 ADuM target side | Repeat under load; measure current/source impedance and all partial-power/ramp states; do not inject external VCC |
| M/I families | Outer dispatch known; CW0D emits `I` plus LF, but general payload semantics remain unresolved | Deeper data-flow analysis or controlled capture |
| Board routing | Full 9067-0604 marking and both PCB sides are photographed. Reported J3 continuity checks cover the pin-3-to-VDD series path. Some routing under components remains unresolved | Additional protected net tracing only as needed |
| Input wiring | Door/drawer/thermostat/fuel/buttons/pots and the J10 blower correlation are live-validated; J9 has partial start/stop support; CR02.1/CR02.7, J9 polarity, and J9 timing remain unresolved | Passive observation or a separately supervised bounded sensor test |
| Telemetry conversions | [Conversions](reverse-engineering/telemetry-conversions.md), [ash estimate](reverse-engineering/ash-estimate.md) and per-field freshness have offline tests | Calibrated reference readings, operating captures and a matching 2.02 vendor application |
| Table-only telemetry | [5.5.01 formats TFD–TFF from DW data](reverse-engineering/auxiliary-telemetry.md). T20 is a display change event on later firmware | Check a 5.5.01 log and screen against simultaneous traffic |
| EEPROM semantics | Live format-04 backup/checksum/identity are preserved; stored serial/date differ from the appliance nameplate and many calibration meanings rely on labels | Compare another format-04 unit or recovered 2.02 BixCheck/firmware |
| Checkout thresholds | Buttons, pots, doors, thermostat, exhaust CR05, feeder CR07, and igniter result bits are mapped; several engineering units/state meanings remain unresolved | Trace remaining manual/no-op cases and conversions |
| Downloader | The [bench matrix](preservation/qualification.md) distinguishes stock transfers, subsequent application replies and independent readback. | Investigate missed or wrong-address application replies and missing loader acknowledgements. Repeat on independent fixtures, including the limited FTDI-only paths. |
| Minimal J3 cable | P0 is built and isolated UART/EEPROM communication is established on 2.06, but module identity, under-load current, partial-power behavior, 5 V logic margin, and manual-reset loader repeatability remain unresolved | Run one zero-write rehearsal; keep RTS#/CTS# and J5 absent, and verify the electrical limits |
| Combined service adapter | Architecture is documented but the independent J5 confirmation, protected power measurements, exact schematic, reviewed parts/footprints, PCB, enclosure, and first articles remain open | Preserve as fallback; close measurements before schematic capture if promoted |
| Full-controller Rev A | The last corrected route reached two airwires with zero multi-net pins and zero cross-net clearance findings, but it predates later safety corrections and is obsolete. Exact footprints, native KiCad DRC, harnesses, enclosure, and first-article tests remain open | Keep paused until service hardware qualifies the shared interface; no board order |

## Current boundary

Read-only J3 access and the four normal-control button bytes are now established
for serial 5215. Exact 2.02 code and bounded live evidence establish T0C state
readback, including Off and Prefill. The direct low-level button path remains
explicitly authorized; the high-level API executor still fails closed because
format-04 level changes and the post-ON UART recovery interval are not fully
qualified.
Firmware 2.02 program memory, EEPROM, User IDs, and configuration are preserved
from the original complete read. A second complete read after the failed J3
block proved EEPROM/User IDs/config intact and isolated corruption to three
relocated reset-vector words. According to the bench notes, an external
programmer restored the only hash-pinned pre-write 2.02 image. The controller
then booted normally and returned matching J3 identity and EEPROM data. No
post-program whole-chip readback or IPE log was retained.
J3-3 is passively traced through approximately 100 ohms to PIC VDD and measured
4.95 VDC to J3-4 on the current controller. It powers only the ADuM target side
in P0. Current capacity and transition behavior remain unqualified.
Later private builds demonstrated corrected loader framing on a spare.
The public configuration and Checkout actuator tests remain simulator-only.
The bare-FTDI/BREAK and
direct RTS#/diode reset paths are retired. The new fixture-specific software
retains one handle, never controls reset, and remains behind the documented
no-backpower, fresh rehearsal, recovery and readback checks. A matching
register readback verifies a byte only, not physical actuator behavior or
overall controller safety.

The [minimal J3 service/loader cable](../hardware/openmaxfire-j3-service-cable/README.md)
is the selected first hardware prototype. The
[combined service adapter](../hardware/openmaxfire-service-adapter/README.md)
remains the protected UART/PICkit fallback, and the
[full-controller PCB](../hardware/openmaxfire-controller/CURRENT_STATUS.md) is a
paused source-level checkpoint. None is fabrication-ready or authorizes an
installed-stove connection. P0 physical work is limited to the staged,
expendable cold-bench procedure and does not constitute a production release.
