"""Build and inspect PIC16F877A service images without talking to hardware.

The catalog contains logical applications and executable loader words only.
Device IDs, configuration, EEPROM and the physical application startup are
handled separately. No owner settings are included in the catalog.
"""
from __future__ import annotations

from functools import lru_cache
from hashlib import sha256
from importlib.resources import files
import json
import re
from struct import pack, unpack
import zlib

from .backup import build_eeprom_backup
from .client import StoveIdentity
from .configuration import ConfigurationImage
from .firmware import FirmwareImage, FirmwareImageError, FirmwareVariant
from .firmware_catalog import FIRMWARE_CORPUS
from .pickit import serialize_intel_hex
from .preservation import inspect_pic16f877a_dump
from .profiles import PROFILES
from .migration import migrate_with_backup, simulation_template as template
from .omf_protocol import metadata, pack_application

# The entire uncompressed payload is pinned, including labels, overlays and loaders.
_CATALOG_DIGEST = "7eb6344d4bc7b4760295a0f1e71f1cbedca1bbdb9ef0c22077acd42f47145b76"
_START = 0x1E80
_ENTRY = _START + 8
_END = 0x2000
_REQUIRED = frozenset((*range(_END + 4), 0x2007, *range(0x2100, 0x2200)))
_MAX_HEX_SIZE = 512 * 1024
# Historical 2026-12-17 H1 bench build. Recognize its exact code for loader
# replacement without adding it as a selectable or programmable catalog loader.
_H1_BODY = "9219454926f51f04c3ba3295148dec76cc190c2c6e9af7d2fe6da30ba8be8f0b"
OMF_LOADERS = ("omf1", "omf11")
LOADERS = ("stock", *OMF_LOADERS)


# Canonical digests ignore line endings, record layout and optional read-only ID.
_ARCHIVES = {
    "98564d9eab5107061446cef6fcd7e384ecbfef5a9d4299d10468a70d42718b5f",
    "9c5ddf4cbd605eeefba38290d1009d47e508e513737a53c502f4cddc7a8d41c1",
}
FIXTURE_MARK = b"; OpenMaxFire simulation fixture - OFFLINE ONLY\n"

def writable_words(parsed):
    """Normalize EEPROM padding and omit silicon ID, which cannot be programmed."""
    return {**parsed.program_words, **parsed.user_id_words, 0x2007: parsed.configuration_word,
            **{0x2100 + i: b for i, b in parsed.eeprom_words.items()}}


def fixture_origin(raw: bytes, parsed: FirmwareImage) -> str | None:
    """Recognize known test inputs even with EEPROM padding or a reordered export."""
    if raw.startswith(FIXTURE_MARK.rstrip()):
        return "simulation"
    if len(parsed.eeprom_words) == 256:
        settings = bytes(parsed.eeprom_words[i] for i in range(256))
        if (settings[3:11].strip().upper().startswith((b"SIM", b"DEMO", b"TEST", b"MOCK"))
                or settings[0x13:0x23].upper().startswith((b"SIMULATED", b"DEMO"))):
            return "simulation"
    if (_REQUIRED <= parsed.intel_hex.words.keys()
            and sha256(_encode(writable_words(parsed))).hexdigest() in _ARCHIVES):
        return "archived factory reference"
    return None


def check_records(raw: bytes, parsed: FirmwareImage) -> None:
    """Reject ambiguous duplicate records, non-PIC entry points and stray text."""
    count = 0
    for row in raw.splitlines():
        if not row.strip():
            continue
        if not re.fullmatch(rb":(?:[A-Fa-f0-9]{2}){5,260}", row):
            raise FirmwareImageError("Unexpected text or malformed HEX record")
        rec = bytes.fromhex(row[1:].decode("ascii"))
        if rec[3] == 0:
            count += rec[0]
        elif rec[3] not in (1, 2, 4) or rec[1:3] != bytes(2):
            raise FirmwareImageError("Unsupported entry or address record in PIC dump")
    if count != len(parsed.intel_hex.memory):
        raise FirmwareImageError("Overlapping HEX records cannot establish an unambiguous read")


