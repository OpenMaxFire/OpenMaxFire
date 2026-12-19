"""Rebuild the offline service catalog from hash-pinned project inputs.

Run PYTHONPATH=src:. python -m tools.build_service_catalog --check with
gpasm on PATH. Only the application and loader program words are included.
Original Bixby firmware rights remain with their respective owners.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import zlib

from openmaxfire.omf_protocol import pack_application
from openmaxfire.service_images import _CATALOG_DIGEST
from tools.firmware_pipeline import parse_ihex
from tools.omf_images import _source
from tools.omf_patch import SOURCE, patched_application
from tools.verify_omf_loader import (
    CASES, COMMIT, END, ENTRY, RESET, ROOT, application, blank_flash, check_build,
)

OUTPUT = ROOT / "src/openmaxfire/service_catalog.dat"
LEGACY = ROOT / "firmware/openmaxfire/v1.0/bootloader.hex"
LEGACY_SHA256 = "28401c5c06f49fe3df383926455c6e6dc0fa37680d3061432b95289a67137711"


def build() -> bytes:
    legacy = LEGACY.read_bytes()
    current = check_build(rebuild=True)
    if sha256(legacy).hexdigest() != LEGACY_SHA256 or current["hex_sha256"] == LEGACY_SHA256:
        raise ValueError("Expected distinct OMF-BL v1.0 and v1.1 builds")
    old = parse_ihex(legacy).words
    report = json.loads(SOURCE.with_name("verification.json").read_bytes())
    if (report["guard_asm_sha256"] != sha256(SOURCE.read_bytes()).hexdigest()
            or report["loader"]["hex_sha256"] not in (LEGACY_SHA256, current["hex_sha256"])
            or report["patch_version"] != 1):
        raise ValueError("Patch or OMF1 source differs from the verification report")
    verified = {(row["lineage"], row["firmware"]): row["application_sha256"]
                for row in report["cases"]}
    stock = _source("2.02", pickit=True)
    second = _source("2.06", pickit=True)
    addresses = [*range(4), *range(COMMIT, COMMIT + 4), *range(ENTRY, END)]
    if any(stock[i] != second[i] for i in addresses):
        raise ValueError("Archived stock loaders differ")
    applications = []
    for case in CASES:
        original = pack_application(application(case))
        patched = pack_application(patched_application(case))
        if sha256(patched).hexdigest() != verified[case]:
            raise ValueError(f"Patch for {case} differs from its verified test image")
        applications.append((*case, original.hex(), patched.hex()))
    payload = {
        "reset": RESET,
        "stock": [stock[i] for i in range(COMMIT, COMMIT + 4)],
        "stock_body": [stock[i] for i in range(ENTRY, END)],
        "omf1_body": [old[i] for i in range(ENTRY, END)],
        "omf11_body": blank_flash()[ENTRY:],
        "applications": applications,
    }
    return json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("ascii")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare without writing")
    args = parser.parse_args()
    raw = build()
    digest = sha256(raw).hexdigest()
    if digest != _CATALOG_DIGEST:
        parser.error(f"Unexpected source digest {digest}. Review source changes first.")
    if args.check:
        if zlib.decompress(OUTPUT.read_bytes()) != raw:
            parser.error("Installed service catalog differs from the original programs")
    else:
        OUTPUT.write_bytes(zlib.compress(raw, 9))
    print(f"Verified {len(CASES)} layouts, three loaders and patch v1. SHA-256 {digest}")


if __name__ == "__main__":
    main()
