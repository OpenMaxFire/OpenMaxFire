# Record, graph and replay readings

**Use Review to plot saved columns. Use Replay to decode a conversation with the controller.** Both can use JSONL files, so choose by the way the file was created.

## Try the included recording

1. In the [portable download](Getting-started.md), locate `MaxFire-2.06-cooldown.jsonl`.
2. On the desktop, open **Logs & replay → Replay traffic → Open traffic file…**. In the browser choose **Replay**. Select the sample.
3. Expect 332 frames, firmware 2.06 and a final state of **Cooldown**. Selection is 1. Current heat has no value during cooldown.

You can also run `replay MaxFire-2.06-cooldown.jsonl` inside the app’s [shell](Command-line.md) started from the extracted folder. Replay reads the file offline. It sends no commands.

## Save a graph or a recording

| What you need | Desktop action under Logs & replay | Result |
| --- | --- | --- |
| A trend for a spreadsheet | Record & graph → Choose readings… → Start logging → Stop & save… | Selected readings, one row per update |
| An earlier graph | Record & graph → Open log… | Saved columns in file order |
| A record for diagnosis | Replay traffic → Save traffic… | Raw traffic from the session |
| A readable summary | Replay traffic → open a capture → Save report… | Decoded observations |

CSV works well in spreadsheets. JSON stores a list. JSONL stores one object per line. A blank CSV cell or JSON `null` means no value was available. Check the sample’s age before trusting a [reading](Signals.md).

## Record three samples in the simulator

Start a fresh `openmaxfire shell` in a writable folder. Use new filenames. The `log` commands work **inside** this shell.

```text
log start --fields observed_utc,current_heat_level,target_heat_level
watch --count 3 --interval 0.1
log stop
log export -o readings.csv
review readings.csv
audit -o traffic.jsonl
replay traffic.jsonl
```

Expect three rows in `readings.csv`. The audit file holds many more events because every poll can involve multiple requests and replies.

For a one-time export, run this from your operating system terminal.

```sh
openmaxfire watch --count 5 --preset essentials -o trend.csv
```

**Before you share a file** • Save before switching profiles or closing. The traffic audit rotates between workflows after 16,000 events. Keep originals private. Examine a copy for device IDs, dates, serial numbers, port names and identifying paths. Include the firmware, symptom and time of the event in your report.

### Sources

[Logging and replay](../docs/app/README.md) · [Columns and file formats](../docs/api/telemetry-logging.md) · [Desktop controls](../src/openmaxfire/app/desktop/logs.py)

---

[All guides](Home.md)  /  **OpenMaxFire**  /  Previous • [Python API](Python-API.md)  /  Next • [Hardware projects](Project-hardware.md)
