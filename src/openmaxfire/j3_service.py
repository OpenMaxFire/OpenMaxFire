"""J3 application updates and program backups in an explicit loader session.

The service layer owns the port, matched backup, target choice, physical
preflight, confirmation and independent readback. This adapter never enters
recovery from a running stove or changes loaders. Only the stock loader
accepts an explicit settings delta before handoff.
"""
from __future__ import annotations

from collections.abc import Callable, Iterator
from hashlib import sha256
from struct import pack
from time import monotonic
from typing import Protocol

from . import omf_protocol as omf, service_images
from .configuration import ConfigurationImage
from .firmware import (
    LOADER_CHECKSUM_ACCEPTED_RESPONSE, LOADER_CHECKSUM_REJECTED_RESPONSE,
    LOADER_COMPLETE_REQUEST, LOADER_COMPLETE_RESPONSE, LOADER_IDENTIFY_REQUEST,
    LOADER_IDENTIFY_RESPONSE, LOADER_WRITE_FAILED_RESPONSE,
    LOADER_WRITE_VERIFIED_RESPONSE, ProgramBlock,
)
from .flashing import LOADER_BAUDRATE
from .profiles import PROFILES
from .transport import SerialSettings, Transport

_HELLO = omf.frame(omf.HELLO)
_READBACK = omf.frame(omf.READBACK)
# 16,384 bytes at 9600 8N1 take just over 17 s. Bound both a stalled
# serial read and the total time for a stream of partial reads.
_STREAM_SECONDS = 25.0
_BLOCK_OK = LOADER_CHECKSUM_ACCEPTED_RESPONSE + LOADER_WRITE_VERIFIED_RESPONSE
_PROBE_SECONDS = 10.0
_CONTROLS = {omf.BEGIN: "BEGIN", omf.COMMIT: "COMMIT"}


class _LoaderPort(Transport, Protocol):
    settings: SerialSettings

    def set_timeout(self, timeout: float) -> None: ...
    def read_available(self) -> bytes: ...


def _stock_blocks(words: tuple[int, ...]) -> Iterator[ProgramBlock]:
    # Keep the four relocated startup words in their own block. The body
    # uses whole four-word rows, at most sixteen words per E3 request.
    yield ProgramBlock(0, pack(">4H", *words[:4]))
    for start in range(4, len(words), 16):
        block = words[start:start + 16]
        yield ProgramBlock(start, pack(f">{len(block)}H", *block))


def _settings_blocks(change: tuple[bytes, bytes], packed: bytes) -> Iterator[ProgramBlock]:
    """Stock E3 maps 21xx to EEPROM. Only the low byte of each word is stored."""
    if (type(change) is not tuple or len(change) != 2
            or any(type(raw) is not bytes or len(raw) != 256 for raw in change)):
        raise ValueError("Supply complete original and target EEPROM bytes")
    before, after = change
    if not all(ConfigurationImage(raw).checksum_valid for raw in change):
        raise ValueError("Both settings images must have valid nonzero checksums")
    if before[3:0x30] != after[3:0x30]:
        raise ValueError("J3 settings must preserve the controller identity")
    _, version, patched = service_images._catalog()["matches"][sha256(packed).digest()]
    if patched or not any(p.firmware_version == version and p.data_format == after[2] for p in PROFILES):
        raise ValueError("Target settings format must match the exact stock application")
    # Unchanged bytes are never rewritten. Finish the data first, then the
    # layout tag, then the checksum. The stock protocol cannot make this atomic.
    for start, stop in ((0x30, 256), (2, 3), (0, 2)):
        while start < stop:
            if before[start] == after[start]:
                start += 1
                continue
            end = start + 1
            while end < min(stop, start + 16) and before[end] != after[end]:
                end += 1
            yield ProgramBlock(0x2100 + start, pack(f">{end - start}H", *after[start:end]))
            start = end


class J3TransferError(OSError):
    """Never infer no-write, success, or an automatic retry from a lost reply."""

    def __init__(self, loader: str, step: str, acknowledged: int, detail: str):
        self.loader = loader
        self.step = step
        self.acknowledged = acknowledged
        super().__init__(
            f"{loader} {step} failed after {acknowledged} acknowledged blocks. {detail}. "
            "Transfer unverified. Preserve the backup and check the target by independent readback."
        )


