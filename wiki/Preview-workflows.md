# Where did that option go?

**Check the app version first.** The public [OpenMaxFire 0.14.0 guide](OpenMaxFire.md) and the private 0.18 Preview 12 test screens describe different builds. This page explains the menus in the later test records. It does not announce an update to the public download.

## Reading a Preview 12 screen

- **Firmware** identifies the running application. **Expected** is the layout that version uses. **Stored** comes from the controller. A complete settings read checks the checksum.
- **Reported bootloader** can be a hint from modified firmware. A stock application can leave that field unknown even when everything works normally.
- **Disconnected** after a programmer operation describes the serial session. Look separately at the programming result. [Read an update message](Update-results.md).

## Find a task in the test records

| Goal | Where the preview put it | What to keep |
| --- | --- | --- |
| See why a warning appeared | Overview warning or Diagnostics → Fault History | A diagnostic snapshot. A later settings edit can make the previous report stale. |
| Track an intermittent fault | Monitor → Logs & Replay on desktop or Data Logging in the browser | The original recording. A graph of a few samples is only a snapshot. |
| Check settings after an update | Check Stored Settings, then Settings → Compare with Backup | The original backup and the comparison. A failed read leaves the result unknown. |
| Inspect changes without touching the board | Settings → Convert a Backup | The source file and the destination preview. A saved conversion leaves the controller alone. |
| Compare calibration | Fuel Settings → Fuel Presets on supported profiles | Both banks and the changes from the current values. A factory calculator cannot certify a stove's calibration. |
| Identify the application update route | Flashing → Update Firmware | The private stock route saves settings. A J3 settings file alone cannot restore the program. |
| Understand a full restore | Flashing → Program with PICkit 3 | The original same-controller backup. [Archive files and application donors](Firmware-files.md) serve different purposes. |
| Find the combined custom choice | Flashing → Program with PICkit 3 → Install OMF-CFW | The plan names both the 2.71 application and the v1.2 loader. A matching installed loader can stay in place. |
| Compare two image plans | Advanced Tools → Image Builder | A reviewed file or comparison. Exporting it does not program the controller. |

A missing or unknown application can limit the available tasks. A bootloader reply alone cannot identify the previous application. The 2.73 example in the tests was a simulated unsupported controller.

[Screen examples and test results](../docs/research-record/preview-12.md) · [Which build?](Development-versions.md) · [All guides](Home.md)
