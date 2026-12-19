# OpenMaxFire 0.16.5 • Firmware service preview

**Simulation is opt-in.** This local development build includes Service on the
desktop, browser and terminal. It has real programmer and serial adapters.
[Local validation](validation-20261218.md) covers one isolated, unloaded spare and offline tests.
No physical update, calibration or recovery is certified.

> Modify a stove at your own risk. To the extent permitted by law, OpenMaxFire
> is not responsible for damage, a bricked controller, injury, fire or property
> loss from modifications. A programmer read alone can interrupt the controller.
> Physical service is for a qualified technician with an isolated, cold
> controller removed from operation, outputs disconnected and no mains exposure.
> Never interrupt operation or cooldown. Keep discovery off and do not
> probe, reset or program a mains-connected controller.
> The auxiliary board also has a J5, which carries mains voltage.

## Before using hardware

Use an isolated socket for a removed spare or an electrically isolated
low-voltage fixture with loads disconnected. Disconnect all power and USB
before changing wiring. The PIC needs power for reads and writes. Keep
PICkit target power off on a board or any externally powered target.

On the 9067-0604 main board, J3 serial data uses PIC16F877A DIP pins
25 and 26. J5 programming data and clock use pins 40 and 39. This pin
separation cannot establish isolation or rule out electrical interaction.
J3 and J5 may stay attached only on a fixture qualified for both cables.
Follow any stricter fixture requirements. **Use one interface at a time.**
Stop J3 traffic before PICkit operations. The PICkit can hold the PIC in
reset. Wait for it to finish and confirm reset is released before starting
J3 traffic. Closing a serial port provides no electrical isolation.

## Choose what to change

Extract the entire ZIP to a new folder. Startup is disconnected.
The [image builder](image-cli.md) works without MPLAB. Use
`python3 OpenMaxFire.pyz image desktop` or the **Image builder** entry
in the browser. A preview or export never grants write access.
Only integrated PICkit operations require [IPE 6.20](programmer.md).

Open the desktop launcher or run
`python3 OpenMaxFire.pyz desktop` with Python 3.11+. Windows also accepts
`py -3 OpenMaxFire.pyz desktop`. Use `gui` for the local browser or `shell`
for the terminal. Use Connection to select an adapter explicitly. Opening a port may toggle control
lines. The PICkit is always selected explicitly. Use `--simulate desktop`
or `--profile 2.02 desktop` for offline practice.

Open **Firmware service**. Save a fresh backup, choose **Flash** and select a mode.
Review the target, settings warnings and exact confirmation phrase before writing.

| Flash mode | Connection | Result |
| --- | --- | --- |
| Firmware only | J3 or J5 | Keep the installed loader. Select an application and review any settings conversion. A matching saved `application.hex` can supply the program. |
| Bootloader only | J5 | Keep the exact application and EEPROM. Choose stock, OMF-BL v1.0 or v1.1. The app rebuilds the startup and integrity record. A matching recognized loader HEX is optional. |
| Firmware + bootloader | J5 | Select both together. Device configuration and user IDs come from the target. |
| Restore backup | J5 | Select an earlier verified `controller.hex` from the same controller. Restore the known application, loader and settings. The target identity and configuration must still match. |

**J5 can physically rewrite the whole chip in any mode.** Bootloader only
describes the difference between the original and resulting images. Never
feed a standalone loader fragment directly to a programmer. The service
uses a complete reconstructed image and compares an independent readback.

## First installation or a full restore

1. Install MPLAB IPE and PIC16 device support. After startup, open
   **Service → Service connection…**. **Choose IPECMD…** overrides the
   launcher for this desktop session only. Set `OPENMAXFIRE_PICKIT_SERIAL`
   before launch to select a particular PICkit 3.
   Leave **Power target from PICkit 3 at 5.0 V** off for a controller board.
2. On the isolated controller use **J5 · PICkit 3** and save a full backup.
   Preserve this folder separately. The first installation of v1.1 requires J5
   even if v1.0 is installed. Choose **Bootloader only** and **OMF-BL v1.1**
   to keep the existing verified stock application.
