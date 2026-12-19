"""Exercise live Workspace routes without opening a port or invoking IPECMD."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from openmaxfire import service_images as images
from openmaxfire.app import service, workspace
from openmaxfire.configuration import ConfigurationImage
from openmaxfire.pickit import serialize_intel_hex
from openmaxfire.programmer import Pickit3, matching_dumps
from openmaxfire.simulator import SimulatedLoaderTransport, SimulatedTransportFactory, SimulatedController, SimulatedTransport
from openmaxfire.app.service_sim import _OMF1
from openmaxfire.profiles import PROFILES
from openmaxfire.transport import SerialPortInfo


PORT = "TEST-J3"


class StockPort(SimulatedLoaderTransport):
    """Reuse the independent stock loader's address, row and byte-order model."""

    def __init__(self, settings, image):
        self.settings = settings
        self.source = images.parse_dump(image)
        super().__init__(initial_program_words=self.source.program_words, initial_eeprom=images.split_dump(image)[0])

    def set_timeout(self, duration):
        self.timeout = duration

    def export(self):
        memory = dict(self.source.intel_hex.memory)
        for word, value in self.flash_words.items():
            memory[word * 2], memory[word * 2 + 1] = value & 255, value >> 8
        for address, value in enumerate(self.eeprom, 0x2100):
            memory[address * 2] = value
        return serialize_intel_hex(memory, record_size=32).encode("ascii")


def fake_chip(version):
    # Keep the fake device identity distinct from templates rejected by PICkit.
    raw = images.split_dump(images.demo_image(version))[0]
    settings = ConfigurationImage(raw[:3] + b"00019283" + raw[11:19] +
                                  b"Bixby Model 110" + bytes(1) + raw[35:]).with_checksum().raw
    return images.replace_settings(images.demo_image(version), settings)


class HardwareServiceTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.app = self.enterContext(workspace.Workspace(folder))
        self.act = self.app.run
        self.chip = fake_chip("2.70")
        self.events = []
        self.link = None
        self.fail_identify = False
        self.ignore_program = False
        self.serial = self.enterContext(patch.object(workspace, "SerialTransport"))
        for module in (service, workspace):
            self.enterContext(patch.object(module, "list_serial_ports", return_value=[SerialPortInfo(PORT)]))
        self.enterContext(patch.object(service, "SerialTransport", side_effect=self.open_loader))
        # Replace only the subprocess boundary, leaving all adapter comparison,
        # export parsing, programming and on-disk receipt checks active.
        fake = folder / "ipecmd.exe"
        fake.touch(mode=0o700)
        self.app.ipecmd = fake
        self.enterContext(patch.object(Pickit3, "_run", side_effect=self.ipe))
        self.enterContext(patch("time.sleep"))

    def test_socket_power_needs_explicit_confirmation_and_resets_on_reconnect(self):
        for flags in ({"power_5v": True}, {"socket_only": True},
                      {"power_5v": 1, "socket_only": True}, {"power_5v": True, "socket_only": 1},
                      {"power_5v": False, "socket_only": "false"}):
            with self.subTest(flags=flags), self.assertRaises(PermissionError):
                self.act("service-open", mode="pickit", ack=True, **flags)
        for mode in ("unknown", "loader"):
            with self.assertRaises(ValueError):
                self.act("service-open", mode=mode, ack=True, power_5v=True, socket_only=True)
        self.assertEqual(self.events, [])
        opened = self.act("service-open", mode="pickit", ack=True, power_5v=True, socket_only=True)
        self.assertTrue(opened["power_5v"])
        saved = self.act("service-backup")
        self.assertTrue(saved["power_5v"])
        with self.assertRaisesRegex(PermissionError, "socket"):
            self.act("service-plan", route="j3", version="2.71", loader="stock", port=PORT)
        self.assertIsNone(self.link)
        plan = self.act("service-plan", route="j5", operation="bootloader", loader="omf11")["plan"]
        self.assertTrue(plan["allowed"])
        self.act("service-flash", token=plan["token"], confirm=plan["confirm"], ack=True)
        self.assertTrue(self.act("service-info")["power_5v"])
        reopened = self.act("service-open", mode="pickit", ack=True)
        self.assertFalse(reopened["power_5v"])
        self.assertFalse(reopened["can_flash"])
        log = (self.app.directory / "logs" / "activity.jsonl").read_text()
        events = [json.loads(line) for line in log.splitlines()]
        self.assertTrue(any(e.get("requested_power_5v") and e.get("result_power_5v") for e in events))
        self.assertTrue(any(e["action"] == "service-flash" and e["power_5v"] for e in events))
        self.assertFalse(events[-1]["result_power_5v"])

    def ipe(self, action, directory):
        self.assertTrue(self.link is None or self.link.closed, "PICkit invoked while J3 is open")
        self.events.append(action)
        if action == "read":
            (directory / "read.hex").write_bytes(self.chip)
        elif action == "program":
            if not self.ignore_program:
                self.chip = (directory / "write.hex").read_bytes()
        else:
            self.fail(f"Unexpected programmer action {action}")

    def open_loader(self, settings):
        self.assertEqual(settings.port, PORT)
        self.assertTrue(self.link is None or self.link.closed)
        self.events.append("serial")
        self.link = StockPort(settings, self.chip)
        if self.fail_identify:
            self.link.faults.identify_failures = 1
        return self.link

    def restricted(self, result):
        self.assertTrue(result["connection"]["restricted"])
        self.assertFalse(result["connection"]["connected"])
        self.assertFalse(result["connection"]["simulated"])
        self.assertIsNone(result["session_features"])
        for action in ("control", "status", "settings", "edit", "restore", "checkout", "diagnostics",
                       "read", "check-patch", "calibration", "backup", "demo"):
            with self.subTest(action=action), self.assertRaises(PermissionError):
                self.act(action)
        self.assertIsNone(self.act("info")["identity"])

    def open_pickit(self):
        opened = self.act("service-open", mode="pickit", ack=True)
        self.assertFalse(opened["can_flash"])
        return opened

    def backup(self):
        result = self.act("service-backup")
        self.assertTrue(result["can_flash"])
        folder = Path(result["backup_path"])
        self.assertEqual((folder / "controller.hex").read_bytes(), self.chip)
        raw, loader = images.split_dump(self.chip)
        self.assertEqual((folder / "loader.hex").read_bytes(), loader)
        self.assertEqual((folder / "settings.bin").read_bytes(), raw)
        self.assertFalse(json.loads((folder / "manifest.json").read_bytes())["simulated"])
        return folder

    def plan(self, route="j5", **options):
        params = {"version": "2.71", "route": route, "loader": "stock", "patch": False}
        if route == "j3":
            params["port"] = PORT
        return self.act("service-plan", **{**params, **options})["plan"]

    def flash(self, plan, **overrides):
        self.assertTrue(plan["allowed"], plan["blocker"])
        return self.act("service-flash", **{"token": plan["token"], "confirm": plan["confirm"],
                                           "ack": True, **overrides})

    def test_unknown_serial_backups_only_read_settings_and_do_not_unlock_flashing(self):
        factory = SimulatedTransportFactory("fw271-format07", port=PORT)

        def unknown(settings):
            transport = factory(settings)
            transport.controller.registers["C", 0x0C] = 0x73
            return transport

        self.serial.side_effect = unknown
        opened = self.act("connect", port=PORT, ack_live=True)
        self.restricted(opened)
        self.assertEqual(opened["service"]["version"], "2.73")
        self.assertIn("contact@openmaxfire.com", opened["service"]["message"])
        for action in ("service-enter", "service-detect"):
            with self.assertRaises(PermissionError):
                self.act(action)
        result = self.act("service-backup")
        self.assertFalse(result["can_flash"])
        path = Path(result["backup_path"])
        self.assertEqual((path / "settings.bin").stat().st_size, 256)
        self.assertFalse((path / "controller.hex").exists())
        with self.assertRaises(PermissionError):
            self.act("service-backup", kind="full")
        with self.assertRaises(PermissionError):
            self.plan("j3")
        self.assertTrue(all(t.closed for t in factory.transports))
        self.assertTrue(all(cmd[1:2] == b"R" for t in factory.transports for cmd in t.writes))
        self.assertFalse(self.events)

    def test_running_serial_reads_marker_but_cannot_force_software_entry(self):
        factory = SimulatedTransportFactory("fw271-format07", port=PORT)
        self.serial.side_effect = factory
        self.act("connect", port=PORT, ack_live=True, baudrate=19200)
        link = factory.transports[-1]
        link.controller.registers.update({("C", 0xF0): 0x4F, ("C", 0xF1): 0xA1})
        info = self.act("service-info")
        self.assertEqual((info["patch"], info["loader"]), (1, "unknown"))
        self.assertFalse(info["can_enter"])
        with self.assertRaises(PermissionError):
            self.act("service-enter")
        self.assertFalse(self.act("service-backup")["can_flash"])
        self.assertTrue(all(cmd[1:2] == b"R" for cmd in link.writes))
        self.open_pickit()
        self.assertTrue(link.closed)

    def test_unknown_j5_needs_a_complete_backup_before_replacement(self):
        self.chip = fake_chip("2.73")
        opened = self.open_pickit()
        self.restricted(opened)
        self.assertTrue(opened["unsupported"])
        self.assertIn("contact@openmaxfire.com", opened["message"])
        with self.assertRaises(PermissionError):
            self.plan()
        with self.assertRaises(PermissionError):
            self.act("service-backup", kind="settings")
        with self.assertRaises(PermissionError):
            self.act("service-enter", power_cycle=True)
        self.backup()
        self.assertTrue(self.plan()["allowed"])
        self.assertNotIn("program", self.events)

    def test_loader_detection_alone_is_never_a_backup(self):
        opened = self.act("service-open", mode="loader", port=PORT, ack=True)
        self.restricted(opened)
        self.assertEqual(opened["loader"], "stock")
        self.assertFalse(opened["can_backup"] or opened["can_flash"])
        with self.assertRaises(PermissionError):
            self.plan("j3")
        self.assertEqual(self.link.writes, [b"\xea"])
        self.assertTrue(self.link.closed)
        self.assertEqual(self.events, ["serial"])

    def test_j5_program_requires_new_matching_read_and_confirms_all_sections(self):
        opened = self.open_pickit()
        self.restricted(opened)
        with self.assertRaises(PermissionError):
            self.plan()
        folder = self.backup()
        base = self.chip
        result = self.flash(self.plan(loader="omf1"))
        self.assertEqual(self.events, ["read", "read", "read", "program", "read"])
        self.assertTrue(result["result"]["independent_readback_verified"])
        self.assertEqual((result["version"], result["loader"]), ("2.71", "omf1"))
        self.assertFalse(result["can_flash"])
        self.assertEqual((folder / "controller.hex").read_bytes(), base)
        self.assertEqual(images.split_dump(base)[0], images.split_dump(self.chip)[0])
        self.assertIsNone(result["plan"])

    def test_model115_202_to_206_and_back_on_j5(self):
        root = Path(__file__).resolve().parents[1]
        self.chip = (root / "reverse-engineering/firmware/2.02/extracted/Bixby_0202_260827_PICkit.hex").read_bytes()
        original = images.split_dump(self.chip)[0]
        self.open_pickit()
        for target, fmt, loader in (("2.06", 5, "stock"), ("2.02", 4, "omf1")):
            self.backup()
            self.assertFalse(self.plan(version=target, update_format=False)["allowed"])
            for v in ("2.70", "2.71"):
                self.assertTrue(self.plan(version=v)["allowed"])
            with patch.object(images, "template", side_effect=AssertionError("simulated calibration")):
                plan = self.plan(version=target, loader=loader)
            self.assertEqual(plan["migration"]["origin"], "model115-bench")
            result = self.flash(plan)
            self.assertTrue(result["result"]["independent_readback_verified"])
            self.assertEqual((result["version"], result["format"], result["loader"]), (target, fmt, loader))
            image = ConfigurationImage(images.split_dump(self.chip)[0])
            self.assertTrue(image.checksum_valid)
            self.assertEqual(image.raw[3:0x30], original[3:0x30])
            self.assertEqual(image.sha256, plan["migration"]["result_sha256"])
        self.assertEqual(image.raw[:0x6A], original[:0x6A])
        self.assertEqual(self.events.count("program"), 2)
        self.assertNotIn("serial", self.events)

    def test_stock_j3_migrates_both_ways_and_compares_pic_readback(self):
        root = Path(__file__).resolve().parents[1]
        self.chip = (root / "reverse-engineering/firmware/2.02/extracted/Bixby_0202_260827_PICkit.hex").read_bytes()
        self.open_pickit()
        for target, fmt in (("2.06", 5), ("2.70", 7), ("2.71", 7), ("2.02", 4)):
            self.backup()
            before = images.split_dump(self.chip)[0]
            off = self.plan("j3", version=target, update_format=False)
            self.assertEqual(off["allowed"], before[2] == fmt)
            plan = self.plan("j3", version=target)
            self.assertTrue(plan["update_format"])
            sent = self.flash(plan)
            self.assertTrue(sent["verification_pending"])
            self.chip = self.link.export()
            after = images.split_dump(self.chip)[0]
            self.assertEqual(after[2], fmt)
            self.assertTrue(ConfigurationImage(after).checksum_valid)
            self.assertEqual(after[3:0x30], before[3:0x30])
            if before[2] == fmt:
                self.assertEqual(after, before)
            verified = self.act("service-detect")
            self.assertTrue(verified["result"]["independent_readback_verified"])
            self.assertEqual(verified["version"], target)

    def test_omf_j3_migration_requires_exact_new_app_and_unchanged_source(self):
        root = Path(__file__).resolve().parents[1]
        self.chip = (root / "reverse-engineering/firmware/2.02/extracted/Bixby_0202_260827_PICkit.hex").read_bytes()
        self.open_pickit()
        self.backup()
        self.flash(self.plan(version="2.02", loader="omf1"))
        self.backup()
        before = images.split_dump(self.chip)[0]
        plan = self.plan("j3", version="2.71", loader="omf1")
        profile = next(p for p in PROFILES if p.firmware_version == "2.71")
        app = SimulatedController(profile, allow_writes=True, eeprom=before)
        link = SimulatedTransport(app)
        loader = _OMF1(images.parse_dump(self.chip).program_words)
        loader.close = lambda: None
        with patch.object(service, "SerialTransport", side_effect=[loader, link]) as adapter:
            result = self.flash(plan)
        self.assertEqual([c.args[0].baudrate for c in adapter.call_args_list], [9600, 19200])
        self.assertTrue(result["verification_pending"])
        self.assertEqual(result["result"]["settings_bytes_verified"], 256)
        self.assertTrue(link.closed)
        after = bytes(app.registers["A", i] for i in range(256))
        self.assertEqual(after[2], 7)
        self.assertTrue(ConfigurationImage(after).checksum_valid)
        self.assertEqual(after[3:0x30], before[3:0x30])
        memory = dict(images.parse_dump(self.chip).intel_hex.memory)
        for address, value in loader.flash_words.items():
            memory[address*2], memory[address*2+1] = value & 255, value >> 8
        self.chip = images.replace_settings(serialize_intel_hex(memory).encode("ascii"), after)
        self.assertTrue(self.act("service-detect")["result"]["independent_readback_verified"])
        for key in (("C", 0x0C), ("A", 0x03)):
            wrong = SimulatedController(profile, allow_writes=True, eeprom=before)
            wrong.registers[key] ^= 1
            link = SimulatedTransport(wrong)
            with patch.object(service, "SerialTransport", return_value=link), self.assertRaises(ValueError):
                service._apply_after_commit(PORT, "2.71", before, after)
            self.assertFalse(any(cmd[1:2] == b"W" for cmd in link.writes))

    def test_j5_target_changed_before_backup_and_before_write(self):
        self.open_pickit()
        self.chip = fake_chip("2.71")
        with self.assertRaises(ValueError):
            self.act("service-backup")
        self.assertFalse(self.act("service-info")["can_flash"])
        self.backup()
        plan = self.plan(loader="omf1")
        self.chip = fake_chip("2.70")
        with self.assertRaises(OSError):
            self.flash(plan)
        self.assertNotIn("program", self.events)
        self.assertFalse(self.act("service-info")["can_flash"])

    def test_j5_failed_readback_consumes_grant_and_logs_uncertain_result(self):
        self.open_pickit()
        folder = self.backup()
        self.ignore_program = True
        plan = self.plan()
        with self.assertRaisesRegex(OSError, "readback"):
            self.flash(plan)
        status = self.act("service-info")
        self.assertFalse(status["can_flash"])
        self.assertIsNone(status["result"])
        self.assertTrue(list(folder.glob("intent-*.json")))
        self.assertTrue(list(folder.glob("unverified-*.json")))
        with self.assertRaises(PermissionError):
            self.flash(plan)
        self.assertEqual(self.events.count("program"), 1)

    def test_j3_requires_matching_j5_before_a_serial_port_can_open(self):
        self.open_pickit()
        self.backup()
        for options in ({"loader": "omf1"}, {"version": "2.06"}, {"patch": True}):
            plan = self.plan("j3", **options)
            self.assertFalse(plan["allowed"])
            self.assertFalse(plan["token"])
        self.chip = fake_chip("2.71")
        with self.assertRaises(ValueError):
            self.plan("j3")
        self.assertEqual(self.events, ["read", "read", "read"])
        self.assertFalse(self.act("service-info")["can_flash"])

    def test_j3_transfer_rechecks_loader_and_needs_an_independent_j5_readback(self):
        self.open_pickit()
        folder = self.backup()
        plan = self.plan("j3")
        self.assertEqual(self.events, ["read", "read", "read"])
        result = self.flash(plan)
        self.assertEqual(self.events[-1], "serial")
        self.assertEqual((self.link.writes[0], self.link.writes[-1]), (b"\xea", b"\xed"))
        self.assertTrue(self.link.closed and self.link.completed)
        self.assertTrue(self.link.settings.exclusive)
        lines = (folder / "j3-loader.jsonl").read_text().splitlines()
        self.assertEqual(json.loads(lines[0])["metadata"]["baudrate"], 9600)
        traffic = [json.loads(line) for line in lines[1:]]
        self.assertEqual([bytes.fromhex(e["data_hex"]) for e in traffic if e["direction"] == "tx"],
                         self.link.writes)
        replies = [e["data_hex"] for e in traffic if e["direction"] == "rx"]
        self.assertEqual((replies[0], replies[-1]), ("EB", "E4"))
        self.assertFalse((folder / "j3-application.jsonl").exists())
        self.assertTrue(result["verification_pending"])
        self.assertFalse(result["can_flash"] or result["can_backup"])
        self.assertFalse(result["result"]["independent_readback_verified"])
        self.assertIsNone(result["version"])
        with self.assertRaises((ValueError, PermissionError)):
            self.act("service-backup")
        self.chip = self.link.export()
        final = self.act("service-detect")
        self.assertEqual(self.events, ["read", "read", "read", "serial", "read"])
        self.assertFalse(final["verification_pending"])
        self.assertTrue(final["result"]["independent_readback_verified"])
        journal = json.loads(next(folder.glob("readback-*.json")).read_bytes())
        self.assertTrue(journal["matched"])
        self.assertEqual(journal["expected_sha256"], plan["sha256"])
        self.assertEqual(final["result"]["readback_file"], journal["file"])
        self.assertEqual((folder / journal["file"]).read_bytes(), self.chip)
        self.assertEqual(final["version"], "2.71")
        self.assertFalse(final["can_flash"])
        target = images.compose_image(fake_chip("2.70"), "2.71", "stock", False,
                                      images.split_dump(fake_chip("2.70"))[0])
        self.assertTrue(matching_dumps(self.chip, target))

    def test_separate_v11_startup_and_strict_transfer_after_j5(self):
        self.chip = images.compose_loader(self.chip, "omf11")
        self.open_pickit()
        folder = self.backup()
        plan = self.plan("j3", loader="omf11")
        start, transfer = (_OMF1(images.parse_dump(self.chip).program_words) for _ in range(2))
        start.buffer = b"\0\n"
        with patch.object(service, "SerialTransport", side_effect=[start, transfer]):
            result = self.flash(plan)
        self.assertTrue(start.closed and transfer.closed)
        self.assertEqual(start.count, 0)
        self.assertTrue(result["result"]["program_readback_verified"])
        self.assertEqual(transfer.count, 1952)
        messages = [json.loads(line) for line in (folder / "j3-startup.jsonl").read_text().splitlines()[1:]]
        self.assertEqual([m["direction"] for m in messages], ["rx", "tx", "rx"])
        self.assertEqual(messages[0]["data_hex"], "00 0A")
        self.assertEqual(messages[-1]["data_hex"], "B1 4A FF FF")
        self.assertTrue((folder / "j3-loader.jsonl").exists())

    def test_unexpected_input_never_unlocks_v11_preflight(self):
        from openmaxfire.j3_service import J3Loader
        for data in (b"\x00", b"\n", b"\x00\nX", b"\xb1J\xff\xff"):
            with self.subTest(data=data):
                serial = _OMF1(images.parse_dump(images.compose_loader(self.chip, "omf11")).program_words)
                serial.buffer = data
                with patch.object(serial, "write", side_effect=AssertionError), self.assertRaises(OSError):
                    J3Loader(serial).confirm_v11_window()
        # The same two bytes arriving after TX must never be stripped.
        serial = _OMF1(images.parse_dump(images.compose_loader(self.chip, "omf11")).program_words)
        def late(frame):
            serial.buffer = b"\0\n\xb1J\xff\xff"
        serial.write = late
        with self.assertRaisesRegex(OSError, "buffered"):
            J3Loader(serial).confirm_v11_window()

    def test_existing_traffic_log_stops_before_opening_serial(self):
        self.open_pickit()
        path = self.backup() / "j3-loader.jsonl"
        path.write_bytes(b"earlier capture\n")
        with self.assertRaises(OSError):
            self.flash(self.plan("j3"))
        self.assertEqual(path.read_bytes(), b"earlier capture\n")
        self.assertIsNone(self.link)

    def test_270_missing_ar04_stops_before_settings_then_j5_restores(self):
        # A committed application can still have the old EEPROM layout.
        # Reproduce the observed no-reply with unrelated telemetry continuing.
        after = images.split_dump(self.chip)[0]
        old = images.split_dump(fake_chip("2.02"))[0]
        before = ConfigurationImage(old[:3] + after[3:0x30] + old[0x30:]).with_checksum().raw
        self.assertEqual((before[2], after[2]), (4, 7))
        app = SimulatedController("fw270-format07", eeprom=before, allow_writes=True)
        link = SimulatedTransport(app)
        original = app.handle

        def telemetry(command):
            return b"T0cfa\n" * 128 if command == b"AR04" else original(command)

        with patch.object(app, "handle", telemetry), self.assertRaisesRegex(TimeoutError, "AR04"):
            service._write_app_settings(service.MaxFireClient(link), app.profile, before, after, delay=0.025)
        self.assertEqual(link.writes[-1], b"AR04")
        self.assertEqual(link.writes.count(b"AR04"), 1)
        self.assertTrue(all(cmd[1:2] == b"R" for cmd in link.writes))
        link.close()

        saved = images.compose_loader(self.chip, "omf11", simulated=True)
        self.chip = images.replace_settings(saved, before)
        opened = self.open_pickit()
        self.assertTrue(opened["unsupported"])
        self.assertIn("2.70 expects EEPROM 07", opened["layout_warning"])
        self.assertIn("J5 read format 04", opened["message"])
        self.assertIn("Restore", opened["message"])
        backup = self.backup()
        plan = self.act("service-plan", route="j5", operation="restore",
                        supplied=saved.decode("ascii"))["plan"]
        result = self.flash(plan)
        self.assertTrue(result["result"]["independent_readback_verified"])
        self.assertFalse(result["layout_warning"])
        self.assertEqual(images.split_dump((backup / "controller.hex").read_bytes())[0], before)
        self.assertTrue(matching_dumps(saved, self.chip))

    def test_lost_settings_readback_never_replays_the_write(self):
        before = images.split_dump(self.chip)[0]
        changed = bytearray(before)
        changed[0x40] ^= 1
        after = ConfigurationImage(bytes(changed)).with_checksum().raw
        app = SimulatedController("fw270-format07", eeprom=before, allow_writes=True)
        link = SimulatedTransport(app)
        write = link.write

        def drop_verification(frame):
            write(frame)
            if frame.startswith(b"AW40"):
                app.faults.drop_reads.add(("A", 0x40))

        with patch.object(link, "write", drop_verification), patch.object(service, "SerialTransport", return_value=link):
            with self.assertRaises(TimeoutError):
                service._apply_after_commit(PORT, "2.70", before, after)
        self.assertTrue(link.closed)
        self.assertEqual([cmd for cmd in link.writes if cmd[1:2] == b"W"], [f"AW40{after[0x40]:02X}".encode()])
        self.assertEqual(link.writes[-1], b"AR40")

    def test_j3_wrong_identity_sends_no_data_and_invalidates_plan(self):
        self.open_pickit()
        self.backup()
        self.fail_identify = True
        with self.assertRaises(OSError):
            self.flash(self.plan("j3"))
        self.assertEqual(self.link.writes, [b"\xea"])
        self.assertTrue(self.link.closed)
        self.assertFalse(self.act("service-info")["can_flash"])

    def test_j3_acknowledgments_do_not_hide_inconsistent_readback(self):
        self.open_pickit()
        folder = self.backup()
        self.flash(self.plan("j3"))
        # A successful exchange with the wrong board must not qualify this board.
        with self.assertRaisesRegex(ValueError, "readback"):
            self.act("service-detect")
        status = self.act("service-info")
        self.assertFalse(status["can_flash"] or status["verification_pending"])
        self.assertFalse(status["result"]["independent_readback_verified"])
        journal = json.loads(next(folder.glob("readback-*.json")).read_bytes())
        self.assertFalse(journal["matched"])

    def test_tampered_backup_or_stale_plan_never_authorizes_a_write(self):
        self.open_pickit()
        folder = self.backup()
        plan = self.plan()
        with self.assertRaises(PermissionError):
            self.flash(plan, confirm="not the preview")
        self.assertIsNone(self.act("service-info")["plan"])
        with self.assertRaises(PermissionError):
            self.flash(plan)
        plan = self.plan()
        (folder / "loader.hex").write_bytes(b":00000001FF\n")
        with self.assertRaises(ValueError):
            self.flash(plan)
        self.assertFalse(self.act("service-info")["can_flash"])
        self.assertEqual(self.events, ["read", "read"])

    def test_canonical_hex_layout_changes_retain_the_backup(self):
        self.open_pickit()
        self.backup()
        original = self.chip
        self.chip = serialize_intel_hex(images.parse_dump(original).intel_hex.memory,
                                       record_size=32).encode("ascii")
        self.assertNotEqual(original, self.chip)
        self.assertTrue(self.act("service-detect")["can_flash"])
        self.assertTrue(self.plan("j3")["allowed"])
        self.assertIsNone(self.link)

    def test_no_hardware_access_from_stale_sessions_or_untrusted_paths(self):
        first = self.act("info")["connection"]["session_id"]
        with self.assertRaises(PermissionError):
            self.act("service-open", mode="pickit", ack=False)
        with self.assertRaises(ValueError):
            self.act("service-open", mode="pickit", ack=True, executable="ipecmd.exe")
        self.assertFalse(self.events)
        self.open_pickit()
        self.backup()
        plan = self.plan()
        with self.assertRaises(ValueError):
            self.flash(plan, expected_session_id=first)
        self.assertEqual(self.events, ["read", "read"])
        with self.assertRaises(ValueError):
            self.plan("j3", port="not a listed serial port")
        with self.assertRaises(ValueError):
            self.plan("j5", supplied="tampered.hex")
        self.assertIsNone(self.act("service-info")["plan"])
        self.assertIsNone(self.link)
        self.assertNotIn("program", self.events)