def parse_dump(image: bytes) -> FirmwareImage:
    """Require complete readable memory, even when the application is unknown."""
    if not isinstance(image, bytes) or not 0 < len(image) <= _MAX_HEX_SIZE:
        raise FirmwareImageError("A complete PIC16F877A Intel HEX dump is required")
    return _validate_dump(FirmwareImage.parse(image, variant=FirmwareVariant.PICKIT))


def _validate_dump(parsed: FirmwareImage) -> FirmwareImage:
    words = parsed.intel_hex.words
    if (len(parsed.intel_hex.memory) != 2 * len(words)
            or not _REQUIRED.issubset(words) or words.keys() - _REQUIRED - {0x2006}):
        raise FirmwareImageError(
            "Expected 8,192 program words, four user IDs, configuration, 256 EEPROM bytes "
            "and no extra addresses except an optional device ID"
        )
    if any(w > 0x3FFF for address, w in words.items() if 0x2000 <= address < 0x2100):
        raise FirmwareImageError("Invalid PIC14 ID or configuration word")
    if any(words[i] >> 8 not in (0, 0xFF) for i in range(0x2100, 0x2200)):
        raise FirmwareImageError("Invalid EEPROM word padding")
    if words[0x2007] & 0x1030 != 0x1030:
        raise FirmwareImageError("Invalid PIC16F877A configuration fixed bits")
    report = inspect_pic16f877a_dump(parsed)
    if not report.safe_read:
        raise FirmwareImageError(". ".join(report.blockers))
    return parsed


def _encode(words: dict[int, int]) -> bytes:
    memory = {2 * i + n: b for i, word in words.items() for n, b in enumerate(word.to_bytes(2, "little"))}
    return serialize_intel_hex(memory).encode("ascii")


def _words(raw: bytes) -> tuple[int, ...]:
    if not isinstance(raw, bytes) or len(raw) != 2 * _END:
        raise FirmwareImageError("Expected exactly 16,384 bytes of physical J3 program memory")
    words = unpack(f"<{_END}H", raw)
    if any(word > 0x3FFF for word in words):
        raise FirmwareImageError("J3 readback contains a word outside the PIC14 range")
    return words


def _program(dump: FirmwareImage) -> tuple[int, ...]:
    return tuple(dump.program_words[i] for i in range(_END))


def _application(words: tuple[int, ...]) -> tuple[int, ...]:
    return words[_START + 4:_ENTRY] + words[4:_START]


def logical_application(image: bytes) -> tuple[int, ...]:
    """Unrelocate the application startup and exclude the actual loader."""
    return _application(_program(parse_dump(image)))


def program_bytes(image: bytes) -> bytes:
    """Normalize a complete PICkit dump to the little-endian J3 wire format."""
    return pack(f"<{_END}H", *_program(parse_dump(image)))


def program_hex(raw: bytes) -> bytes:
    """Archive physical program memory only, without inventing board data."""
    _words(raw)
    return serialize_intel_hex(dict(enumerate(raw))).encode("ascii")


def loader_hex(raw: bytes) -> bytes:
    """Extract the physical reset vector, loader and app-specific startup and CRC."""
    words = _words(raw)
    return _encode({i: words[i] for i in (*range(4), *range(_START, _END))})


def application_hex(raw: bytes) -> bytes:
    """Archive the logical application, including the four relocated startup words."""
    return _encode(dict(enumerate(_application(_words(raw)))))


def split_dump(image: bytes) -> tuple[bytes, bytes]:
    """Return EEPROM and a partial loader archive, including reset and metadata."""
    dump = parse_dump(image)
    return bytes(dump.eeprom_words[i] for i in range(256)), _encode({
        a: w for a, w in dump.program_words.items() if a < 4 or a >= _START
    })


def _eeprom(settings: bytes) -> dict[int, int]:
    if not isinstance(settings, bytes) or len(settings) != 256:
        raise FirmwareImageError("Expected exactly 256 EEPROM bytes")
    return dict(enumerate(settings, 0x2100))


def replace_settings(image: bytes, settings: bytes) -> bytes:
    """Update simulated RAM-backed EEPROM, preserving unknown firmware and IDs."""
    return _encode({**parse_dump(image).intel_hex.words, **_eeprom(settings)})


