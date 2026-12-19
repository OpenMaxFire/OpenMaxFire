"""Closed in-memory J3 transfer checks for the Service simulator.

There is deliberately no transport input. The instruction-level PIC tests
independently exercise these protocols against the resident binaries.
"""

from hashlib import sha256
from struct import pack, unpack
from zlib import crc32

from .. import omf_protocol as omf
from ..j3_service import J3Loader
from ..service_images import inspect_program, logical_application, parse_dump, program_bytes
from ..simulator import SimulatedController, SimulatedTransport, SimulatedLoaderTransport
from ..client import MaxFireClient
from ..profiles import PROFILES
from .service import _write_app_settings
from ..transport import SerialSettings


class _Stock(SimulatedLoaderTransport):
    settings = SerialSettings("simulator", 9600, exclusive=True)

    def set_timeout(self, timeout):
        self.timeout = timeout


class _OMF1:
    settings = SerialSettings("simulator", 9600, exclusive=True)

    def __init__(self, program_words):
        self.flash_words = dict(program_words)
        self.loader = inspect_program(self.program())["loader"]
        if self.loader not in ("omf1", "omf11"):
            raise ValueError("Expected an OMF-BL program image.")
        self.buffer = b""
        self.position = None
        self.count = 0
        self.closed = False

    def close(self):
        self.closed = True

    def program(self):
        return pack("<8192H", *(self.flash_words[i] for i in range(omf.PROGRAM_WORDS)))

    def read_available(self):
        return self.buffer

    def read(self, size):
        reply, self.buffer = self.buffer[:size], self.buffer[size:]
        return reply

    def set_timeout(self, timeout):
        self.timeout = timeout

    def write(self, frame):
        if self.closed:
            raise OSError("Simulated J3 port is closed.")
        if frame == b"\xea":  # A standalone identification starts with the stock probe.
            return
        magic, address, raw, checksum = unpack("<2sH8sI", frame)
        if magic != omf.MAGIC or checksum != crc32(frame[:-4]):
            raise ValueError("Simulated OMF-BL frame checksum failed.")
        values = unpack("<4H", raw)
        status = omf.ACK
        if address == omf.HELLO:
            status = omf.IDENT_11 if self.loader == "omf11" else omf.IDENT
            next_address = self.position if self.position is not None else omf.IDLE
        elif address == omf.READBACK:
            if self.loader == "omf11" and self.position is None:
                self.buffer = self.program()
                return
            status = omf.NAK
            next_address = self.position if self.position is not None else omf.IDLE
        elif address == omf.BEGIN and raw == omf.BEGIN_PAYLOAD and self.position is None:
            self.position = next_address = 0
        elif address != self.position:
            raise ValueError("Unexpected simulated OMF-BL address.")
        elif address == omf.COMMIT:
            # Compute the checksum from memory, reading the four moved words first.
            order = (*range(omf.COMMIT + 4, omf.COMMIT + 8), *range(4, omf.COMMIT))
            data = pack("<7808H", *(self.flash_words[a] for a in order))
            expected = tuple(0x2A00 | b for b in crc32(data).to_bytes(4, "little"))
            if values != expected:
                raise ValueError("Simulated OMF-BL application checksum failed.")
            self.flash_words.update(enumerate(values, omf.COMMIT))
            status, next_address = omf.DONE, omf.IDLE
            self.position = None
        else:
            if address == 0:
                self.flash_words.update(enumerate((0,) * 4, omf.COMMIT))
            self.flash_words.update(enumerate(values, address or omf.COMMIT + 4))
            self.position = next_address = address + 4
            self.count += 1
        self.buffer = pack("<BBH", omf.REPLY_MAGIC, status, next_address)


def _program_link(raw: bytes) -> _OMF1:
    if inspect_program(raw)["loader"] != "omf11":
        raise ValueError("Program readback requires OMF-BL v1.1.")
    return _OMF1(enumerate(unpack("<8192H", raw)))


def simulate_readback(raw: bytes) -> bytes:
    """Run both backup reads against a physical program image in memory."""
    return J3Loader(_program_link(raw)).read_program()


def simulate_program(original: bytes, target: bytes) -> dict:
    """Exercise a program-only v1.1 preflight, write and readback."""
    link = _program_link(original)
    info = inspect_program(target)
    if info["loader"] != "omf11" or not info["loader_valid"]:
        raise ValueError("Expected a valid OMF-BL v1.1 target program.")
    words = unpack("<8192H", target)
    application = words[omf.COMMIT + 4:omf.COMMIT + 8] + words[4:omf.COMMIT]
    result = J3Loader(link).program("omf11", application, expected_program=original)
    if link.program() != target:
        raise ValueError("Simulated J3 transfer differed from the planned program.")
    return result


def simulate_transfer(original: bytes, target: bytes, plan: dict, *, progress=None) -> dict:
    before, after = parse_dump(original), parse_dump(target)
    application = logical_application(target)
    old, new = (bytes(d.eeprom_words[i] for i in range(256)) for d in (before, after))
    evidence = {}
    if plan["loader"] == "stock":
        link = _Stock(initial_program_words=before.program_words, initial_eeprom=old)
        extra = {"settings_change": (old, new)} if old != new else {}
        J3Loader(link, progress=progress).program("stock", application, **extra)
        if link.eeprom != new:
            raise ValueError("Stock J3 simulation did not produce the planned settings.")
        count = link.blocks_accepted
    else:
        link = _OMF1(before.program_words)
        device = J3Loader(link, progress=progress)
        check = plan["loader"] == "omf11"
        if plan["patch"]:
            # The physical J3 adapter deliberately rejects the virtual cold fixture.
            if check and device.read_program() != program_bytes(original):
                raise ValueError("Simulated program no longer matches the backup.")
            for packet in omf.transfer(application):
                link.write(packet)
                address = int.from_bytes(packet[2:4], "little")
                omf.check_reply(address, link.read(4))
                if progress and address < omf.COMMIT:
                    progress(link.count, omf.ROWS)
            if check:
                readback = device.read_program()
                if readback != program_bytes(target):
                    raise ValueError("Simulated patch readback did not match the plan.")
                evidence.update(program_readback_verified=True, program_sha256=sha256(readback).hexdigest())
        else:
            evidence = device.program(plan["loader"], application,
                                      expected_program=program_bytes(original) if check else None)
        count = link.count
        if old != new or (plan["version"] != "custom" and not plan["patch"]):
            profile = next(p for p in PROFILES if p.firmware_version == plan["version"])
            # Exercise read-only verification through the application even
            # when source and destination use the same EEPROM format.
            app = SimulatedController(profile, allow_writes=old != new, eeprom=old)
            client = MaxFireClient(SimulatedTransport(app))
            try:
                evidence.update(_write_app_settings(client, profile, old, new, delay=0))
            finally:
                client.close()
    if (link.flash_words != after.program_words or before.user_id_words != after.user_id_words
            or before.configuration_word != after.configuration_word):
        raise ValueError("Simulated J3 transfer differed from the planned image.")
    return {**evidence, "settings_verification": "verified", "settings_bytes_verified": 256,
            "blocks": count, "program_words_compared": len(link.flash_words),
            "separate_settings_conversion": before.eeprom_words != after.eeprom_words}
