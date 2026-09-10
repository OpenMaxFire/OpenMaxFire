import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from openmaxfire.cli import main


class CliFlashSafetyLockTests(unittest.TestCase):
    def test_physical_invocation_is_rejected_before_image_or_serial_access(self):
        error = io.StringIO()
        with mock.patch("openmaxfire.cli.FirmwareImage.load", side_effect=AssertionError):
            with mock.patch("openmaxfire.cli.SerialTransport", side_effect=AssertionError):
                with contextlib.redirect_stderr(error):
                    result = main(["flash", "not-opened.hex"])
        self.assertEqual(result, 4)
        self.assertIn("Refusing generic physical loader traffic", error.getvalue())
        self.assertIn("loader-rehearsal", error.getvalue())

    def test_plan_only_remains_reachable_without_serial_access(self):
        image = object()
        with mock.patch("openmaxfire.cli.FirmwareImage.load", return_value=image):
            with mock.patch("openmaxfire.cli._run_flash_plan", return_value=0) as run_plan:
                with mock.patch("openmaxfire.cli.SerialTransport", side_effect=AssertionError):
                    result = main(
                        [
                            "flash",
                            "authenticated.hex",
                            "--plan-only",
                            "--current-profile",
                            "fw202-format04",
                        ]
                    )
        self.assertEqual(result, 0)
        run_plan.assert_called_once_with(mock.ANY, image)

    def test_retired_physical_options_are_absent_from_help(self):
        output = io.StringIO()
        with self.assertRaises(SystemExit) as raised:
            with contextlib.redirect_stdout(output):
                main(["flash", "--help"])
        self.assertEqual(raised.exception.code, 0)
        help_text = output.getvalue()
        normalized_help = " ".join(help_text.split())
        self.assertIn("generic command has no physical mode", normalized_help)
        self.assertIn("loader-rehearsal and bench-flash", normalized_help)
        for retired in (
            "--session-dir",
            "--recover-from-session",
            "--rehearsal-only",
            "--hold-tx-break-during-power-off",
            "--confirm-actuator-loads-unplugged",
        ):
            with self.subTest(retired=retired):
                self.assertNotIn(retired, help_text)

    def test_manual_rehearsal_missing_interlocks_fails_before_serial_open(self):
        root = Path(__file__).resolve().parents[1]
        image = (
            root
            / "reverse-engineering/firmware/2.06/extracted/"
            "Bixby_02060021_Downloader.hex"
        )
        error = io.StringIO()
        with tempfile.TemporaryDirectory() as directory:
            session = Path(directory) / "rehearsal"
            with contextlib.redirect_stderr(error):
                result = main(
                    [
                        "--port",
                        "COM7",
                        "--baud",
                        "9600",
                        "loader-rehearsal",
                        str(image),
                        "--session-dir",
                        str(session),
                        "--cable-id",
                        "P0-001",
                        "--j3-pin3-voltage",
                        "4.95",
                    ]
                )
            self.assertFalse(session.exists())
        self.assertEqual(result, 4)
        self.assertIn("safety prerequisites are not satisfied", error.getvalue())


if __name__ == "__main__":
    unittest.main()
