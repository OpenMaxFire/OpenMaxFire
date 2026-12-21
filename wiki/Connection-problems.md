# Why can’t my computer see the stove?

**First find where the conversation stops.** Seeing a USB port means the computer sees an adapter. A controller identity means the stove answered. A bootloader reply is a third, separate result.

**After a programmer operation?** The storage result and the next serial connection are separate. An earlier programmer could hold reset. Later checks also found failed reconnections after correct writes. See [what the last message means](Update-results.md).

If the board or cable is loose, the electrical arrangement is uncertain or the controller is open and energized, stop. Diagnose saved data or use the simulator. Opening a port can change control signals before any command is sent. [Identify the boards and ports](J3-and-J5.md).

## Start on the computer

With OpenMaxFire installed, these commands show a demo reading and list available ports. Neither one probes a stove.

```sh
openmaxfire status --brief
openmaxfire ports
```

The first command uses a **simulator**. Seeing 2.06 here says nothing about which firmware is in your stove.

| What you see | What to check next |
| --- | --- |
| No serial port | Check the computer’s USB device list and adapter driver. A port can be missing even when the adapter has a power light. |
| Port busy or access denied | Close other programs holding the same port, including BixCheck, terminal windows and other OpenMaxFire sessions. Check OS permissions. |
| A port opens but the application never identifies | Confirm that the selected device really is the intended serial adapter. Verify the controller family and [J3 cable evidence](Project-hardware.md). A PICkit on J5 does not provide a Monitor connection. |
| Garbled text or repeated timeouts | Check the expected speed in the table below. Save raw traffic and time stamps. Avoid sending commands at random. |
| An unrecognized build | Keep the exact version, build and board number. Some releases are missing from the archive. [Report the missing version by email or GitHub issue](Contribute.md#report-unsupported-firmware). |
| One value freezes while other readings change | Check the individual reading’s age, units and availability on this version. A new reply does not refresh every field. |
| Numbers appeared in the demo but controls are unavailable now | Real connections in the app are read-only. Changes to power, heat and outputs are available in simulation. |

## Which speed belongs to which mode?

| Mode | Bits per second | Typical sign |
| --- | ---: | --- |
| Application 2.02 / 2.06 | 9,600 | Text replies and periodic readings |
| Application 2.70 / 2.71 | 19,200 | Text replies and periodic readings |
| Stock loader or OMF-BL v1.0 | 9,600 | Short binary exchanges during loader entry |

OpenMaxFire normally detects application speed. A valid loader reply at 9,600 followed by silence can mean a later application took over at 19,200. An incomplete update can produce similar symptoms. [Check what happened after the update](After-an-update.md) before drawing a conclusion.

## Sources

[Serial access in the app](../docs/app/README.md) · [Application rates](../docs/protocol/j3-protocol.md) · [J3 electrical limits](../docs/hardware/j3-interface.md) · [Reading age](../docs/api/telemetry.md)

---

[All guides](Home.md)  /  **Troubleshooting**  /  Previous • [Unexpected stops](Unexpected-shutdown.md)  /  Next • [After an update](After-an-update.md)
