# Read a snapshot with Python

**Start with `ControllerSession.simulated()`.** It gives you a working controller model without a cable. The library handles profile differences, serial parsing and units. Use the [source installation](Getting-started.md) for these examples.

Run Python from the repository root with the project installed. Use `python` in your activated virtual environment or `.\.venv\Scripts\python.exe` in Windows PowerShell.

## Read one simulated stove

```python
from openmaxfire import ControllerSession

with ControllerSession.simulated("fw206-format05") as stove:
    s = stove.poll_snapshot()
    print(s.firmware_version, s.current_heat_level, s.target_heat_level)
```

Expected output is `2.06 4 4`. For another firmware version, use `fw202-format04`, `fw270-format07` or `fw271-format07`. Check `s.stale_fields` and `s.sample_age_seconds` before using a reading.

## Request a different selection

This example enables writes **only in a new in-memory simulator**.

```python
from openmaxfire import ControllerSession, execute_control

with ControllerSession.simulated("fw206-format05", allow_writes=True) as stove:
    stove.poll_snapshot()
    result = execute_control(
        stove, "set_level", target_level=6, authorize=True,
    )
    print(result.outcome.value, len(result.requests))
    if result.after is not None:
        print(result.after.current_heat_level, result.after.target_heat_level)
```

On this fixture the result is `verified 2` followed by `4 6`. Two simulated button requests changed the selection to 6. The actual running level in this snapshot is still 4. The app’s interactive demo can advance its simulated state faster. See [Commands](Commands.md).

## Decode a real recording offline

```python
from pathlib import Path
from openmaxfire import replay_capture

folder = Path("research/live/2026-08-30-fw206-compatibility/live-qualification")
capture = replay_capture(folder / "checksum-valid-cooldown-traffic.jsonl")
s = capture.typed_snapshot()
print(s.firmware_version, s.operating_state.label,
      s.current_heat_level, s.target_heat_level)
```

Expect `2.06 Off None 1`. The controller finished cooling. `None` means no current operating level applies. The [portable sample](Logging.md) is a different, shorter recording that ends in Cooldown.

## Try the virtual serial lab

Run `python tools/virtual_serial_lab.py --demo` to see two reads and a blocked write. Use `python tools/virtual_serial_lab.py` on Linux or macOS to create a local pseudo-terminal for a serial client. It provides synthetic register responses. It cannot validate real timing, electrical connections or bootloader transfers.

### Sources

[Python API](../docs/api/README.md) · [Control example](../examples/simulate_control.py) · [Replay example](../examples/replay_telemetry.py) · [Virtual lab](../docs/lab/virtual-serial-lab.md)

---

[All guides](Home.md)  /  **OpenMaxFire**  /  Previous • [Terminal guide](Command-line.md)  /  Next • [Logs and replay](Logging.md)
