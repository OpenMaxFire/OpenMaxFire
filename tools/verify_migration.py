"""Exercise all settings conversions in the offline PIC emulator.

Run PYTHONPATH=src:. python3 -m tools.verify_migration from a checkout.
2.02 uses the existing CCP1 state fixture and 32-byte read batches.
Results check byte layout and checksum arithmetic only.
"""
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import json

from openmaxfire import ConfigurationImage, PROFILES, load_eeprom_backup, plan_checksum_repair
from openmaxfire.migration import migrate_settings, simulation_template
from openmaxfire.protocol import parse_response_line
from tools.pic14_emulator import APPLICATION_SPECS, execute_request
from tools.verify_configuration import BACKUPS, _exercise, _start


def _fixture(version):
    if version in BACKUPS:
        return load_eeprom_backup(BACKUPS[version]).image.raw
    return simulation_template(version)


def verify(pair):
    source, (target, path, fmt) = pair
    profile = next(p for p in PROFILES if p.firmware_version == target)
    migration = migrate_settings(_fixture(source), _fixture(target))
    result = ConfigurationImage(migration.data)
    chip = _start(target, path, result)
    for request in (b"CR08", b"AR02"):
        reply = execute_request(chip, request, step_limit=30_000)
        if reply.error or reply.response.strip().upper() != request + f"{fmt:02X}".encode("ascii"):
            raise RuntimeError(f"{pair}: missing or unexpected {request!r} reply")
        if parse_response_line(reply.response).value != result.data_format:
            raise RuntimeError(f"{pair}: expected and stored formats differ")
    # Damage one checksum bit so the loaded firmware must regenerate both
    # checksum bytes. Then compare the entire UART readback with the preview.
    chip.eeprom[0] ^= 1
    damaged = ConfigurationImage(bytes(chip.eeprom[i] for i in range(256)))
    plan = plan_checksum_repair(damaged, profile)
    if _exercise(chip, target, plan) != result:
        raise RuntimeError(f"{pair}: controller and host disagree on the settings image")
    return {
        "source": source, "target": target, "format": fmt,
        "checksum": migration.report["checksum"], "bytes_matched": len(result.raw),
        "sha256": result.sha256,
    }


if __name__ == "__main__":
    pairs = product((profile.firmware_version for profile in PROFILES), APPLICATION_SPECS)
    with ProcessPoolExecutor(max_workers=2) as pool:
        print(json.dumps({
            "scope": "PIC emulator only. No operating values or physical updates verified.",
            "fixtures": "Archived 2.02 and repaired 2.06, simulated QuickCal 2.70 and 2.71.",
            "limitation": "2.02 uses an Off seed and cloned 32-byte read batches.",
            "cases": list(pool.map(verify, pairs)),
        }, indent=2))
