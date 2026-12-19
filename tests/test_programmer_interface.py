"""The alternate programmer is an in-memory test double, with no USB or IPE."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from openmaxfire import service_images as images
from openmaxfire.app.workspace import Workspace
from openmaxfire.configuration import ConfigurationImage
from openmaxfire.programmer import IpecmdFailure, matching_dumps


class MemoryProgrammer:
    def __init__(self, *, power_5v=False):
        self.power_5v = power_5v
        self.reads = self.writes = 0
        settings = images.template("2.02")
        settings = ConfigurationImage(settings[:3]+b"90128754"+settings[11:19]+
                                      b"Bixby Model 115\0"+settings[35:]).with_checksum().raw
        self.image = images.replace_settings(images.demo_image("2.02"), settings)

    def read(self):
        self.reads += 1
        return self.image

    def program(self, image, *, expected_backup):
        if not matching_dumps(self.read(), expected_backup):
            raise ValueError("Source mismatch")
        self.writes += 1
        self.image = image
        return self.read()


class InterfaceTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("openmaxfire.programmer.find_ipecmd", side_effect=AssertionError))
        self.enterContext(patch("openmaxfire.app.workspace.list_serial_ports", side_effect=AssertionError))
        self.device = MemoryProgrammer()
        self.app = self.enterContext(Workspace(self.folder, programmer_factory=lambda **kw: self.device))

    def test_local_adapter_requires_fresh_backup_and_full_verification(self):
        self.assertEqual(self.device.reads, 0)
        self.app.run("service-open", mode="pickit", ack=True)
        original = self.device.image
        before = self.app.run("service-backup")
        plan = self.app.run("service-plan", operation="bootloader", route="j5", loader="omf11")["plan"]
        self.assertTrue(plan["allowed"])
        result = self.app.run("service-flash", ack=True, token=plan["token"], confirm=plan["confirm"])
        self.assertTrue(result["result"]["independent_readback_verified"])
        self.assertEqual((self.device.reads, self.device.writes), (4, 1))
        self.assertEqual(images.logical_application(self.device.image), images.logical_application(original))
        self.assertEqual((Path(before["backup_path"])/"controller.hex").read_bytes(), original)

    def test_generic_readback_checks_device_revision_and_saves_mismatch(self):
        def revision(data, word):
            return images._encode({**images.parse_dump(data).intel_hex.words, 0x2006: word})

        self.device.image = revision(self.device.image, 0x0E28)
        self.app.run("service-open", mode="pickit", ack=True)
        folder = Path(self.app.run("service-backup")["backup_path"])
        plan = self.app.run("service-plan", operation="firmware", route="j5", version="2.02")["plan"]
        def wrong_revision(image, *, expected_backup):
            return revision(image, 0x0E24)

        with patch.object(self.device, "program", side_effect=wrong_revision), self.assertRaisesRegex(OSError, "readback"):
            self.app.run("service-flash", ack=True, token=plan["token"], confirm=plan["confirm"])
        self.assertTrue(list(folder.glob("unverified-*.json")))
        self.assertFalse(list(folder.glob("result-*.json")))
        self.assertEqual(images.parse_dump(next(folder.glob("observed-*.hex")).read_bytes()).device_id_word, 0x0E24)
        self.assertIsNone(images.parse_dump(next(folder.glob("planned-*.hex")).read_bytes()).device_id_word)

    def test_backend_is_not_an_api_parameter_or_power_override(self):
        with self.assertRaises(ValueError):
            self.app.run("service-open", mode="pickit", ack=True, programmer_factory="untrusted")
        self.device.power_5v = True
        with self.assertRaisesRegex(PermissionError, "power mode"):
            self.app.run("service-open", mode="pickit", ack=True)
        self.assertEqual(self.device.reads, 0)

    def test_diagnostics_do_not_infer_missing_voltage_from_exit_seven(self):
        for text, category in (("Read failed.", "tool"), ("LIBUSB_ERROR_ACCESS", "usb-access"),
                               ("target VDD is missing", "missing-vdd")):
            failure = IpecmdFailure("read", 7, text, None)
            with patch.object(self.device, "read", side_effect=failure), self.assertRaises(IpecmdFailure):
                self.app.run("service-open", mode="pickit", ack=True)
            log = json.loads((self.folder/"logs/activity.jsonl").read_text().splitlines()[-1])
            self.assertEqual(log["ipecmd_category"], category)
            self.assertNotIn(text, str(log))