def replace_program(image: bytes, raw: bytes) -> bytes:
    """Model the resulting program memory on a simulated board, preserving all other sections."""
    return _encode({**parse_dump(image).intel_hex.words, **dict(enumerate(_words(raw)))})


@lru_cache(maxsize=1)
def _catalog() -> dict:
    try:
        raw = zlib.decompress(files("openmaxfire").joinpath("service_catalog.dat").read_bytes())
    except (OSError, zlib.error) as exc:
        raise FirmwareImageError("Cannot load the service firmware catalog") from exc
    if sha256(raw).hexdigest() != _CATALOG_DIGEST:
        raise FirmwareImageError("Firmware catalog checksum mismatch")
    catalog = json.loads(raw)
    # Match complete executable contents, never a filename, version reply or a marker alone.
    apps = {}
    matches = {}
    for lineage, version, stock, patched in catalog.pop("applications"):
        for patch, data in ((False, stock), (True, patched)):
            packed = bytes.fromhex(data)
            key = lineage, version, patch
            apps[key] = unpack(f"<{_START}H", packed)
            matches[sha256(packed).digest()] = key
    return {**catalog, "apps": apps, "matches": matches}


def _identify(words: tuple[int, ...], settings_format: int | None) -> dict:
    catalog = _catalog()
    app = _application(words)
    digest = sha256(pack(f"<{_START}H", *app)).digest()
    lineage, version, patch = catalog["matches"].get(digest, (None, None, False))
    reset = [words[i] for i in range(4)]
    header = [words[i] for i in range(_START, _START + 4)]
    body = [words[i] for i in range(_ENTRY, _END)]
    loader, valid = "unknown", False
    if reset == catalog["reset"]:
        if header == catalog["stock"] and body == catalog["stock_body"]:
            loader, valid = "stock", True
        else:
            loader = next((name for name in OMF_LOADERS if body == catalog[name + "_body"]), "unknown")
        if loader == "unknown" and sha256(pack("<376H", *body)).hexdigest() == _H1_BODY:
            loader = "omf1-h1"
        if loader in (*OMF_LOADERS, "omf1-h1"):
            try:
                valid = metadata(app) == pack("<4H", *header)
            except ValueError:
                # An unsupported application startup cannot pass host verification.
                pass
    return {
        "version": version, "loader": loader, "loader_valid": valid,
        "patch": 1 if patch else None, "format": settings_format,
        "application_sha256": digest.hex(), "lineage": lineage,
    }


def _identity(dump: FirmwareImage) -> dict:
    return _identify(_program(dump), dump.eeprom_words[2])


def inspect_program(raw: bytes) -> dict:
    """Identify physical program memory without implying a settings capture."""
    return _identify(_words(raw), None)


def inspect_dump(image: bytes) -> dict:
    """Identify a complete dump without trusting its EEPROM layout or name."""
    return _identity(parse_dump(image))


def _import_hex(data: bytes) -> FirmwareImage:
    if not isinstance(data, bytes) or not 0 < len(data) <= _MAX_HEX_SIZE:
        raise FirmwareImageError("Choose a valid Intel HEX file of at most 512 KiB")
    source = FirmwareImage.parse(data)
    parsed = source.intel_hex
    if parsed.start_linear is not None or parsed.start_segment is not None:
        raise FirmwareImageError("PIC images cannot specify an alternate entry point")
    if len(parsed.memory) != 2 * len(parsed.words):
        raise FirmwareImageError("Incomplete PIC14 word in the supplied file")
    return source


def _donor(source: FirmwareImage) -> tuple[tuple[int, ...], dict | None]:
    """Distinguish dense program archives, logical apps and full PICkit exports."""
    words = source.program_words
    if len(source.intel_hex.memory) == 2 * len(words):
        if len(words) == _START and max(words) == _START - 1:
            return tuple(words[i] for i in range(_START)), None
        if len(words) == _END:
            program = _program(source)
            return _application(program), _identify(program, None)
    full = _validate_dump(source)
    return _application(_program(full)), _identity(full)


