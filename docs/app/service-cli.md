# Firmware service from the terminal

For an existing Intel HEX backup, start with the [offline image commands](image-cli.md).
They can inspect, preserve, preview, export and compare files without hardware.
For live service, keep the same shell open for backup, preview and confirmation.
A new invocation starts a fresh session. On Windows, use `py -3` in place of `python3`.

## Set up MPLAB X IPE 6.20 for PICkit operations

OpenMaxFire starts disconnected. Simulation, file tools and J3 run without
MPLAB. Only PICkit operations and explicit setup check for IPECMD. To use
IPE manually, export the full device read and open it with `image inspect`.

```sh
python3 OpenMaxFire.pyz service setup-pickit
python3 OpenMaxFire.pyz service setup-pickit --directory-path "/opt/microchip/mplabx/v6.20"
```

The first command checks the launcher without accessing USB. Add `--download`
to open the official installer link if needed. The second saves the path for
future launches. Substitute your installation folder or launcher file. The
global `--directory` option selects the workspace for logs and backups.
See the [installation steps](programmer.md) for details.

For read-only monitoring on a qualified J3 setup, explicitly select a port
with `--port DEVICE --ack-live` before the command. `--auto-connect --ack-live`
opts into discovery of a single matching FTDI adapter. Opening a serial
port can toggle control lines. Keep discovery off during file and PICkit work.

## Try OMF-BL v1.1 in the simulator

Run `python3 OpenMaxFire.pyz --profile 2.70 shell` to practice offline.

1. Save the original controller and preview a loader change.

   ```text
   service backup
   service plan --route j5 --operation bootloader --loader omf11
   ```

2. Review the preview. To apply it in the simulator, enter `service flash --confirm "PHRASE"`
   with the exact phrase from that preview, including its spaces. Each write
   consumes its backup authorization. Keep the original backup folder.
3. Read the simulated program twice and preview a firmware change.

   ```text
   service backup --program
   service plan 2.71 --route j3 --operation firmware --loader omf11
   ```

4. Confirm the new preview as in step 2. Check `service info` for the result.
   The J3 readback compares all 8,192 program words. Both applications use
   settings format 07.

For a guided update, `service update` combines a **fresh** backup, preview
and interactive confirmation. Press Enter without a phrase to cancel.
Use `help service update` for all options. Use `service plan ... --json`
for a machine-readable preview.

## Choose what changes

| Preview in the shell | What changes |
| --- | --- |
| `service plan --route j5 --operation bootloader --loader omf11` | Install OMF-BL v1.1 while retaining the application and settings. |
| `service plan 2.71 --route j5 --operation firmware --loader stock` | Update firmware on a controller with its stock loader. |
| `service plan 2.71 --route j5 --operation image --loader omf11` | Select firmware and loader together. |
| `service plan --route j5 --operation restore --image "saved/controller.hex"` | Restore a verified full backup from the same controller. Retain the current IDs and configuration. |
| `service plan 2.71 --route j3 --operation firmware --loader omf11 --image "saved/application.hex"` | Use a matching application backup with the installed loader. |

Replace example file paths with your saved files. The loader choices are
`stock`, `omf1` (v1.0) and `omf11` (v1.1). J3 always keeps the resident loader.
J5 defaults to `image` if you omit `--operation`. The PICkit can rewrite the
entire chip even for a loader-only change. The app reconstructs the target
from your backup and checks the result.

## Physical backups

**Bench testing only.** Read the [service guide](service.md) and
[PICkit precautions](programmer.md) before connecting hardware. A programmer
read can interrupt operation. Use a removed spare in an isolated socket
or a cold, isolated low-voltage fixture with no mains or loads. Disconnect
all power and USB before wiring changes. Keep PICkit target power off on
boards and externally powered targets. Both cables may stay attached only
on a fixture qualified for both. Stop J3 traffic before using the PICkit.
It can hold the PIC in reset. Finish programmer operations and confirm
reset is released before using J3. Closing a serial port cannot isolate it.
Modification can brick the controller, damage the stove or cause a fire.
OpenMaxFire is not responsible or liable for damage from modifications.

- **Complete controller on J5.** Use `service backup --pickit --bench`. This
  saves `controller.hex`, including IDs, configuration and settings. A full
  backup is required for J5 writes and for stock or v1.0 J3 updates.
- **Removed chip in an isolated socket.** Only when the PICkit is the sole
  power source, `service backup --pickit --bench --socket-5v` requests 5.0 V
  from the PICkit 3 (30 mA maximum). This option also works with
  `service pickit --bench` and `service update --pickit --route j5 --bench`.
  It applies to the current PICkit connection, including subsequent reads,
  writes and verification. Never use it on the controller board or with
  another supply. Unplug PICkit USB before changing connections.
- **Program on J3 with v1.1.** In a live shell, save `service backup --settings`
  while the application is running. Keep the same controller, port and
  session. Use `service loader COM8 --bench` during the bootloader window,
  substituting the actual port. Use `service backup --program` for the next
  bootloader window. Allow about 40 seconds for two matching reads. The
  combined command `service backup --program --j3-port COM8 --bench` requests
  detection and readback in succession.
- **Backup scope.** J3 saves `program.hex`, `application.hex` and `loader.hex`.
  Check whether the preview includes a separate settings capture. J3
  program memory excludes EEPROM, configuration and user IDs. A J3 backup
  cannot authorize a J5 write. Never use `loader.hex` alone as a full image.
- **Settings migration.** Leave format updates enabled. For layout changes,
  check retained, reset and dropped values and all warnings. A dash means
  no value is available for that layout. A saved target profile can
  be selected with `--settings-backup "saved/settings.json"`. Confirm the
  format and calibration after restarting.
- **J3 verification.** Read the settings verification status separately from
  the program result. With a v1.1 program backup paired to settings, a
  stock update that preserves all settings bytes checks the running
  application and all 256 EEPROM bytes using reads only. An unavailable
  or unverified EEPROM still needs an
  independent check. A program match alone cannot establish settings
  integrity. Complete any pending external comparison before further changes.

Physical confirmation requires `--bench` as well as the exact phrase. Keep
the backup, manifest and write records together. If verification fails or a
reply is lost, inspect the actual contents before deciding whether to retry.
For unsupported firmware, contact contact@openmaxfire.com or open a GitHub
issue with the model and version. Keep identifying data and HEX files private.
