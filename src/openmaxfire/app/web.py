"""Loopback-only browser bridge for the local OpenMaxFire application."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
import json
import math
from pathlib import Path
import re
import secrets
import threading
from typing import Protocol
import webbrowser


_STATIC = files(__package__) / "static"
_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".woff2": "font/woff2",
    ".svg": "image/svg+xml",
}
# Leave room for escaping the largest archived JSONL capture inside JSON.
_MAX_BODY = 32 * 1024 * 1024
_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "font-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; "
    "form-action 'none'; frame-ancestors 'none'"
)


class _Application(Protocol):
    def run(self, action: str, **params: object) -> object: ...


class _Server(ThreadingHTTPServer):
    # Wait for an active action to finish before the caller closes its session.
    daemon_threads = False

    def __init__(self, app: _Application, port: int):
        super().__init__(("127.0.0.1", port), _Handler)
        self.app = app
        self.dispatch_lock = threading.Lock()
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = f"http://{self.host}"
        self.token = secrets.token_urlsafe(32)
        # Browsers never include a fragment in the HTTP request target.
        self.url = f"{self.origin}/#{self.token}"


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def _finite_number(text: str) -> float:
    number = float(text)
    if not math.isfinite(number):
        raise ValueError("Invalid JSON number")
    return number


class _Handler(BaseHTTPRequestHandler):
    server: _Server
    timeout = 5

    def log_message(self, *args):
        # Never log the request target, headers or controller data.
        pass

    def _reply(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", _CSP)
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _error(self, status: int, message: str) -> None:
        body = json.dumps({"ok": False, "error": message}).encode()
        self._reply(status, "application/json", body)

    def send_error(self, code, message=None, explain=None):
        # The stdlib's HTML error page can echo parts of the request line.
        self._error(code, self.responses[code][0])

    def _local_request(self) -> bool:
        if self.headers.get_all("Host") != [self.server.host]:
            self._error(403, "Invalid local host.")
            return False
        if self.headers.get_all("Origin", []) not in ([], [self.server.origin]):
            self._error(403, "Invalid request origin.")
            return False
        return True

    def do_GET(self) -> None:
        if not self._local_request():
            return
        name = self.path.removeprefix("/") or "index.html"
        media_type = (
            "text/html; charset=utf-8" if name == "index.html"
            else _TYPES.get(Path(name).suffix)
        )
        if not media_type or not re.fullmatch(r"[\w-][\w.-]*(?:/[\w-][\w.-]*)*", name, re.ASCII):
            self._error(404, "Unknown resource.")
            return
        try:
            # A wheel uses filesystem paths, a portable .pyz uses zipfile.Path.
            # The URL allowlist above excludes absolute paths and dot segments.
            asset = _STATIC / name
            if isinstance(asset, Path):
                asset = asset.resolve(strict=True)
                if not asset.is_relative_to(_STATIC.resolve()):
                    raise FileNotFoundError
            if not asset.is_file():
                raise FileNotFoundError
            body = asset.read_bytes()
        except (OSError, RuntimeError):
            self._error(404, "Unknown resource.")
            return
        self._reply(200, media_type, body)

    do_HEAD = do_GET

    def do_POST(self) -> None:
        if not self._local_request():
            return
        if self.path != "/api":
            self._error(404, "Unknown endpoint.")
            return
        tokens = self.headers.get_all("X-OpenMaxFire", [])
        if (
            len(tokens) != 1
            or not tokens[0].isascii()
            or not secrets.compare_digest(tokens[0], self.server.token)
        ):
            self._error(403, "Invalid access token. Reopen the URL printed at launch.")
            return
        if (
            len(self.headers.get_all("Content-Type", [])) != 1
            or self.headers.get_content_type() != "application/json"
            or "Content-Encoding" in self.headers
        ):
            self._error(415, "Expected uncompressed application/json.")
            return
        lengths = self.headers.get_all("Content-Length", [])
        if (
            "Transfer-Encoding" in self.headers
            or len(lengths) != 1
            or not re.fullmatch(r"[0-9]+", lengths[0])
        ):
            self._error(400, "Expected one valid Content-Length.")
            return
        if len(lengths[0]) > len(str(_MAX_BODY)) or int(lengths[0]) > _MAX_BODY:
            self._error(413, "Request exceeds the 32 MiB limit.")
            return
        length = int(lengths[0])
        raw = self.rfile.read(length)
        if len(raw) != length:
            self._error(400, "Incomplete request.")
            return
        try:
            request = json.loads(
                raw.decode("utf-8"), object_pairs_hook=_unique_object,
                parse_float=_finite_number, parse_constant=_finite_number,
            )
        except (ValueError, RecursionError):
            self._error(400, "Invalid UTF-8 JSON request.")
            return
        if (
            not isinstance(request, dict)
            or request.keys() - {"action", "params"}
            or not isinstance(request.get("action"), str)
            or not request["action"].strip()
            or not isinstance(request.get("params", {}), dict)
        ):
            self._error(400, "Expected an action name and an optional params object.")
            return
        try:
            with self.server.dispatch_lock:
                data = self.server.app.run(request["action"], **request.get("params", {}))
                body = json.dumps({"ok": True, "data": data}, allow_nan=False).encode()
        except Exception as exc:
            self._error(400, str(exc) or type(exc).__name__)
            return
        self._reply(200, "application/json", body)


def create_server(app: _Application, port: int = 0) -> _Server:
    """Bind a fresh local application endpoint, with an ephemeral port by default."""
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("Port must be an integer from 0 to 65535.")
    return _Server(app, port)


def launch(app: _Application, *, port: int = 0, open_browser: bool = True) -> int:
    """Serve until interrupted. The caller retains ownership of the application."""
    with create_server(app, port) as server:
        print(f"OpenMaxFire  {server.url}", flush=True)
        if open_browser:
            threading.Thread(target=webbrowser.open, args=(server.url,), daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0
