import contextlib
import io
import runpy
import unittest
from pathlib import Path
from unittest import mock


TOOL = Path(__file__).resolve().parents[1] / "tools/manual_rts_reset.py"


class ManualRtsResetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = runpy.run_path(str(TOOL))

    def device(self):
        device = mock.Mock(is_open=False)
        device.open.side_effect = lambda: setattr(device, "is_open", True)
        device.close.side_effect = lambda: setattr(device, "is_open", False)
        return device

    def test_timing_and_cleanup_use_only_a_fake_serial_device(self):
        device = self.device()
        output = io.StringIO()
        with mock.patch("serial.Serial", return_value=device) as constructor:
            with mock.patch("time.sleep") as sleep:
                with contextlib.redirect_stdout(output):
                    self.module["main"]()
        self.assertIsNone(constructor.call_args.kwargs["port"])
        self.assertEqual(sleep.call_args_list, [mock.call(5), mock.call(0.100), mock.call(15)])
        self.assertIs(device.rts, False)
        self.assertIs(device.dtr, False)
        self.assertIs(device.is_open, False)
        device.open.assert_called_once_with()
        device.close.assert_called_once_with()
        device.write.assert_not_called()
        for marker in ("OPENING PORT", "PULSE START", "PULSE RELEASED", "PORT CLOSED"):
            self.assertIn(marker, output.getvalue())

    def test_interruption_during_pulse_requests_release_and_closes(self):
        device = self.device()
        with mock.patch("serial.Serial", return_value=device):
            with mock.patch("time.sleep", side_effect=[None, KeyboardInterrupt]):
                with contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaises(KeyboardInterrupt):
                        self.module["main"]()
        self.assertIs(device.rts, False)
        self.assertIs(device.is_open, False)
        device.close.assert_called_once_with()
        device.write.assert_not_called()


if __name__ == "__main__":
    unittest.main()
