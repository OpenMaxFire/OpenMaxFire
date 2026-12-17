"""Compare the ten archived 2.02 and 2.06 backup files without any controller."""

import argparse
import json
from pathlib import Path

from openmaxfire import load_eeprom_backup, plan_checksum_repair


LIVE = Path(__file__).resolve().parents[1] / "research/live"
FW206 = "2026-08-30-fw206-compatibility"
REPAIR = FW206 + "/checksum-repair"
SNAPSHOTS = (
    "2026-08-22-fw202-format04/maxfire-fw202-format04-eeprom.json",
    "2026-08-30-fw202-compatibility/fw202-format04-baseline-backup.json",
    FW206 + "/initial-identification/eeprom-01.json",
    FW206 + "/initial-identification/eeprom-02.json",
    REPAIR + "/prewrite-eeprom.json",
    REPAIR + "/postwrite-eeprom.json",
    REPAIR + "/postwrite-eeprom-02.json",
    REPAIR + "/post-coldboot-eeprom.json",
    "2026-09-09-isolated-cable/eeprom-01.json",
    "2026-09-09-isolated-cable/eeprom-02.json",
)


def replay():
    backups = [load_eeprom_backup(LIVE / file) for file in SNAPSHOTS]
    images = [backup.image for backup in backups]
    before = backups[4]
    plan = plan_checksum_repair(before.image, before.identity.profile)
    return {
        "files": [
            {"file": file, "profile": backup.identity.profile.key, "sha256": backup.sha256,
             "checksum": f"{backup.image.stored_checksum:04X}", "valid": backup.image.checksum_valid}
            for file, backup in zip(SNAPSHOTS, backups)
        ],
        "fw202_same_bytes": images[0] == images[1],
        "fw206_initial_same_bytes": all(image == before.image for image in images[2:5]),
        "fw206_repair_diff": [change.to_dict() for change in plan.changes],
        "fw206_after_matches": [image == plan.target for image in images[5:]],
        "fw206_settings_unchanged": all(image.raw[2:] == before.image.raw[2:] for image in images[2:]),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    if parser.parse_args().json:
        print(json.dumps(replay(), indent=2))
    else:
        result = replay()
        for row in result["files"]:
            status = "valid" if row["valid"] else "mismatch"
            print(row["profile"], row["checksum"], status, row["file"])
        print("Both 2.02 backups identical", result["fw202_same_bytes"])
        print("All three pre-repair backups identical", result["fw206_initial_same_bytes"])
        print("Later images matching the predicted repair", sum(result["fw206_after_matches"]), "of 5")
        print("All 254 bytes outside the checksum unchanged", result["fw206_settings_unchanged"])
