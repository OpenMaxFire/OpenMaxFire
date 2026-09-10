import contextlib
import io
import json
import runpy
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/offline_flash_test.py"
FW270 = ROOT / "reverse-engineering/firmware/2.70/extracted/Bixby_0270_070206.hex"


def block_physical_serial():
    module = ModuleType("serial")
    module.EIGHTBITS = 8
    module.PARITY_NONE = "N"
    module.STOPBITS_ONE = 1
    module.Serial = mock.Mock(side_effect=AssertionError("physical serial"))
    return mock.patch.dict("sys.modules", {"serial": module})


class OfflineFlashToolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = runpy.run_path(str(TOOL))

    def test_full_transfer_and_rehearsal_never_open_serial(self):
        with block_physical_serial():
            report = self.module["run_simulation"](FW270, "fw206-format05")
        self.assertTrue(report["successful"])
        self.assertEqual(report["execution_mode"], "in_process_simulation_only")
        self.assertFalse(report["physical_programming_performed"])
        self.assertFalse(report["reset_time_loader_entry_tested"])
        self.assertTrue(report["rehearsal_exact_exchange_and_memory_unchanged"])
        self.assertEqual(report["rehearsal"]["program_blocks_sent"], 0)
        self.assertEqual(report["full_transfer"]["blocks_completed"], 481)
        self.assertTrue(
            report["whole_image_model_verification"]["memory_verified"]
        )

    def test_rehearsal_only_cannot_reach_full_executor(self):
        function = self.module["run_simulation"]
        with mock.patch.dict(
            function.__globals__,
            execute_live_loader_plan=mock.Mock(side_effect=AssertionError("full transfer")),
            qualify_flash_preparation=mock.Mock(side_effect=AssertionError("image transfer")),
        ):
            with block_physical_serial():
                report = function(FW270, "fw206-format05", rehearsal_only=True)
        self.assertTrue(report["successful"])
        self.assertIsNone(report["full_transfer"])

    def test_failed_rehearsal_blocks_full_transfer(self):
        function = self.module["run_simulation"]
        failed = mock.Mock(successful=False)
        failed.to_dict.return_value = {"successful": False}
        with mock.patch.dict(
            function.__globals__,
            execute_loader_rehearsal=mock.Mock(return_value=failed),
            execute_live_loader_plan=mock.Mock(side_effect=AssertionError("full transfer")),
            qualify_flash_preparation=mock.Mock(side_effect=AssertionError("image transfer")),
        ):
            report = function(FW270, "fw206-format05")
        self.assertFalse(report["successful"])
        self.assertIsNone(report["full_transfer"])

    def test_cli_rejects_physical_port_argument(self):
        with block_physical_serial():
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as raised:
                    self.module["main"]([
                        str(FW270), "--current-profile", "fw206-format05",
                        "--port", "/dev/ttyUSB0",
                    ])
        self.assertEqual(raised.exception.code, 2)

    def test_unknown_image_fails_without_serial_access(self):
        with tempfile.TemporaryDirectory() as directory:
            with block_physical_serial():
                with contextlib.redirect_stderr(io.StringIO()):
                    result = self.module["main"]([
                        str(Path(directory) / "missing.hex"),
                        "--current-profile", "fw206-format05",
                    ])
        self.assertEqual(result, 1)

    def test_same_version_is_rejected_with_a_clean_error(self):
        error = io.StringIO()
        with block_physical_serial():
            with contextlib.redirect_stderr(error):
                result = self.module["main"]([
                    str(FW270), "--current-profile", "fw270-format07",
                ])
        self.assertEqual(result, 1)
        self.assertIn("same-version", error.getvalue())
        self.assertNotIn("Traceback", error.getvalue())

    def test_report_is_saved_with_explicit_simulation_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            report_path = Path(directory) / "simulation.json"
            args = [
                str(FW270), "--current-profile", "fw206-format05",
                "--rehearsal-only", "--output", str(report_path),
            ]
            with contextlib.redirect_stdout(io.StringIO()):
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(self.module["main"](args), 0)
                    original = report_path.read_bytes()
                    self.assertEqual(self.module["main"](args), 1)
            self.assertEqual(report_path.read_bytes(), original)
            self.assertFalse(json.loads(original)["physical_serial_opened"])


if __name__ == "__main__":
    unittest.main()