3. The service reads the controller again before programming, writes once,
   then checks a separate export against the plan. Verify firmware, stored
   format and calibration again after restart. A new backup is required
   before another write. Use the same procedure with **Restore backup** and
   the earlier file to return to the saved version.

### If the firmware and EEPROM differ

A successful program commit can leave the earlier settings layout.
For example, a J5 read identified 2.70 with format 04 after the first
settings scan timed out. Firmware 2.70 expects format 07. The service
shows both formats and keeps normal controls unavailable.

Stop serial activity and preserve the entire report. Do not repeat the
transfer. Save a fresh **full** programmer backup in a new folder. Review
the application, loader and settings independently. Use **Restore backup**
with the same controller's earlier verified complete image on the
qualified fixture. Check the new programmer read and the running application
separately. Keep the unit out of service until calibration is verified.
See [the physical recovery result](validation-20261218.md).

### When the PICkit reports no target voltage

The PICkit can be visible on USB while its target voltage input sees no
power. With all power and USB disconnected, check the main-board cable's
VDD and ground contacts. Never try to correct a missing voltage indication
by turning on a second supply.

**Removed PIC in a programming socket only.** If the PICkit is the only
source of power, select **Power target from PICkit 3 at 5.0 V** when
connecting. This requests power during reads, programming and verification
for this session. The PICkit 3 can supply at most 30 mA. J3 is unavailable
in this mode. Unplug PICkit USB before changing connections, even after
a failed read. The setting resets on a new connection.

## J3 with OMF-BL v1.1

**J3 can now save both the firmware and the bootloader.** A program
backup does not contain the chip configuration or user IDs. EEPROM is a
separate read from the running application.

1. To verify or convert settings, first select **Back up settings** on the
   running application. Keep the same controller, app session and J3 port.
   The service can pair this capture with the program backup when the
   recognized version matches. The port alone cannot identify a controller.
2. Select the J3 bootloader connection during a startup or recovery window.
   Look for **OMF-BL v1.1**. Choose the J3 program backup. Detection, backup
   and flashing each need an active window. A valid application normally
   launches about 1.7 seconds after the last reply, so separate actions may
   require another startup window. No software reset of a running stove is used.
3. Allow about 40 seconds for two complete reads at 9,600 baud. The app
   compares 8,192 words per read, including the loader, reset and startup.
   It also checks application integrity. A damaged program can be saved
   for diagnosis and replaced. Matching copies do not fix a bad CRC.
4. Choose **Firmware only** and review the format change. Without a settings
   capture, a known layout change is blocked. Recovery from an unidentified
   application can leave incompatible settings. Verify the EEPROM separately
   before operation. A J3 program backup cannot authorize any J5 write.
5. Confirm with the same controller in a fresh loader window. The app
   compares another read with the backup before sending the first write.
   It then checks each acknowledgement and compares the entire program
   after commit. Keep J3 connected for any settings update. A program
   comparison does not verify the EEPROM, configuration or IDs. With paired
   settings, the v1.1 program-only path checks the running stock application
   identity and all 256 bytes even on same-layout updates. When the preview
   preserves those bytes, this check uses only reads. It sends no settings
   or checksum write. An unanswered application leaves these checks open.

**Stock J3 and OMF-BL v1.0** require a fresh PICkit backup. For these
loaders, or if starting from a full J5 backup, preview the J3 transfer
with J3 idle so the PICkit can recheck the same chip. Select the serial port.
Once the PICkit is idle and reset is released, complete the J3 session on
that controller. Stop J3 traffic and use **Detect** for the independent
full PICkit comparison. A stock interruption may leave a partial
application capable of starting. OMF-BL checks the application CRC and can
accept a full resend if the loader is intact. There is no automatic rollback.

## Try it without hardware

Start with `--profile 2.02 desktop`. Save a full backup. Install OMF-BL
v1.1 using **Bootloader only**. Choose **J3 program backup** and then
**Firmware only** to preview 2.06 with settings format 04 → 05. The
simulator pairs its virtual settings automatically. After the simulated
update, save a new full backup. Choose **Restore backup** and select the
first folder's `controller.hex`. The original 2.02 application and stock
loader should return. Other useful pairs include 2.06 → 2.70 (05 → 07)
and 2.70 ↔ 2.71 (07, unchanged).

