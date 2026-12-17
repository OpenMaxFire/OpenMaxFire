"""Exercise two fuel banks, full restore and recovery in memory. No physical port."""

import argparse
from datetime import datetime
import json
from pathlib import Path
from tempfile import mkdtemp

from openmaxfire import (
    PROFILES_BY_KEY, ControllerSession, SimulatedController, compare_configuration_report,
    execute_configuration_plan, format_configuration_report, load_eeprom_backup,
    parse_configuration_report, plan_configuration_restore, plan_configuration_update,
    plan_saved_recovery, preview_quickcal, quickcal_settings,
)


def simulate(profile_key="fw206-format05", directory=None):
    """Create fresh, synthetic backups in a unique directory. Never select hardware."""
    profile = PROFILES_BY_KEY[profile_key]
    path = Path(mkdtemp(prefix=f"{profile_key}-", dir=directory))
    with ControllerSession.simulated(profile) as seed:
        original = seed.read_configuration_image()

    # Use synthetic data only. These are test inputs, not operating recommendations.
    if profile.data_format == 4:
        edits = {"fuel_a.fan.level_1": 1, "fuel_b.feed.level_8": 2}
        calculator = None
    else:
        first = preview_quickcal(original, profile, quickcal_settings(model=0))
        original = original.with_edits({**first.fuel_a.values, **first.fuel_b.values})
        second = preview_quickcal(original, profile, quickcal_settings(model=1, altitude=2))
        # The two calculator previews are independent. Select just their settings.
        edits = {**second.fuel_a.values, **second.fuel_b.values}
        calculator = second.fuel_a.bixcheck_version

    device = SimulatedController(profile, eeprom=original.raw, allow_writes=True)
    receipts = {}

    def apply(session, name, plan, cancel=None):
        result = execute_configuration_plan(
            session, plan, backup_path=path / f"{name}.json", authorize=True, cancel=cancel,
        )
        receipts[name] = result.to_dict()
        if cancel is None and not result.verified:
            raise RuntimeError(result.message)
        return result

    with ControllerSession.simulated(controller=device) as session:
        before = session.read_configuration_image()
        plan = plan_configuration_update(before, edits, profile)
        changed = apply(session, "edit", plan)
        if calculator:
            report = format_configuration_report(changed.observed, profile, run_date=datetime.now())
            (path / "comparison.txt").write_bytes(report.encode("ascii"))
            parsed = parse_configuration_report(report, profile=profile)
            if compare_configuration_report(parsed, changed.observed, profile):
                raise RuntimeError("printed settings differ from the observed image")

        saved = load_eeprom_backup(changed.backup_path)
        restore = plan_configuration_restore(changed.observed, saved, profile)
        restored = apply(session, "restore", restore)
        if restored.observed != original:
            raise RuntimeError("restore did not reproduce the starting image")

        # Stop immediately after one simulated write and close the connection.
        start = len(device.requests)
        interrupted = apply(session, "interrupt", plan, cancel=lambda: (
            len(device.requests) > start and device.requests[-1].opcode == "W"
        ))
        if not interrupted.recovery_required:
            raise RuntimeError("expected an interrupted edit")

    with ControllerSession.simulated(controller=device) as reopened:
        observed = reopened.read_configuration_image()
        backup = load_eeprom_backup(interrupted.backup_path)
        undo = plan_saved_recovery(observed, backup, profile)
        recovered = apply(reopened, "recover", undo)
        if recovered.observed != original:
            raise RuntimeError("recovery did not reproduce the starting image")

    return {
        "profile": profile.key, "calculator": calculator, "simulated": True,
        "directory": str(path), "receipts": receipts, "original_sha256": original.sha256,
        "changed_settings_bytes": sum(change.address >= 2 for change in plan.changes),
        "restored_sha256": restored.observed.sha256, "recovered_sha256": recovered.observed.sha256,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=sorted(PROFILES_BY_KEY), default="fw206-format05")
    parser.add_argument("--directory", type=Path, help="existing parent folder for synthetic backups")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = simulate(args.profile, args.directory)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"{result['profile']} simulated edit changed {result['changed_settings_bytes']} settings bytes.")
        print("Restore and interrupted edit recovery matched the original 256 bytes.")
        print("Synthetic backups saved in", result["directory"])
