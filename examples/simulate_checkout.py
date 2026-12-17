"""Generate a synthetic 45-row report. No serial device or physical measurements."""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone

from openmaxfire import (
    PROFILES_BY_KEY,
    AuditTrail,
    CheckoutObservation,
    CheckoutReport,
    ControllerSession,
    ReadOnlyCheckoutRunner,
    SimulatedController,
    build_checkout_report,
    checkout_host,
    evaluate_checkout_output,
    evaluate_checkout_sequence,
    execute_simulated_checkout,
)


def simulate(profile_key: str = "fw271-format07") -> CheckoutReport:
    """Exercise all rows with artificial inputs, including the six observation-only outputs."""

    profile = PROFILES_BY_KEY[profile_key]
    host = checkout_host(profile)
    device = SimulatedController(profile, allow_writes=True)
    started = datetime.now(timezone.utc).isoformat()
    began = time.monotonic()
    with ControllerSession.simulated(controller=device, audit=AuditTrail()) as session:
        runner = ReadOnlyCheckoutRunner(session)
        config = session.read_configuration_image()
        rows = list(runner.run_tests((1, 2, 3)))
        # Set each switch independently. A single static snapshot cannot
        # simulate both the open and closed positions.
        inputs = {
            4: (1, 0), 5: (1, 2), 6: (1, 1), 7: (1, 4), 8: (1, 8),
            11: (2, 32), 12: (2, 0), 13: (2, 64), 14: (2, 0), 16: (2, 0),
            25: (4, 21), 26: (9, 0), 27: (9, 255), 28: (9, 128),
            29: (10, 0), 30: (10, 255), 31: (10, 128),
            33: (6, 4), 34: (6, 0), 36: (2, 0), 37: (2, 4),
            38: (5, 120), 39: (5, 64), 40: (5, 0),
        }
        for number in range(4, 41):
            if number in inputs:
                address, value = inputs[number]
                device.registers["C", address] = value
            if number == 15:
                # Only an operator result. There is no known separate stop command.
                row = evaluate_checkout_output(number, profile, observed=True, note="synthetic")
            elif number >= 38 and host is None:
                row, = evaluate_checkout_sequence(number, profile, ())
            elif number in (9, 10, 18, 19, 20, 21, 22, 23, 24, 38, 39, 40):
                row = execute_simulated_checkout(
                    session, number, authorize=True, observation_provider=lambda _: True
                )
            else:
                row = runner.run_test(number, observation=True)
            rows.append(row)

        # Synthetic events only. These traces exercise decisions with no
        # simulated commands, no waiting and no assumption of physical cleanup.
        igniter_ms = 2700 if host == "5.0.21" else 510
        feed_ms = 270 if host == "5.0.21" else 510
        timed = [
            CheckoutObservation(index * 1000, "SCAN", code)
            for index, code in enumerate((0x49, 0, 0, 0, 0, 0), 1)
        ]
        timed.extend(CheckoutObservation(t * 1000, "CR03", 0) for t in range(7, 67))
        timed.append(CheckoutObservation(66100 + igniter_ms, "CR06", 3))
        rows.extend(evaluate_checkout_sequence(42, profile, timed))
        followup = [CheckoutObservation(igniter_ms, "CR06", 3)]
        rows.extend(evaluate_checkout_sequence(44, profile, followup))
        feed = [CheckoutObservation(i * feed_ms, "CR07", 32) for i in range(1, 52)]
        rows.extend(evaluate_checkout_sequence(45, profile, feed))
        return build_checkout_report(
            profile, rows, identity=session.identity, configuration=config,
            source="synthetic", operator_id="synthetic fixture", started_at=started,
            duration_seconds=time.monotonic() - began,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES_BY_KEY, default="fw271-format07")
    selected = parser.parse_args()
    print(json.dumps(simulate(selected.profile).to_dict(), indent=2, allow_nan=False))
