"""Compare complete PICkit HEX exports from one spare-chip idle test offline."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import pack

from openmaxfire.firmware import FirmwareImage
from openmaxfire.preservation import inspect_pic16f877a_dump
from tools.bench_write_test import OMF_IDLE_IMAGE, STOCK_FULL_IMAGE, STOCK_IDLE_ROW
from tools.omf_protocol import metadata


# SHA-256 of little-endian word pairs for the physical reset vector and
# immutable loader code. Stock includes 1E80–83. OMF-BL v1.0 uses that row for CRC.
# Derived from the preserved stock extract and OMF-BL v1.0 HEX.
LOADER_HASH = {
    "stock": "d5dcbcadc6f64901c67ea6d6150ed7201b3d7c1717f81a97916877afc52f5f07",
    "omf1": "c852130d9d0644ba164a66dd56fde0b5837b9f0fa0244338f5e2c044f8402468",
}


def _read(path: Path) -> FirmwareImage:
    image = FirmwareImage.load(path)
    report = inspect_pic16f877a_dump(image)
    if report.blockers:
        raise ValueError(f"{path.name}: {', '.join(report.blockers)}")
    if (len(image.program_words) != 8192 or len(image.user_id_words) != 4
            or len(image.eeprom_words) != 256
            or len(image.intel_hex.memory) != 2 * len(image.intel_hex.words)):
        raise ValueError(f"{path.name}: incomplete PICkit export, include all words and IDs")
    return image


def verify(loader: str, before: Path, after: Path, *, full: bool = False) -> dict:
    """Check the entire byte map, retaining differences in EEPROM padding too."""
    if loader not in LOADER_HASH:
        raise ValueError("unknown loader")
    if full and loader != "stock":
        raise ValueError("--full is only valid for the stock loader")
    first, last = _read(before), _read(after)
    addresses = [*range(4), *range(0x1E88, 0x2000)]
    if loader == "stock":
        addresses[4:4] = range(0x1E80, 0x1E84)
    code = b"".join(pack("<H", first.program_words[i]) for i in addresses)
    if sha256(code).hexdigest() != LOADER_HASH[loader]:
        raise ValueError(f"reset vector or resident code does not match {loader}")

    expected = dict(first.intel_hex.memory)
    if loader == "stock":
        expected.update(enumerate(pack("<4H", *STOCK_IDLE_ROW), 2 * 0x1E84))
        if full:
            expected.update(enumerate(pack("<7808H", *STOCK_FULL_IMAGE)[8:], 8))
    else:
        body = pack("<7808H", *OMF_IDLE_IMAGE)
        expected.update(enumerate(body[8:] + metadata(OMF_IDLE_IMAGE) + body[:8], 8))
    observed = last.intel_hex.memory
    if observed != expected:
        mismatch = min(i for i in expected.keys() | observed.keys()
                       if expected.get(i) != observed.get(i))
        raise ValueError(f"unexpected readback at PIC word 0x{mismatch // 2:04X}")
    changed = sum(first.program_words[i] != last.program_words[i] for i in range(8192))
    if not changed:
        raise ValueError("unchanged image, cannot establish that a write occurred")
    return {"loader": loader, "before_sha256": first.sha256, "after_sha256": last.sha256,
            "changed_program_words": changed, "matched_expected_readback": True,
            "restore_required": True}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--loader", choices=LOADER_HASH, required=True,
                        help="known installed loader (omf1 selects OMF-BL v1.0)")
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    parser.add_argument("--full", action="store_true",
                        help="check the full stock test pattern instead of only the startup row")
    args = parser.parse_args()
    try:
        report = verify(args.loader, args.before, args.after, full=args.full)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
