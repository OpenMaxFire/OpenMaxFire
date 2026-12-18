"""Exercise the spare-only diagnostic with scripted serial replies, never a port."""
import argparse
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from openmaxfire.errors import SafetyInterlockError, VerificationError
from tools import bench_write_test as bench, omf_protocol as omf


def omf_reply(status, address):
    return struct.pack("<BBH", omf.REPLY_MAGIC, status, address)


class ScriptedLink:
    def __init__(self):
        self.writes = []
        self.pending = b""
        self.responses = iter(())
        self.closed = False

    def read_available(self):
        return self.read(len(self.pending))

    def set_timeout(self, timeout):
        self.timeout = timeout

    def write(self, packet):
        self.writes.append(packet)
        self.pending += next(self.responses)

    def read(self, size):
        reply, self.pending = self.pending[:size], self.pending[size:]
        return reply

    def close(self):
        self.closed = True


class SpareBenchTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.args = argparse.Namespace(
            loader="stock", full=False, spare_id="spare-2", session_dir=root / "test",
            port="MOCK", j3_pin3_voltage=4.93, confirm_isolated_load_free_bench=True,
        )
        self.link = ScriptedLink()
        self.open = self.enterContext(patch.object(bench, "SerialTransport", return_value=self.link))
        self.confirm = self.enterContext(patch.object(bench, "exact_operator_confirmation",
                                                      return_value=True))
        self.enterContext(patch.object(bench, "SleepInhibitor"))

    def state(self):
        return json.loads((self.args.session_dir / "result.json").read_text(encoding="utf-8"))

    def test_bench_and_loader_checks_precede_port_open(self):
        for key, value in (("loader", "unknown"), ("confirm_isolated_load_free_bench", False),
                           ("j3_pin3_voltage", 0), ("j3_pin3_voltage", float("nan")),
                           ("spare_id", "")):
            with self.subTest(key=key), patch.object(self.args, key, value):
                with self.assertRaises((ValueError, SafetyInterlockError)):
                    bench.run(self.args)
        self.open.assert_not_called()

    def test_no_consent_no_traffic(self):
        self.confirm.return_value = False
        with self.assertRaises(SafetyInterlockError):
            bench.run(self.args)
        self.assertFalse(self.link.writes)
        self.assertTrue(self.link.closed)
        self.assertEqual(self.state()["status"], "no_write")

    def test_full_option_is_stock_only(self):
        self.args.loader = "omf1"
        self.args.full = True
        with self.assertRaisesRegex(ValueError, "--full"):
            bench.run(self.args)
        self.open.assert_not_called()

    def test_silent_loader_never_writes(self):
        self.link.responses = iter([b""] * 400)
        with self.assertRaisesRegex(VerificationError, "No loader"):
            bench.run(self.args)
        self.assertEqual(self.link.writes, [b"\xea"] * 400)
        self.assertFalse(self.state()["write_possible"])

    def test_omf1_rejects_partial_transfer_or_wrong_loader(self):
        self.args.loader = "omf1"
        for i, reply in enumerate((omf_reply(omf.IDENT, 4), b"\xeb")):
            with self.subTest(reply=reply):
                self.args.session_dir = self.args.session_dir.parent / str(i)
                self.link = self.open.return_value = ScriptedLink()
                self.link.responses = iter([reply])
                with self.assertRaises(ValueError):
                    bench.run(self.args)
                self.assertEqual(self.link.writes, [omf.frame(omf.HELLO)])
                self.assertFalse(self.state()["write_possible"])

    def test_stale_reply_before_identification_stops(self):
        self.link.pending = b"\xEB"
        with self.assertRaises(VerificationError):
            bench.run(self.args)
        self.assertFalse(self.link.writes)
        self.assertFalse(self.state()["write_possible"])

    def test_unknown_or_extra_reply_never_starts_writing(self):
        for i, reply in enumerate((b"\xe7", b"\xeb\xeb", b"\xb1\x49\xff\xff")):
            with self.subTest(reply=reply):
                self.args.session_dir = self.args.session_dir.parent / str(i)
                self.link = self.open.return_value = ScriptedLink()
                self.link.responses = iter([reply])
                with self.assertRaises(VerificationError):
                    bench.run(self.args)
                self.assertEqual(self.link.writes, [b"\xea"])
                self.assertFalse(self.state()["write_possible"])

    def test_stock_writes_one_row_with_no_rehearsal_or_application(self):
        self.link.responses = iter([b"", b"\xeb", b"\xe7\xe4", b"\xe4"])
        result = bench.run(self.args)
        self.assertEqual(self.confirm.call_args.args[1], "OVERWRITE spare-2 stock")
        self.assertEqual(self.link.writes[:2], [b"\xea"] * 2)
        self.assertEqual(len(self.link.writes), 4)
        row = self.link.writes[2]
        self.assertEqual(row[:4], b"\xe3\x00\x00\x08")
        self.assertEqual(row[4], sum(row[5:]) & 255)
        self.assertEqual(row[5:], bytes.fromhex("3018 008A 0064 2E86"))
        self.assertEqual(self.link.writes[3], b"\xed")
        self.assertEqual(result, self.state())
        self.assertEqual(result["status"], "acknowledged_restore_required")
        self.assertFalse(result["entire_application"])
        self.assertFalse(result["independent_readback_verified"])
        self.assertFalse(result["ready_for_operation"])
        self.assertTrue(self.link.closed)
        self.assertEqual(self.open.call_count, 1)
        request = self.open.call_args.args[0]
        self.assertTrue(request.exclusive)
        self.assertFalse(request.rts or request.dtr)
        self.assertTrue((self.args.session_dir / "traffic.jsonl").is_file())

    def test_stock_full_first_installs_idle_then_covers_application_once(self):
        self.args.full = True
        self.link.responses = iter([b"\xeb", *([b"\xe7\xe4"] * 489), b"\xe4"])
        with patch("openmaxfire.audit.os.fsync"):
            result = bench.run(self.args)
        self.assertEqual(self.confirm.call_args.args[1], "OVERWRITE spare-2 stock FULL")
        self.assertTrue(result["entire_application"])
        self.assertEqual(result["acknowledged_steps"], 490)
        self.assertEqual(tuple(self.link.writes[:2]), bench.packets("stock")[:2])
        self.assertEqual(self.link.writes[-1], b"\xed")
        offset = 4
        for packet in self.link.writes[2:-1]:
            opcode, address, length, checksum = struct.unpack(">BHBB", packet[:5])
            self.assertEqual((opcode, address, length, checksum),
                             (0xE3, offset, min(32, (7808-offset)*2), sum(packet[5:]) & 255))
            for word, in struct.iter_unpack(">H", packet[5:]):
                self.assertEqual(word, 0x3000 | (offset & 255))
                offset += 1
        self.assertEqual(offset, 7808)

    def test_stock_full_stops_on_lost_reply(self):
        self.args.full = True
        self.link.responses = iter([b"\xeb", b"\xe7\xe4", b"\xe7", b"\xe5"])
        with self.assertRaises(VerificationError):
            bench.run(self.args)
        self.assertEqual(tuple(self.link.writes), bench.packets("stock", full=True)[:3])
        self.assertEqual(self.state()["acknowledged_steps"], 1)
        self.assertEqual(self.state()["status"], "restore_required")

    def test_stock_e7_without_e4_never_retries_or_exits_loader(self):
        self.link.responses = iter([b"\xeb", b"\xe7"])
        with self.assertRaises(VerificationError):
            bench.run(self.args)
        self.assertEqual(tuple(self.link.writes), bench.packets("stock")[:2])
        self.assertEqual(self.state()["status"], "restore_required")
        self.assertTrue(self.state()["write_possible"])

    def test_missing_omf_begin_ack_prevents_row_data(self):
        self.args.loader = "omf1"
        self.link.responses = iter([omf_reply(omf.IDENT, omf.IDLE), omf_reply(omf.NAK, 0)])
        with self.assertRaises(ValueError):
            bench.run(self.args)
        self.assertEqual(tuple(self.link.writes), bench.packets("omf1")[:2])
        self.assertTrue(self.state()["write_possible"])

    def test_omf1_checks_all_ack_addresses_and_commit(self):
        self.args.loader = "omf1"
        self.link.responses = iter([
            omf_reply(omf.IDENT, omf.IDLE), omf_reply(omf.ACK, 0),
            *(omf_reply(omf.ACK, i) for i in range(4, omf.COMMIT + 1, 4)),
            omf_reply(omf.DONE, omf.IDLE),
        ])
        # Do not require thousands of synchronous disk writes in CI.
        with patch("openmaxfire.audit.os.fsync"):
            result = bench.run(self.args)
        self.assertEqual(tuple(self.link.writes), bench.packets("omf1"))
        self.assertEqual(result["acknowledged_steps"], 1954)
        self.assertEqual(result["status"], "acknowledged_restore_required")
        self.assertFalse(result["ready_for_operation"])
