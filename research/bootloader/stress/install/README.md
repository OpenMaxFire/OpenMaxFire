# First installation and damage to the boot area

These tests model an external programmer by placing memory contents into an emulator. The scripts never open a port, invoke a programmer or export a combined device image. They use the two original PICkit reads and five predicted, pre-calibration layouts from the local derived-image manifest. Both loader versions are tested in memory.

From the full OpenMaxFire checkout on Linux, point STRESS to the extracted suite directory that contains the install and support directories. Use Python 3.12 with assertions enabled, gpasm 1.5.2 and a C99 compiler named cc.

```sh
export PYTHONPATH="src:.:$STRESS/support" PYTHONDONTWRITEBYTECODE=1
python "$STRESS/install/install.py"
python "$STRESS/install/install_interruptions.py"
python "$STRESS/install/resident_integrity.py"
```

## Reading the results

- **install.json** compares an in-memory conversion against the independently composed expected program. Only the validity record and resident code are replaced. The physical reset, application, relocated startup, configuration, IDs and archived EEPROM are preserved. The Python PIC interpreter checks cold handoff and application status, identity and stored settings format. The 2.02 fixture supplies Off after handoff because CCP1 timing is incomplete. Configuration and IDs are compared as data only. A matching format alone cannot qualify calibration.
- **install-interruptions.json** uses the C interpreter. Erasing the entire resident code area while keeping the reset vector and application intact produces an instruction loop that ignores incoming traffic. Direct in-memory restoration of the resident code simulates an external repair. The six other scenarios per layout keep the loader and reset vector intact. Each requires a delayed identification response, a complete serial replay, exact comparison of all 8,192 program words and two application entries. These replays test program memory only.
- **Additional synthetic prefixes** in that file put back the first 0 through 93 of the 94 resident rows on the original 2.02 layout, with or without a valid application marker. Each observation is limited to one identification attempt over four million instructions. A reply alone cannot verify the entire loader.
- **resident-integrity.json** removes one four-word row of resident code at a time on the 2.02 layout. It checks unattended startup, then resets and probes identification. A normal reply triggers a complete 2.71 stream in the emulator. Successful commits require the expected replies and comparison of the entire program against the target with the original simulated damage retained. This assesses what application verification can and cannot detect.

Cuts and damage are constructed fault states. They predict neither PICkit sequencing nor the likelihood of electrical failures. A model limit means the interpreter rejected an unsupported state. No reply in a bounded trial alone cannot prove a permanent loss of communication. C stops at the application entry address. The tests do not model supply collapse, physical programming pulses, chip damage or a running appliance.

## Observed counts

Both builds completed all seven conversions. Each changed 378 words within the reservation, and all five predicted pre-calibration cases per build retained an older settings format. Across both builds 84 damaged or incomplete applications with the loader intact were recovered by complete serial replay. All 14 simulated resident erasures required external restoration.

The 376 strict-prefix cases produced no valid identification. Of these, 347 stopped at a C model limit (343 stack checks and four flash padding checks). The other 29 exhausted the instruction budget. These 376 cases remain inconclusive with respect to physical bricking.

In the separate single-row survey, 92 of 188 pre-damaged loaders identified normally. The probe sent a complete 2.71 stream to each responder and inspected its replies. A real updater should stop immediately on an incorrect reply. Among the 24 cases that provided all expected replies, 16 reached 2.71 on cold reset despite retaining the damaged loader. Eight failed to reach the expected application within the reset budget. In six of these, the application and validity record were both correct. In the other two, the application matched but all four validity words differed. This is why an independent comparison of the entire programmed chip matters, even after a successful application comparison or version read. These are constructed fault counts, not a failure rate for normal updates.
