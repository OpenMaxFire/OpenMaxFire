# PICkit 3 and full backups

**Experimental local adapter.** The unit tests use a simulated process. A [separate bench run](validation-20261218.md) used IPE 6.20 on Debian for a full read, program and independent comparison on one powered spare. A programmer read can interrupt the running controller or leave it held in reset.

> **Modifications are at your own risk.** To the extent permitted by law, OpenMaxFire is not responsible or liable for malfunctions, a bricked controller, stove damage, fire, injury or property damage caused by tampering with or modifying a stove, its wiring or its firmware. Read the [safety guidance](../../SAFETY.md).

## What can it save?

A full read includes all 8,192 program words, including the bootloader, plus four user ID words, configuration and all 256 settings bytes. The read-only silicon ID is retained when present. Keep the original HEX file private. It can contain settings and identifying information. A settings file or a bootloader extract alone cannot restore the whole PIC.

A full backup works independently of the application's version. For an unrecognized version, please [email the project or open an issue](../../SUPPORT.md#report-unsupported-firmware) with the model and version. Other firmware exists that OpenMaxFire has been unable to archive. Ask how to share it privately. The app does not send files.

## Local software

The [image builder](image-cli.md), J3 and simulation work without MPLAB. Only the
integrated PICkit 3 adapter needs Microchip MPLAB X IPE 6.20. Selecting
PICkit or requesting setup checks for the launcher without starting it.
Only an explicit programmer operation communicates with the PICkit.

**Manual IPE workflow.** With J3 idle and the designated spare on a
qualified fixture, export a fresh full device read to a new HEX file. Ensure
all memory regions are included. Preserve that file and use Image builder
to preview and export a new target. A loader change may erase the entire
device. Program only the reviewed full target. After a power cycle, run
another device read, export to a different file and use **Compare**.
The previously loaded IPE buffer cannot prove that the flash matches.
A file match alone does not establish a cold boot.

