"""Read-only evaluation of BixCheck thermometer, trim and thermocouple rows."""

from __future__ import annotations

from typing import Mapping

from .checkout import CheckoutOutcome, CheckoutResult, checkout_host
from .profiles import PROFILES_BY_KEY, ControllerProfile


_TRIM_LIMITS = ((0, 3), (252, 255), (121, 134))


def _known(profile: ControllerProfile) -> bool:
    return PROFILES_BY_KEY.get(profile.key) == profile and (
        profile.key == "fw202-format04" or checkout_host(profile) is not None
    )


def checkout_input_register(number: int, profile: ControllerProfile) -> int | None:
    """Return the addressed C read for this row, if one is supported."""

    if type(number) is not int or not _known(profile):
        return None
    if number == 25:
        return 0x04
    if 26 <= number <= 28:
        return 0x09
    if 29 <= number <= 31:
        return 0x0A
    return None


def evaluate_checkout_input(
    number: int, profile: ControllerProfile, observations: Mapping[str, object]
) -> CheckoutResult:
    """Evaluate one Checkout row from a supplied observation, without I/O.

    For 25–31 provide a raw integer CR byte and fresh=True for that read.
    Operator booleans are plausible (25), position_confirmed (26–31) and
    connected (32). See docs/reverse-engineering/checkout-inputs.md.
    """

    if type(number) is not int or not 25 <= number <= 32:
        raise ValueError("expected Checkout test number 25 through 32")
    evidence = dict(observations)

    def result(outcome: CheckoutOutcome, message: str) -> CheckoutResult:
        return CheckoutResult(
            number, outcome, evidence, message,
            profile_key=profile.key, source="offline_input",
        )

    unknown = CheckoutOutcome.INDETERMINATE
    if not observations:
        return result(CheckoutOutcome.NOT_RUN, "No observation supplied")
    if not _known(profile) or observations.get("profile_key", profile.key) != profile.key:
        return result(unknown, "Unrecognized or mismatched controller profile")

    host = checkout_host(profile)
    evidence["bixcheck_version"] = host
    stale = observations.get("stale_fields", ())
    if not isinstance(stale, (list, tuple)) or any(
        not isinstance(key, str) or not key.strip() for key in stale
    ):
        return result(unknown, "Invalid stale field list")
    expired = {key.strip().upper() for key in stale}
    operator_key = {25: "plausible", 32: "connected"}.get(number, "position_confirmed")
    if operator_key.upper() in expired:
        return result(unknown, "A current operator observation is required")
    if number == 32:
        # The program has no register predicate for this visual check.
        connected = observations.get("connected")
        if type(connected) is not bool or observations.get("fresh", True) is not True:
            return result(unknown, "A current visual check of the thermocouple is required")
        if connected:
            return result(CheckoutOutcome.PASS, "Operator confirmed the connection")
        return result(CheckoutOutcome.FAIL, "Operator reported a disconnected thermocouple")

    register = checkout_input_register(number, profile)
    if register is None:
        return result(unknown, "No verified input register")
    source = f"CR{register:02X}"
    raw = observations.get(source)
    if type(raw) is not int or not 0 <= raw <= 255:
        return result(unknown, f"Missing or invalid {source} byte")
    if observations.get("fresh") is not True or source in expired:
        return result(unknown, f"A fresh {source} reading is required")

    if number == 25:
        celsius = raw if raw < 128 else raw - 256
        fahrenheit = int(celsius * 9 / 5) + 32
        evidence.update(board_temperature_c=celsius, board_temperature_f=fahrenheit)
        if host:
            # All three Checkout routines narrow Fahrenheit to a signed byte.
            evidence["bixcheck_checkout_temperature_f"] = (fahrenheit + 128) % 256 - 128
        plausible = observations.get("plausible")
        if type(plausible) is not bool:
            return result(unknown, "Operator must assess the displayed temperature")
        if plausible:
            return result(CheckoutOutcome.PASS, "Operator judged the temperature plausible")
        return result(CheckoutOutcome.FAIL, "Operator judged the temperature implausible")

    low, high = _TRIM_LIMITS[(number - 26) % 3]
    matches = low <= raw <= high
    evidence.update(vendor_minimum=low, vendor_maximum=high, in_vendor_range=matches)
    if host is None:
        return result(unknown, "No paired BixCheck for 2.02. Range shown for comparison only.")
    if observations.get("position_confirmed") is not True:
        return result(unknown, "Operator must confirm the requested trim position")
    outcome = CheckoutOutcome.PASS if matches else CheckoutOutcome.FAIL
    return result(outcome, f"{source} measured {raw}. BixCheck {host} accepts {low} to {high}.")
