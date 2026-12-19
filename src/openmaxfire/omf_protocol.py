"""Offline OMF-BL v1 frame encoding and reply checks. No transport or hardware I/O.

Addresses count 14-bit logical application words. CRC-32 detects corruption
but cannot authenticate an application or establish that it is safe to run.
"""

from collections.abc import Iterable, Iterator, Sequence
from struct import pack, unpack
from zlib import crc32


MAGIC = b"\xA5\x5A"
HELLO = 0xFFFF
BEGIN = 0xFFFE
READBACK = 0xFFFD  # v1.1 idle only, returns program bytes instead of a status
BEGIN_PAYLOAD = b"OMF1BOOT"
COMMIT = 0x1E80
APPLICATION_WORDS = COMMIT
PROGRAM_WORDS = 0x2000
PROGRAM_BYTES = PROGRAM_WORDS * 2
ROW_WORDS = 4
ROWS = APPLICATION_WORDS // ROW_WORDS
FRAME_BYTES = 16
REPLY_BYTES = 4
REPLY_MAGIC = 0xB1
IDENT = 0x49
IDENT_11 = 0x4A
ACK = 0x06
NAK = 0x15
ERROR = 0x18
DONE = 0x43
IDLE = 0xFFFF

_STARTUPS = ((0x3018, 0x008A, 0x2800, 0), (0x3018, 0x008A, 0x2825, 0))
_ROW_ADDRESSES = range(0, APPLICATION_WORDS, ROW_WORDS)


def _octets(data: bytes, size: int) -> bytes:
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise ValueError(f"expected {size} bytes")
    data = bytes(data)
    if len(data) != size:
        raise ValueError(f"expected {size} bytes")
    return data


def frame(address: int, payload: bytes = bytes(8)) -> bytes:
    """Encode one raw frame. Only transfer() constrains the row sequence."""
    if type(address) is not int or not 0 <= address <= 0xFFFF:
        raise ValueError("address must be an unsigned 16-bit integer")
    body = MAGIC + pack("<H", address) + _octets(payload, 8)
    return body + pack("<I", crc32(body))


def pack_application(application: Sequence[int]) -> bytes:
    """Validate the entire logical image, including the four relocated startup words."""
    if not isinstance(application, Sequence) or len(application) != APPLICATION_WORDS:
        raise ValueError(f"expected exactly {APPLICATION_WORDS} logical words")
    words = tuple(application)
    if len(words) != APPLICATION_WORDS or words[:4] not in _STARTUPS:
        raise ValueError("unexpected logical application startup")
    for address, word in enumerate(words):
        if type(word) is not int or not 0 <= word <= 0x3FFF:
            raise ValueError(f"invalid 14-bit word at 0x{address:04X}")
    # Validation guarantees that each high byte contains only its low six bits.
    return pack(f"<{APPLICATION_WORDS}H", *words)


def _metadata(packed: bytes) -> bytes:
    return bytes(octet for value in pack("<I", crc32(packed)) for octet in (value, 0x2A))


def metadata(application: Sequence[int]) -> bytes:
    """Store the four little-endian application CRC bytes in words 0x2Axx."""
    return _metadata(pack_application(application))


def _frames(packed: bytes) -> Iterator[bytes]:
    yield frame(HELLO)
    yield frame(BEGIN, BEGIN_PAYLOAD)
    for address in _ROW_ADDRESSES:
        offset = 2 * address
        yield frame(address, packed[offset:offset + 8])
    yield frame(COMMIT, _metadata(packed))


def transfer(application: Sequence[int]) -> Iterator[bytes]:
    """Snapshot and validate before returning an iterator, even before HELLO."""
    return _frames(pack_application(application))


def parse_reply(reply: bytes) -> tuple[int, int]:
    """Decode a single status and next-word address, including negative replies."""
    magic, status, address = unpack("<BBH", _octets(reply, REPLY_BYTES))
    if magic != REPLY_MAGIC or status not in (IDENT, IDENT_11, ACK, NAK, ERROR, DONE):
        raise ValueError("invalid OMF-BL reply header or status")
    if address not in _ROW_ADDRESSES and address not in (COMMIT, IDLE):
        raise ValueError("invalid OMF-BL next address")
    if (status == DONE and address != IDLE) or (status == ACK and address == IDLE):
        raise ValueError("inconsistent OMF-BL status and next address")
    return status, address


def check_reply(address: int, reply: bytes) -> tuple[int, int]:
    """Require the exact successful response to this step in a fresh transfer."""
    if type(address) is not int:
        raise ValueError("expected an integer request address")
    actual = parse_reply(reply)
    if address == HELLO:
        if actual == (IDENT_11, IDLE):
            return actual
        expected = IDENT, IDLE
    elif address == BEGIN:
        expected = ACK, 0
    elif address == COMMIT:
        expected = DONE, IDLE
    elif address in _ROW_ADDRESSES:
        expected = ACK, address + ROW_WORDS
    else:
        raise ValueError("unknown or unaligned OMF-BL request address")
    if actual != expected:
        raise ValueError(
            f"unexpected reply to 0x{address:04X}: status 0x{actual[0]:02X}, "
            f"next 0x{actual[1]:04X}"
        )
    return actual


def verify_replies(replies: Iterable[bytes]) -> None:
    """Require one success per step, with no missing, duplicate or extra replies."""
    addresses = (HELLO, BEGIN, *_ROW_ADDRESSES, COMMIT)
    for address, reply in zip(addresses, replies, strict=True):
        check_reply(address, reply)
