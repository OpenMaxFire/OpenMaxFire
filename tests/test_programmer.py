"""PICkit 3 tests use temporary HEX files and a fake IPECMD process only."""

import os
from pathlib import Path, PurePosixPath
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from openmaxfire.configuration import ConfigurationImage
from openmaxfire.service_images import demo_image, replace_settings, split_dump
from openmaxfire.pickit import serialize_intel_hex
from openmaxfire.programmer import Pickit3, ProgrammerError, find_ipecmd, matching_dumps, pickit_dependency
from openmaxfire.service_images import compose_image, parse_dump, template


ARCHIVE = (Path(__file__).resolve().parents[1] / "reverse-engineering" / "firmware"
        / "2.06" / "extracted" / "Bixby_02060021_PICkit.hex").read_bytes()


def bench_settings(version):
    # Synthetic identity in a temporary fake programmer. No direct archive writes.
    raw = template(version)
    return ConfigurationImage(raw[:3] + b"00019283" + raw[11:19] +
                              b"Bixby Model 115" + bytes(1) + raw[35:]).with_checksum().raw


BASE = replace_settings(ARCHIVE, bench_settings("2.06"))


def altered(base=BASE, *, toggle=(), remove=(), device=None, padded=False):
    mem = dict(parse_dump(base).intel_hex.memory)
    for offset in toggle:
        mem[offset] ^= 1
    for offset in remove:
        mem.pop(offset)
    if device is not None:
        mem[0x400C], mem[0x400D] = device & 255, device >> 8
    if padded:
        for offset in range(0x4201, 0x4400, 2):
            mem[offset] = 255
    return serialize_intel_hex(mem, record_size=32).encode("ascii")


@unittest.skipUnless(os.name == "posix", "Microchip shell launcher")
class IpeShellTests(unittest.TestCase):
    def test_relative_config_and_absolute_private_files(self):
        root = Path(self.enterContext(TemporaryDirectory(prefix="ipe fixture ")))
        launch = root / "v6.20" / "mplab_platform" / "mplab_ipe" / "ipecmd.sh"
        launch.parent.mkdir(parents=True)
        etc = launch.parent.parent / "etc"
        etc.mkdir()
        (etc / "mplab_ipe.conf").write_text('fixture="../etc"\n')
        (etc / "device.hex").write_bytes(BASE)
        launch.write_text("""#!/bin/sh
set -eu
. ../etc/mplab_ipe.conf
test "$1" = -P16F877A
test "$2" = -TPPK3
case "$3" in
    -GF/*/read.hex)
        file="${3#-GF}"
        test "$#" = 3
        test ! -e "$file"
        cp "$fixture/device.hex" "$file"
        echo 'Read successfully.'
        ;;
    -F/*/write.hex)
        file="${3#-F}"
        test "$#" = 5
        test "$4" = -M
        test "$5" = -Y
        cp "$file" "$fixture/device.hex"
        echo 'Program succeeded.'
        ;;
    *) exit 91 ;;
esac
echo "$file" >> "$fixture/paths"
""")
        launch.chmod(0o700)
        other = root / "unrelated"
        other.mkdir()
        before = Path.cwd()
        wrong_dir = subprocess.run([str(launch), "-T"], cwd=other, capture_output=True)
        self.assertNotEqual(wrong_dir.returncode, 0)
        self.assertIn(b"mplab_ipe.conf", wrong_dir.stderr)
        tool = Pickit3(launch)
        self.assertEqual(tool.read(), BASE)
        target = compose_image(BASE, "2.71", "omf1", False, bench_settings("2.71"))
        self.assertTrue(matching_dumps(tool.program(target, expected_backup=BASE), target))
        self.assertEqual(before, Path.cwd())
        self.assertEqual(list(launch.parent.iterdir()), [launch])
        paths = [Path(item) for item in (etc / "paths").read_text().splitlines()]
        self.assertEqual([item.name for item in paths], ["read.hex", "read.hex", "write.hex", "read.hex"])
        self.assertEqual(len({item.parent for item in paths}), 4)
        self.assertFalse(any(item.parent.exists() for item in paths))


class ProgrammerTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory(prefix="trusted app ")))
        self.enterContext(patch("openmaxfire.programmer._ipe_config_path", return_value=folder / "ipe.json"))
        self.path = folder / ("ipecmd.exe" if os.name == "nt" else "ipecmd.sh")
        self.path.touch(mode=0o700)
        self.tool = Pickit3(str(self.path))
        self.run = self.enterContext(patch("openmaxfire.programmer.subprocess.run"))

    def fake(self, *steps, power_5v=False, evidence=False):
        self.folders = []
        self.writes = []
        steps = iter(steps)

        def call(cmd, *, cwd, stdin, stdout, stderr, timeout, check, shell):
            self.assertFalse(shell)
            self.assertFalse(check)
            self.assertEqual((stdin, stdout, stderr), (subprocess.DEVNULL, subprocess.PIPE, subprocess.STDOUT))
            self.assertGreater(timeout, 0)
            self.assertEqual(cmd[:3], [str(self.path), "-P16F877A", "-TPPK3"])
            args = cmd[3:]
            if args[0].startswith("-TS"):
                args = args[1:]
            if power_5v:
                self.assertEqual(args[0], "-W5.0")
                args = args[1:]
            image, code, output = next(steps)
            prefix = "-GF" if args[0].startswith("-GF") else "-F"
            filename = Path(args[0].removeprefix(prefix))
            self.assertEqual(filename.is_absolute(), self.path.name == "ipecmd.sh")
            target = (cwd / filename).resolve()
            self.assertNotEqual(target.parent, self.path.parent.resolve())
            self.assertNotIn(target.parent, self.folders)
            self.folders.append(target.parent)
            if self.path.name == "ipecmd.sh":
                self.assertEqual(cwd, self.path.parent.resolve())
            else:
                self.assertEqual(cwd.resolve(), target.parent)
            if prefix == "-GF":
                self.assertEqual(args, ["-GF" + str(filename)])
                self.assertEqual(target.name, "read.hex")
                self.assertEqual(list(target.parent.iterdir()), [target.parent / "request.json"] if evidence else [])
                if image is not None:
                    target.write_bytes(image)
            else:
                self.assertEqual(args, ["-F" + str(filename), "-M", "-Y"])
                self.assertEqual(target.name, "write.hex")
                self.writes.append(target.read_bytes())
            return subprocess.CompletedProcess(cmd, code, output)

        self.run.side_effect = call

    def test_socket_uses_same_power_setting_for_each_independent_call(self):
        tool = Pickit3(self.path, serial="PK3", power_5v=True)
        target = compose_image(BASE, "2.71", "omf1", False, bench_settings("2.71"))
        power = b"Programmer to target power is enabled - VDD = 5.000000 volts.\n"
        read = power + b"Read successfully."
        self.fake((BASE, 0, read), (BASE, 0, read),
                  (None, 0, power + b"Program succeeded."),
                  (target, 0, read.replace(b"5.0", b"5,0")), power_5v=True)
        backup = tool.read()
        self.assertTrue(matching_dumps(tool.program(target, expected_backup=backup), target))
        self.assertEqual(self.run.call_count, 4)
        self.assertEqual(len(self.writes), 1)
        self.assertTrue(tool.power_5v)
        self.assertFalse(self.tool.power_5v)

    def test_5v_is_explicit_and_does_not_override_voltage_or_read_errors(self):
        for invalid in ("false", None, 0, 1, 5.0):
            with self.assertRaises(ProgrammerError):
                Pickit3(self.path, power_5v=invalid)
        tool = Pickit3(self.path, power_5v=True)
        power = b"Programmer to target power is enabled - VDD = "
        for line in (b"4,500000 volts.", b"5.1 volts.", b"5.0 volts.\nRead failed",
                     b"5.0 volts.\nOvercurrent", b"5.0 volts.\nCould not detect target voltage VDD"):
            self.fake((BASE, 0, power + line + b"\nRead successfully."), power_5v=True)
            with self.subTest(line=line), self.assertRaises(ProgrammerError):
                tool.read()
        self.assertEqual(self.run.call_count, 5)

    def test_exit_seven_missing_target_voltage_does_not_retry_with_power(self):
        from openmaxfire.programmer import IpecmdFailure
        self.fake((None, 7, b"Target device was not found (could not detect target voltage VDD).\n"
                            b"Read Target Failed.\nPICkit 3 removed"))
        with self.assertRaisesRegex(IpecmdFailure, "exit 7.*No target VDD") as caught:
            self.tool.read()
        self.assertIn("could not detect target voltage VDD", caught.exception.report)
        self.run.assert_called_once()
        self.assertFalse(self.writes)

    def test_discovery_uses_only_standard_620_install_or_explicit_launcher(self):
        missing = self.path.parent / "missing" / self.path.name
        with patch.dict(os.environ, {"OPENMAXFIRE_IPECMD": "", "PATH": str(self.path.parent)}):
            with patch("openmaxfire.programmer._default_ipecmd_paths", return_value=(missing,)):
                with self.assertRaisesRegex(ProgrammerError, "Install Microchip MPLAB X IPE 6.20"):
                    find_ipecmd()
            with patch("openmaxfire.programmer._default_ipecmd_paths", return_value=(missing, self.path)):
                self.assertEqual(find_ipecmd(), self.path)
                tool = Pickit3.from_environment()
                os.environ["OPENMAXFIRE_IPECMD"] = str(missing)
                with self.assertRaisesRegex(ProgrammerError, "OPENMAXFIRE_IPECMD.*not found"):
                    Pickit3.from_environment()
                self.assertEqual(find_ipecmd(self.path), self.path)
            with patch("openmaxfire.programmer.os.access", return_value=False):
                with self.assertRaisesRegex(ProgrammerError, "not executable"):
                    find_ipecmd(self.path)
        self.run.assert_not_called()
        self.fake((BASE, 0, b"Read successfully."))
        self.assertEqual(tool.read(), BASE)

    def test_usb_access_error_does_not_look_like_missing_software(self):
        self.fake((BASE, 0, b"LIBUSB_ERROR_ACCESS\nRead successfully."))
        with self.assertRaisesRegex(ProgrammerError, "USB access"):
            self.tool.read()

    def test_exit_two_preserves_specific_output_without_hex_serial_or_retry(self):
        from openmaxfire.programmer import IpecmdFailure

        home = PurePosixPath("/home", "fixture", "mplab")
        self.fake((None, 2, b"Connecting to MPLAB PICkit 3\n1 PICkit3 S.No : ABC123456\n"
                            b"User " + str(home).encode() + b"\n:10000000112233445566\nConnection Failed.\n"
                            b"\x1b[31mError: device pack not found\x1b[0m\nOperation Failed."))
        with self.assertRaises(IpecmdFailure) as context:
            self.tool.read()
        failure = context.exception
        self.assertEqual((failure.code, failure.action), (2, "read"))
        self.assertIn("IPECMD exit 2", str(failure))
        self.assertIn("device pack not found", str(failure))
        self.assertIn("Connection Failed.", failure.report)
        for value in ("ABC123456", "fixture", "11223344", "\x1b"):
            self.assertNotIn(value, failure.report)
        self.run.assert_called_once()
        self.assertFalse(self.writes)

    def test_exit_two_cannot_be_turned_into_success_by_an_export_or_message(self):
        for output, expected in [(b"Read successfully.", "failure code"),
                                 (b"", "no diagnostic text"),
                                 (b"Programmer not found\nOperation Succeeded", "Programmer not found")]:
            self.fake((BASE, 2, output))
            with self.assertRaisesRegex(ProgrammerError, expected):
                self.tool.read()

    def test_setup_uses_pinned_vendor_packages_without_opening_them(self):
        for system, suffix in (("linux", "linux-installer.tar"), ("darwin", "osx-installer.dmg"),
                               ("win32", "windows-installer.exe"), ("other", None)):
            with self.subTest(system=system), patch("sys.platform", system), patch("platform.machine", return_value="x86_64"):
                info = pickit_dependency(self.path)
                self.assertTrue(info["found"])
                self.assertEqual(info["version"], "6.20")
                if suffix:
                    self.assertTrue(info["download_url"].startswith("https://ww1.microchip.com/"))
                    self.assertTrue(info["download_url"].endswith("/MPLABX-v6.20-" + suffix))
                else:
                    self.assertEqual(info["download_url"], "")
                self.assertTrue(info["archive_url"].startswith("https://www.microchip.com/"))
        with patch("sys.platform", "linux"), patch("platform.machine", return_value="aarch64"):
            self.assertFalse(pickit_dependency(self.path)["download_url"])
        self.run.assert_not_called()

    def test_known_newer_mplab_release_cannot_satisfy_pickit3_dependency(self):
        newer = self.path.parent / "v6.25" / "mplab_platform" / "mplab_ipe" / self.path.name
        newer.parent.mkdir(parents=True)
        newer.touch(mode=0o700)
        info = pickit_dependency(newer)
        self.assertFalse(info["found"])
        self.assertIn("6.20", info["message"])
        with self.assertRaisesRegex(ProgrammerError, "PICkit 3 support"):
            Pickit3(newer)
        self.run.assert_not_called()

    def test_config_is_explicit_and_serial_cannot_inject_options(self):
        invalid = ["", "ipecmd", "ipecmd.exe -W", str(self.path.parent), str(self.path) + ".bat"]
        for path in invalid:
            with self.subTest(path=path), self.assertRaises(ProgrammerError):
                Pickit3(path)
        for serial in ("x -W", "abc\n-E", "/tmp", ""):
            with self.subTest(serial=serial), self.assertRaises(ProgrammerError):
                Pickit3(str(self.path), serial=serial)
        self.run.assert_not_called()
        with patch.dict(os.environ, {"OPENMAXFIRE_IPECMD": str(self.path),
                                    "OPENMAXFIRE_PICKIT_SERIAL": "DEFAULT_PK3"}):
            self.fake((BASE, 0, b"Read successfully.\r\n"))
            self.assertEqual(Pickit3.from_environment().read(), BASE)
            self.assertEqual(self.run.call_args.args[0][3], "-TSDEFAULT_PK3")
            self.assertFalse(self.folders[0].exists())

    def test_private_capture_preserves_failure_and_distinct_fresh_exports(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        tool = Pickit3(self.path, evidence=directory)
        target = compose_image(BASE, "2.71", "omf11", False, bench_settings("2.71"))
        self.fake((BASE, 0, b"Read successfully."), (None, 0, b"Program Succeeded"),
                  (target, 0, b"Read successfully."), (BASE, 7, b"Target VDD missing"), evidence=True)
        self.assertEqual(tool.program(target, expected_backup=BASE), target)
        with self.assertRaises(ProgrammerError):
            tool.read()
        self.assertEqual(len(set(self.folders)), 4)
        self.assertTrue(all(d.parent == directory for d in self.folders))
        for d in self.folders:
            self.assertTrue((d / "result.json").is_file())
            self.assertNotIn("-W", (d / "request.json").read_text())
        self.assertEqual((self.folders[-1] / "raw.log").read_bytes(), b"Target VDD missing")
        self.assertEqual((self.folders[-1] / "read.hex").read_bytes(), BASE)
        self.assertTrue(matching_dumps((self.folders[1] / "write.hex").read_bytes(), target))

    def test_program_requires_backup_and_verifies_full_fresh_export(self):
        backup = altered(device=0x0E2A)
        readback = compose_image(BASE, "2.71", "omf1", False, bench_settings("2.71"))
        target = altered(readback, device=0x0E2A, padded=True)
        self.fake((BASE, 0, b"Operation Succeeded"),
                  (None, 0, b"Programming/Verify complete\nProgram Succeeded\nVerify Succeeded"),
                  (readback, 0, b"Read successfully."))
        with self.assertRaises(TypeError):
            self.tool.program(target)
        self.run.assert_not_called()
        self.assertEqual(self.tool.program(target, expected_backup=backup), readback)
        self.assertEqual(self.run.call_count, 3)
        self.assertEqual(len(self.writes), 1)
        self.assertTrue(matching_dumps(self.writes[0], target))
        canonical = parse_dump(self.writes[0])
        self.assertIsNone(canonical.device_id_word)
        self.assertEqual(canonical.intel_hex.memory[0x4201], 0)
        self.assertTrue(all(not folder.exists() for folder in self.folders))

    def test_refuse_reference_and_inconsistent_settings_before_read(self):
        raw = split_dump(BASE)[0]
        other = ConfigurationImage(raw[:3] + b"11083746" + raw[11:]).with_checksum().raw
        for image in (ARCHIVE, altered(ARCHIVE, padded=True), demo_image("2.06"),
                      altered(toggle=(0x42fe,)), replace_settings(BASE, other),
                      replace_settings(BASE, bench_settings("2.71"))):
            with self.assertRaises(ProgrammerError):
                self.tool.program(image, expected_backup=BASE)
        self.run.assert_not_called()

    def test_no_unrecognized_app_or_virtual_patch_via_programmer(self):
        lab = compose_image(BASE, "2.71", "omf1", True, template("2.71"), simulated=True)
        for image in (altered(toggle=(0x2A,)), lab):
            with self.assertRaisesRegex(ProgrammerError, "verified stock"):
                self.tool.program(image, expected_backup=BASE)
        self.run.assert_not_called()

    def test_no_program_with_missing_stale_or_protected_backup(self):
        for bad in (b"", b":00000001FF\n", altered(remove=(0x4222, 0x4223)),
                    altered(device=0x1234), altered(toggle=(0x400F,))):
            with self.subTest(length=len(bad)), self.assertRaises(ProgrammerError):
                self.tool.program(BASE, expected_backup=bad)
        for bad in (altered(toggle=(0x400E,)), altered(toggle=(0x4004,)),
                    altered(toggle=(0x400F,)), altered(remove=(0, 1))):
            with self.assertRaises(ProgrammerError):
                self.tool.program(bad, expected_backup=BASE)
        self.run.assert_not_called()
        self.fake((altered(toggle=(0x41,)), 0, b"Operation succeeded"))
        with self.assertRaisesRegex(ProgrammerError, "no longer matches"):
            self.tool.program(BASE, expected_backup=BASE)
        self.assertEqual(self.writes, [])

    def test_optional_device_id_must_agree_across_live_reads(self):
        before = altered(device=0x0E20)
        other = altered(device=0x0E21)
        self.fake((before, 0, b"Operation Succeeded"))
        with self.assertRaises(ProgrammerError):
            self.tool.program(other, expected_backup=BASE)
        self.assertEqual(self.writes, [])
        self.fake((before, 0, b"Operation Succeeded"), (None, 0, b"Program Succeeded"),
                  (other, 0, b"Read Successfully."))
        with self.assertRaisesRegex(ProgrammerError, "readback differs"):
            self.tool.program(BASE, expected_backup=BASE)

    def test_tool_status_cannot_substitute_for_a_successful_read(self):
        for step in ((BASE, 1, b"Operation Succeeded"),
                     (BASE, 0, b"Connection Failed.\nOperation Succeeded"),
                     (BASE, 0, b"Invalid Device ID\nRead successfully."),
                     (BASE, 0, b"Programmer to target power is enabled\nRead successfully."),
                     (BASE, 0, b""), (None, 0, b"Operation Succeeded"),
                     (altered(toggle=(0x400F,)), 0, b"Read successfully.")):
            self.fake(step)
            with self.assertRaises(ProgrammerError):
                self.tool.read()
        for failure in (subprocess.TimeoutExpired("ipecmd", 180), OSError("failed")):
            self.run.side_effect = failure
            with self.assertRaises(ProgrammerError):
                self.tool.read()

    def test_ambiguous_program_result_stops_without_automatic_retry(self):
        for result in (b"Operation Succeeded", b"Verify failed\nProgram Succeeded",
                       b"Invalid option\nProgram Succeeded", b""):
            self.fake((BASE, 0, b"Operation Succeeded"), (None, 0, result))
            with self.assertRaisesRegex(ProgrammerError, "incomplete"):
                self.tool.program(BASE, expected_backup=BASE)
            self.assertEqual(len(self.writes), 1)
            self.assertEqual(len(self.folders), 2)

    def test_readback_detects_all_sections_and_preserves_original_backup(self):
        for offset in (0, 0x3FFE, 0x4000, 0x400E, 0x43FE):
            different = altered(toggle=(offset,))
            self.assertFalse(matching_dumps(BASE, different))
            self.fake((BASE, 0, b"Operation Succeeded"), (None, 0, b"Program Succeeded"),
                      (different, 0, b"Read Successfully."))
            with self.subTest(offset=offset), self.assertRaisesRegex(ProgrammerError, "readback differs"):
                self.tool.program(BASE, expected_backup=BASE)
            self.assertEqual(len(self.writes), 1)
        self.assertFalse(matching_dumps(altered(device=0x0E20), altered(device=0x0E21)))
