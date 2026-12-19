"""Service commands share the backup, preview and write policy of the GUI."""

from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, call, patch

from openmaxfire.app import service_cli
from openmaxfire.app.cli import _parser
from openmaxfire.app.workspace import Workspace


class ServiceCliTests(unittest.TestCase):
    def setUp(self):
        self.parser = _parser(shell=True)
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("openmaxfire.programmer._ipe_config_path", return_value=self.folder / "ipe.json"))
        self.app = self.enterContext(Workspace(self.folder, simulate=True))
        for adapter in ("Pickit3", "SerialTransport"):
            self.enterContext(patch("openmaxfire.app.service." + adapter, side_effect=AssertionError))

    def step(self, *args):
        return service_cli.run(self.app, self.parser.parse_args(["service", *args]))

    def apply(self, *args):
        data = self.step("plan", *args)
        self.assertTrue(data["plan"]["allowed"], data["message"])
        with redirect_stdout(StringIO()) as output:
            service_cli.display(data)
        self.assertIn(data["plan"]["confirm"], output.getvalue())
        return self.step("flash", "--confirm", data["plan"]["confirm"])

    def test_setup_does_not_touch_session_or_programmer(self):
        tool = self.folder / ("ipecmd.exe" if os.name == "nt" else "ipecmd.sh")
        self.enterContext(patch.dict(os.environ, {"OPENMAXFIRE_IPECMD": ""}))
        self.enterContext(patch("openmaxfire.programmer._default_ipecmd_paths", return_value=(tool,)))
        browser = self.enterContext(patch("webbrowser.open_new_tab", return_value=True))
        before = self.step("backup")
        setup = self.step("setup-pickit")["pickit"]
        self.assertFalse(setup["found"])
        browser.assert_not_called()
        self.step("setup-pickit", "--download")
        browser.assert_called_once_with(setup["download_url"] or setup["archive_url"])
        tool.touch(mode=0o700)
        self.assertTrue(self.step("setup-pickit", "--download")["pickit"]["found"])
        browser.assert_called_once()
        with self.assertRaises(ValueError):
            self.app.run("service-dependencies", executable=str(tool))
        after = self.step("info")
        self.assertEqual(before["connection"]["session_id"], after["connection"]["session_id"])
        self.assertEqual(before["backup_path"], after["backup_path"])

    def test_install_readback_update_and_restore(self):
        self.app.run("connect", profile="2.70")
        old = Path(self.step("backup")["backup_path"]) / "controller.hex"
        installed = self.apply("--operation", "bootloader", "--route", "j5", "--loader", "omf11")
        self.assertEqual((installed["version"], installed["loader"]), ("2.70", "omf11"))
        read = self.step("backup", "--program")
        self.assertEqual(read["backup_kind"], "program")
        folder = Path(read["backup_path"])
        self.assertTrue((folder / "program.hex").is_file())
        changed = self.apply("2.71", "--route", "j3", "--loader", "omf11")
        self.assertEqual((changed["version"], changed["loader"]), ("2.71", "omf11"))
        self.assertEqual(changed["result"]["program_words_compared"], 8192)

        def record(event):
            path, = folder.glob(event + "-*.json")
            return json.loads(path.read_bytes())

        self.assertEqual(record("program-read")["matching_reads"], 2)
        self.assertEqual(record("intent")["operation"], "firmware")
        self.assertEqual(record("result")["program_sha256"], changed["result"]["program_sha256"])
        self.assertTrue(record("result")["program_readback_verified"])
        self.step("backup")
        restored = self.apply("--operation", "restore", "--route", "j5", "--image", str(old))
        self.assertEqual((restored["version"], restored["loader"]), ("2.70", "stock"))

    def test_mixed_scopes_and_simulator_hardware_flags_are_rejected(self):
        for args in (
            "backup --program --j3-port COM8 --bench",
            "backup --pickit --bench",
            "update --route j3 --operation bootloader --loader omf11 --pickit --bench",
            "update --route j5 --operation restore --pickit --bench",
            "update 2.06 --route j5 --operation bootloader --loader stock",
            "update 2.06 --route j3 --loader omf1 --program",
            "update --route j5 --operation firmware --loader stock",
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.step(*args.split())
        self.assertFalse((self.folder / "backups").exists())

    def test_program_backup_opens_only_the_requested_port(self):
        app = Mock()
        app.service.simulated = False
        app.service.mode = "serial"
        args = self.parser.parse_args(["service", "backup", "--program", "--j3-port", "COM8", "--bench"])
        service_cli.run(app, args)
        self.assertEqual(app.run.call_args_list, [
            call("service-open", mode="loader", port="COM8", ack=True),
            call("service-backup", kind="program"),
        ])

    def test_socket_power_only_for_explicit_pic_operations(self):
        app = Mock()
        app.service.simulated = False
        for args in ("backup --socket-5v --bench",
                     "backup --program --socket-5v --bench",
                     "update 2.71 --route j3 --loader stock --pickit --bench --socket-5v"):
            with self.subTest(args=args), self.assertRaisesRegex(ValueError, "--socket-5v"):
                service_cli.run(app, self.parser.parse_args(["service", *args.split()]))
        app.run.assert_not_called()
        for cmd in ("pickit", "backup --pickit", "update 2.71 --route j5 --loader stock --pickit"):
            app.reset_mock()
            app.run.return_value = {"plan": {"allowed": False}}
            args = self.parser.parse_args(["service", *cmd.split(), "--bench", "--socket-5v"])
            service_cli.run(app, args)
            self.assertEqual(app.run.call_args_list[0], call("service-open", mode="pickit", ack=True,
                                                              power_5v=True, socket_only=True))
        service_cli.run(app, self.parser.parse_args(["service", "pickit", "--bench"]))
        self.assertEqual(app.run.call_args_list[-1], call("service-open", mode="pickit", ack=True))

    def test_display_program_only_unknown_settings_and_readback(self):
        data = self.step("info")
        data.update(loader="omf11", backup_path="saved", backup_kind="program", settings_available=False)
        data["plan"] = {
            "operation": "firmware", "route": "j3", "version": "2.71", "loader": "omf11",
            "patch": False, "update_format": False, "allowed": False,
            "migration": {"source_format": None, "target_format": None, "copied": 0,
                          "defaulted": 0, "dropped": 0, "warnings": ["No EEPROM capture"]},
        }
        with redirect_stdout(StringIO()) as output:
            service_cli.display(data)
            data.update(plan=None, result={"program_readback_verified": True, "program_sha256": "test"})
            service_cli.display(data)
        for text in ("OMF-BL v1.1", "Format unknown", "settings excluded", "No EEPROM capture", "8,192"):
            self.assertIn(text, output.getvalue())

    def test_display_values_and_independent_settings_status(self):
        self.step("backup")
        data = self.step("plan", "2.70", "--operation", "firmware", "--route", "j3", "--loader", "stock")
        data["plan"]["migration"]["values"] = {
            "retained": [{"field": "fan", "before": 0, "after": 0}],
            "reset": [{"field": "thermostat", "before": None, "after": 4}],
            "dropped": [{"field": "old", "before": 62, "after": None}],
        }
        with redirect_stdout(StringIO()) as out:
            service_cli.display(data)
        for value in ("Retained (1)", "0 → 0", "Reset (1)", "— → 4", "Dropped (1)", "62 → —"):
            self.assertIn(value, out.getvalue())
        data.update(plan=None, verification_pending=True)
        for state, count in (("unavailable", None), ("unverified", 0), ("verified", 256)):
            data["result"] = {"program_readback_verified": state != "unavailable", "settings_verification": state}
            if count is not None:
                data["result"]["settings_bytes_verified"] = count
            with self.subTest(state=state), redirect_stdout(StringIO()) as out:
                service_cli.display(data)
                self.assertIn("Settings verification   " + state, out.getvalue())
                if count is not None:
                    self.assertIn(f"Settings bytes verified   {count}/256", out.getvalue())
                else:
                    self.assertNotIn("Settings bytes verified", out.getvalue())
                self.assertTrue(data["verification_pending"])
