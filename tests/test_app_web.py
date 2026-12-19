"""Exercise the local browser bridge over real loopback sockets."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from http.client import HTTPConnection
from io import StringIO
import json
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from openmaxfire.app import web
from openmaxfire.app.workspace import Workspace
from openmaxfire.compatibility import FIRMWARE_ISSUE_URL


class BrowserBridgeTests(unittest.TestCase):
    def setUp(self):
        self.app = Mock(spec=["run"])
        self.app.run.return_value = {"reading": 123}
        self.server = self.enterContext(web.create_server(self.app))
        worker = threading.Thread(target=self.server.serve_forever, args=(0.01,))
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(self.server.shutdown)
        self.headers = {
            "Content-Type": "application/json; charset=utf-8",
            "X-OpenMaxFire": self.server.token,
        }

    def request(self, path="/api", *, method="POST", body=b'{"action":"read"}', headers=None):
        connection = HTTPConnection(*self.server.server_address, timeout=3)
        try:
            if headers is None:
                headers = self.headers if method == "POST" else {}
            connection.request(method, path, body if method == "POST" else None, headers)
            response = connection.getresponse()
            self.assertIsNone(response.getheader("Access-Control-Allow-Origin"))
            self.assertIsNone(response.getheader("Set-Cookie"))
            return response.status, response.headers, response.read()
        finally:
            connection.close()

    def test_loopback_and_per_launch_token(self):
        self.assertEqual(self.server.server_address, ("127.0.0.1", self.server.server_port))
        self.assertEqual(self.server.url, f"http://127.0.0.1:{self.server.server_port}/#{self.server.token}")
        self.assertRegex(self.server.token, r"^[a-zA-Z0-9_-]{40,}$")
        with web.create_server(self.app) as second:
            self.assertNotEqual(second.token, self.server.token)
            self.assertEqual(self.request(headers={**self.headers, "X-OpenMaxFire": second.token})[0], 403)
        for port in (True, -1, 65536, "localhost"):
            with self.assertRaises(ValueError):
                web.create_server(self.app, port)
        self.app.run.assert_not_called()

    def test_packaged_app_has_all_local_assets(self):
        for name in (
            "index.html", "app.js", "monitor.js", "ui.js", "chart.js", "checkout.js",
            "quick.js", "help.js", "instruments.js", "instruments.css", "controls.css",
            "settings.js", "logs.js", "service.js", "service.css", "app.css", "settings.css", "checkout.css", "logs.css",
            "Inter.woff2", "stove.svg", "mark.svg",
        ):
            with self.subTest(name=name):
                status, _, content = self.request("/" + name, method="GET")
                self.assertEqual(status, 200)
                self.assertTrue(content)
                if name == "index.html":
                    self.assertIn(b'OpenMaxFire', content)
                elif name == "instruments.js":
                    self.assertIn(b"Check firmware patch", content)
                    self.assertIn(b"api('check-patch')", content)
                elif name == "help.js":
                    self.assertIn(b"bricked controller, fire", content)
                    self.assertIn(b"mailto:contact@openmaxfire.com", content)
                    self.assertIn(FIRMWARE_ISSUE_URL.encode(), content)
                    self.assertIn(b'target="_blank" rel="noopener noreferrer"', content)
                elif name == "Inter.woff2":
                    self.assertEqual(content[:4], b'wOF2')

    def test_static_resources_are_scoped_and_do_not_disclose_token(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        root = base / "static"
        (root / "fonts").mkdir(parents=True)
        self.enterContext(patch.object(web, "_STATIC", root))
        files = {
            "index.html": "text/html", "app.js": "text/javascript",
            "app.css": "text/css", "sub.mjs": "text/javascript",
            "logo.svg": "image/svg+xml", "fonts/digits.woff2": "font/woff2",
        }
        for name, expected in files.items():
            (root / name).write_bytes(b"asset")
            status, headers, body = self.request("/" + name, method="GET")
            self.assertEqual((status, headers.get_content_type(), body), (200, expected, b"asset"))
        status, headers, body = self.request("/", method="GET")
        self.assertEqual((status, body), (200, b"asset"))
        self.assertNotIn(self.server.token, str(headers))
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["Referrer-Policy"], "no-referrer")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        for rule in ("default-src 'none'", "script-src 'self'", "connect-src 'self'",
                     "frame-ancestors 'none'", "font-src 'self'"):
            self.assertIn(rule, headers["Content-Security-Policy"].split("; "))
        self.assertEqual(self.request("/", method="HEAD")[2], b"")

        (base / "private.js").write_bytes(b"private")
        (root / "secret.json").write_bytes(b"private")
        for path in ("/../private.js", "/%2e%2e/private.js", "/..\\private.js", "/secret.json",
                     "/fonts/", "/.hidden.js", "/index.html?test", "/api", "/missing.js"):
            with self.subTest(path=path):
                self.assertEqual(self.request(path, method="GET")[0], 404)
        try:
            (root / "link.js").symlink_to(base / "private.js")
        except OSError:  # Creating symlinks may require privileges on Windows.
            pass
        else:
            self.assertEqual(self.request("/link.js", method="GET")[0], 404)
        self.app.run.assert_not_called()

    def test_bundled_entry_page_and_dependencies(self):
        status, _, body = self.request("/", method="GET")
        self.assertEqual(status, 200)
        self.assertIn(b"OpenMaxFire", body)
        self.assertNotIn(self.server.token.encode(), body)
        self.assertIn(b"app.js", body)
        self.assertIn(b"app.css", body)
        for name in ("mark.svg", "Inter.woff2"):
            with self.subTest(name=name):
                status, _, content = self.request("/" + name, method="GET")
                self.assertEqual(status, 200)
                self.assertTrue(content)
        self.app.run.assert_not_called()

    def test_only_run_receives_validated_request(self):
        text = '{"value":1}\n' * 100_000
        payload = {"action": "replay", "params": {"content": text, "label": "°F"}}
        status, headers, body = self.request(
            body=json.dumps(payload, ensure_ascii=False).encode(),
            headers={**self.headers, "Origin": self.server.origin},
        )
        self.assertEqual((status, headers.get_content_type()), (200, "application/json"))
        self.assertEqual(json.loads(body), {"ok": True, "data": {"reading": 123}})
        self.app.run.assert_called_once_with("replay", content=text, label="°F")
        self.assertEqual(self.request()[0], 200)
        self.app.run.assert_called_with("read")

    def test_workspace_guards_survive_http_dispatch(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server.app = self.enterContext(Workspace(root, simulate=True))
        serial = self.enterContext(patch("openmaxfire.app.workspace.SerialTransport"))
        ports = self.enterContext(patch("openmaxfire.app.workspace.list_serial_ports"))
        status, _, body = self.request(body=b'{"action":"info"}')
        self.assertEqual(status, 200)
        connection = json.loads(body)["data"]["connection"]
        self.assertTrue(connection["simulated"])
        status, _, body = self.request(body=b'{"action":"check-patch"}')
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["data"]["status"], "absent")
        for action, params in (
            ("connect", {"port": "dummy", "ack_live": False}),
            ("check-patch", {"apply": True}),
            ("control", {"expected_session_id": "obsolete", "command": "up", "apply": True}),
            ("replay", {"path": "capture.jsonl"}),
            ("backup", {"path": "backup.json"}),
        ):
            with self.subTest(action=action):
                raw = json.dumps({"action": action, "params": params}).encode()
                status, _, body = self.request(body=raw)
                self.assertEqual(status, 400)
                self.assertFalse(json.loads(body)["ok"])
        ports.assert_not_called()
        serial.assert_not_called()
        self.assertEqual(list(root.iterdir()), [root / "logs"])

    def test_service_preview_and_backup_lock_on_the_loopback_bridge(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server.app = self.enterContext(Workspace(root, simulate=True))

        def invoke(action, expected=200, **params):
            raw = json.dumps({"action": action, "params": params}).encode()
            status, _, body = self.request(body=raw)
            self.assertEqual(status, expected, body[:300])
            return json.loads(body).get("data")

        state = invoke("service-info")
        self.assertEqual(state["mode"], "sim")
        self.assertFalse(state["can_flash"])
        target = dict(version="2.71", loader="omf1", patch=True, route="j5")
        invoke("service-plan", 400, **target)
        self.assertFalse(invoke("service-backup", kind="settings")["can_flash"])
        self.assertTrue(invoke("service-backup")["can_flash"])
        preview = invoke("service-plan", **target)["plan"]
        self.assertEqual(preview["migration"]["target_format"], 7)
        confirmation = dict(token=preview["token"], ack=True, confirm=preview["confirm"])
        invoke("service-flash", 400, **{**confirmation, "confirm": "wrong"})
        invoke("service-flash", 400, **confirmation)
        second = invoke("service-plan", **target)["plan"]
        self.assertNotEqual(preview["token"], second["token"])
        confirmation = dict(token=second["token"], ack=True, confirm=second["confirm"])
        written = invoke("service-flash", **confirmation)
        self.assertFalse(written["can_flash"])
        self.assertEqual((written["version"], written["patch"], written["loader"]), ("2.71", 1, "omf1"))
        invoke("service-flash", 400, **confirmation)
        limited = invoke("service-open", mode="unknown", ack=True)
        self.assertTrue(limited["connection"]["restricted"])
        self.assertTrue(limited["unsupported"])
        invoke("status", 400)
        invoke("service-enter", 400)
        self.assertFalse(limited["can_flash"])
        self.assertTrue(invoke("service-backup")["can_flash"])

    def test_stale_browser_cannot_probe_the_replacement_source(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server.app = self.enterContext(Workspace(root, simulate=True))
        _, _, body = self.request(body=b'{"action":"check-patch"}')
        first_id = json.loads(body)["data"]["connection"]["session_id"]
        _, _, body = self.request(body=b'{"action":"connect","params":{"profile":"2.71"}}')
        self.assertNotEqual(first_id, json.loads(body)["data"]["connection"]["session_id"])
        stale = {"action": "check-patch", "params": {"expected_session_id": first_id}}
        with patch("openmaxfire.app.workspace.detect_firmware_patch") as probe:
            status, _, body = self.request(body=json.dumps(stale).encode())
            self.assertEqual(status, 400)
            self.assertFalse(json.loads(body)["ok"])
            probe.assert_not_called()

    def test_no_cross_site_access_or_token_fallback(self):
        for headers in (
            {"Host": f"localhost:{self.server.server_port}"},
            {"Host": "127.0.0.1"}, {"Host": "rebind.invalid"},
            {"Origin": "null"}, {"Origin": self.server.origin + ".invalid"},
            {"Origin": "https://rebind.invalid"},
        ):
            for path, method in (("/", "GET"), ("/api", "POST")):
                with self.subTest(headers=headers, method=method):
                    status, _, body = self.request(path, method=method, headers={**self.headers, **headers})
                    self.assertEqual(status, 403)
                    self.assertNotIn(self.server.token.encode(), body)
        for token in (None, "", "other", "é"):
            headers = {"Content-Type": "application/json", "Cookie": f"token={self.server.token}"}
            if token is not None:
                headers["X-OpenMaxFire"] = token
            self.assertEqual(self.request(headers=headers)[0], 403)
        self.assertEqual(self.request("/api?token=" + self.server.token)[0], 404)
        self.assertGreaterEqual(self.request(method="OPTIONS")[0], 400)
        self.app.run.assert_not_called()

    def test_rejects_ambiguous_oversize_or_encoded_body(self):
        for changes, expected in (
            ({"Content-Type": "text/plain"}, 415), ({"Content-Encoding": "gzip"}, 415),
            ({"Transfer-Encoding": "chunked"}, 400), ({"Content-Length": "-1"}, 400),
            ({"Content-Length": "33554433"}, 413), ({"Content-Length": "9" * 5000}, 413),
        ):
            with self.subTest(changes=changes):
                status, _, body = self.request(headers={**self.headers, **changes})
                self.assertEqual(status, expected)
                self.assertFalse(json.loads(body)["ok"])
        for duplicate in (None, "Host", "Origin", "X-OpenMaxFire", "Content-Type", "Content-Length"):
            with self.subTest(duplicate=duplicate):
                connection = HTTPConnection(*self.server.server_address, timeout=3)
                try:
                    connection.putrequest("POST", "/api", skip_host=True)
                    body = b'{"action":"read"}'
                    # With unique fields, simulate EOF before the declared
                    # length. Duplicate-field tests use a complete body.
                    length = len(body) if duplicate else len(body) + 1
                    fields = {**self.headers, "Host": self.server.host, "Origin": self.server.origin,
                              "Content-Length": str(length)}
                    for name, value in fields.items():
                        connection.putheader(name, value)
                        if name == duplicate:
                            connection.putheader(name, value)
                    connection.endheaders(body)
                    if duplicate is None:
                        connection.sock.shutdown(socket.SHUT_WR)
                    response = connection.getresponse()
                    self.assertIn(response.status, (400, 403, 415))
                    self.assertFalse(json.loads(response.read())["ok"])
                finally:
                    connection.close()
        self.app.run.assert_not_called()

    def test_rejects_malformed_json_before_dispatch(self):
        for raw in (
            b"", b"\xff", b"[]", b"{}", b'{"action":false}', b'{"action":"  "}',
            b'{"action":"read","params":null}', b'{"action":"read","params":[]}',
            b'{"action":"read","extra":true}', b'{"action":"x","action":"y"}',
            b'{"action":"read","params":{"x":1,"x":2}}',
            b'{"action":"read","params":{"x":NaN}}', b'{"action":"read","params":{"x":1e999}}',
            b"[" * 2000 + b"]" * 2000,
        ):
            with self.subTest(raw=raw[:50]):
                status, _, body = self.request(body=raw)
                self.assertEqual(status, 400)
                self.assertFalse(json.loads(body)["ok"])
        self.app.run.assert_not_called()

    def test_errors_are_json_and_do_not_break_subsequent_requests(self):
        self.app.run.side_effect = [ValueError("No session selected"), float("nan"), None]
        status, _, body = self.request()
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body), {"ok": False, "error": "No session selected"})
        self.assertFalse(json.loads(self.request()[2])["ok"])
        self.assertEqual(json.loads(self.request()[2]), {"ok": True, "data": None})

    def test_serialized_actions(self):
        entered = threading.Event()
        release = threading.Event()

        def wait_for_release(action):
            entered.set()
            return release.wait(3)

        self.app.run.side_effect = wait_for_release
        with ThreadPoolExecutor(max_workers=2) as worker:
            first = worker.submit(self.request)
            self.assertTrue(entered.wait(2))
            second = worker.submit(self.request)
            try:
                self.assertEqual(self.request("/missing", method="GET")[0], 404)
                self.assertEqual(self.app.run.call_count, 1)
            finally:
                release.set()
            self.assertEqual(first.result()[0], 200)
            self.assertEqual(second.result()[0], 200)
            self.assertEqual(self.app.run.call_count, 2)

    def test_launch_reports_fragment_url_and_closes_on_interrupt(self):
        for open_browser in (False, True):
            opened = threading.Event()
            output = StringIO()
            with (
                patch.object(web._Server, "serve_forever", side_effect=KeyboardInterrupt),
                patch.object(web.webbrowser, "open", side_effect=lambda url: opened.set()) as browser,
                redirect_stdout(output),
            ):
                self.assertEqual(web.launch(self.app, open_browser=open_browser), 0)
                url = output.getvalue().split()[-1]
                self.assertRegex(url, r"^http://127\.0\.0\.1:\d+/#[-\w]+$")
                if open_browser:
                    self.assertTrue(opened.wait(2))
                    browser.assert_called_once_with(url)
                else:
                    browser.assert_not_called()
            port = int(url.split(":")[-1].split("/")[0])
            with web.create_server(self.app, port) as server:
                self.assertEqual(server.server_port, port)
