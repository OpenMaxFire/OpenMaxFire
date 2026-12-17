"""Exercise normal control on one in-memory stove. No port or physical command."""

import argparse
import json

from openmaxfire import (
    PROFILES_BY_KEY, AuditTrail, ControllerSession, SimulatedController,
    SimulationFaults, execute_control,
)


def simulate(profile_key="fw206-format05"):
    """Start from a synthetic Off baseline and show selection separately from phase."""
    profile = PROFILES_BY_KEY[profile_key]
    state, selected = (0x0C, 0x0B) if profile.data_format == 4 else (0x09, 0x14)
    faults = SimulationFaults(remote_button_delay_polls=1)
    device = SimulatedController(
        profile, allow_writes=True, telemetry={state: 0x20, selected: 3}, faults=faults,
    )
    results = {}
    with ControllerSession.simulated(controller=device, audit=AuditTrail()) as session:
        def request(label, action, target=None):
            # Advance by simulated polls. No physical timing is inferred.
            results[label] = execute_control(
                session, action, target_level=target, authorize=True,
                minimum_interval=0, poll_interval=0, max_polls=5,
            )

        request("Start", "on")
        request("Already starting", "on")
        request("Raise selection", "up")
        request("Lower selection", "down")
        request("Select level 7", "set_level", 7)
        request("Repeat level 7", "set_level", 7)
        faults.off_cooldown_polls = 4
        request("Request shutdown", "off")
        request("Still cooling", "off")
        request("Confirm Off", "off")

    # A different fixture ignores the first press. Never retry automatically.
    device = SimulatedController(
        profile, allow_writes=True, telemetry={state: 0x30, selected: 3},
        faults=SimulationFaults(ignore_remote_buttons=1),
    )
    with ControllerSession.simulated(controller=device, audit=AuditTrail()) as session:
        results["Ignored OFF"] = execute_control(
            session, "off", authorize=True, poll_interval=0, max_polls=3,
        )
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES_BY_KEY, default="fw206-format05")
    parser.add_argument("--json", action="store_true", help="Write full synthetic evidence")
    args = parser.parse_args()
    results = simulate(args.profile)
    if args.json:
        print(json.dumps({
            "source": "simulated", "profile": args.profile,
            "results": {name: result.to_dict() for name, result in results.items()},
        }, indent=2, allow_nan=False))
        return
    print(f"{args.profile}   Simulated controls only. The ignored OFF uses a separate fixture.")
    print(f"{'Scenario':<20} {'Outcome':<20} {'State':<12} {'Selected':>8}  Presses")
    for name, result in results.items():
        view = result.after
        phase = view.operating_state.phase if view and view.operating_state else "unknown"
        selected = view.target_heat_level if view else None
        print(f"{name:<20} {result.outcome.value:<20} {phase:<12} {selected or '-':>8}  {len(result.requests)}")


if __name__ == "__main__":
    main()
