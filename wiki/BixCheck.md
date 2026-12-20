# Which BixCheck do I need?

BixCheck is Bixby’s Windows service program. **Match the program to the controller’s firmware.**

| BixCheck | Application | What to know |
| --- | --- | --- |
| No verified pairing | 2.02 | Format 04 has a different telemetry map. Use the recovered firmware and recordings as references. |
| 5.0.21 | 2.06 | Format 05, 9,600 baud, 71 named fuel settings, 70 in the normal editor. The vendor package includes a separate Downloader image. |
| 5.5.00 | 2.70 | Format 07, 82 settings. Selectable host speed. The application normally uses 19,200 baud. Includes the 2.70 payload. |
| 5.5.01 | 2.71 | Same format number, four additional PC telemetry records and a Wheat choice in place of the 2% ash Biomass preset. Includes the 2.71 payload. |

**Why four additional records but only one more T field?** BixCheck can log derived values and data from auxiliary messages. Its table sizes of 30, 30 and 34 include entries that have no matching T number. See [flue history](Flue-monitor.md).

## Can I trust a printed report for Fuel B?

**Check the original settings backup for the two Fuel B convection points.** All three Factory Checkout reports request Fuel A’s values again on the Fuel B fan-speed line. This finding is specific to that report. The [report comparison](../reverse-engineering/eeprom/references/bixcheck/README.md) explains what each type of file contains.

## Where did that BixCheck function go?

| Task | OpenMaxFire desktop | Browser or terminal |
| --- | --- | --- |
| Watch a run | Overview and Monitor | Telemetry or `watch` |
| Select heat or power in simulation | Overview | Overview or `heat 6` |
| Investigate a warning | Monitor | Flue monitor, Fault history or `alarms` |
| Inspect settings | Fuel settings | Fuel settings or `settings` |
| Try QuickCal | Fuel presets | Fuel presets or `calibration --bank both` |
| Compare saved settings | Backups & reports | Backups & reports or `report` |
| Review a factory test | Checkout | Checkout or `checkout guide` |
| Record and replay | Logs & replay | Data logging, Replay or `log` |
| Individualize or Format | [Preview and limits](Calibration.md) | No general live Format command |
| Download firmware | Outside the app | [Separate bench research](Bench-results.md) |

The terminal examples refer to the [OpenMaxFire shell](Command-line.md). Real connections in the desktop, browser and shell are read-only. The presence of a button in the simulator does not authorize a physical test.

[Get the archived releases](Archive.md) · [Try OpenMaxFire](Getting-started.md) · [Compare Checkout results](Checkout.md)

## Sources

[BixCheck program comparison](../docs/reverse-engineering/bixcheck-comparison.md) · [Service packages](../docs/bixcheck/firmware-servicing.md) · [App navigation](../docs/app/README.md)

---

[All guides](Home.md)  /  **Bixby software**  /  Previous • [Operating states](Operating-states.md)  /  [Back to the index](Home.md#browse-the-guides)
