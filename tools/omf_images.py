"""Read authenticated logical application words for offline PIC14 emulation.

Word zero is the application's reset instruction. Neither the physical reset
vector nor the resident loader, device configuration, IDs or EEPROM are part
of the returned tuple. The sparse overlays predict inherited code in gaps.
They have not been confirmed by post-update physical reads.
"""

from collections.abc import Mapping
from hashlib import sha256
from pathlib import Path
from struct import pack

from openmaxfire.firmware import (
    FirmwareVariant, LOADER_PROTECTED_START, LOADER_RESET_RELOCATION_START,
)
from openmaxfire.firmware_catalog import FIRMWARE_CORPUS, validate_firmware_corpus


ROOT = Path(__file__).resolve().parents[1]
_VERSIONS = ("2.02", "2.06", "2.70", "2.71")
_PHYSICAL_RESET = (0x0000, 0x158A, 0x160A, 0x2E88)
_TRAMPOLINE = LOADER_RESET_RELOCATION_START
_SIZE = LOADER_PROTECTED_START

# Independent checks of the normalized application, little-endian 16-bit
# containers. From the two original PICkit reads and the five archived
# predictions in reverse-engineering/firmware/derived-pickit.
_DIGESTS = {
    "2.02": {
        "2.02": "426dc870f109ff39899922edcf3191755f66f04f9bc580682b45f0c31ef907ec",
        "2.06": "fb2b5e0ca7bacba2845ad5742fa6d879ad8109a66839fe04ad50d046c87bb1cb",
        "2.70": "7d5e57f61a258536d34c5e441309fd126178e3e5201a8f9dd4bd89b3463c5d45",
        "2.71": "850197bbf2d52fcb8c28850658deb060c44435d3aded870fe56e9fade292b72f",
    },
    "2.06": {
        "2.06": "3f73412605e74b226249c07fa69f87c123b3d369e4ef7af09c1278d1ab27aa96",
        "2.70": "ff3a2b4e0ac659abbf680c2184bd5726e7ee3f319bb1016647a5ba40fb6acd15",
        "2.71": "340316de3e33891e948221aea20fdfcd1c4079d9258c9b4f916aad1f62fa4247",
    },
}


def _verify(words: tuple[int, ...], base: str, version: str) -> None:
    startup = (0x3018, 0x008A, 0x2825 if version == "2.71" else 0x2800, 0x0000)
    if words[:4] != startup:
        raise ValueError(f"Unexpected application reset for {version}")
    if len(words) != _SIZE or sha256(pack(f"<{_SIZE}H", *words)).hexdigest() != _DIGESTS[base][version]:
        raise ValueError(f"Application hash mismatch for {version} on the {base} base")


def _source(version: str, *, pickit: bool) -> Mapping[int, int]:
    # The 2.70/2.71 downloader payloads are catalogued as embedded.
    sources = tuple(
        entry for entry in FIRMWARE_CORPUS
        if entry.firmware_version == version and (entry.variant is FirmwareVariant.PICKIT) == pickit
    )
    if len(sources) != 1:
        raise ValueError(f"Expected a unique {version} firmware source")
    result, = validate_firmware_corpus(ROOT, catalog=sources).results
    if not result.valid or result.image is None:
        raise ValueError(f"{result.entry.filename}: {', '.join(result.errors)}")
    return result.image.program_words


def _application(base: str, version: str) -> tuple[int, ...]:
    if not isinstance(version, str) or version not in _DIGESTS[base]:
        raise ValueError(f"Unsupported application version {version!r} on the {base} base")

    physical = _source(base, pickit=True)
    if tuple(physical[i] for i in range(4)) != _PHYSICAL_RESET:
        raise ValueError(f"Unexpected physical reset for {base}")
    words = tuple(physical[_TRAMPOLINE + i if i < 4 else i] for i in range(_SIZE))
    _verify(words, base, base)
    # Include the 2.06 payload as a golden check even on the factory 2.06 base.
    for target in _VERSIONS[1:_VERSIONS.index(version) + 1]:
        patch = _source(target, pickit=False)
        # Every archived payload supplies all four startup words, including
        # the final NOP. Never infer an absent reset word or erase a hole.
        if any(i not in patch for i in range(4)) or max(patch) >= _SIZE:
            raise ValueError(f"Invalid application address coverage for {target}")
        if target == base and any(words[i] != value for i, value in patch.items()):
            raise ValueError("Factory 2.06 PICkit and downloader payload disagree")
        words = tuple(patch.get(i, old) for i, old in enumerate(words))
        _verify(words, base, target)
    return words


def stock_application(version: str) -> tuple[int, ...]:
    """Return 0x0000–0x1E7F for the 5215 sequence 2.02 → 2.06 → 2.70 → 2.71."""
    return _application("2.02", version)


def factory_application(version: str) -> tuple[int, ...]:
    """Return the alternative factory 2.06 lineage for 2.06, 2.70 or 2.71."""
    return _application("2.06", version)
