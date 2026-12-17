"""Read-only pySerial integration through a Linux kernel pseudo-terminal.

The peer has a fixed list of permitted read requests and independent replies.
No device enumeration, external hardware, or simulator transport is involved.
"""

import errno
import importlib.util
import os
import select
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

from openmaxfire import (
    AuditTrail, RecordingTransport, SerialSettings, SerialTransport,
    ConfigurationImage,
    ControllerSession,
    UnsupportedFirmwareError,
    load_eeprom_backup,
    parse_eeprom_backup,
)
from openmaxfire.session import IdentityChangedError, LinkStatus


def _identity(data_format=b"07", minor=b"71", build=b"00"):
    return [
        (b"CR00", b"CR0000\n"),
        (b"CR08", b"CR08" + data_format + b"\n"),
        (b"CR0B", b"CR0b02\r\n"),
        (b"CR0C", b"CR0c" + minor + b"\n"),
        (b"CR0D", b"CR0d00\n"),
        (b"CR0E", b"CR0e" + build + b"\n"),
    ]


def _bank(raw):
    return [
        (f"AR{address:02X}".encode("ascii"), f"AR{address:02x}{value:02x}\n".encode("ascii"))
        for address, value in enumerate(raw)
    ]


def _serve(master, exchanges):
    for expected, reply in exchanges:
        received = bytearray()
        while len(received) < 4:
            if not select.select([master], [], [], 2)[0]:
                raise AssertionError(f"timed out waiting for {expected!r}")
            part = master.read(4 - len(received))
            if not part:
                raise AssertionError("unexpected EOF from serial client")
            received.extend(part)
        if received != expected or received[:2] not in (b"CR", b"AR"):
            raise AssertionError(f"expected {expected!r}, received {received!r}")
        if reply is None:
            # Closing the master hangs up the pySerial slave mid-request.
            master.close()
            return
        for i, chunk in enumerate(reply if isinstance(reply, tuple) else (reply,)):
            if i:
                time.sleep(0.002)
            if master.write(chunk) != len(chunk):
                raise AssertionError("short write from emulated stove")


@contextmanager
def _peer(exchanges):
    """Keep a spare slave FD for discovery's close/reopen, then check for leaks."""

    master_fd, slave_fd = os.openpty()
    with (
        os.fdopen(master_fd, "r+b", buffering=0) as master,
        os.fdopen(slave_fd, "rb", buffering=0) as slave,
    ):
        with ThreadPoolExecutor(max_workers=1) as worker:
            serving = worker.submit(_serve, master, exchanges)
            yield os.ttyname(slave.fileno())
            serving.result(timeout=2)
        slave.close()
        if not master.closed:
            # Linux returns EIO after the last slave closes. Any additional
            # bytes here would also be a violation of the read-only script.
            if not select.select([master], [], [], 1)[0]:
                raise AssertionError("serial handle remained open")
            try:
                extra = master.read(256)
            except OSError as exc:
                if exc.errno != errno.EIO:
                    raise
            else:
                raise AssertionError(f"unexpected trailing serial bytes: {extra!r}")