def _supplied(image: bytes) -> tuple[str | None, str | None]:
    if not isinstance(image, bytes) or not 0 < len(image) <= _MAX_HEX_SIZE:
        raise FirmwareImageError("Supply a Bixby Downloader or complete PICkit Intel HEX file")
    digest = sha256(image).hexdigest()
    for entry in FIRMWARE_CORPUS:
        if entry.variant != FirmwareVariant.PICKIT and entry.sha256 == digest:
            # A sparse Downloader alone cannot say what fills the omitted words.
            return entry.firmware_version, None
    app, details = _donor(_import_hex(image))
    if details is None:
        match = _catalog()["matches"].get(sha256(pack(f"<{_START}H", *app)).digest())
        return (match[1], match[0]) if match and not match[2] else (None, None)
    if not details["loader_valid"] or details["patch"]:
        return None, None
    return details["version"], details["lineage"]


def inspect_supplied(image: bytes) -> str | None:
    """Recognize a pinned Downloader, stock logical app, program or PICkit image."""
    return _supplied(image)[0]


def is_stock_application(words: tuple[int, ...]) -> bool:
    """Match a complete, unmodified logical application in either known lineage."""
    try:
        packed = pack_application(words)
    except ValueError:
        return False
    match = _catalog()["matches"].get(sha256(packed).digest())
    return match is not None and not match[2]


def require_custom_application(words: tuple[int, ...]) -> None:
    """Check the OMF1 layout and exclude stock programs and the emulator guard.

    This cannot validate what unknown code does or which settings it expects.
    """
    if type(words) is not tuple:
        raise FirmwareImageError("Expected a tuple of complete application words")
    try:
        packed = pack_application(words)
    except ValueError as exc:
        raise FirmwareImageError(str(exc)) from exc
    catalog = _catalog()
    match = catalog["matches"].get(sha256(packed).digest())
    if match and not match[2]:
        raise FirmwareImageError("Recognized stock firmware. Select its verified version.")
    # Also reject v1 if unrelated words changed after the lab image was built.
    # These are the marker and recovery sections of firmware/openmaxfire/patch/guard.asm.
    for (_, _, patched), lab in catalog["apps"].items():
        if patched and (words[0x17F3:0x1800] == lab[0x17F3:0x1800]
                        or words[0x1E5F:_START] == lab[0x1E5F:_START]):
            raise FirmwareImageError("OpenMaxFire patch v1 is for simulation only")


def custom_application(supplied: bytes) -> tuple[int, ...]:
    """Extract user application words from a dense app, program or recognized dump."""
    words, details = _donor(_import_hex(supplied))
    if details is not None and not details["loader_valid"]:
        raise FirmwareImageError("Unrecognized loader or invalid OMF1 application checksum in the supplied dump")
    require_custom_application(words)
    return words


def compose_custom(base: bytes, supplied: bytes) -> bytes:
    """Predict an OMF1 J3 transfer. Preserve the target's loader, IDs and settings."""
    target = parse_dump(base)
    # 'omf1' requires exact reset and resident code. The old application's
    # validity record is deliberately absent during interrupted transfers.
    # A full resend replaces it. The supplied donor still needs a valid CRC.
    if _identity(target)["loader"] not in OMF_LOADERS:
        raise FirmwareImageError("Custom J3 updates require intact OMF1 reset and loader code")
    app = custom_application(supplied)
    # Only OMF1's validity record, relocated startup and application body change.
    result = dict(target.intel_hex.words)
    result.update(enumerate(app[4:], 4))
    result.update(enumerate((*unpack("<4H", metadata(app)), *app[:4]), _START))
    return _encode(result)


def _physical(app: tuple[int, ...], loader: str) -> dict[int, int]:
    catalog = _catalog()
    header = catalog["stock"] if loader == "stock" else unpack("<4H", metadata(app))
    program = (*catalog["reset"], *app[4:], *header, *app[:4], *catalog[loader + "_body"])
    return dict(enumerate(program))


