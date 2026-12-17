"""Collect a complete read-only report and replay its audit through the public API."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from openmaxfire import (
    PROFILES_BY_KEY, AuditTrail, ControllerSession, TelemetryRecorder,
    collect_diagnostics, load_eeprom_backup, replay_capture, save_json_document,
)


def simulate(profile_key, directory):
    directory = Path(directory)
    audit_path = directory / "traffic.jsonl"
    audit = AuditTrail(audit_path, metadata={"source": "simulated", "profile": profile_key})
    with ControllerSession.simulated(profile_key, audit=audit) as session:
        report = collect_diagnostics(session, request_delay=0)
        with (directory / "readings.csv").open("x", encoding="utf-8", newline="") as output:
            with TelemetryRecorder(output) as recorder:
                recorder.record(report.snapshot)
                for snapshot in session.iter_snapshots(cycles=2, interval=0):
                    recorder.record(snapshot)
    backup = save_json_document(report.backup.to_dict(), directory / "backup.json")
    if load_eeprom_backup(backup) != report.backup:
        raise RuntimeError("backup failed to round trip")
    replay = replay_capture(audit_path)
    final = replay.typed_snapshot()
    if replay.malformed_lines or replay.trailing_bytes or final.profile_key != profile_key:
        raise RuntimeError("audit replay incomplete")
    if (final.current_heat_level, final.target_heat_level, final.operating_state) != (
        snapshot.current_heat_level, snapshot.target_heat_level, snapshot.operating_state
    ):
        raise RuntimeError("replay does not match the final poll")
    save_json_document(replay.to_dict(), directory / "replay.json")
    save_json_document(report.to_dict(), directory / "diagnostics.json")
    return report.to_dict()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES_BY_KEY, default="fw206-format05")
    parser.add_argument("--directory", type=Path, help="keep report files in a new or empty folder")
    args = parser.parse_args()
    if args.directory:
        result = simulate(args.profile, args.directory)
    else:
        with TemporaryDirectory() as tmp:
            result = simulate(args.profile, tmp)
    print(json.dumps(result, indent=2, allow_nan=False))
