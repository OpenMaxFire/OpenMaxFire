"""Connection and action boundary shared by the local browser and shell."""

from __future__ import annotations

from collections import deque
from dataclasses import asdict
from functools import lru_cache
import json
from pathlib import Path
import threading
import time
import uuid

from .._version import __version__
from ..audit import AuditTrail
from ..control import ControlOutcome, plan_control
from ..control_runner import execute_control
from ..diagnostics import session_features
from ..profiles import PROFILES, PROFILES_BY_KEY
from ..protocol import decode_register_request
from ..session import ControllerSession
from ..simulator import SimulatedTransport
from ..transport import RecordingTransport, SerialTransport, list_serial_ports
from . import settings
from .checkout import Checkout
from .demo import DemoController
from .telemetry import Telemetry


_AUDIT_LIMIT = 16_000


class _ReadOnlyPort:
    """Restrict even delegated workflows and discovery to single register reads."""

    def __init__(self, settings):
        self.port = SerialTransport(settings)

    def write(self, data: bytes) -> None:
        if decode_register_request(data).opcode != "R":
            raise PermissionError("Physical connections are read-only")
        self.port.write(data)

    def read(self, size: int = 1) -> bytes:
        return self.port.read(size)

    def read_available(self) -> bytes:
        # Checkout drains buffered replies before asking for a fresh sample.
        return self.port.read_available()

    def close(self) -> None:
        self.port.close()


def _point(snapshot: dict) -> dict:
    readings = snapshot["telemetry"]
    return {
        "board_temperature_c": readings["board_temperature_c"],
        "board_temperature_f": readings["board_temperature_f"],
        "exhaust_fan_count": readings["exhaust_fan_count"],
        "exhaust_fan_rpm": readings["exhaust_fan_rpm"],
        "convection_percent": readings["convection_percent"],
        "thermocouple_points": readings["thermocouple_points"],
        "current_heat_level": snapshot["current_heat_level"],
    }


@lru_cache(maxsize=len(PROFILES))
def _history(profile_key: str) -> list[tuple[int, dict]]:
    """Poll a separate simulator at 30 virtual times, outside the session audit."""
    demo = DemoController(PROFILES_BY_KEY[profile_key])
    points = []
    with ControllerSession.simulated(controller=demo) as source:
        for seconds in range(-60, 0, 2):
            demo.virtual_seconds = seconds
            points.append((seconds, _point(source.poll_snapshot(last=0).to_dict())))
    return points


def _only(params, *keys):
    if params.keys() - set(keys):
        raise ValueError("Unexpected action parameters")


def _control(session, params):
    _only(params, "command", "level", "apply")
    command = params.get("command")
    apply = params.get("apply", False)
    if command not in ("on", "off", "up", "down", "heat") or type(apply) is not bool:
        raise ValueError("Expected on, off, up, down or heat and a boolean apply flag")
    level = params.get("level")
    if command == "heat":
        if type(level) is not int or not 1 <= level <= 8:
            raise ValueError("Heat requires an integer level from 1 to 8")
        command = "set_level"
    elif "level" in params:
        raise ValueError("Level is only valid with heat")
    if not apply:
        snapshot = session.poll_snapshot(request_delay=0 if session.simulated_backend else 0.1)
        plan = plan_control(command, session.profile, snapshot, target_level=level)
        return {"applied": False, "plan": plan.to_dict()}
    if not session.simulated_backend:
        raise PermissionError("Physical connections are read-only")
    result = execute_control(
        session, command, target_level=level, authorize=True, minimum_interval=0, poll_interval=0,
    )
    return {"applied": result.outcome is ControlOutcome.VERIFIED, "result": result.to_dict()}