def demo_image(version: str) -> bytes:
    """Synthetic image for the app demo. No device configuration is read."""
    unknown = version == "2.73"
    key = "2.71" if unknown else version
    settings = template(key)
    lineage = "5215" if key == "2.02" else "factory"
    app = _catalog()["apps"][lineage, key, False]
    if unknown:
        # The unknown-device demo has no executable 2.73 firmware.
        app = (0x3FFF,) * _START
    return _encode({
        **_physical(app, "stock"),
        **dict.fromkeys(range(0x2000, 0x2004), 0x000F),
        0x2007: 0x3F32,
        **_eeprom(settings),
    })


def _select_application(lineage: str | None, version: str, patch: bool,
                        supplied: bytes | None) -> tuple[int, ...]:
    if supplied is not None:
        selected, history = _supplied(supplied)
        if selected != version:
            raise FirmwareImageError("The supplied image does not match the selected verified firmware")
        lineage = history or lineage
    if version == "2.02":
        lineage = "5215"
    elif not lineage:
        lineage = "factory"
    try:
        return _catalog()["apps"][lineage, version, patch]
    except (TypeError, KeyError) as exc:
        raise FirmwareImageError("Select a supported application") from exc


def compose_program(raw: bytes, version: str, *, supplied: bytes | None = None) -> bytes:
    """Predict a v1.1 application transfer from physical program memory alone.

    An interrupted application can be replaced. The physical reset and resident
    code must still match the catalog. EEPROM is outside this representation.
    """
    info = inspect_program(raw)
    if info["loader"] != "omf11":
        raise FirmwareImageError("J3 program backups require an intact OMF-BL v1.1 bootloader")
    if version == "custom":
        if supplied is None:
            raise FirmwareImageError("Supply a complete custom application")
        app = custom_application(supplied)
    else:
        app = _select_application(info["lineage"], version, False, supplied)
    # The first four logical words live at 1E84. Only the application and
    # validity row can change, even when importing a full programmer export.
    return raw[:8] + pack_application(app)[8:] + metadata(app) + pack("<4H", *app[:4]) + raw[2 * _ENTRY:]


def compose_image(
    base: bytes, version: str, loader: str, patch: bool, settings: bytes,
    *, simulated: bool = False, supplied: bytes | None = None,
) -> bytes:
    """Choose a complete known application and loader, preserving board-specific fields.

    The decision to program, matching backup, connection and calibration checks
    belong to the caller. Only a supplied *application* is selected from an
    external image. Its configuration, IDs, EEPROM and loader never carry over.
    """
    target = next((p for p in PROFILES if p.firmware_version == version), None)
    if target is None or loader not in LOADERS:
        raise FirmwareImageError("Select a supported firmware and bootloader")
    if type(patch) is not bool or type(simulated) is not bool:
        raise FirmwareImageError("Expected explicit patch and simulation flags")
    if patch and (not simulated or loader not in OMF_LOADERS):
        raise FirmwareImageError("Patch v1 requires OMF-BL and a simulated controller")
    eeprom = _eeprom(settings)
    if settings[2] != target.data_format or not ConfigurationImage(settings).checksum_valid:
        raise FirmwareImageError("Settings must match the selected format and pass the EEPROM checksum")
    original = parse_dump(base)
    app = _select_application(_identity(original)["lineage"], version, patch, supplied)
    # The optional device ID at 2006 is read-only and never goes into a write image.
    return _encode({
        **_physical(app, loader), **original.user_id_words,
        0x2007: original.configuration_word, **eeprom,
    })


