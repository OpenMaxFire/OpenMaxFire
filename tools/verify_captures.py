"""Replay the saved non-flashing application traffic and match complete EEPROM sweeps."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path

from openmaxfire import (
    AddressedResponse, AuditTrail, ConfigurationImage, JsonlTrafficRecorder, load_eeprom_backup,
    replay_capture,
)


ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / "research/live"


def verify_captures():
    backups = {}
    for path in LIVE.rglob("*.json"):
        with path.open(encoding="utf-8") as f:
            document = json.load(f)
        if isinstance(document, dict) and document.get("schema") == "openmaxfire.eeprom-backup.v1":
            backup = load_eeprom_backup(path)
            backups.setdefault(backup.sha256, []).append(backup)

    rows = []
    for path in sorted(LIVE.rglob("*.jsonl")):
        with path.open(encoding="utf-8") as f:
            header = json.loads(f.readline().strip() or "{}")
        if header.get("schema") not in (AuditTrail.SCHEMA, JsonlTrafficRecorder.SCHEMA):
            continue
        readings = []

        def observe(frame):
            if isinstance(frame, AddressedResponse) and (frame.unit, frame.opcode) == ("A", "R"):
                readings.append((frame.address, frame.value))

        replay = replay_capture(path, on_frame=observe)
        json.dumps(replay.to_dict(), allow_nan=False)
        view = replay.typed_snapshot()
        digest = None
        if readings:
            # The current corpus has eleven ordered single-pass banks. Never
            # turn a gap or two different acquisitions into a full backup.
            if [address for address, _ in readings] != list(range(256)):
                raise ValueError(f"inspect partial, repeated or reordered bank in {path}")
            image = ConfigurationImage(bytes(value for _, value in readings))
            digest = image.sha256
            if not any(b.image.raw == image.raw and view.profile_key in (None, b.image.source_profile_key)
                       for b in backups.get(digest, ())):
                raise ValueError(f"no compatible preserved backup for {path}")
        rows.append({
            "file": path.relative_to(ROOT).as_posix(), "profile": view.profile_key,
            "rx_bytes": replay.rx_bytes, "frames": replay.parsed_frames,
            "malformed": replay.malformed_lines, "trailing": len(replay.trailing_bytes),
            "alarm_observations": len(replay.state.alarm_history),
            "fresh_at_end": view.fresh, "matched_image_sha256": digest,
        })

    if not rows or {r["matched_image_sha256"] for r in rows if r["matched_image_sha256"]} != set(backups):
        raise ValueError("not all distinct backup images were observed")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, help="create a new per-recording CSV")
    args = parser.parse_args()
    rows = verify_captures()
    if args.csv:
        with args.csv.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print("Recordings", len(rows))
    print("Exact profile", dict(Counter(r["profile"] or "unknown" for r in rows)))
    for field in ("frames", "malformed", "trailing", "rx_bytes"):
        print(field, sum(r[field] for r in rows))
    print("Matched 256-byte transfers", sum(bool(r["matched_image_sha256"]) for r in rows))