@unittest.skipUnless(
    sys.platform == "linux" and importlib.util.find_spec("serial") is not None,
    "requires Linux pseudo-terminals and pySerial",
)
class SerialApiTests(unittest.TestCase):
    def test_reconfigure_open_read_transport_and_record_settings(self):
        with _peer([]) as port:
            audit = AuditTrail()
            transport = RecordingTransport(SerialTransport(SerialSettings(port, 9600)), audit)
            try:
                transport.set_timeout(0.125)
                transport.set_baudrate(19200)
                self.assertEqual(transport.settings, SerialSettings(port, 19200, 0.125))
                for invalid in (False, 0, -1):
                    with self.assertRaises(ValueError):
                        transport.set_baudrate(invalid)
                    with self.assertRaises(ValueError):
                        transport.set_timeout(invalid)
                self.assertEqual(transport.settings, SerialSettings(port, 19200, 0.125))
            finally:
                transport.close()
            self.assertTrue(audit.closed)
            self.assertEqual(audit.span().event_count, 0)

    def test_split_replies_interleaved_telemetry_and_exact_audit(self):
        exchanges = _identity() + [
            (b"CR00", (b"partial\r\nT0", b"943\r\nCR0", b"000\n")),
            (b"CR01", (b"T14", b"85\nCR0100\n")),
            (b"CR02", (b"AR0200\nCR0320\r\nCR02", b"20\n")),
            (b"AR2A", (b"AR2", b"aff\n")),
        ]
        audit = AuditTrail()
        with _peer(exchanges) as port:
            with ControllerSession.connect(port, baudrate=19200, request_delay=0, audit=audit) as session:
                self.assertFalse(session.simulated_backend)
                self.assertEqual(session.identity.firmware_version, "2.71")
                self.assertEqual(session.profile.key, "fw271-format07")
                frames = []
                view = session.poll_snapshot(last=2, on_frame=frames.append)
                self.assertEqual([frame.raw for frame in frames], [
                    b"T0943", b"CR0000", b"T1485", b"CR0100", b"AR0200", b"CR0320", b"CR0220"
                ])
                self.assertEqual(view.current_heat_level, 4)
                self.assertEqual(view.target_heat_level, 6)
                self.assertTrue(view.physical_inputs.firebox_door_open)
                self.assertEqual(view.controller_registers[3], 0x20)
                self.assertEqual(session.read_register(0x2A, unit="A"), 0xFF)
            self.assertTrue(session.closed)
            self.assertIs(session.link_status, LinkStatus.CLOSED)
            self.assertTrue(audit.closed)
            session.close()
            with self.assertRaises(RuntimeError):
                session.read_register(1)
        tx = b"".join(event.data for event in audit.events if event.direction == "tx")
        rx = b"".join(event.data for event in audit.events if event.direction == "rx")
        self.assertEqual(tx, b"".join(request for request, _ in exchanges))
        self.assertEqual(rx, b"".join(
            b"".join(reply) if isinstance(reply, tuple) else reply for _, reply in exchanges
        ))

    def test_discovery_reopens_port_and_reads_a_full_eeprom_capture(self):
        path = Path(__file__).resolve().parents[1] / "research/live/2026-09-09-isolated-cable/eeprom-01.json"
        capture = load_eeprom_backup(path)
        identity = _identity(b"05", b"06", b"21")
        # Discovery, session open, and identity checks on both sides of the bank.
        exchanges = identity * 3 + _bank(capture.image.raw) + identity
        with _peer(exchanges) as port:
            with ControllerSession.connect(port, baudrates=(9600,), request_delay=0) as session:
                backup = parse_eeprom_backup(session.configuration_backup_document())
                self.assertEqual(session.connection.baudrate, 9600)
                self.assertEqual(backup.identity, capture.identity)
                self.assertEqual(backup.sha256, capture.sha256)
                self.assertEqual(backup.image.raw, capture.image.raw)

    def test_changed_identity_after_image_read_is_rejected_even_for_same_format(self):
        raw = ConfigurationImage(b"\x00\x00\x07" + bytes(253)).with_checksum().raw
        # The first different byte (CR0C) should stop the identity sequence.
        exchanges = _identity() * 2 + _bank(raw) + _identity(minor=b"70", build=b"02")[:4]
        with _peer(exchanges) as port:
            with ControllerSession.connect(port, baudrate=19200, request_delay=0) as session:
                with self.assertRaises(IdentityChangedError):
                    session.read_configuration_image()
                self.assertTrue(session.closed)
                self.assertIs(session.link_status, LinkStatus.IDENTITY_CHANGED)

    def test_partial_response_times_out_and_next_query_resynchronizes(self):
        exchanges = _identity() + [
            (b"CR02", b"T0943\nCR02"),
            (b"CR02", b"20\nCR0200\n"),
        ]
        with _peer(exchanges) as port:
            with ControllerSession.connect(port, baudrate=19200, timeout=0.15, request_delay=0) as session:
                with self.assertRaises(TimeoutError):
                    session.read_register(2)
                self.assertIs(session.link_status, LinkStatus.TIMED_OUT)
                self.assertEqual(session.read_register(2), 0)
                self.assertIs(session.link_status, LinkStatus.RESPONDING)
                self.assertEqual(session.monitor.typed_snapshot().current_heat_level, 4)

    def test_unrelated_traffic_cannot_keep_a_poll_alive(self):
        exchanges = _identity() + [(b"CR01", b"T0943\n" * 128), (b"CR01", b"CR0102\n")]
        with _peer(exchanges) as port:
            with ControllerSession.connect(port, baudrate=19200, request_delay=0) as session:
                with self.assertRaisesRegex(TimeoutError, "128 frames"):
                    session.poll_snapshot(first=1, last=1)
                self.assertEqual(session.read_register(1), 2)

    def test_unsupported_identity_closes_audit_and_serial_handle(self):
        audit = AuditTrail()
        with _peer(_identity(minor=b"73")) as port:
            with self.assertRaises(UnsupportedFirmwareError):
                ControllerSession.connect(port, baudrate=19200, request_delay=0, audit=audit)
            self.assertTrue(audit.closed)

    def test_failed_monitor_setup_closes_owned_client_and_audit(self):
        audit = AuditTrail()
        with _peer(_identity()) as port:
            with self.assertRaisesRegex(ValueError, "stale_after"):
                ControllerSession.connect(
                    port, baudrate=19200, request_delay=0, audit=audit, stale_after=0
                )
            self.assertTrue(audit.closed)

    def test_peer_disconnect_during_read_ends_the_session(self):
        audit = AuditTrail()
        with _peer(_identity() + [(b"CR04", None)]) as port:
            with ControllerSession.connect(port, baudrate=19200, request_delay=0, audit=audit) as session:
                with self.assertRaises(OSError):
                    session.read_register(4)
                self.assertIs(session.link_status, LinkStatus.IO_ERROR)
            self.assertTrue(session.closed)
            self.assertTrue(audit.closed)