class Workspace:
    """One serialized connection, with isolated telemetry, reports and audit."""

    def __init__(self, directory: Path | None = None):
        self.directory = Path(directory) if directory is not None else Path.home() / ".openmaxfire"
        self._lock = threading.Lock()
        self._closed = False
        self.session: ControllerSession | None = None
        self._connect({"profile": "2.06"})

    def _connect(self, params):
        if "port" in params:
            _only(params, "port", "baudrate", "ack_live")
            port, baud = params["port"], params.get("baudrate")
            if params.get("ack_live") is not True:
                raise PermissionError("Opening a live serial port requires ack_live=true")
            if baud is not None and (type(baud) is not int or baud not in (9600, 19200)):
                raise ValueError("Select 9600, 19200 or automatic baud detection")
            if not isinstance(port, str) or not port or port not in {p.device for p in list_serial_ports()}:
                raise ValueError("Select an available serial port")
            demo = None
        else:
            _only(params, "profile")
            key = params.get("profile", "2.06")
            profile = next((p for p in PROFILES if key in (p.key, p.firmware_version)), None)
            if profile is None:
                raise ValueError("Unknown simulator profile")
            demo = DemoController(profile, clock=time.monotonic)

        if self.session is not None:
            self.session.close()
            self._session_id = str(uuid.uuid4())  # A failed open still retired the previous link.
        audit = AuditTrail(metadata={"simulated": demo is not None})
        if demo is None:
            session = ControllerSession.connect(
                port, baudrate=baud, transport_factory=_ReadOnlyPort, audit=audit,
            )
        else:
            session = ControllerSession.simulated(controller=demo, audit=audit)
        audit.metadata.update(profile_key=session.profile.key, **session.connection.to_dict())
        if self.session is not None:
            try:
                self.telemetry.close()
            except Exception:
                session.close()
                raise
        self.session = session
        self._demo = demo
        self._session_id = audit.session_id
        self._samples = deque(maxlen=1800)
        if demo is not None:
            # Anchor the prelude only once. Refreshing a browser must never
            # give the initial settings new timestamps after a heat change.
            self._samples.extend((demo.start + seconds, point)
                                 for seconds, point in _history(session.profile.key))
        self.telemetry = Telemetry()
        self.checkout = Checkout()

    def _prepare_action(self, session):
        # Rotate only between workflows so every per-action audit span is intact.
        audit = session.audit
        endpoint = session.client.transport
        if audit and isinstance(endpoint, RecordingTransport):
            if audit.checkpoint() >= _AUDIT_LIMIT:
                metadata = dict(audit.metadata)
                metadata["discarded_events"] = metadata.get("discarded_events", 0) + audit.checkpoint()
                audit.close()
                session.audit = endpoint.recorder = AuditTrail(metadata=metadata, session_id=self._session_id)
            if isinstance(endpoint.transport, SimulatedTransport):
                del endpoint.transport.writes[:-256]
                del endpoint.transport.controller.requests[:-256]

    def _dispatch(self, action, params):
        if action in ("info", "ports", "audit", "disconnect"):
            _only(params)
        if action == "connect":
            self._connect(params)
        session = self.session
        if action == "disconnect":
            if not session.closed:
                session.close()
                self._session_id = str(uuid.uuid4())
            return {}
        if action in ("info", "connect"):
            info = {"version": __version__, "profiles": [p.to_dict() for p in PROFILES],
                    "identity": None if session.closed else session.identity.to_dict()}
            if not session.closed and session.simulated_backend:
                now = time.monotonic()
                info["history"] = [{**point, "elapsed_seconds": observed - now}
                                   for observed, point in self._samples]
            return info
        if action == "ports":
            return {"ports": [p.to_dict() for p in list_serial_ports()]}
        if action == "audit":
            audit = session.audit
            data = audit.to_dict()
            lines = [audit.session_document(), *data["events"]]
            return {"audit": data, "jsonl": "".join(json.dumps(row) + "\n" for row in lines)}
        if action in ("replay", "log"):
            return self.telemetry.handle(None if session.closed else session, action, params, self.directory)
        if session.closed:
            if action == "checkout":
                return self.checkout.handle(None, action, params, self.directory)
            raise ValueError("Connect to a controller or simulator first")
        if action == "demo":
            if self._demo is None or not session.simulated_backend:
                raise PermissionError("Demo inputs require the simulator")
            self._demo.configure(params)
            return {}
        if action == "control":
            self._prepare_action(session)
            return _control(session, params)
        if action in ("status", "read", "diagnostics"):
            handler = self.telemetry
        elif action == "checkout":
            handler = self.checkout
        elif action in ("settings", "backup", "restore", "edit", "report", "calibration"):
            handler = settings
        else:
            raise ValueError("Unknown workspace action")
        self._prepare_action(session)
        if action == "status" and self._demo is not None and session.simulated_backend:
            self.telemetry.set_simulated_image(self._demo.image())
        response = handler.handle(session, action, params, self.directory)
        if action == "status" and session.simulated_backend:
            self._samples.append((time.monotonic(), _point(response["snapshot"])))
        return response

    def run(self, action: str, **params) -> dict:
        with self._lock:
            if self._closed:
                raise RuntimeError("Workspace is closed")
            if not isinstance(action, str):
                raise ValueError("Expected an action name")
            if params.pop("expected_session_id", self._session_id) != self._session_id:
                raise ValueError("Connection changed. Refresh before trying again.")
            response = self._dispatch(action, params)
            session = self.session
            if (action in ("demo", "info", "connect", "status") and not session.closed
                    and self._demo is not None and session.simulated_backend):
                response.update(demo=asdict(self._demo.inputs), panel_led_mask=self._demo.panel_led_mask)
            connection = {
                **session.connection.to_dict(),
                "session_id": self._session_id,
                "connected": not session.closed,
                "link_status": session.link_status.value,
                "profile": session.profile.firmware_version,
                "profile_key": session.profile.key,
                "format": f"{session.profile.data_format:02X}",
                "read_only": session.closed or not session.simulated_backend,
            }
            return {**response, "connection": connection,
                    "session_features": None if session.closed else session_features(session).to_dict()}

    def close(self) -> None:
        with self._lock:
            self._closed = True
            try:
                self.session.close()
            finally:
                self.telemetry.close()

    def __enter__(self) -> Workspace:
        return self

    def __exit__(self, *args) -> None:
        self.close()
