"""Backup and service policy across the shared API, interactive shell and CLI."""

from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from openmaxfire.app.cli import main
from openmaxfire.app.workspace import Workspace
from openmaxfire.backup import load_eeprom_backup
from openmaxfire.configuration import ConfigurationImage
from openmaxfire.pickit import serialize_intel_hex
from openmaxfire.service_images import inspect_dump, parse_dump, split_dump


def custom_input():
    # Inert loop with one accepted startup vector in a dense application.
    words = [0x3018, 0x008A, 0x2800, 0] + [0x3FFF] * (0x1E80 - 4)
    words[0x1800] = 0x2800
    raw = b"".join(w.to_bytes(2, "little") for w in words)
    return serialize_intel_hex(dict(enumerate(raw)))


class ServiceWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.ws = self.enterContext(Workspace(self.directory, simulate=True))
        for name in ("Pickit3", "SerialTransport"):
            self.enterContext(patch("openmaxfire.app.service." + name, side_effect=AssertionError))

    def call(self, action, **params):
        return self.ws.run("service-" + action, **params)

    def plan(self, version="2.71", route="j5", loader="omf1", **kw):
        return self.call("plan", version=version, route=route, loader=loader, **kw)["plan"]

    def write(self, plan):
        return self.call("flash", token=plan["token"], confirm=plan["confirm"], ack=True)

    def test_backup_is_durable_complete_and_session_bound(self):
        before = self.call("backup")
        folder = Path(before["backup_path"])
        raw = (folder / "controller.hex").read_bytes()
        eeprom, loader = split_dump(raw)
        self.assertEqual(eeprom, (folder / "settings.bin").read_bytes())
        self.assertEqual(loader, (folder / "loader.hex").read_bytes())
        self.assertEqual(load_eeprom_backup(folder / "settings.json").image.raw, eeprom)
        self.assertTrue(json.loads((folder / "manifest.json").read_text())["complete"])
        self.assertEqual(inspect_dump(raw)["version"], "2.06")
        plan = self.plan()
        self.ws.run("connect", profile="2.06")
        with self.assertRaises(PermissionError):
            self.write(plan)
        self.assertFalse(self.call("backup", kind="settings")["can_flash"])

    def test_modified_capture_and_arbitrary_parameters_fail_closed(self):
        for name in ("controller.hex", "loader.hex", "settings.json", "settings.bin", "manifest.json"):
            folder = Path(self.call("backup")["backup_path"])
            plan = self.plan()
            with (folder / name).open("ab") as f:
                f.write(b"x")
            with self.assertRaisesRegex(ValueError, "backup|Backup"):
                self.write(plan)
            self.assertFalse(self.call("info")["can_flash"])
        self.call("backup")
        with self.assertRaises(ValueError):
            self.plan(patch=1)
        with self.assertRaises(ValueError):
            self.plan(supplied=":00000001FF")
        with self.assertRaises(ValueError):
            self.plan(skip_verification=True)

    def test_all_version_pairs_preserve_settings_or_report_mapping(self):
        versions = {"2.02": 4, "2.06": 5, "2.70": 7, "2.71": 7}
        for src, fmt in versions.items():
            for dst, target in versions.items():
                with self.subTest(src=src, dst=dst):
                    self.ws.run("connect", profile=src)
                    old = Path(self.call("backup")["backup_path"])
                    original = (old / "settings.bin").read_bytes()
                    p = self.plan(dst)
                    summary = p["migration"]
                    self.assertEqual((summary["source_format"], summary["target_format"]), (fmt, target))
                    result = self.write(p)
                    self.assertEqual(result["connection"]["profile"], dst)
                    self.assertFalse(result["can_flash"])
                    self.assertEqual(self.ws.run("status")["connection"]["profile"], dst)
                    after = Path(self.call("backup")["backup_path"])
                    data = (after / "settings.bin").read_bytes()
                    self.assertEqual(data[2], target)
                    self.assertTrue(ConfigurationImage(data).checksum_valid)
                    self.assertEqual(data[3:0x30], original[3:0x30])
                    if fmt == target:
                        self.assertEqual(data, original)
                    self.assertNotEqual(old, after)
                    self.assertEqual((old / "settings.bin").read_bytes(), original)

    def test_loader_and_patch_policies_and_no_warm_jump_after_start(self):
        with self.assertRaises(PermissionError):
            self.call("enter")
        self.call("backup")
        self.assertFalse(self.plan(route="j3")["allowed"])
        self.assertFalse(self.plan(route="j3", loader="stock", patch=True)["allowed"])
        self.write(self.plan(patch=True))
        self.assertEqual(self.ws.run("check-patch")["version"], 1)
        self.assertTrue(self.call("info")["can_enter"])
        self.ws.run("control", command="on", apply=True)
        self.assertFalse(self.call("info")["can_enter"])
        with self.assertRaises(PermissionError):
            self.call("enter")
        self.call("backup")
        self.write(self.plan(patch=True))
        self.assertEqual(self.call("enter")["phase"], "bootloader")
        with self.assertRaises(PermissionError):
            self.ws.run("status")
        with self.assertRaises(PermissionError):
            self.call("backup", kind="settings")
        self.call("backup")
        updated = self.write(self.plan("2.70", route="j3"))
        self.assertEqual(updated["result"]["entry"], "already-in-loader")
        self.assertEqual(updated["result"]["blocks"], 1952)
        self.assertEqual(updated["result"]["program_words_compared"], 8192)
        self.assertEqual(self.ws.run("check-patch")["status"], "absent")

    def test_custom_only_from_installed_omf1_then_restricted(self):
        text = custom_input()
        self.call("backup")
        for route, loader in (("j3", "stock"), ("j3", "omf1"), ("j5", "omf1")):
            with self.assertRaises(PermissionError):
                self.plan("custom", route=route, loader=loader, supplied=text)
        self.write(self.plan("2.06"))
        old = Path(self.call("backup")["backup_path"])
        with self.assertRaises(PermissionError):
            self.plan("custom", route="j5", supplied=text)
        current = self.write(self.plan("custom", route="j3", supplied=text))
        self.assertTrue(current["unsupported"])
        self.assertIn("contact@openmaxfire.com", current["message"])
        for action in ("status", "settings", "control", "check-patch", "service-enter", "service-detect"):
            with self.assertRaises(PermissionError):
                self.ws.run(action)
        new = Path(self.call("backup")["backup_path"])
        original, actual = [parse_dump((d / "controller.hex").read_bytes()) for d in (old, new)]
        self.assertEqual(actual.eeprom_words, original.eeprom_words)
        for addr in (*range(4), *range(0x1E88, 0x2000)):
            self.assertEqual(original.program_words[addr], actual.program_words[addr])
        restored = self.write(self.plan("2.06", route="j3"))
        self.assertFalse(restored["connection"]["restricted"])

    def test_unsupported_then_backup_then_restore(self):
        state = self.call("open", mode="unknown", ack=True)
        self.assertEqual(state["version"], "2.73")
        self.assertTrue(state["unsupported"])
        with self.assertRaises(PermissionError):
            self.plan()
        self.call("backup")
        p = self.plan(route="j3", loader="stock")
        self.assertTrue(p["allowed"])
        restored = self.write(p)
        self.assertFalse(restored["unsupported"])
        self.assertEqual(restored["result"]["entry"], "simulated-power-cycle")
        self.assertEqual(restored["result"]["blocks"], 489)
        with self.assertRaises(PermissionError):
            self.write(p)

    def test_cli_shell_and_cancel(self):
        tool = self.directory / ("ipecmd.exe" if os.name == "nt" else "ipecmd.sh")
        tool.touch(mode=0o700)
        self.enterContext(patch.dict(os.environ, {"OPENMAXFIRE_IPECMD": str(tool)}))

        def run(*argv, lines=""):
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err), patch("sys.stdin", StringIO(lines)):
                status = main(["--directory", str(self.directory), "--simulate", *argv])
            return status, out.getvalue(), err.getvalue()
        status, out, _ = run("service", "info", "--json")
        self.assertEqual(status, 0)
        self.assertFalse(json.loads(out)["can_flash"])
        status, out, _ = run("--json", "shell", lines="service backup\nservice plan 2.71 --route j5 --loader omf1\n")
        self.assertEqual(status, 0)
        self.assertTrue(json.loads(out.splitlines()[-1])["plan"]["allowed"])
        argv = ("service", "update", "2.71", "--route", "j5", "--loader", "omf1", "--patch")
        status, _, error = run(*argv)
        self.assertEqual(status, 1)
        self.assertIn("cancelled", error)
        def confirm(*_):
            import sys
            return re.search(r"Confirmation  (FLASH 2.71 [A-F0-9]{6})", sys.stdout.getvalue())[1]
        with patch("builtins.input", side_effect=confirm):
            status, out, err = run(*argv)
        self.assertEqual(status, 0, err)
        self.assertIn("Simulation complete", out)
