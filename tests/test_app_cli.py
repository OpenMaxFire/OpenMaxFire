"""Drive the console without a terminal, a real port or external services."""

import csv
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from openmaxfire import (
    SerialPortInfo, SimulatedController, SimulatedTransport, SimulatedTransportFactory, load_eeprom_backup,
)
from openmaxfire.app.cli import main
from openmaxfire.compatibility import FIRMWARE_ISSUE_URL
from tools.build_app import build


class AppCliTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        # Direct invoke() cases omit --directory. Keep their activity log here too.
        self.enterContext(patch.object(Path, "home", return_value=self.folder))
        self.enterContext(patch.dict(os.environ, {"OPENMAXFIRE_IPECMD": str(self.folder / "missing")}))

    @staticmethod
    def invoke(*args, script=""):
        if args and "--profile" not in args and "--port" not in args and "--simulate" not in args:
            args = ("--simulate", *args)
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr), patch("sys.stdin", io.StringIO(script)):
            code = main(list(map(str, args)))
        return code, stdout.getvalue(), stderr.getvalue()

    def ok(self, *args, script=""):
        code, out, err = self.invoke("--directory", self.folder, *args, script=script)
        self.assertEqual(code, 0, err)
        return out

    def test_startup_help_and_gui(self):
        with patch("openmaxfire.app.workspace.list_serial_ports", side_effect=AssertionError):
            default = self.invoke()
        self.assertEqual(default[0], 0)
        self.assertIn("Disconnected", default[1])
        self.assertNotIn("2.06", default[1])
        self.assertIn("Simulator", self.ok("--simulate", "overview"))
        self.assertIn("openmaxfire gui", default[1])
        self.assertIn("openmaxfire shell", self.ok("--help"))
        self.assertIn("--apply", self.ok("control", "--help"))
        self.assertIn("OpenMaxFire", self.ok("--version"))
        with patch("openmaxfire.app.web.launch", return_value=0) as launch:
            self.ok("--profile", "2.71", "gui", "--listen-port", "8081", "--no-browser")
        self.assertEqual(launch.call_args.kwargs, {"port": 8081, "open_browser": False})
        self.assertTrue(launch.call_args.args[0].session.closed)

    def test_modification_and_firmware_notices_in_console_and_shell_help(self):
        for output in (self.ok("--help"), self.ok("shell", script="help\nexit\n")):
            words = " ".join(output.split())
            self.assertIn("not responsible or liable", words)
            self.assertIn("bricked controller, fire", words)
            self.assertIn("Other Bixby firmware versions", words)
            self.assertIn("contact@openmaxfire.com", output)
            self.assertIn(FIRMWARE_ISSUE_URL, output.splitlines())

    def test_desktop_and_tk_share_the_workspace_and_serial_guards(self):
        sessions = []

        def launch(app):
            sessions.append((app, app.run("info")["connection"]))

        factory = SimulatedTransportFactory("fw271-format07", port="COM9")
        with (
            patch.dict(sys.modules, {"openmaxfire.app.desktop": SimpleNamespace(launch=launch)}),
            patch("openmaxfire.app.workspace.list_serial_ports", return_value=[SerialPortInfo("COM9")]) as ports,
            patch("openmaxfire.app.workspace.SerialTransport", factory),
            patch("time.sleep"),
        ):
            self.ok("desktop")
            self.ok("--profile", "2.70", "tk")
            self.assertNotEqual(self.invoke("--port", "COM9", "desktop")[0], 0)
            ports.assert_not_called()
            self.ok("--port", "COM9", "--ack-live", "desktop")
        self.assertEqual([c["profile"] for _, c in sessions], ["2.06", "2.70", "2.71"])
        self.assertTrue(sessions[-1][1]["read_only"])
        self.assertTrue(all(app.session.closed for app, _ in sessions))
        self.assertTrue(all(t.closed for t in factory.transports))
        self.assertTrue(all(req[1:2] == b"R" for t in factory.transports for req in t.writes))

    def test_desktop_startup_errors_do_not_break_other_commands(self):
        def missing_tk(app):
            raise ModuleNotFoundError("No Tk installed", name="_tkinter")

        def no_display(app):
            raise RuntimeError("No display available")

        for launch, message in ((missing_tk, "python -m tkinter"), (no_display, "No display available")):
            with patch.dict(sys.modules, {"openmaxfire.app.desktop": SimpleNamespace(launch=launch)}):
                code, out, err = self.invoke("desktop")
                self.assertEqual((code, out), (1, ""))
                self.assertIn(message, err)
                self.assertNotIn("Traceback", err)
                self.assertIn("Simulator", self.ok("status", "--brief"))

    def test_portable_launchers_select_desktop_or_web_from_the_same_bundle(self):
        # A tiny CLI double prints the received arguments without opening a window.
        wheel = self.folder / "fixture.whl"
        with ZipFile(wheel, "w") as package:
            package.writestr("openmaxfire.dist-info/METADATA", "Name: OpenMaxFire\nVersion: 1.0\n")
            package.writestr("openmaxfire/app/static/Inter-OFL.txt", "Test fixture")
            package.writestr("openmaxfire/__init__.py", "")
            package.writestr("openmaxfire/app/__init__.py", "")
            package.writestr("openmaxfire/app/cli.py", "def main(args):\n    print(*args)\n")
        dest = self.folder / "Folder with spaces"
        with (
            patch("tools.build_app.distribution", return_value=SimpleNamespace(version="3.5", files=[])),
            patch("tools.build_app.sample", return_value=b""),
            ZipFile(build(wheel, self.folder)) as archive,
        ):
            archive.extractall(dest)
            for name, extension in (("OpenMaxFire", ".pyz"), ("OpenMaxFire Desktop", ".pyw")):
                path = f"OpenMaxFire-1.0/{name}"
                self.assertTrue(archive.getinfo(path + ".command").external_attr >> 16 & 0o111)
                for suffix in (".command", ".cmd"):
                    self.assertIn((name + extension).encode(), archive.read(path + suffix))
        root = dest / "OpenMaxFire-1.0"
        command = [sys.executable, "-I", "-S"]
        for launcher, args, expected in (
            ("OpenMaxFire.pyz", [], "gui"),
            ("OpenMaxFire.pyz", ["shell"], "shell"),
            ("OpenMaxFire Desktop.pyw", [], "desktop"),
            ("OpenMaxFire Desktop.pyw", ["--profile", "2.71"], "--profile 2.71 desktop"),
        ):
            out = subprocess.check_output([*command, root / launcher, *args], cwd=self.folder, text=True)
            self.assertEqual(out.strip(), expected)

    def test_all_profiles_and_machine_output(self):
        for version, fmt in (("2.02", "04"), ("2.06", "05"), ("2.70", "07"), ("2.71", "07")):
            with self.subTest(profile=version):
                row = json.loads(self.ok("--profile", version, "status", "--json"))
                self.assertEqual(row["snapshot"]["firmware_version"], version)
                self.assertEqual(row["snapshot"]["data_format"], fmt)
                self.assertTrue(row["connection"]["simulated"])
                self.assertEqual(row["snapshot"]["target_heat_level"], 4)
        self.assertIn("CR02", self.ok("read", "cr02"))
        self.assertIn("Alarm history", self.ok("alarms"))
        self.assertIn("session_features", json.loads(self.ok("info", "--json")))
        self.assertIn("telemetry.board_temperature_c", self.ok("fields", "temperature"))
        self.assertIn("telemetry_bytes.T08", self.ok("fields", "T08"))

    def test_check_patch_console_shell_and_inconclusive_exit(self):
        result = json.loads(self.ok("check-patch", "--json"))
        self.assertEqual(result["status"], "absent")
        self.assertEqual(result["marker"], [0, 0])
        self.assertIn(result["message"], self.ok("shell", script="check-patch\nexit\n"))
        with patch("openmaxfire.app.workspace.detect_firmware_patch",
                   return_value={"status": "timeout", "message": "Patch status unknown."}):
            code, out, _ = self.invoke("check-patch")
            self.assertEqual(code, 1)
            self.assertIn("Patch status unknown.", out)

    def test_refuse_live_access_before_port_enumeration_and_forbid_raw_writes(self):
        with patch("openmaxfire.app.workspace.list_serial_ports") as ports:
            for args in (
                ("--port", "COM3", "status"),
                ("--port", "COM3", "check-patch"),
                ("--port", "COM3", "--ack-live", "control", "on", "--apply"),
                ("--port", "COM3", "--ack-live", "start"),
                ("--port", "COM3", "--ack-live", "stop"),
                ("--port", "COM3", "--ack-live", "heat", "6"),
                ("--port", "COM3", "--ack-live", "demo", "--fuel", "B"),
                ("--port", "COM3", "--ack-live", "checksum", "--apply"),
                ("--port", "COM3", "--ack-live", "replay", "unused.jsonl"),
                ("--port", "COM3", "--ack-live", "--baud", "4800", "status"),
                ("--ack-live", "status"),
                ("--profile", "2.73", "status"),
                ("write", "A40", "72"),
                ("raw", "foo"),
                ("read", "CW00"),
            ):
                with self.subTest(args=args):
                    code, out, err = self.invoke(*args)
                    self.assertNotEqual(code, 0)
                    self.assertEqual(out, "")
                    self.assertNotIn("Traceback", err)
            self.assertNotEqual(self.invoke("shell", script="connect COM3\nexit\n")[0], 0)
            ports.assert_not_called()
            ports.return_value = []
            self.assertIn("No entries", self.ok("ports"))
            self.assertNotEqual(self.invoke("--port", "MISSING", "--ack-live", "status")[0], 0)

    def test_json_shell_controls_are_dry_by_default_and_remain_in_one_session(self):
        output = self.ok("--json", "shell", script="""
            control level 6
            status
            control level 6 --apply
            status
            simulator 2.02
            status
            disconnect
            exit
        """)
        preview, old, applied, changed, switch, fresh, end = map(json.loads, output.splitlines())
        self.assertFalse(preview["applied"])
        self.assertEqual(old["snapshot"]["target_heat_level"], 4)
        self.assertEqual(applied["result"]["outcome"], "verified")
        self.assertEqual(changed["snapshot"]["target_heat_level"], 6)
        self.assertEqual(fresh["connection"]["profile"], "2.02")
        self.assertEqual(fresh["snapshot"]["target_heat_level"], 4)
        self.assertNotEqual(switch["connection"]["session_id"], old["connection"]["session_id"])
        self.assertFalse(end["connection"]["connected"])

    def test_mock_serial_session_allows_only_reads_even_after_switching_sources(self):
        factory = SimulatedTransportFactory("fw271-format07", port="COM9")
        with (
            patch("openmaxfire.app.workspace.list_serial_ports", return_value=[SerialPortInfo("COM9")]),
            patch("openmaxfire.app.workspace.SerialTransport", factory),
            patch("time.sleep"),
        ):
            status = json.loads(self.ok("--port", "COM9", "--ack-live", "status", "--json"))
            self.assertTrue(status["connection"]["read_only"])
            self.assertEqual(status["connection"]["baudrate"], 19200)
            code, out, err = self.invoke("shell", script="""
                connect COM9 --baud 19200 --ack-live
                control off --apply
                heat 6
                heat up --preview
                stop
                demo --door open
                edit fuel_a.fan.level_1=71 --apply
                checkout simulate --apply
                status --brief
            """)
            self.assertNotEqual(code, 0)
            self.assertIn("Read only", out)
            self.assertIn("Preview only", out)
            self.assertEqual(err.count("error"), 6)
        self.assertTrue(all(t.closed for t in factory.transports))
        self.assertTrue(all(req[1:2] == b"R" for t in factory.transports for req in t.writes))

    def test_watch_export_is_exclusive_and_respects_selected_columns(self):
        path = self.folder / "test.csv"
        rows = self.ok("watch", "--count", "3", "--interval", "0", "--output", path,
                       "--fields", "current_heat_level,target_heat_level", "--json")
        self.assertEqual(len(rows.splitlines()), 3)
        with path.open(encoding="utf-8", newline="") as stream:
            self.assertEqual(list(csv.reader(stream)), [
                ["current_heat_level", "target_heat_level"], ["4", "4"], ["4", "4"], ["4", "4"]
            ])
        before = path.read_bytes()
        self.assertNotEqual(self.invoke("watch", "--count", "1", "-o", path)[0], 0)
        code, out, err = self.invoke("watch", "--count", "1", "-o", path / "child.csv")
        self.assertNotEqual(code, 0)
        self.assertEqual(out, "")
        self.assertIn("directory", err)
        self.assertEqual(path.read_bytes(), before)

    def test_failed_watch_and_mislabeled_logs_do_not_publish_files(self):
        path = self.folder / "shared name.json"
        code, _, err = self.invoke("watch", "--count", "1", "--format", "csv", "-o", path)
        self.assertNotEqual(code, 0)
        self.assertIn(".csv", err)
        self.assertFalse(path.exists())
        code, _, err = self.invoke("shell", script=f'disconnect\nwatch --count 1 -o "{path}"\n')
        self.assertNotEqual(code, 0)
        self.assertNotIn("Saved", err)
        self.assertFalse(path.exists())
        valid = path.with_suffix(".JSONL")
        code, _, err = self.invoke("shell", script=f"""
            log start --format jsonl --fields current_heat_level
            status --brief
            log stop
            log export -o "{path}"
            log export -o "{valid}"
        """)
        self.assertNotEqual(code, 0)
        self.assertIn(".jsonl", err)
        self.assertFalse(path.exists())
        self.assertEqual(json.loads(valid.read_text(encoding="utf-8")), {"current_heat_level": 4})

    def test_invalid_settings_are_inspectable_but_exit_unsuccessfully(self):
        wire = SimulatedTransport(SimulatedController("fw271-format07"))
        wire.controller.registers["A", 1] ^= 1
        with (
            patch("openmaxfire.app.workspace.list_serial_ports", return_value=[SerialPortInfo("COM9")]),
            patch("openmaxfire.app.workspace.SerialTransport", return_value=wire),
            patch("time.sleep"),
        ):
            code, out, _ = self.invoke("--port", "COM9", "--baud", "19200", "--ack-live", "settings", "--json")
        self.assertEqual(code, 1)
        settings = json.loads(out)
        self.assertFalse(settings["validation"]["valid"])
        self.assertFalse(any(f["editable"] for f in settings["fields"]))
        self.assertTrue(all(req[1:2] == b"R" for req in wire.writes))

    def test_mismatched_restore_and_recovery_fail_before_change(self):
        path = self.folder / "saved.json"
        self.ok("--profile", "2.71", "backup", "-o", path)
        for options in ((), ("--apply",), ("--apply", "--recover")):
            with self.subTest(options=options):
                code, out, _ = self.invoke(
                    "--directory", self.folder, "--profile", "2.70", "restore", path, "--json", *options
                )
                self.assertEqual(code, 1)
                result = json.loads(out)
                self.assertFalse(result["preflight"]["valid"])
                self.assertIsNone(result["execution"])
                self.assertFalse(result["applied"])
        self.assertCountEqual(self.folder.iterdir(), [path, self.folder / "logs"])

    def test_blocked_control_preview_and_execution_fail_but_noop_succeeds(self):
        for action in ("up", "up --apply"):
            with self.subTest(action=action):
                code, out, _ = self.invoke(
                    "shell", script=f"control off --apply\ncontrol {action}\nstatus --brief\n"
                )
                self.assertEqual(code, 1)
                self.assertIn("rejected" if "--apply" in action else "Blocked", out)
                self.assertIn("Selected 4", out)
        same = json.loads(self.ok("control", "level", "4", "--apply", "--json"))
        self.assertEqual(same["result"]["outcome"], "already_satisfied")
        self.assertFalse(same["applied"])

    def test_shell_logging_pause_resume_audit_and_replay(self):
        log = self.folder / "room log.json"
        traffic = self.folder / "traffic.jsonl"
        output = self.ok("shell", script=f"""
            help watch
            log start --fields target_heat_level --format json
            status --brief
            log pause
            control up --apply
            status --brief
            log resume
            watch --count 1
            log stop
            log export -o "{log}"
            audit -o "{traffic}"
            exit
        """)
        self.assertIn("--interval", output)
        self.assertEqual(json.loads(log.read_text(encoding="utf-8")), [
            {"target_heat_level": 4}, {"target_heat_level": 5}
        ])
        replay = json.loads(self.ok("--profile", "2.71", "--json", "replay", traffic))
        self.assertGreater(replay["parsed_frames"], 0)
        self.assertEqual(replay["snapshot"]["target_heat_level"], 5)
        self.assertEqual(replay["snapshot"]["firmware_version"], "2.06")
        self.assertNotIn("connection", replay)
        self.assertIn("Replay", self.ok("replay", traffic))

    def test_interrupt_publishes_complete_valid_rows(self):
        path = self.folder / "first.json"
        with patch("openmaxfire.app.cli.time.sleep", side_effect=KeyboardInterrupt):
            self.ok("watch", "-o", path, "--fields", "target_heat_level")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), [{"target_heat_level": 4}])

    def test_checkout_retains_observations_exports_and_distinguishes_synthetic(self):
        path = self.folder / "report.json"
        output = self.ok("shell", script=f"""
            checkout manual 17 --observed yes --operator "Test User" --note "Cold bench"
            checkout report -o "{path}"
        """)
        self.assertIn("1 passed", output)
        report = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(report["operator_id"], "Test User")
        self.assertEqual(report["results"][16]["observations"]["operator_note"], "Cold bench")
        self.assertEqual(len(report["results"]), 45)
        self.assertNotEqual(self.invoke("checkout", "simulate")[0], 0)
        self.assertNotEqual(self.invoke("checkout", "simulate", "--app")[0], 0)
        demo = json.loads(self.ok("checkout", "simulate", "--apply", "--json"))
        self.assertTrue(demo["synthetic"])
        self.assertEqual(demo["counts"]["pass"], 45)

    def test_settings_edit_compare_and_restore_full_backup(self):
        flags = self.ok("--profile", "2.71", "settings", "--filter", "disable_auto_restart")
        self.assertIn("true/false", flags)
        self.assertNotIn("None..None", flags)
        path = self.folder / "original.json"
        result = self.ok("shell", "--json", script=f"""
            backup -o "{path}"
            edit fuel_a.fan.level_1=71
            edit fuel_a.fan.level_1=71 --apply
            settings --bank A --filter fan.level_1
            restore "{path}" --apply
            backup
        """)
        original, preview, applied, fields, restored, final = map(json.loads, result.splitlines())
        self.assertEqual(load_eeprom_backup(path).sha256, original["raw_sha256"])
        self.assertFalse(preview["applied"])
        self.assertTrue(applied["execution"]["verified"])
        self.assertTrue(Path(applied["execution"]["backup_path"]).is_file())
        self.assertEqual(len(fields["fields"]), 1)
        self.assertEqual(fields["fields"][0]["value"], 71)
        self.assertTrue(restored["execution"]["verified"])
        self.assertEqual(final["raw_hex"], original["raw_hex"])
        self.assertNotEqual(self.invoke("backup", "-o", path)[0], 0)
        self.assertEqual(load_eeprom_backup(path).sha256, original["raw_sha256"])

    def test_vendor_report_preserves_crlf_and_calibration_respects_profile(self):
        report = self.folder / "settings.txt"
        self.ok("report", "-o", report)
        self.assertIn(b"\r\n", report.read_bytes())
        self.assertNotIn(b"\r\r\n", report.read_bytes())
        self.assertEqual(json.loads(self.ok("report", report, "--json"))["differences"], {})
        self.assertIn("Bixby Model 110", self.ok("calibration", "--model", "110"))
        self.assertNotEqual(self.invoke("calibration", "--fuel-a", "wheat")[0], 0)
        self.assertNotEqual(self.invoke("--profile", "2.02", "calibration")[0], 0)
        row = json.loads(self.ok("--profile", "2.71", "calibration", "--json", "--fuel-a", "wheat",
                                 "--date", "02292024", "--serial", "A123"))
        self.assertEqual(row["fuel_a"]["labels"]["fuel"], "Wheat")
        self.assertEqual(row["quickcal"]["individualization"]["serial_number"], "A123")

    def test_diagnostics_and_bad_arguments(self):
        path = self.folder / "reports" / "diagnostics.json"
        self.assertIn("Stored checksum", self.ok("diagnostics", "-o", path))
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual([r["outcome"] for r in data["checks"]], ["pass"] * 3)
        for bad in (
            ("watch", "--interval", "nan"), ("watch", "--count", "0"),
            ("control", "level"), ("control", "on", "4"), ("edit", "test=abc"),
            ("edit", "test=0", "test=1"), ("read", "CR100"), ("checkout", "list", "46"),
            ("restore", self.folder / "missing"), ("log", "start"),
        ):
            with self.subTest(args=bad):
                code, out, err = self.invoke("--json", *bad)
                self.assertNotEqual(code, 0)
                self.assertEqual(out, "")
                self.assertIn("error", json.loads(err))

    def test_shell_recovers_from_bad_input(self):
        code, out, err = self.invoke("shell", script='status "broken\ninvalid\nstatus --brief\nquit\n')
        self.assertNotEqual(code, 0)
        self.assertIn("error", err)
        self.assertIn("Simulator", out)

    def test_owner_buttons_preview_then_change_a_shared_simulator(self):
        for profile in ("2.02", "2.06", "2.70", "2.71"):
            with self.subTest(profile=profile):
                out = self.ok("--profile", profile, "shell", "--json", script="""
                    heat 6 --preview
                    heat
                    heat 6
                    heat up
                    down
                    stop
                    start
                """)
                plan, initial, level, up, down, stop, start = map(json.loads, out.splitlines())
                self.assertFalse(plan["applied"])
                self.assertEqual(initial["snapshot"]["target_heat_level"], 4)
                self.assertEqual(
                    [row["result"]["after"]["target_heat_level"] for row in (level, up, down)], [6, 7, 6]
                )
                for row in (level, up, down, stop, start):
                    self.assertEqual(row["result"]["outcome"], "verified")
        for target in ("0", "9", "high"):
            self.assertNotEqual(self.invoke("heat", target)[0], 0)

    def test_overview_reflects_demo_switches_and_flue_support(self):
        out = self.ok("shell", script="""
            demo --fuel A --door open --drawer open --thermostat idle --fan-trim 0 --feed-trim 255
            dashboard -F
            flue
        """)
        for text in ("Fuel switch  A", "Thermostat  Idle", "Firebox door  Open", "Ash drawer  Open",
                     " F  |  Exhaust", "start   stop", "Warning history", "Normal history"):
            self.assertIn(text, out)
        self.assertIn("No verified", self.ok("--profile", "2.02", "flue"))
        self.assertNotEqual(self.invoke("demo", "--fan-trim", "256")[0], 0)

    def test_bixcheck_aliases_and_rehearsal_are_available_from_one_session(self):
        out = self.ok("--profile", "2.71", "shell", script="""
            monitor
            off
            on
            telemetry --brief
            flue
            quickcal --date 01162026
        """)
        for label in ("Firebox door", "Off  |  Heat", "Prefill", "Board", "Recent sample",
                      "Setup rehearsal on a disposable copy"):
            self.assertIn(label, out)

    def test_fuel_shortcuts_share_the_reviewed_settings_workflow(self):
        out = self.ok("--profile", "2.71", "shell", "--json", script="""
            fuel A --level 3 --fan 80 --feed 95 --ash 3
            fuel A --level 3 --fan 80 --feed 95 --ash 3 --apply
            fuel A --level 3
            fuel B --thermostat 4 --apply
            readback --bank B --filter thermostat_heat_level
            checksum --apply
        """)
        preview, change, fuel, thermostat, readback, checksum = map(json.loads, out.splitlines())
        self.assertFalse(preview["applied"])
        self.assertEqual(len(preview["field_changes"]), 3)
        self.assertTrue(change["execution"]["verified"])
        self.assertEqual({f["name"].split(".")[1]: f["value"] for f in fuel["fields"]},
                         {"fan": 80, "feed": 95, "ash_increment": 3})
        self.assertTrue(thermostat["execution"]["verified"])
        self.assertEqual(readback["fields"][0]["value"], 4)
        self.assertEqual(checksum["execution"]["outcome"], "no_changes")
        self.assertIn("counts/feed", self.ok("fuel", "B"))
        self.assertNotEqual(self.invoke("fuel", "A", "--feed", "95")[0], 0)

    def test_calibration_bank_preview_and_apply_require_explicit_choices(self):
        options = ("calibration", "--bank", "both", "--fuel-a", "wood-rich", "--fuel-b", "corn", "--json")
        preview = json.loads(self.ok(*options))
        self.assertFalse(preview["applied"])
        result = json.loads(self.ok(*options, "--apply", "--source-sha256", preview["source_sha256"]))
        self.assertTrue(result["execution"]["verified"])
        for flags in ((), ("--bank", "A", "--wheel", "beveled"), ("--bank", "B", "--date", "02292024")):
            self.assertNotEqual(self.invoke("calibration", "--apply", *flags)[0], 0)

    def test_checkout_guide_follows_unrecorded_steps_and_prints_report(self):
        report = self.folder / "checkout.txt"
        out = self.ok("shell", "--json", script=f"""
            checkout guide
            checkout prepare
            checkout guide
            checkout practice 4 --apply
            checkout automatic --apply
            checkout guide
            checkout print --operator Jones -o "{report}"
        """)
        begin, prepared, guide, practice, automatic, later, final = map(json.loads, out.splitlines())
        self.assertEqual(begin["guide"]["next"], "checkout prepare")
        self.assertEqual(prepared["counts"]["pass"], 3)
        self.assertEqual(guide["guide"]["practice"], "checkout practice 4 --apply")
        self.assertEqual(practice["counts"]["pass"], 4)
        self.assertEqual(automatic["counts"]["pass"], 12)
        self.assertEqual(later["guide"]["number"], 5)
        self.assertIn("Jones", report.read_text(encoding="utf-8"))
        self.assertIn("Simulated", final["print_text"])
        self.assertNotEqual(self.invoke("checkout", "automatic")[0], 0)

    def test_record_hold_and_review_presets(self):
        path = self.folder / "readings.csv"
        self.ok("shell", script=f"""
            log start --preset essentials
            overview
            log hold
            heat 6
            overview
            log resume
            overview
            log stop
            log export -o "{path}"
        """)
        field = "current_heat_level"
        result = json.loads(self.ok("review", path, "--field", field, "--json"))
        self.assertEqual(result["rows"], 2)
        self.assertEqual([point["value"] for point in result["points"]], [4, 6])
        self.assertNotIn("connection", result)
        self.assertIn("Average 5", self.ok("review", path, "--field", field))
        self.assertIn("ash_estimate.seconds", self.ok("fields", "--preset", "bixcheck"))
        self.assertNotEqual(self.invoke("--profile", "2.02", "fields", "--preset", "bixcheck")[0], 0)
        path = self.folder / "bixcheck.csv"
        self.ok("watch", "--preset", "bixcheck", "--count", "1", "-o", path)
        self.assertIn("ash_estimate.seconds", path.read_text(encoding="utf-8"))
