"""Extract the matching Bixby PIC16F877A loader from two preserved originals.

Run with PYTHONPATH=src python -m tools.extract_stock_bootloader. Offline only.
"""

import argparse
import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from openmaxfire.pickit import serialize_intel_hex
from tools.firmware_pipeline import parse_ihex


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "reverse-engineering/firmware/stock-bootloader"
ORIGINAL = "preservation/original/firmware/2.02/Bixby_0202_260827_PICkit.hex"
PACKAGE = "preservation/original/vendor-packages/Bixby110_115_02060021_and_manual.zip"
MEMBER = "Bixby_02060021_PICkit.hex"
NAME = "Bixby_MaxFire_stock_bootloader_1E80-1FFF"


def extract() -> dict[str, bytes]:
    hashes = {}
    source_list = ROOT / "preservation/SHA256SUMS.txt"
    for line in source_list.read_text(encoding="utf-8").splitlines():
        if line.strip():
            digest, path = line.split(maxsplit=1)
            hashes[path] = digest

    def verified(path: str, data: bytes) -> bytes:
        if sha256(data).hexdigest() != hashes[path]:
            raise ValueError(f"Preservation hash mismatch for {path}")
        return data

    original = verified(ORIGINAL, (ROOT / ORIGINAL).read_bytes())
    package = verified(PACKAGE, (ROOT / PACKAGE).read_bytes())
    with ZipFile(BytesIO(package)) as archive:
        member = verified(
            f"reverse-engineering/firmware/2.06/extracted/{MEMBER}", archive.read(MEMBER)
        )

    # Intel HEX addresses bytes. Preserve both bytes per PIC word, including
    # explicitly erased words, and reject holes instead of synthesizing fill.
    first = parse_ihex(original).memory
    second = parse_ihex(member).memory

    def matched(start: int, stop: int) -> bytes:
        addresses = range(2 * start, 2 * stop)
        data = bytes(first[i] for i in addresses)
        if data != bytes(second[i] for i in addresses):
            raise ValueError(f"Source disagreement at PIC words {start:04X}-{stop - 1:04X}")
        return data

    region = matched(0x1E80, 0x2000)
    reset = matched(0, 4)
    memory = dict(enumerate(region, 0x3D00))
    ihex = serialize_intel_hex(memory).encode("ascii")
    if parse_ihex(ihex).memory != memory:
        raise ValueError("Intel HEX round trip changed the extracted region")

    manifest = {
        "title": "Bixby MaxFire 110/115 stock bootloader",
        "device": "PIC16F877A",
        "purpose": "Partial archival extracts only. Do not program as a complete chip image.",
        "rights": "Original rights retained by the respective owners.",
        "sources": [
            {"firmware": "2.02", "path": ORIGINAL, "sha256": hashes[ORIGINAL]},
            {"firmware": "2.06", "path": PACKAGE, "sha256": hashes[PACKAGE],
             "member": MEMBER, "member_sha256": sha256(member).hexdigest()},
        ],
        "comparison": "Both source images match byte for byte in both extracted ranges.",
        "encoding": "14-bit PIC words stored in 16-bit little-endian containers.",
        "region": {
            "files": [NAME + ".bin", NAME + ".hex"],
            "pic_words_inclusive": "0x1E80-0x1FFF",
            "intel_hex_bytes_inclusive": "0x3D00-0x3FFF",
            "word_count": len(region) // 2,
            "entry_word": "0x1E88",
            "relocated_application_reset": "0x1E84-0x1E87 can change with the application.",
            "body_1E88_1FFF_sha256": sha256(region[16:]).hexdigest(),
            "erased_tail": "0x1FF8-0x1FFF preserved as stored",
        },
        "physical_reset": {
            "file": "reset-vector_0000-0003.bin",
            "pic_words_inclusive": "0x0000-0x0003",
            "word_count": len(reset) // 2,
        },
        "excluded": ["remaining application", "EEPROM", "configuration", "user IDs"],
    }
    files = {
        NAME + ".bin": region,
        NAME + ".hex": ihex,
        "reset-vector_0000-0003.bin": reset,
        "manifest.json": (json.dumps(manifest, indent=2) + "\n").encode(),
    }
    files["SHA256SUMS"] = "".join(
        f"{sha256(data).hexdigest()}  {name}\n" for name, data in files.items()
    ).encode()
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, help="Also save a local preservation ZIP")
    args = parser.parse_args()
    files = extract()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    outputs = {OUTPUT / name: data for name, data in files.items()}
    if args.zip:
        if args.zip.suffix.lower() != ".zip":
            parser.error("The archive filename must end in .zip")
        buffer = BytesIO()
        with ZipFile(buffer, "w") as archive:
            for name, data in files.items():
                info = ZipInfo(name)  # Fixed timestamp for reproducible archives.
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, data)
        outputs[args.zip] = buffer.getvalue()
    for path, data in outputs.items():
        if path.exists():
            if path.read_bytes() != data:
                raise FileExistsError(f"Refusing to replace different file: {path}")
        else:
            with path.open("xb") as stream:
                stream.write(data)
        print(sha256(data).hexdigest(), path)


if __name__ == "__main__":
    main()