class J3Loader:
    """Use one open, exclusive 9600 8N1 transport dedicated to a loader window.

    The optional progress sink must return immediately. Running sensors,
    application diagnostics, or a second reader on this link is unsupported.
    """

    def __init__(self, transport: _LoaderPort, *, progress: Callable[[int, int], None] | None = None):
        self._port = transport
        self._progress = progress
        self._timeout = None

    def _check_port(self) -> None:
        settings = getattr(self._port, "settings", None)
        if (getattr(settings, "baudrate", None) != LOADER_BAUDRATE
                or not getattr(settings, "exclusive", False)
                or getattr(settings, "rts", False) or getattr(settings, "dtr", False)):
            raise ValueError("Use a dedicated exclusive 9600 baud J3 port with RTS and DTR inactive")
        if not all(callable(getattr(self._port, name, None)) for name in ("set_timeout", "read_available")):
            raise ValueError("The J3 port must support bounded reads and pending-input detection")

    def _quiet(self) -> None:
        if self._port.read_available():
            raise OSError("Unexpected buffered J3 input. Check the connection and operating mode")

    def _exchange(self, packet: bytes, size: int, timeout: float, *, budget: float | None = None) -> bytes:
        self._quiet()
        if timeout != self._timeout:
            self._port.set_timeout(timeout)
            self._timeout = timeout
        self._port.write(packet)
        deadline = monotonic() + (budget or timeout)
        reply = bytearray()
        # A successful short read can represent a fragment. Stop on timeout
        # or the first empty read. Never retransmit a programming packet.
        while len(reply) < size and monotonic() < deadline:
            part = self._port.read(min(size - len(reply), 512))
            if not part:
                break
            reply.extend(part)
        self._quiet()
        if budget is not None and monotonic() > deadline:
            raise TimeoutError("J3 program readback exceeded the transfer deadline")
        return bytes(reply)

    def identify(self) -> str:
        """Explicit identification only. No reset command, BEGIN, E3 or exit."""
        return self._probe(None)

    def confirm_v11_window(self) -> None:
        """Read-only check after J5 reset release, on its own recorded port.

        Only before sending anything, identify the short startup fragment seen
        on the bench. Never resynchronize a reply or discard transfer data.
        A new programming session must independently probe and compare memory.
        """
        self._check_port()
        self._port.set_timeout(0.080)
        self._timeout = 0.080
        prefix = self._port.read(16)
        if prefix not in (b"", b"\x00\x0a") or self._port.read(16):
            raise OSError("Unexpected startup traffic before OMF-BL identification")
        reply = self._exchange(_HELLO, omf.REPLY_BYTES, 0.20)
        if omf.check_reply(omf.HELLO, reply)[0] != omf.IDENT_11:
            raise OSError("Expected OMF-BL v1.1 at reset release")

    def _probe(self, expected: str | None) -> str:
        self._check_port()
        self._timeout = None
        deadline = monotonic() + _PROBE_SECONDS
        # Any non-EA first byte makes stock launch the application. The
        # programming path knows the protocol from the verified backup and
        # must never alternate. Only standalone identification tries both.
        # Give stock several probes between HELLO attempts in that mode.
        for attempt in range(125 if expected in ("omf1", "omf11") else 400):
            if monotonic() >= deadline:
                break
            stock = expected == "stock" or (expected is None and attempt % 9 != 1)
            if stock:
                reply = self._exchange(LOADER_IDENTIFY_REQUEST, 1, 0.025)
                if not reply:
                    continue
                if reply == LOADER_IDENTIFY_RESPONSE:
                    return "stock"
                raise OSError(f"Unexpected stock J3 identification reply {reply.hex()}")
            reply = self._exchange(_HELLO, omf.REPLY_BYTES, 0.080)
            if not reply:
                continue
            try:
                status, _ = omf.check_reply(omf.HELLO, reply)
            except ValueError as exc:
                raise OSError(f"Unknown or busy J3 loader ({reply.hex()})") from exc
            return "omf11" if status == omf.IDENT_11 else "omf1"
        raise TimeoutError("No idle J3 loader replied. No application data was sent")

    @staticmethod
    def _check_program(raw: bytes) -> None:
        if type(raw) is not bytes or len(raw) != omf.PROGRAM_BYTES:
            raise ValueError("Expected exactly 16,384 J3 program bytes")
        if any(b > 0x3F for b in raw[1::2]):
            raise ValueError("Invalid 14-bit word in the J3 program image")
        # A damaged application still needs a backup before recovery. Check
        # the actual reset and resident code independently of the app CRC.
        if service_images.inspect_program(raw)["loader"] != "omf11":
            raise ValueError("J3 program image does not contain OMF-BL v1.1")

    def _read_program_once(self) -> bytes:
        raw = self._exchange(_READBACK, omf.PROGRAM_BYTES, 1.5, budget=_STREAM_SECONDS)
        try:
            self._check_program(raw)
        except ValueError as exc:
            raise OSError(f"J3 program readback failed ({len(raw)} bytes). {exc}") from exc
        return raw

    def read_program(self) -> bytes:
        """Return two matching physical program reads, including the loader.

        Each idle v1.1 request streams 8,192 little-endian PIC14 words.
        EEPROM, user IDs and configuration are outside this address range.
        A matching pair proves repeatability, not a valid application CRC.
        """
        if self._probe("omf11") != "omf11":
            raise OSError("J3 program readback requires OMF-BL v1.1")
        first = self._read_program_once()
        if first != self._read_program_once():
            raise OSError("J3 program reads differed. No verified backup was obtained")
        return first

    def program(self, loader: str, application: tuple[int, ...], *,
                settings_change: tuple[bytes, bytes] | None = None,
                expected_program: bytes | None = None) -> dict:
        """Transfer one validated logical application after a fresh loader check.

        Both paths require exactly 7,808 logical PIC14 words. The loader's
        relocated startup, reserved region and IDs are never direct destinations.
        A stock transfer may include settings from the verified backup and plan.
        On v1.1 compare the physical program to an optional backup before
        BEGIN and always verify the entire program after the commit.
        """
        if loader not in ("stock", "omf1", "omf11"):
            raise ValueError("Choose the stock loader or OMF-BL v1.0 or v1.1")
        if expected_program is not None:
            if loader != "omf11":
                raise ValueError("Program comparison over J3 requires OMF-BL v1.1")
            self._check_program(expected_program)
        if settings_change is not None and loader != "stock":
            raise ValueError("Only the stock loader accepts J3 EEPROM blocks")
        if not isinstance(application, tuple):
            raise ValueError("Provide an immutable tuple of logical application words")
        words = tuple(application)
        packed = omf.pack_application(words)
        # Enforce the loader policy even for callers outside the app UI.
        # Reject before identification so a bad target cannot change modes.
        if not service_images.is_stock_application(words):
            if loader == "stock":
                raise ValueError("Stock J3 requires an exact verified stock application")
            service_images.require_custom_application(words)
        settings = tuple(_settings_blocks(settings_change, packed)) if settings_change is not None else ()
        if loader == "stock":
            blocks = tuple((b.word_address, b.frame) for b in _stock_blocks(words))
            blocks += tuple((b.word_address, b.frame) for b in settings)
            verify = "Every stock block reported E7 then E4. Exit acknowledged. No whole-image checksum."
        else:
            frames = omf.transfer(words)
            next(frames)  # _probe() supplies the HELLO just before BEGIN.
            blocks = tuple((int.from_bytes(p[2:4], "little"), p) for p in frames)
            verify = "OMF-BL acknowledged each row and committed the complete application CRC-32."
        total = len(blocks) if loader == "stock" else omf.ROWS
        detected = self._probe(loader)
        if detected != loader:
            raise OSError(f"Expected {loader}, detected {detected}. No application data was sent")
        evidence = {}
        if expected_program is not None:
            if self._read_program_once() != expected_program:
                raise OSError("J3 program differs from the backup. No application data was sent")
            evidence["preflight_program_sha256"] = sha256(expected_program).hexdigest()
        count = 0
        step = "starting"
        try:
            for address, packet in blocks:
                step = f"word 0x{address:04X}"
                if loader == "stock":
                    reply = self._exchange(packet, 2, 0.75)
                    if reply != _BLOCK_OK:
                        if reply == LOADER_CHECKSUM_REJECTED_RESPONSE:
                            raise OSError("Stock checksum rejected")
                        if reply.endswith(LOADER_WRITE_FAILED_RESPONSE):
                            raise OSError("Stock block write or readback failed")
                        raise OSError(f"Expected E7 then E4, received {reply.hex() or 'silence'}")
                else:
                    step = _CONTROLS.get(address, step)
                    timeout = 4.0 if address == omf.COMMIT else 0.75
                    reply = self._exchange(packet, omf.REPLY_BYTES, timeout)
                    omf.check_reply(address, reply)
                    if address in _CONTROLS:
                        continue
                count += 1
                if self._progress is not None:
                    self._progress(count, total)
            if loader == "stock":
                step = "exit"
                if self._exchange(LOADER_COMPLETE_REQUEST, 1, 0.75) != LOADER_COMPLETE_RESPONSE:
                    raise OSError("Stock exit acknowledgement missing")
            elif loader == "omf11":
                step = "post-commit readback"
                physical = self._read_program_once()
                # _check_program matched the reset and loader bytes. Compare
                # every other word, including the CRC tags and relocated entry.
                expected = packed[8:] + omf.metadata(words) + packed[:8]
                if physical[8:2 * (omf.COMMIT + 8)] != expected:
                    raise OSError("Committed J3 program differs from the planned image")
                evidence.update(program_readback_verified=True, program_words_compared=omf.PROGRAM_WORDS,
                                program_sha256=sha256(physical).hexdigest())
                verify += " J3 readback matched all 8,192 program words. EEPROM was not read."
        except (ValueError, OSError) as exc:
            raise J3TransferError(loader, step, count, str(exc)) from exc
        return {
            **evidence,
            "loader": loader,
            "application_sha256": sha256(packed).hexdigest(),
            "words": len(words),
            "blocks": count,
            "eeprom_blocks": len(settings),
            "eeprom_bytes": sum(len(b.data) // 2 for b in settings),
            "verification": verify,
            "independent_readback_verified": False,
        }
