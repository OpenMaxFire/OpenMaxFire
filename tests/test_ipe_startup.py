"""CLI startup stays disconnected. Only PICkit operations and explicit setup need IPECMD."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from openmaxfire.app.cli import main
from openmaxfire.programmer import ProgrammerError, find_ipecmd, save_ipecmd


class StartupTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.config = self.root / "preferences" / "ipe.json"
        self.work = self.root / "stove"
        self.base = self.root / "Microchip tools" / "mplabx"
        self.install = self.base / "v6.20"
        self.tool = self.install / "mplab_platform" / "mplab_ipe" / ("ipecmd.exe" if os.name == "nt" else "ipecmd.sh")
        self.tool.parent.mkdir(parents=True)
        self.tool.touch(mode=0o700)
        self.enterContext(patch.dict(os.environ, {"OPENMAXFIRE_IPECMD": ""}))
        self.enterContext(patch("openmaxfire.programmer._ipe_config_path", return_value=self.config))
        self.defaults = self.enterContext(patch("openmaxfire.programmer._default_ipecmd_paths", return_value=()))
        self.ports = self.enterContext(patch("openmaxfire.app.workspace.list_serial_ports", side_effect=AssertionError))
        self.enterContext(patch("openmaxfire.app.workspace.SerialTransport", side_effect=AssertionError))
        self.enterContext(patch("openmaxfire.programmer.Pickit3._run", side_effect=AssertionError))

    def invoke(self, *args, terminal=False):
        out, err = StringIO(), StringIO()
        stdin = StringIO()
        stdin.isatty = lambda: terminal
        with redirect_stdout(out), redirect_stderr(err), patch("sys.stdin", stdin):
            code = main(["--directory", str(self.work), *map(str, args)])
        return code, out.getvalue(), err.getvalue()

    def test_no_setup_or_discovery_for_startup_and_simulation(self):
        with (patch("openmaxfire.programmer.find_ipecmd", side_effect=AssertionError),
              patch("builtins.input", side_effect=AssertionError)):
            for cmd in (("info",), ("--profile", "2.71", "status"), ("--simulate", "info"),
                        ("--simulate", "service", "info"), ("service", "info"), ("fields",),
                        ("--help",), ("--version",), ("service", "setup-pickit", "--help")):
                with self.subTest(cmd=cmd):
                    code, _, err = self.invoke(*cmd, terminal=True)
                    self.assertEqual(code, 0, err)
        code, out, err = self.invoke("info", "--json")
        self.assertEqual(code, 0, err)
        self.assertFalse(json.loads(out)["connection"]["auto_connect"])
        self.assertFalse(json.loads(out)["connection"]["connected"])
        self.assertEqual(self.invoke("shell")[0], 0)
        self.assertFalse(self.config.exists())
        self.defaults.assert_not_called()

    def test_discovery_needs_explicit_live_ack_and_foregoes_mplab(self):
        for cmd in (("--auto-connect", "status"), ("--auto-connect", "--ack-live", "service", "info"),
                    ("--auto-connect", "--ack-live", "image", "inspect", "absent.hex"),
                    ("--auto-connect", "--ack-live", "start"),
                    ("--auto-connect", "--ack-live", "gui", "--simulate"),
                    ("--port", "COM9", "--ack-live", "service", "pickit", "--bench"),
                    ("--port", "COM9", "--ack-live", "service", "backup", "--pickit", "--bench")):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.invoke(*cmd)[0], 2)
        self.ports.assert_not_called()
        self.ports.side_effect = None
        self.ports.return_value = []
        code, out, err = self.invoke("--auto-connect", "--ack-live", "info", "--json")
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(out)["connection"]["auto_connect"])
        self.ports.assert_called_once()
        self.defaults.assert_not_called()

    def test_missing_dependency_blocks_only_explicit_pickit(self):
        self.assertEqual(self.invoke("service", "pickit")[0], 1)
        self.defaults.assert_not_called()
        code, out, err = self.invoke("service", "pickit", "--bench", "--json")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("IPECMD", json.loads(err)["error"])
        self.defaults.assert_called_once()

    def test_folder_levels_and_persistence_with_no_workspace_input(self):
        for path in (self.base, self.install, self.tool.parent.parent, self.tool.parent, self.tool):
            with self.subTest(path=path):
                self.assertEqual(save_ipecmd(path), self.tool)
                self.assertEqual(find_ipecmd(), self.tool)
        if os.name == "posix":
            self.assertEqual(self.config.stat().st_mode & 0o077, 0)
        with self.assertRaises(ProgrammerError):
            save_ipecmd(self.root)
        self.assertEqual(find_ipecmd(), self.tool)
        with patch.dict(os.environ, {"OPENMAXFIRE_IPECMD": str(self.root / "bad")}):
            with self.assertRaisesRegex(ProgrammerError, "OPENMAXFIRE_IPECMD"):
                find_ipecmd()
        self.tool.unlink()
        self.assertEqual(self.invoke("--simulate", "info")[0], 0)
        self.config.write_text("broken")
        self.assertEqual(self.invoke("--simulate", "info")[0], 0)
        self.tool.touch(mode=0o700)
        self.defaults.return_value = (self.tool,)
        self.assertEqual(find_ipecmd(), self.tool)

    def test_setup_command_bootstraps_and_allows_a_later_launch(self):
        args = ("service", "setup-pickit")
        code, out, _ = self.invoke(*args, "--json")
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(out)["pickit"]["found"])
        self.assertEqual(self.invoke(*args, "--directory-path", self.root)[0], 1)
        self.assertFalse(self.config.exists())
        code, out, err = self.invoke(*args, "--directory-path", self.install, "--json")
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(out)["pickit"]["found"])
        code, out, err = self.invoke("--simulate", "info", "--json")
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(out)["connection"]["simulated"])
        self.assertNotIn(str(self.tool), (self.work / "logs" / "activity.jsonl").read_text())

    def test_graphical_modes_launch_without_setup(self):
        try:
            from openmaxfire.app.desktop import ipe_setup
        except ImportError:
            self.skipTest("Tk not installed")
        for name, backend in (("desktop", "desktop"), ("tk", "desktop"), ("gui", "web")):
            with (patch.object(ipe_setup, "prompt_ipe", side_effect=AssertionError),
                  patch(f"openmaxfire.app.{backend}.launch", return_value=0) as launch):
                self.assertEqual(self.invoke(name)[0], 0)
                app = launch.call_args.args[0]
                self.assertIsNone(app.ipecmd)
                self.assertIsNone(app.session)
                self.assertFalse(app._auto)
        self.defaults.assert_not_called()
