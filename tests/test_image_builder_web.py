"""Exercise the offline image page's JSON contract on the loopback bridge."""
from http.client import HTTPConnection
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from openmaxfire import service_images
from openmaxfire.app.web import create_server
from openmaxfire.app.workspace import Workspace


class BrowserImageTests(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.directory = directory
        self.probes = [
            self.enterContext(patch(target, side_effect=AssertionError("offline only")))
            for target in (
                "openmaxfire.app.workspace.list_serial_ports",
                "openmaxfire.app.workspace.SerialTransport",
                "openmaxfire.app.service.Pickit3",
                "openmaxfire.app.service.SerialTransport",
                "openmaxfire.app.workspace.pickit_dependency",
            )
        ]
        app = self.enterContext(Workspace(directory))
        self.server = self.enterContext(create_server(app))
        thread = threading.Thread(target=self.server.serve_forever, args=(0.01,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def tearDown(self):
        for probe in self.probes:
            probe.assert_not_called()

    def request(self, action=None, *, path="/api", status=200, **params):
        connection = HTTPConnection(*self.server.server_address, timeout=5)
        try:
            if action:
                connection.request("POST", path, json.dumps(dict(action=action, params=params)),
                                   {"Content-Type": "application/json", "X-OpenMaxFire": self.server.token})
            else:
                connection.request("GET", path)
            result = connection.getresponse()
            data = result.read()
            self.assertEqual(result.status, status)
            self.assertEqual(result.getheader("Cache-Control"), "no-store")
            if not action:
                return data
            return json.loads(data)["data" if status == 200 else "error"]
        finally:
            connection.close()

    def test_disconnected_export_and_compare(self):
        self.assertIn(b"builder.css", self.request(path="/"))
        self.assertIn(b"builder.js", self.request(path="/app.js"))
        self.assertIn(b"image-preview", self.request(path="/builder.js"))
        self.assertTrue(self.request(path="/builder.css"))
        session = self.request("info")["connection"]
        self.assertFalse(session["connected"] or session["auto_connect"])
        source = service_images.compose_loader(
            service_images.demo_image("2.02"), "omf1", simulated=True
        ).decode("ascii")
        args = dict(source=source, expected_session_id=session["session_id"])
        self.assertTrue(self.request("image-inspect", **args)["source"]["fixture"])
        target = dict(**args, operation="bootloader", loader="omf11")
        self.request("image-preview", status=400, **target)
        plan = self.request("image-preview", fixture=True, **target)
        self.assertEqual(plan["changes"]["eeprom"]["changed"], 0)
        self.assertGreater(plan["changes"]["resident"]["changed"], 0)
        opts = dict(**target, preview_id=plan["preview_id"], fixture=True)
        self.request("image-export", status=400, **{**opts, "loader": "stock"})
        self.request("image-export", status=400, **opts, path_override="other.hex")
        result = self.request("image-export", **opts)
        exported = Path(result["path"])
        self.assertTrue(exported.is_relative_to(self.directory / "images"))
        self.assertEqual(exported.suffix, ".offline")
        self.assertEqual(result["hex"].encode("ascii"), exported.read_bytes())
        check = dict(source=result["hex"], fixture=True)
        self.assertFalse(self.request("image-compare", **check, readback=source)["matches"])
        compared = self.request("image-compare", **check, readback=exported.read_text())
        self.assertTrue(compared["matches"])
        self.assertFalse(compared["hardware_verified"])
        self.assertEqual(compared["program_words_compared"], 8192)
        self.assertEqual(compared["connection"], session)

    def test_unknown_file_can_be_kept_but_never_exported(self):
        source = ":020000000000FE\r\n:00000001FF\r\n"
        result = self.request("image-preserve", source=source)
        self.assertEqual(result["source"]["kind"], "partial")
        self.assertEqual(Path(result["path"]).read_bytes(), source.encode("ascii"))
        self.request("image-preview", source=source, operation="firmware", version="2.06",
                     fixture=True, status=400)
        self.assertFalse(list(self.directory.rglob("target.hex")))
