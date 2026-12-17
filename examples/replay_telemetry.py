"""Run `python examples/replay_telemetry.py` after installing OpenMaxFire.

Each file is an independent recording. Times mark when evidence became
available or expired. A change during a gap can only be observed afterwards.
"""

from pathlib import Path

from openmaxfire import AlarmState, StoveSnapshot, replay_capture


LIVE = Path(__file__).resolve().parents[1] / "research" / "live"
EARLY = LIVE / "2026-08-23-fw202-control-faults"
LATER = LIVE / "2026-08-30-fw206-compatibility" / "live-qualification"
SESSIONS = (
    EARLY / "validation/traffic.jsonl",
    EARLY / "captures/fw202-fault8-traffic.jsonl",
    LATER / "accidental-on-off-monitor-traffic.jsonl",
    LATER / "checksum-valid-cooldown-traffic.jsonl",
)


def alarm_text(alarm: AlarmState) -> str | None:
    if alarm.indicator_active_mask is not None:
        # A flashing lamp can be dark in an individual sample.
        lights = ", ".join(map(str, alarm.indicator_lights)) or "none"
        label = f" (matches {alarm.fault_label})" if alarm.fault_label else ""
        return f"recent lights {lights}{label}"
    if alarm.raw is not None:
        return f"{alarm.raw_source} 0x{alarm.raw:02X}"
    return None


def report(path: Path) -> None:
    print(f"\n{path.parent.name}/{path.name}")
    previous = {}

    def changed(sample: StoveSnapshot) -> None:
        if sample.profile_key is None:
            if previous:
                print(f"  {sample.observed_utc}  identity lost")
                previous.clear()
            return
        readings = {
            "firmware": sample.firmware_version,
            "format": f"{sample.data_format:02X}",
            "state": sample.operating_state.label if sample.operating_state else None,
            "current": sample.current_heat_level,
            "target": sample.target_heat_level,
            "alarm": alarm_text(sample.alarms),
        }
        updates = [
            f"{key}={value if value is not None else 'unknown'}"
            for key, value in readings.items()
            if key not in previous or previous[key] != value
        ]
        if updates:
            print(f"  {sample.observed_utc}  {'  '.join(updates)}")
            previous.update(readings)

    replay = replay_capture(path, on_snapshot=changed)
    if not previous:
        print("  No confirmed controller identity at the end of this capture.")
    print(f"  {replay.parsed_frames} parsed frames, {replay.malformed_lines} malformed lines")
    if replay.trailing_bytes:
        print(f"  {len(replay.trailing_bytes)} bytes of incomplete input")


def main() -> None:
    print("Recorded observations only. Unknown means missing, stale or inapplicable.")
    print("A matching light pattern alone cannot establish a fault.")
    for path in SESSIONS:
        report(path)


if __name__ == "__main__":
    main()
