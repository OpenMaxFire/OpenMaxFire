"""Shared, fail-closed controller compatibility policy.

OpenMaxFire exposes typed behavior only for complete identities that exactly
match a preserved profile.  An unknown identity is useful research evidence,
but it must never silently inherit behavior from a nearby firmware version or
from another controller that happens to use the same data format.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .errors import UnsupportedControllerError, UnsupportedFirmwareError
from .profiles import ControllerProfile, IdentityLike, select_profile


PROJECT_CONTACT_EMAIL = "contact@openmaxfire.com"
PROJECT_URL = "https://openmaxfire.com/"
KNOWN_UNSUPPORTED_FIRMWARE_VERSIONS = frozenset({(0x02, 0x73)})


class ControllerSupportStatus(str, Enum):
    """Compatibility decision for one complete controller identity."""

    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    KNOWN_UNSUPPORTED = "known_unsupported"


@dataclass(frozen=True, slots=True)
class ControllerSupportDecision:
    """Machine-readable compatibility result with human recovery guidance."""

    status: ControllerSupportStatus
    code: str
    message: str
    profile: ControllerProfile | None = None
    contact_email: str | None = None
    project_url: str | None = None

    @property
    def supported(self) -> bool:
        return self.status is ControllerSupportStatus.SUPPORTED

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status.value,
            "code": self.code,
            "message": self.message,
            "profile_key": self.profile.key if self.profile else None,
            "contact_email": self.contact_email,
            "project_url": self.project_url,
        }


def _contact_guidance() -> str:
    return f"Contact {PROJECT_CONTACT_EMAIL} or visit {PROJECT_URL}."


def firmware_version_is_known_unsupported(firmware_version: str | None) -> bool:
    """Return whether a two-component version is explicitly blocked."""

    if not isinstance(firmware_version, str):
        return False
    parts = firmware_version.strip().split(".")
    if len(parts) != 2:
        return False
    try:
        parsed = tuple(int(part, 16) for part in parts)
    except ValueError:
        return False
    return parsed in KNOWN_UNSUPPORTED_FIRMWARE_VERSIONS


def assess_controller_support(identity: IdentityLike) -> ControllerSupportDecision:
    """Return the exact support decision for a read-only controller identity."""

    version_key = (identity.firmware_major, identity.firmware_minor)
    version = f"{identity.firmware_major:X}.{identity.firmware_minor:02X}"
    if version_key in KNOWN_UNSUPPORTED_FIRMWARE_VERSIONS:
        return ControllerSupportDecision(
            status=ControllerSupportStatus.KNOWN_UNSUPPORTED,
            code="firmware_2_73_not_preserved",
            message=(
                "Firmware 2.73 is documented but is not preserved or supported by "
                f"OpenMaxFire. {_contact_guidance()}"
            ),
            contact_email=PROJECT_CONTACT_EMAIL,
            project_url=PROJECT_URL,
        )

    profile = select_profile(identity)
    if profile is not None:
        return ControllerSupportDecision(
            status=ControllerSupportStatus.SUPPORTED,
            code="exact_profile_match",
            message=f"Controller exactly matches supported profile {profile.key}.",
            profile=profile,
        )

    return ControllerSupportDecision(
        status=ControllerSupportStatus.UNSUPPORTED,
        code="no_exact_profile",
        message=(
            f"Controller firmware {version}/data format {identity.data_format:02X} "
            "does not match an exact OpenMaxFire profile. "
            f"{_contact_guidance()}"
        ),
        contact_email=PROJECT_CONTACT_EMAIL,
        project_url=PROJECT_URL,
    )


def require_supported_profile(identity: IdentityLike) -> ControllerProfile:
    """Return the exact profile or raise the public compatibility exception."""

    decision = assess_controller_support(identity)
    if decision.status is ControllerSupportStatus.KNOWN_UNSUPPORTED:
        raise UnsupportedFirmwareError(decision.message)
    if decision.profile is None:
        raise UnsupportedControllerError(decision.message)
    return decision.profile


__all__ = [
    "KNOWN_UNSUPPORTED_FIRMWARE_VERSIONS",
    "PROJECT_CONTACT_EMAIL",
    "PROJECT_URL",
    "ControllerSupportDecision",
    "ControllerSupportStatus",
    "assess_controller_support",
    "firmware_version_is_known_unsupported",
    "require_supported_profile",
]
