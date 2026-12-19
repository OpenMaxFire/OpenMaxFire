"""Explicit read-only identification of the OpenMaxFire application patch."""

from __future__ import annotations

from .client import MaxFireClient
from .protocol import AddressedResponse, ProtocolError


def detect_firmware_patch(client: MaxFireClient) -> dict[str, object]:
    """Read CRF0 and CRF1 on an already identified, supported controller.

    Call on demand with exclusive access to the client. The marker describes
    application firmware only. It neither identifies the bootloader nor
    establishes that entering recovery would be safe.
    """
    marker: list[int | None] = [None, None]

    def result(status: str, message: str, version: int | None = None) -> dict[str, object]:
        return {"status": status, "version": version, "message": message, "marker": marker}

    for index, address in enumerate((0xF0, 0xF1)):
        try:
            reply = client.query_register(address, unit="C")
        except TimeoutError:
            return result("timeout", f"Patch status unknown. CR{address:02X} timed out.")
        except OSError:
            return result("error", f"Patch status unknown. Could not read CR{address:02X}.")
        except ProtocolError:
            return result("unknown", f"Patch status unknown. Invalid CR{address:02X} reply.")
        if (not isinstance(reply, AddressedResponse)
                or (reply.unit, reply.opcode, reply.address) != ("C", "R", address)
                or type(reply.value) is not int or not 0 <= reply.value <= 0xFF):
            return result("unknown", f"Patch status unknown. Invalid CR{address:02X} reply.")
        marker[index] = reply.value

    signature, tag = marker
    if signature == tag == 0:
        return result("absent", "No OpenMaxFire patch marker detected.")
    if signature != 0x4F or tag is None or not 0xA1 <= tag <= 0xAF:
        return result("unknown", "Patch status unknown. The marker is invalid.")
    version = tag & 0x0F
    if version != 1:
        return result("unrecognized", f"Unrecognized OpenMaxFire patch version {version}.", version)
    return result("detected", "OpenMaxFire patch v1 detected", version)