**Need to install IPE?** Choose **Download MPLAB X 6.20** or select 6.20 in the [Microchip archives](https://www.microchip.com/en-us/tools-resources/microcontroller-microprocessor-tools/archives/mplab-ecosystem). On Debian x86-64, extract `MPLABX-v6.20-linux-installer.tar` and follow [Microchip’s Linux installation guide](https://developerhelp.microchip.com/xwiki/bin/view/software-tools/ides/x/install-guide/). Include **MPLAB IPE** and PIC16 device support. Run OpenMaxFire as your normal user and choose **Check again**.

### Custom installations

Without a graphical setup window, run the following command in the extracted ZIP folder. Replace the Debian example with the full path to your `v6.20` directory, its `mplab_platform/mplab_ipe` folder or the launcher itself.

```sh
python3 OpenMaxFire.pyz service setup-pickit --directory-path "/opt/microchip/mplabx/v6.20"
```

For a PICkit operation, OpenMaxFire checks `OPENMAXFIRE_IPECMD` first, then the saved selection, then the standard installation. On Debian the selection usually lives in `~/.config/openmaxfire/ipe.json`. If the environment variable points to an old installation, correct it or run `unset OPENMAXFIRE_IPECMD` on Linux or macOS and relaunch from that terminal. Remove the stale setting from your shell profile if it returns.

**Choose IPECMD…** under **Service → Service connection…** changes the launcher for the current desktop session only. **Read PICkit 3** starts the actual read after confirmation.

| Variable | Value |
| --- | --- |
| `OPENMAXFIRE_IPECMD` | Absolute path to the installation folder or trusted `ipecmd.exe`, `ipecmd.sh` or `ipecmd` executable. No extra arguments. |
| `OPENMAXFIRE_PICKIT_SERIAL` | Optional programmer serial number. Use a single unambiguous programmer. Some units have duplicate default names. |

**J5 is a route label.** The main board and the separate 120 V igniter
board both have a connector called J5. In-circuit programming remains
unqualified. Never attach a programmer to an installed appliance or a
mains-connected controller. Keep discovery off on mains. Use a removed
spare in an isolated socket or an isolated low-voltage bench fixture
with loads disconnected. Disconnect all power and USB before rewiring.
The PIC needs power during reads and writes. Leave PICkit target power
off on a board or any externally powered target.

The 9067-0604 main board routes J3 to PIC16F877A DIP pins 25 and 26 and
J5 programming data and clock to pins 40 and 39. Separate signals do not
prove isolation. Both cables may stay attached if the fixture is qualified
for both. Stop J3 traffic before PICkit operations. The PICkit can hold the
PIC in reset. Finish programmer operations and confirm reset is released
before using J3. A closed port provides no electrical isolation. See the
[J5 service guide](../guides/j5-service-safety.md) and
[preservation procedure](../guides/pickit3-firmware-preservation.md).

## PICkit detected in Linux but the read fails

First close any other MPLAB X or IPE session using the programmer. In a
terminal under the same account, list the Microchip USB devices and then
ask Microchip's tool to list its programmers. Adjust the path if needed.

```sh
lsusb -d 04d8:
(cd /opt/microchip/mplabx/v6.20/mplab_platform/mplab_ipe && ./ipecmd.sh -T)
```

These checks do not request a controller read or write. Linux can see the
USB device even when IPECMD cannot use it. Check the printed tool list.
An exit code by itself does not identify the cause of a failed read.

On Debian the 6.20 script loads `../etc/mplab_ipe.conf` relative to its
working directory. Launching it from a different folder can cause exit 2
before it checks USB. OpenMaxFire starts the script in its own folder and
passes absolute paths to private, temporary HEX files. No administrator
privileges or changes to Microchip's files are needed for this fix.

When IPECMD reports a failure, the desktop shows a **PICkit 3 diagnostics**
window if the process printed output. Check the text for personal details
before sharing it. The activity log stores the operation and process exit
code, omitting the text. An unsuccessful initial read never authorizes a write.

## What does “could not detect target voltage VDD” mean?

The computer reached the PICkit. The programmer could not sense power at its
target connector. A lit board indicator alone cannot confirm that voltage
reaches the programmer. On the **9067-0604 main controller only**, the
[traced J5 mapping](../hardware/j5-continuity-evidence.md) gives pin 2 for
VDD and pin 3 for ground. With all power and USB disconnected, check the
ribbon, alignment and those two contacts. Do not probe a live mains board.
If the fault persists, have the board supply and programmer checked separately.

MPLAB's **Power target circuit from tool** makes the programmer supply
voltage. Enabling it on an externally powered board can feed one supply
into the other. OpenMaxFire never switches to programmer power automatically.

For a **removed PIC16F877A alone in an isolated programming socket** with
no other supply, the optional **Power target from PICkit 3 at 5.0 V** setting
requests `-W5.0` for each IPECMD operation. The
[PICkit 3 guide, sections 2.5.3–2.5.4](https://ww1.microchip.com/downloads/en/DeviceDoc/52116a.pdf)
specifies a 30 mA limit. The setting applies only to the current service
connection. The app records the requested mode, not a voltage measurement.
Power can remain on after the process exits. Unplug PICkit USB before
changing connections.

## What happens during a PICkit write?

1. The adapter checks the complete image and required backup. Missing memory, inconsistent device IDs or enabled protection block programming. The image must preserve the backed-up configuration and user IDs.
2. A fresh device read must match the backup, including the application, bootloader and settings. Two devices with identical contents cannot be distinguished by this comparison.
3. The adapter requests a single full program and verification using the same power selection as the initial read. It requests no separate bulk erase or release from reset. A program operation can erase existing contents.
4. A separate export must match every writable section. Record lengths, line endings and EEPROM padding can vary. A successful process exit alone cannot confirm a write.

An unknown tool message, conflicting status, timeout or different readback leaves programming unconfirmed. Keep the original backup and check the programmer and target before any further action. There is no automatic retry.

## Verification

The [adapter](../../src/openmaxfire/programmer.py) uses the IPECMD interface described in the local Microchip *Readme for IPECMD*, including the programming, verification and file-export options. See also the [Apache Mynewt IPE integration](https://github.com/apache/mynewt-core/blob/master/hw/scripts/mplab_ipe.sh) for working-directory and exit-status considerations. [Tests](../../tests/test_programmer.py) cover command selection, error handling and independent readback with a preserved image. For a private native run, pass an existing private directory to `Pickit3(executable, evidence=directory)`. This preserves the exact arguments, raw output, HEX files, exit status and timestamps of completed calls, including rejected readbacks. The normal adapter uses temporary storage. Keep the evidence private.


## Programmer interface and diagnostics

A native caller can pass a trusted `programmer_factory` to `Workspace`.
It receives `power_5v` and implements `Programmer` in `programmer.py`.
The adapter must recheck the backup, program once and return a new full read.
The service independently checks all writable sections and compares optional
silicon IDs across reads. Browser requests cannot supply executable paths
or adapter code. The default remains PICkit 3.

Missing target VDD, a conflicting power selection and USB access failures
have separate diagnostic categories. Exit 7 alone establishes no cause.
A VDD detection message does not record current, polarity, voltage magnitude
or electrical isolation. There is no automatic power fallback.

Both supplied stock configurations have the PIC16F877A LVP bit clear.
A bare Pico cannot directly provide the required programming entry. Keep
the existing programmer and verified socket. Any replacement would need
independent voltage control, target sensing and matching readback tests.
No new hardware design or electrical qualification is included.
