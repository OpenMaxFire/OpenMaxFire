#!/usr/bin/env python3
"""Run authenticated rehearsal/full-transfer tests against in-process models.

This is not a physical flasher. There is no port argument or physical transport
factory. The loader model starts in loader mode, so a passing result proves
neither reset-time entry, electrical compatibility, nor recovery on a real PIC.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from openmaxfire.backup import save_json_document
from openmaxfire.client import MaxFireClient
from openmaxfire.errors import OpenMaxFireError
from openmaxfire.firmware import FirmwareImage
from openmaxfire.flashing import (
    FlashSafetyInterlocks,
    LiveLoaderPolicy,
    execute_live_loader_plan,
    execute_loader_rehearsal,
    prepare_live_flash,
    qualify_flash_preparation,
)
from openmaxfire.profiles import PROFILES_BY_KEY
from openmaxfire.simulator import (
    SimulatedController,
    SimulatedLoaderTransport,
    SimulatedTransport,
)


def run_simulation(
    image_path: Path, current_profile: str, *, rehearsal_only: bool = False
) -> dict[str, object]:
    """Construct all transports internally; never accept a hardware endpoint."""
    image = FirmwareImage.load(image_path)
    profile = PROFILES_BY_KEY[current_profile]
    # These are synthetic premises for a wholly in-process test. They are NOT
    # operator confirmations or evidence about the user's physical controller.
    synthetic_interlocks = FlashSafetyInterlocks(
        cold_expendable_bench_target=True,
        igniters_physically_unplugged=True,
        actuator_loads_physically_unplugged=True,
        verified_isolated_j3_wiring=True,
        j3_pin3_voltage=4.95,
        ftdi_vcc_host_side_only=True,
        ftdi_control_wires_disconnected=True,
        host_target_grounds_isolated=True,
        manual_reset_method_ready=True,
        pickit_disconnected=True,
        pickit_recovery_tested_on_spare=True,
        computer_power_stable=True,
        target_power_stable_during_write=True,
        calibration_plan_ready=True,
    )
    client = MaxFireClient(SimulatedTransport(SimulatedController(current_profile)))
    try:
        preparation = prepare_live_flash(
            client,
            image,
            port="IN_PROCESS_MODEL_ONLY",
            current_baudrate=profile.baudrates[0],
            interlocks=synthetic_interlocks,
            request_delay=0,
        )
    finally:
        client.close()

    policy = LiveLoaderPolicy(
        identify_attempts=1, retry_delay=0, post_identify_settle_delay=0
    )
    rehearsal_transport = SimulatedLoaderTransport()
    try:
        rehearsal = execute_loader_rehearsal(
            rehearsal_transport,
            preparation,
            interlocks=synthetic_interlocks,
            policy=policy,
        )
        rehearsal_clean = (
            rehearsal.successful
            and rehearsal_transport.writes == [b"\xEA", b"\xED"]
            and rehearsal_transport.flash_words == rehearsal_transport.initial_flash_words
        )
    finally:
        rehearsal_transport.close()

    report: dict[str, object] = {
        "schema": "openmaxfire.offline-flash-test.v1",
        "execution_mode": "in_process_simulation_only",
        "physical_serial_opened": False,
        "physical_programming_performed": False,
        "reset_time_loader_entry_tested": False,
        "physical_recovery_verified": False,
        "interlocks": "synthetic test premises, not physical confirmations",
        "current_profile": current_profile,
        "target_profile": preparation.approved.target_profile_key,
        "image_sha256": image.sha256,
        "rehearsal": rehearsal.to_dict(),
        "rehearsal_exact_exchange_and_memory_unchanged": rehearsal_clean,
        "full_transfer": None,
        "successful": rehearsal_clean,
        "evidence_boundary": (
            "software tests only; the loader model starts in loader mode; "
            "this tool cannot invoke the separately gated P0 physical workflow"
        ),
    }
    if rehearsal_only or not rehearsal_clean:
        return report

    transfer_transport = SimulatedLoaderTransport()
    try:
        transfer = execute_live_loader_plan(
            transfer_transport,
            preparation,
            interlocks=synthetic_interlocks,
            policy=policy,
        )
        transfer_document = transfer.to_dict()
        # Keep the report concise; the existing executor owns per-block receipts.
        transfer_document.pop("block_receipts", None)
        report["full_transfer"] = transfer_document
        report["successful"] = transfer.successful
    finally:
        transfer_transport.close()

    if transfer.successful:
        qualification = qualify_flash_preparation(preparation)
        report["whole_image_model_verification"] = {
            "successful": qualification.successful,
            "memory_verified": qualification.memory_verified,
            "blocks_completed": qualification.blocks_completed,
            "blocks_total": qualification.blocks_total,
        }
        report["successful"] = qualification.successful
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="exact preserved factory J3 HEX")
    parser.add_argument("--current-profile", required=True, choices=tuple(PROFILES_BY_KEY))
    parser.add_argument("--rehearsal-only", action="store_true")
    parser.add_argument("--output", type=Path, help="new JSON report; never overwrite")
    args = parser.parse_args(argv)
    print("SIMULATION ONLY: no stove connection or physical programming.", file=sys.stderr)
    try:
        report = run_simulation(
            args.image, args.current_profile, rehearsal_only=args.rehearsal_only
        )
        if args.output is not None:
            save_json_document(report, args.output)
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report["successful"] else 1
    except (OSError, ValueError, OpenMaxFireError) as exc:
        print(f"Offline flash test failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
