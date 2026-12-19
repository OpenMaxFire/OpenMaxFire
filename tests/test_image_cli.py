"""Console image tools use regular files and the same offline API as both GUIs."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from openmaxfire.app.cli import main
from openmaxfire.service_images import compose_loader, demo_image, parse_dump


class ImageCommands(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.work = self.root / "Private files"
        self.source = self.root / "before.hex"
        self.source.write_bytes(compose_loader(demo_image("2.02"), "omf1", simulated=True))
        self.options = (self.source, "--operation", "bootloader", "--loader", "omf11", "--fixture")
        for name in ("programmer.find_ipecmd", "app.workspace.list_serial_ports", "app.workspace.SerialTransport",
                     "app.workspace.Workspace._connect", "app.service.Pickit3", "app.service.SerialTransport"):
            self.enterContext(patch("openmaxfire." + name, side_effect=AssertionError))

    def invoke(self, *args, expect=0, flags=()):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = main(["--directory", str(self.work), *flags, "image", *map(str, args)])
        self.assertEqual(status, expect, (out.getvalue(), err.getvalue()))
        return out.getvalue() or err.getvalue()

    def result(self, *args, **kwargs):
        return json.loads(self.invoke(*args, "--json", **kwargs))

    def test_preserve_original_crlf_and_unknown(self):
        original = b"unknown image\r\n:1000\r\n"
        self.source.write_bytes(original)
        report = self.result("preserve", self.source)
        self.assertEqual(Path(report["path"]).read_bytes(), original)
        self.assertEqual(report["sha256"], sha256(original).hexdigest())
        self.assertEqual(report["source"]["kind"], "unknown")
        self.assertIn("Blocked", self.invoke("inspect", self.source))

    def test_partial_loader_and_damaged_readback_cannot_pass(self):
        loader = Path(__file__).resolve().parents[1] / "firmware" / "openmaxfire" / "bootloader.hex"
        self.assertEqual(self.result("inspect", loader)["source"]["kind"], "partial")
        bad = self.root / "truncated.hex"
        bad.write_bytes(self.source.read_bytes()[:-20])
        for path in (loader, bad):
            with self.subTest(name=path.name):
                self.assertIn("error", self.result("preview", path, *self.options[1:], expect=1))
                self.assertIn("error", self.result("compare", self.source, path, "--fixture", expect=1))

    def test_preview_export_reopen_compare_restore(self):
        source = self.source.read_bytes()
        plan = self.result("preview", *self.options)
        self.assertEqual(plan["target"]["loader"], "omf11")
        output = self.root / "new folder" / "fixture.hex.offline"
        export = ("export", *self.options, "--preview-id", plan["preview_id"], "-o", output)
        result = self.result(*export)
        self.assertNotIn("hex", result)
        self.assertFalse(result["hardware_verified"])
        self.assertEqual(Path(result["path"]).read_bytes(), output.read_bytes())
        self.assertEqual(result["sha256"], sha256(output.read_bytes()).hexdigest())
        if os.name == "posix":
            self.assertEqual(output.stat().st_mode & 0o077, 0)
        self.assertIn("already exists", self.invoke(*export, expect=1))
        info = self.invoke("inspect", output, "--fixture")
        for label in ("Offline fixture", "OMF-BL v1.1", "8,192", "2.02", "Valid checksum", result["sha256"]):
            self.assertIn(label, info)
        # A distinct copy exercises comparison mechanics only.
        match = self.result("compare", output, result["path"], "--fixture")
        self.assertTrue(match["matches"])
        self.assertFalse(match["hardware_verified"])
        diff = self.result("compare", output, self.source, "--fixture", expect=1)
        self.assertFalse(diff["matches"])
        self.assertGreater(diff["changes"]["resident"]["changed"], 0)
        restore = (output, "--operation", "restore", "--restore", self.source, "--fixture")
        preview = self.result("preview", *restore)
        restored = self.result("export", *restore, "--preview-id", preview["preview_id"])
        self.assertEqual(parse_dump(Path(restored["path"]).read_bytes()).intel_hex.words,
                         parse_dump(source).intel_hex.words)
        self.assertEqual(source, self.source.read_bytes())

    def test_wrong_target_stale_preview_and_fixture_rejection(self):
        self.assertIn("fixture", self.invoke("preview", *self.options[:-1], expect=1))
        plan = self.result("preview", *self.options)
        changed = (self.source, "--fixture", "--operation", "both", "--loader", "stock", "--version", "2.06")
        output = self.root / "tempting.hex"
        export = ("export", *changed, "--preview-id", plan["preview_id"])
        self.assertIn(".offline", self.invoke(*export, "-o", output, expect=1))
        self.assertIn("Preview", self.invoke(*export, expect=1))
        self.assertFalse(output.exists())
        self.assertFalse(list(self.work.rglob("fixture.hex.offline")))
        self.assertIn("migration", self.invoke("preview", *changed, "--no-migrate", expect=1))
        text = self.invoke("preview", *changed)
        for field in ("Preview ID", "Retained", "Reset", "resident", "startup", "eeprom", "Stock", "2.06"):
            self.assertIn(field, text)
        self.assertEqual(self.result("preview", self.source, "--fixture", "--operation", "firmware",
                                     "--version", "2.70")["target"]["loader"], "omf1")

    def test_same_input_and_aliases_refused(self):
        alias = self.root / "same.hex"
        alias.hardlink_to(self.source)
        for second in (self.source, alias):
            self.assertIn("separate readback", self.invoke("compare", self.source, second, "--fixture", expect=1))
        self.assertFalse(self.work.exists())

    def test_source_changed_after_preview_and_output_alias(self):
        plan = self.result("preview", *self.options)
        args = ("export", *self.options, "--preview-id", plan["preview_id"])
        original = self.source.read_bytes()
        self.assertIn("already exists", self.invoke(*args, "-o", self.source, expect=1))
        self.assertEqual(self.source.read_bytes(), original)
        crlf = b"\r\n".join(original.splitlines()) + b"\r\n"
        changed = crlf if crlf != original else crlf.replace(b"\r\n", b"\n")
        self.source.write_bytes(changed)
        self.assertIn("Preview", self.result(*args, expect=1)["error"])
        self.assertEqual(self.result("inspect", self.source)["sha256"], sha256(changed).hexdigest())

    def test_migration_displays_before_after_and_older_report_fallback(self):
        args = ("preview", self.source, "--fixture", "--operation", "firmware", "--version", "2.70")
        plan = self.result(*args)
        migration = plan["migration"]
        name = migration["reset"][0]
        migration["values"] = {"reset": [{"field": name, "before": None, "after": 0}]}
        with patch("openmaxfire.app.workspace.Workspace.run", return_value=plan):
            output = self.invoke(*args)
        self.assertIn(name, output)
        self.assertIn("— → 0", output)
        self.assertIn(migration["retained"][0], output)

    def test_desktop_and_connection_flags(self):
        launch = Mock()
        with patch.dict(sys.modules, {"openmaxfire.app.desktop": SimpleNamespace(launch_image_builder=launch)}):
            self.invoke("desktop")
        launch.assert_called_once()
        app, = launch.call_args.args
        self.assertFalse(app._auto)
        self.assertIsNone(app.session)
        for flags in (("--port", "COM9", "--ack-live"), ("--profile", "2.06"), ("--simulate",)):
            self.assertIn("files only", self.invoke("inspect", self.source, flags=flags, expect=2))
