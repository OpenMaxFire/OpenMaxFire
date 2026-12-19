"""Reproduce the 2.02 offline upgrade and reversal in a NEW private directory."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
from zlib import crc32

from openmaxfire import service_images as si
from openmaxfire.app.workspace import Workspace
from tools.firmware_pipeline import parse_ihex

ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def proof(directory):
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    base = si.compose_loader(si.demo_image("2.02"), "omf1", simulated=True)
    with Workspace(directory, auto_connect=False) as app:
        def export(src, **kw):
            args = dict(source=src, fixture=True, **kw)
            plan = app.run("image-preview", **args)
            result = app.run("image-export", **args, preview_id=plan["preview_id"])
            raw = Path(result["path"]).read_bytes()
            require(app.run("image-inspect", source=raw, fixture=True)["source"] == plan["target"],
                    "Reopen failed")
            return raw, result
        target, upgrade = export(base, operation="bootloader", loader="omf11")
        require(upgrade["source"]["loader"] == "omf1" and upgrade["target"]["loader"] == "omf11"
                and upgrade["target"]["version"] == "2.02", "Incorrect identities")
        # The research parser and the checked-in partial assembly output give
        # an independent expectation for every physical word, including padding.
        original, actual = (parse_ihex(data).words for data in (base, target))
        loader = parse_ihex((ROOT / "firmware/openmaxfire/bootloader.hex").read_bytes()).words
        logical = [original[i] for i in (*range(0x1e84, 0x1e88), *range(4, 0x1e80))]
        crc = crc32(pack("<7808H", *logical))
        expected = dict(original)
        for i in range(4):
            require(original[i] == loader[i], "Reset mismatch")
            expected[0x1e80+i] = 0x2a00 | ((crc >> (8*i)) & 255)
        for i in range(0x1e88, 8192):
            expected[i] = loader.get(i, 0x3fff)
        require(actual == expected and len(actual) == 8192 + 256 + 4 + 1, "Unexpected content")
        comparison = app.run("image-compare", source=target, fixture=True,
                             readback=si._encode(expected).replace(b"\n", b"\r\n"))
        require(comparison["matches"], "Separate file comparison failed")
        back, restore = export(target, operation="restore", restore=base)
        require(parse_ihex(back).words == original, "Restore failed")
        damaged = dict(actual)
        damaged[4] ^= 1
        rejected = {}
        for key, data in (("changed_code", si._encode(damaged)), ("truncated", target[:-6]),
                          ("partial_loader", (ROOT / "firmware/openmaxfire/bootloader.hex").read_bytes())):
            try:
                export(data, operation="bootloader", loader="stock")
            except ValueError as exc:
                rejected[key] = str(exc)
            else:
                raise ValueError("Accepted " + key)
    report = dict(offline_fixture_only=True, hardware_verified=False, application="2.02",
                  upgrade="omf1 -> omf11", logical_crc32=f"{crc:08X}", program_words_verified=8192,
                  eeprom_bytes_preserved=256, ids_preserved=4, configuration_preserved=True,
                  reset_verified=True, relocated_startup_preserved=True, integrity_verified=True,
                  original_sha256=sha256(base).hexdigest(), upgraded_sha256=upgrade["sha256"],
                  restored_sha256=restore["sha256"], restored_all_addresses=True,
                  changed={k:v["changed"] for k,v in upgrade["changes"].items()}, rejected=rejected)
    with (directory / "proof.json").open("x") as output:
        json.dump(report, output, indent=2)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    print(json.dumps(proof(parser.parse_args().output), indent=2))
