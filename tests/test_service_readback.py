"""Exercise the physical service paths with memory-only ports and no programmer."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from openmaxfire import service_images as images
from openmaxfire.app import service, workspace
from openmaxfire.app.service_sim import _OMF1
from openmaxfire.configuration import ConfigurationImage
from openmaxfire.profiles import PROFILES
from openmaxfire.simulator import SimulatedController, SimulatedTransport
from openmaxfire.transport import SerialPortInfo

PORT = "FAKE-USB"


class ProgramBackupTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.ws = self.enterContext(workspace.Workspace(self.root))
        self.run_app = self.ws.run
        for module in (service, workspace):
            self.enterContext(patch.object(module, "list_serial_ports", return_value=[SerialPortInfo(PORT)]))
        self.enterContext(patch.object(service, "Pickit3", side_effect=AssertionError))
        self.enterContext(patch.object(service, "SerialTransport", side_effect=self._transport))
        self.application = self.enterContext(patch.object(workspace, "SerialTransport"))
        self.enterContext(patch("time.sleep"))

    def _transport(self, settings):
        self.assertTrue(settings.exclusive)
        if self.loader.count == 0:
            self.assertEqual(settings.baudrate, 9600)
            return self.loader
        return SimulatedTransport(self.new_app)

    def install(self, chip):
        self.before = images.compose_loader(chip, "omf11", simulated=True)
        self.loader = _OMF1(images.parse_dump(self.before).program_words)
        self.loader.close = lambda: None

    def backup(self):
        self.run_app("service-open", mode="loader", port=PORT, ack=True)
        result = self.run_app("service-backup", kind="program")
        self.assertTrue(result["can_flash"])
        self.assertEqual(result["backup_kind"], "program")
        folder = Path(result["backup_path"])
        self.assertFalse((folder / "controller.hex").exists())
        self.assertEqual((folder / "program.hex").read_bytes(), images.program_hex(self.loader.program()))
        self.assertEqual((folder / "application.hex").read_bytes(), images.application_hex(self.loader.program()))
        self.assertEqual((folder / "loader.hex").read_bytes(), images.loader_hex(self.loader.program()))
        self.assertFalse(json.loads((folder / "manifest.json").read_text())["complete"])
        return folder

    def plan(self, version):
        return self.run_app("service-plan", operation="firmware", version=version, route="j3", loader="omf11")["plan"]

    def write(self, plan):
        return self.run_app("service-flash", ack=True, token=plan["token"], confirm=plan["confirm"])

    def test_program_only_cannot_authorize_full_restore_and_checks_flash_logs(self):
        self.install(images.demo_image("2.70"))
        folder = self.backup()
        self.assertFalse((folder / "settings.bin").exists())
        for operation in ("image", "restore", "bootloader", "firmware"):
            with self.subTest(operation=operation), self.assertRaises(PermissionError):
                self.run_app("service-plan", route="j5", operation=operation)
        self.assertFalse(self.plan("2.06")["allowed"])
        plan = self.plan("2.71")
        self.assertTrue(plan["allowed"])
        self.assertIsNone(plan["migration"]["source_format"])
        result = self.write(plan)
        self.assertTrue(result["result"]["program_readback_verified"])
        self.assertFalse(result["can_flash"] or result["verification_pending"])
        self.assertFalse(result["result"]["settings_backed_up"])
        self.assertEqual(result["result"]["settings_verification"], "unavailable")
        self.assertEqual(result["result"]["settings_bytes_verified"], 0)
        self.assertIsNone(result["format"])
        self.assertEqual(images.inspect_program(self.loader.program())["version"], "2.71")
        self.assertEqual(result["result"]["program_sha256"], plan["sha256"])
        self.assertEqual(len((folder / "j3-blocks.jsonl").read_text().splitlines()), 1952)
        self.assertEqual(json.loads(next(folder.glob("result-*.json")).read_text())["program_words_compared"], 8192)
        self.assertNotIn(plan["token"], next(folder.glob("intent-*.json")).read_text())
        self.assertNotIn(plan["confirm"], (self.root / "logs/activity.jsonl").read_text())
        with self.assertRaises(PermissionError):
            self.write(plan)

    def test_changed_program_stops_before_begin_and_leaves_archive(self):
        self.install(images.demo_image("2.70"))
        folder = self.backup()
        plan = self.plan("2.71")
        self.loader.flash_words[16] ^= 1
        with self.assertRaisesRegex(OSError, "differs from the backup"):
            self.write(plan)
        self.assertEqual(self.loader.count, 0)
        self.assertIsNone(self.loader.position)
        self.assertTrue(list(folder.glob("unverified-*.json")))
        self.assertFalse(list(folder.glob("result-*.json")))
        self.assertFalse(self.run_app("service-info")["can_flash"])

    def same_version(self, version="2.70"):
        self.install(images.demo_image(version))
        old = images.split_dump(self.before)[0]
        profile = next(p for p in PROFILES if p.firmware_version == version)
        self.application.side_effect = lambda *_: SimulatedTransport(SimulatedController(profile, eeprom=old))
        self.new_app = SimulatedController(profile, eeprom=old, allow_writes=False)
        self.run_app("connect", port=PORT, ack_live=True, baudrate=profile.baudrates[0])
        self.run_app("service-backup", kind="settings")
        self.backup()
        return self.plan(version)

    def test_271_recovers_one_missing_read_and_records_it(self):
        plan = self.same_version("2.71")
        handle = self.new_app.handle
        sent = []

        def with_telemetry(command):
            sent.append(command)
            if command == b"ARFE" and sent.count(command) == 1:
                # An unrelated register and telemetry consume the 24-frame
                # budget. The late wrong value must drain before the retry.
                wrong = self.new_app.registers["A", 0xFE] ^ 1
                return b"AR0b30\n" + b"T0012\n" * 23 + f"ARfe{wrong:02x}\n".encode()
            return handle(command)

        with patch.object(self.new_app, "handle", with_telemetry):
            data = self.write(plan)
        self.assertTrue(all(cmd[1:2] == b"R" for cmd in sent))
        self.assertEqual([cmd for cmd in sent if cmd.startswith(b"AR")],
                         [f"AR{i:02X}".encode() for i in (*range(255), 254, 255)])
        self.assertEqual(sent.count(b"CR08"), 2)
        self.assertEqual(data["result"]["settings_bytes_verified"], 256)
        self.assertIn("ARFE", data["message"])
        receipt = next(Path(data["backup_path"]).glob("result-*.json"))
        self.assertEqual(json.loads(receipt.read_text())["settings_recovered_read"], "ARFE")

    def test_271_one_retry_total_and_none_for_migration_or_other_versions(self):
        for version, change, expected in (("2.71", False, 2), ("2.71", True, 1), ("2.70", False, 1)):
            with self.subTest(version=version, change=change):
                before = images.split_dump(images.demo_image(version))[0]
                after = bytearray(before)
                after[0x40] ^= int(change)
                after = ConfigurationImage(bytes(after)).with_checksum().raw
                profile = next(p for p in PROFILES if p.firmware_version == version)
                app = SimulatedController(profile, eeprom=before)
                link = SimulatedTransport(app)
                handle = app.handle

                def miss(command):
                    if command in (b"AR00", b"AR01") and link.writes.count(command) == 1:
                        return b""
                    return handle(command)

                with patch.object(app, "handle", miss), self.assertRaises(TimeoutError):
                    service._write_app_settings(service.MaxFireClient(link), profile, before, after, delay=0.025)
                self.assertEqual(link.writes.count(b"AR00"), expected)
                self.assertEqual(link.writes.count(b"AR01"), expected - 1)
                self.assertTrue(all(cmd[1:2] == b"R" for cmd in link.writes))

    def test_271_wrong_byte_is_not_a_timeout(self):
        plan = self.same_version("2.71")
        app = self.new_app
        app.faults.read_overrides["A", 0xAB] = app.registers["A", 0xAB] ^ 1
        with self.assertRaisesRegex(OSError, "settings differ"):
            self.write(plan)
        self.assertEqual(sum(r.unit == "A" and r.address == 0xAB for r in app.requests), 1)
        self.assertTrue(all(r.opcode == "R" for r in app.requests))
        self.assertEqual(self.run_app("service-info")["result"]["settings_verification"], "unverified")

    def test_same_version_checks_final_settings_without_writes(self):
        plan = self.same_version()
        with patch.object(service.MaxFireClient, "write_register", side_effect=AssertionError):
            result = self.write(plan)["result"]
        self.assertEqual(result["settings_fields_written"], 0)
        self.assertEqual(result["settings_bytes_verified"], 256)
        self.assertEqual(result["settings_verification"], "verified")
        self.assertTrue(result["application_identity_verified"])
        self.assertFalse(result["independent_readback_verified"])

    def test_previous_application_trace_blocks_before_new_firmware(self):
        plan = self.same_version()
        folder = Path(self.run_app("service-info")["backup_path"])
        prior = folder / "j3-application.jsonl"
        prior.write_bytes(b"previous evidence")
        with self.assertRaisesRegex(OSError, "trace already exists"):
            self.write(plan)
        self.assertEqual(prior.read_bytes(), b"previous evidence")
        self.assertFalse((folder / "j3-loader.jsonl").exists())
        self.assertEqual(self.loader.count, 0)

    def test_post_commit_silence_preserves_program_evidence(self):
        plan = self.same_version()
        self.new_app.faults.drop_reads.add(("C", 0))
        with self.assertRaisesRegex(OSError, "settings unverified"):
            self.write(plan)
        status = self.run_app("service-info")
        folder = Path(status["backup_path"])
        self.assertTrue((folder / "j3-loader.jsonl").is_file())
        lines = (folder / "j3-application.jsonl").read_text().splitlines()
        traffic = [json.loads(line) for line in lines[1:]]
        self.assertEqual([(e["direction"], e["data_ascii"]) for e in traffic], [("tx", "CR00")] * 16)
        with self.assertRaises(PermissionError):
            self.write(plan)
        self.assertEqual(self.loader.count, 1952)
        self.assertFalse(status["can_flash"])
        self.assertTrue(status["result"]["program_readback_verified"])
        self.assertEqual(status["result"]["settings_verification"], "unverified")
        self.assertEqual(status["result"]["settings_bytes_verified"], 0)

    def test_same_port_settings_pair_and_migration(self):
        source = Path(__file__).resolve().parents[1] / "reverse-engineering/firmware/2.02/extracted/Bixby_0202_260827_PICkit.hex"
        self.install(source.read_bytes())
        old = images.split_dump(self.before)[0]
        start, end = (next(p for p in PROFILES if p.firmware_version == ver) for ver in ("2.02", "2.06"))
        self.application.side_effect = lambda *_: SimulatedTransport(SimulatedController(start, eeprom=old))
        self.new_app = SimulatedController(end, eeprom=old, allow_writes=True)
        self.run_app("connect", port=PORT, ack_live=True, baudrate=start.baudrates[0])
        self.run_app("service-backup", kind="settings")
        folder = self.backup()
        self.assertEqual((folder / "settings.bin").read_bytes(), old)
        plan = self.plan("2.06")
        self.assertTrue(plan["allowed"], plan["blocker"])
        self.assertTrue(plan["update_format"])
        self.assertEqual(plan["migration"]["origin"], "model115-bench")
        values = plan["migration"]["values"]
        self.assertEqual(len(values["retained"]), 58)
        self.assertTrue(all(item["before"] == item["after"] for item in values["retained"]))
        self.assertTrue(any(item["before"] is None and item["after"] is not None for item in values["reset"]))
        # The new application stays silent past the old six-attempt startup limit.
        handle = self.new_app.handle

        def slow_start(command):
            if len(self.new_app.requests) < 8:
                self.new_app.faults.drop_reads.add(("C", 0))
            else:
                self.new_app.faults.drop_reads.clear()
            return handle(command)

        with patch.object(self.new_app, "handle", slow_start):
            result = self.write(plan)["result"]
        lines = (folder / "j3-application.jsonl").read_text().splitlines()
        self.assertEqual(json.loads(lines[0])["metadata"]["baudrate"], end.baudrates[0])
        traffic = [json.loads(line) for line in lines[1:]]
        self.assertEqual([(e["direction"], e["data_ascii"]) for e in traffic[:9]], [("tx", "CR00")] * 9)
        self.assertEqual(traffic[9]["direction"], "rx")
        writes = [e["data_ascii"] for e in traffic if e["direction"] == "tx" and e["data_ascii"][1] == "W"]
        self.assertEqual(writes[-1], "CW0100")
        self.assertEqual(len({cmd[:4] for cmd in writes}), len(writes))
        self.assertTrue(result["program_readback_verified"])
        self.assertEqual(result["settings_bytes_verified"], 256)
        raw = bytes(self.new_app.registers["A", i] for i in range(256))
        self.assertEqual(raw[2], 5)
        self.assertTrue(ConfigurationImage(raw).checksum_valid)