def _check_loader_file(supplied: bytes, loader: str) -> None:
    """Match executable words, discarding all donor startup, CRC and board data."""
    source = _import_hex(supplied)
    words = source.intel_hex.words
    catalog = _catalog()
    if len(words) >= _END:
        # Reject extra sections and damaged manifests in full donor images.
        _, info = _donor(source)
        if info is not None and info["loader"] == loader and info["loader_valid"]:
            return
        raise FirmwareImageError("The supplied program does not have the selected valid bootloader")

    # loader.hex from a backup includes the reset vector and all 384 words.
    # The archived stock fragment omits the reset vector. gpasm emits only
    # the vector and executable, omitting v1.1's two unused erased words.
    vector = set(range(4))
    region = set(range(_START, _END))
    body = catalog[loader + "_body"]
    layouts = [vector | region]
    if loader == "stock":
        layouts.append(region)
        if [words.get(i) for i in range(_START, _START + 4)] != catalog["stock"]:
            raise FirmwareImageError("The stock bootloader entry does not match the archive")
    else:
        layouts.append(vector | set(range(_ENTRY, _END)))
        if loader == "omf11":
            layouts.append(vector | set(range(_ENTRY, _END - 2)))
    if (set(words) not in layouts
            or (0 in words and [words[i] for i in range(4)] != catalog["reset"])
            or [words.get(i, 0x3FFF) for i in range(_ENTRY, _END)] != body):
        raise FirmwareImageError("Bootloader file does not match the selected catalog version")


def _verified_application(dump: FirmwareImage, simulated: bool) -> dict:
    info = _identity(dump)
    if not info["version"] or not info["loader_valid"]:
        raise FirmwareImageError("Expected an intact, verified application and recognized bootloader")
    if type(simulated) is not bool or (info["patch"] and (not simulated or info["loader"] == "stock")):
        raise FirmwareImageError("Patch v1 requires OMF-BL and a simulated controller")
    return info


def compose_loader(base: bytes, loader: str, *, supplied: bytes | None = None,
                   simulated: bool = False) -> bytes:
    """Change only the loader and validity row in a full J5 write plan.

    IPECMD may erase and reprogram the entire chip. Rebuild the resident
    region around the target's verified application, retaining its exact
    startup words and all controller-specific data from the fresh backup.
    """
    if loader not in LOADERS:
        raise FirmwareImageError("Choose stock, OMF-BL v1.0 or OMF-BL v1.1")
    current = parse_dump(base)
    info = _verified_application(current, simulated)
    if info["patch"] and loader == "stock":
        raise FirmwareImageError("A patched application requires OMF-BL")
    if supplied is not None:
        _check_loader_file(supplied, loader)
    program = _physical(_application(_program(current)), loader)
    return _encode({**current.intel_hex.words, **program})


def compose_restore(base: bytes, supplied: bytes, *, simulated: bool = False) -> bytes:
    """Plan a J5 restore of known code and settings from this controller's backup.

    The ID and configuration fields must be consistent and are always taken
    from the target. Matching EEPROM identity is not proof of physical origin.
    """
    current = parse_dump(base)
    saved = _validate_dump(_import_hex(supplied))
    info = _verified_application(saved, simulated)
    if not simulated:
        # Check the original bytes before re-encoding can discard provenance.
        if fixture_origin(supplied, saved):
            raise FirmwareImageError("Simulated or archived reference images cannot be restored to hardware")
        check_records(supplied, saved)
        if any(current.eeprom_words[i] != saved.eeprom_words[i] for i in range(3, 0x30)):
            raise FirmwareImageError("The saved controller identity or individualization bytes differ")
    if (saved.user_id_words != current.user_id_words
            or saved.configuration_word != current.configuration_word
            or (saved.device_id_word is not None and current.device_id_word is not None
                and saved.device_id_word != current.device_id_word)):
        raise FirmwareImageError("The backup IDs or configuration differ from this controller")
    # Apply the same identity, checksum, layout and calibration checks as
    # settings.json restores. All metadata is local to this validation.
    if info["loader"] not in LOADERS:
        raise FirmwareImageError("Restores require a catalog loader")
    profile = next(p for p in PROFILES if p.firmware_version == info["version"])
    identity = StoveIdentity(0, profile.data_format, profile.firmware_major, profile.firmware_minor,
                             profile.reserved, profile.version_readback)
    document = build_eeprom_backup(identity, saved.eeprom_words, port="J5/PICkit 3",
                                   baudrate=profile.baudrates[0])
    before = bytes(current.eeprom_words[i] for i in range(256))
    try:
        restored = migrate_with_backup(before, json.dumps(document), info["version"], simulated=simulated)
    except ValueError as exc:
        raise FirmwareImageError(str(exc)) from exc
    return _encode({**current.intel_hex.words, **saved.program_words, **_eeprom(restored.data)})
