"""Public API regression checks with no physical controller."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import openmaxfire as api


class ConnectionTests(unittest.TestCase):
    def test_discovery_reuses_baudrate_iterators_and_rejects_an_ambiguous_string(self):
        factory = api.SimulatedTransportFactory("fw270-format07")
        report = api.detect_controllers(
            ("absent", "SIM0"), baudrates=iter([9600, 19200]), request_delay=0,
            transport_factory=factory,
        )
        self.assertEqual([r.detected for r in report.results], [False, True])
        self.assertTrue(all(t.closed for t in factory.transports))
        with self.assertRaises(TypeError):
            api.detect_controllers("COM10", transport_factory=factory)
        self.assertEqual(len(factory.transports), 4)

    def test_discovery_and_final_open_must_identify_the_same_controller(self):
        profiles = iter(("fw270-format07", "fw271-format07"))
        devices = []

        def open_peer(settings):
            transport = api.SimulatedTransport(api.SimulatedController(next(profiles)))
            devices.append(transport)
            return transport

        with self.assertRaises(api.IdentityChangedError):
            api.ControllerSession.connect("SIM0", baudrates=(19200,), request_delay=0,
                                          transport_factory=open_peer)
        self.assertTrue(all(t.closed for t in devices))

    def test_hot_swap_stops_poll_and_rejects_old_profile_backup(self):
        for action in ("poll_snapshot", "refresh_identity", "configuration_backup_document",
                       "read_configuration_image"):
            with self.subTest(action=action), api.ControllerSession.simulated("fw270-format07") as session:
                session.poll_snapshot()
                transport = session.client.transport
                transport.controller = api.SimulatedController("fw271-format07")
                with self.assertRaises(api.IdentityChangedError):
                    getattr(session, action)()
                self.assertTrue(transport.closed)
                self.assertEqual(session.link_status, api.LinkStatus.IDENTITY_CHANGED)
                with self.assertRaises(RuntimeError):
                    session.configuration_backup_document()

    def test_incomplete_read_taints_buffered_reply_but_keeps_age_distinct(self):
        with api.ControllerSession.simulated() as s:
            endpoint = s.client.transport
            s.poll_snapshot()
            endpoint.queue_incoming(b"T0943\n" * 128)
            with self.assertRaises(TimeoutError):
                s.read_register(2)
            self.assertTrue(s.monitor.typed_snapshot().fresh)
            self.assertIs(s.link_status, api.LinkStatus.TIMED_OUT)
            self.assertFalse(api.session_features(s).read_only_services)
            endpoint.responsive = False
            with self.assertRaises(TimeoutError):
                s.read_register(2)
            endpoint.responsive = True
            s.refresh_identity()
            self.assertIs(s.link_status, api.LinkStatus.RESPONDING)

    def test_parser_applies_the_same_length_limit_at_any_chunk_boundary(self):
        with self.assertRaises(ValueError):
            api.ResponseLineParser(float("nan"))
        parser = api.ResponseLineParser(7)
        with self.assertRaises(api.ProtocolError):
            parser.feed(b"M1234567\n")
        with self.assertRaises(api.ProtocolError):
            parser.feed(b"M1234567")
        self.assertEqual(parser.feed(b"CR0200"), [])
        frames = parser.feed(b"\nCR0220\n")
        self.assertEqual([f.value for f in frames], [0x20])

    def test_simulator_does_not_treat_text_as_permission(self):
        for flag in (1, "false", "yes"):
            with self.assertRaises(TypeError):
                api.ControllerSession.simulated(allow_writes=flag)

    def test_empty_lines_and_unsolicited_identity_traffic_are_bounded(self):
        for data in (b"\n" * 256, b"T0943\n" * 128):
            transport = api.SimulatedTransport(api.SimulatedController())
            transport.queue_incoming(data)
            with self.assertRaises(TimeoutError):
                api.MaxFireClient(transport).identify()
            self.assertEqual(transport.writes, [b"CR00"])

    def test_monitor_callbacks_and_competing_workers_cannot_steal_replies(self):
        with api.ControllerSession.simulated() as s, ThreadPoolExecutor(1) as worker:
            seen = []

            def callback(frame):
                seen.append(frame)
                with self.assertRaises(api.SafetyInterlockError):
                    s.read_register(3)
                with self.assertRaises(api.SafetyInterlockError):
                    worker.submit(s.poll_snapshot).result(timeout=2)

            transport = s.client.transport
            transport.queue_incoming(b"T0943\n")
            start = len(transport.writes)
            s.poll_snapshot(first=2, last=2, on_frame=callback)
            self.assertEqual(len(seen), 2)
            self.assertEqual(transport.writes[start:], [b"CR02"])

    def test_out_of_range_telemetry_pair_and_oversized_frame_suffix(self):
        with self.assertRaises(api.ProtocolError):
            api.parse_response_line(b"TFF0011")
        self.assertEqual(api.parse_response_line(b"TFF00").values, (0,))
        self.assertEqual(api.parse_response_line(b"TFE1122").values, (17, 34))
        with api.ControllerSession.simulated() as s:
            s.client.transport.queue_incoming(b"x" * 256 + b"CR02FF\n")
            self.assertEqual(s.read_register(2), 0)


class TransactionTests(unittest.TestCase):
    def test_malformed_public_transaction_never_executes_a_prefix(self):
        with api.ControllerSession.simulated(allow_writes=True) as s:
            tx = s.client.transport.writes
            first = api.TransactionOperation("read", "C", 1)
            write = api.TransactionOperation("write", "A", 0x40, 3)
            start = len(tx)
            for invalid in (replace(write, op="typo"), replace(write, address=True),
                            replace(write, verify="yes"), replace(write, settle_delay=float("nan")),
                            replace(first, value=1), api.TransactionOperation("delay", seconds=-1)):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    api.execute_transaction(s.client, api.TransactionPlan((first, invalid)))
            for flag in (False, 1, "false"):
                with self.assertRaises(PermissionError):
                    api.execute_transaction(s.client, api.TransactionPlan((write,)), allow_writes=flag)
            self.assertEqual(len(tx), start)

    def test_duplicate_fields_rejected_at_file_boundary(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "plan.json"
            path.write_text('{"schema":"openmaxfire.transaction.v1","operations":'
                            '[{"op":"read","address":0,"address":1}]}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                api.load_transaction_plan(path)

    def test_verified_write_validates_before_sending_and_ignores_buffered_reply(self):
        with api.ControllerSession.simulated(allow_writes=True) as s:
            transport = s.client.transport
            count = len(transport.writes)
            for args, error in (({"max_frames": 0}, ValueError), ({"on_frame": 1}, TypeError)):
                with self.assertRaises(error):
                    s.client.write_register_verified(64, 42, unit="A", **args)
            self.assertEqual(count, len(transport.writes))
            transport.queue_incoming(b"AR402A\n")
            transport.controller.faults.read_overrides["A", 64] = 43
            result = s.client.write_register_verified(64, 42, unit="A")
            self.assertIs(result.verified, False)
            self.assertEqual(result.response.upper(), b"AR402B")
