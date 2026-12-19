"""All four applications through the in-memory J3 adapters, same versions first."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from openmaxfire import service_images as images
from openmaxfire.app.service_sim import simulate_transfer
from openmaxfire.app.workspace import Workspace
from openmaxfire.configuration import ConfigurationImage
from openmaxfire.profiles import PROFILES


def verify(directory):
    profiles = {p.firmware_version: p.data_format for p in PROFILES}
    cases = sorted(((a,b) for a in profiles for b in profiles), key=lambda x: x[0] != x[1])
    records = []
    with Workspace(directory, auto_connect=False) as app:
        for source, version in cases:
            for loader in ("omf11", "omf1", "stock"):
                original = images.compose_loader(images.demo_image(source), loader, simulated=True)
                options = dict(source=original, fixture=True, operation="firmware", version=version)
                preview = app.run("image-preview", **options)
                export = app.run("image-export", **options, preview_id=preview["preview_id"])
                target = Path(export["path"]).read_bytes()
                result = simulate_transfer(original, target, dict(loader=loader, version=version, patch=False))
                before, after = (images.split_dump(raw)[0] for raw in (original,target))
                info = images.inspect_dump(target)
                if (info["version"] != version or info["loader"] != loader or not info["loader_valid"]
                        or not ConfigurationImage(after).checksum_valid or after[2] != profiles[version]
                        or before[3:0x30] != after[3:0x30] or (before[2] == after[2] and before != after)
                        or result["program_words_compared"] != 8192 or result["settings_bytes_verified"] != 256
                        or (loader != "stock" and result.get("settings_sha256") != sha256(after).hexdigest())
                        or (loader != "stock" and before == after and result["settings_fields_written"] != 0)
                        or preview["changes"]["resident"]["changed"]):
                    raise RuntimeError((source, version, loader))
                values = preview["migration"]["values"]
                records.append({"from": source, "to": version, "loader": loader, "layout": after[2],
                                "eeprom_sha256": sha256(after).hexdigest(),
                                "expected_sha256": export["sha256"],
                                "counts": {k:len(v) for k,v in values.items()},
                                "protocol_readback": result.get("program_readback_verified", False),
                                "program_words_compared": 8192, "virtual_settings_checked": 256})
    return {"scope": "Simulator memory and J3 host only. No device or physical calibration.", "cases": records}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="new directory to retain all fixture plans and outputs")
    dest = parser.parse_args().output
    with TemporaryDirectory() as tmp:
        if dest:
            dest.mkdir(mode=0o700, parents=True, exist_ok=False)
        print(json.dumps(verify(dest or Path(tmp)), indent=2))