The app models these steps in memory. Separate instruction tests execute
the compiled loader. Patch v1 and warm entry need a simulated cold reference
and are available only in simulation. No real warm-entry command is enabled.

## Find backups and logs

The default workspace is `~/.openmaxfire`. Use `--directory` to change it.
Keep the time-stamped folders inside `backups` private.

| File | Contents |
| --- | --- |
| controller.hex | Full programmer backup, including configuration, IDs and EEPROM. |
| program.hex | Physical program memory from the two J3 reads. No IDs, configuration or EEPROM. |
| application.hex | Logical firmware including its relocated startup. Use as a firmware source with the matching version. |
| loader.hex | Reset and 384-word loader area. Use only in the matching loader mode. |
| settings.bin and settings.json | Raw 256-byte EEPROM and reusable settings document when available. |
| manifest.json | File hashes, detected versions, scope and simulation status. |
| program-read, intent, firmware-committed, result, readback or unverified records | Available evidence of reads, planned writes, commits and results. |
| j3-startup.jsonl, j3-loader.jsonl and j3-application.jsonl | Private timestamped loader traffic and any separate application verification during a physical J3 update. Treat these as firmware and settings backups. |
| j3-blocks.jsonl | Acknowledged block numbers and times during J3 programming. A row acknowledgement alone cannot establish success. |

The workspace also keeps `logs/activity.jsonl` plus two rotating archives
at 2 MiB each. The desktop, browser and CLI record actions, failures and
verification outcomes without copying settings, serial traffic or confirmation
phrases into this log. Match the manifest identifier to the first 16 digits
of the SHA-256 of `manifest.json`. The backup folder retains the detailed
write records. A missing result or failed comparison is inconclusive. Keep
the backup, read the controller again and investigate before any retry.

## Settings and supplied files

The catalog covers 2.02 (04), 2.06 (05), 2.70 and 2.71 (07). Same-layout
updates normally keep every byte. For a new layout the preview matches fields
by meaning, preserves identity, reports dropped and defaulted fields and
recalculates the checksum. **Update settings format** is checked by default when settings are available.
The command line also accepts `--no-update-format` to keep the original bytes.
The app blocks an incompatible layout if migration is disabled. Custom
applications always preserve EEPROM.

Automatic physical conversion requires an identified Model 115 with a verified
source application, matching layout and valid checksum. Format 05 additions
use archived settings. New format 07 fields use the paired BixCheck 5.5
calculator with Model 115 corn A and rich wood B defaults. This is for bench
tests. No physical format 07 calibration is on file. Check both banks before
use. A downgrade can discard settings. For a previous exact calibration,
choose the same controller's saved target `settings.json` instead. A supplied
backup replaces the entire layout. J3 requires the identity area to stay unchanged.

Stock J3 sends changed settings through the loader before it exits. OMF-BL
preserves EEPROM during the program transfer. For a layout change,
the app then reconnects over J3, verifies the new stock application identity
and original settings, updates changed fields, asks the controller to store
its checksum and compares all 256 bytes. A failed second step can leave new
code with old or incomplete settings. Keep the controller out of operation
until the required readbacks match and calibration is verified.

For a stock target, select the matching version. Supply an archived Downloader
file or a recognized full PICkit image, or use the internal catalog. A donor
file contributes program code only. For **Custom** use J3 with OMF-BL and supply
a dense Intel HEX of exactly 7,808 logical PIC14 words (0000–1E7F) with a
supported startup vector, or a program archive or complete dump with a recognized valid loader.
OMF-BL keeps the current EEPROM. Verify compatibility independently. The loader
checks integrity. It cannot assess the behavior or trustworthiness of custom code.

If the version is unverified, the app restricts ordinary operation and offers
backup and replacement. Flashing requires a fresh backup covering the selected operation.
The 2.73 demo is a placeholder. No image of that release is included.
Other Bixby firmware versions exist. Please email contact@openmaxfire.com
with the model and version before replacing a rare image. Ask how to share
the firmware privately. Keep IDs and settings private. Nothing is sent
automatically. Original Bixby firmware rights remain with the respective owners.

## Terminal

See the accompanying command-line guide for examples. Use `help service`
inside the shell. Each new process starts a separate session.
