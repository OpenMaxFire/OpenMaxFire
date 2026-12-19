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
from ..discovery import detect_controller
from ..errors import OpenMaxFireError, UnsupportedControllerError
from ..programmer import ProgrammerFactory, pickit_dependency
from ..service_images import split_dump
from .service import SerialRelease, Service
from ..firmware_patch import detect_firmware_patch
from ..profiles import PROFILES, PROFILES_BY_KEY
from ..protocol import decode_register_request
from ..session import ControllerSession
from ..simulator import SimulatedTransport
from ..transport import RecordingTransport, SerialTransport, list_serial_ports
from . import settings
from .activity import Activity
from .checkout import Checkout
from .demo import DemoController
from .telemetry import Telemetry


_AUDIT_LIMIT = 16_000


class _ReadOnlyPort:
    """Restrict even delegated workflows and discovery to single register reads."""

    def __init__(self, settings, release):
        self.release = release
        self.release.finish()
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
        self.release.close(self.port)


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

    def __init__(self, directory: Path | None = None, *, simulate=False, auto_connect=False,
                 programmer_factory: ProgrammerFactory | None = None):
        self.directory = Path(directory) if directory is not None else Path.home() / ".openmaxfire"
        self._lock = threading.Lock()
        self._closed = False
        self.session: ControllerSession | None = None
        self._session_id = str(uuid.uuid4())
        self._demo = None
        self.telemetry = Telemetry()
        self.checkout = Checkout()
        self._release = SerialRelease()
        self.service = Service(self.directory, release=self._release)
        # Trusted native selection only. Never accept executable paths from a request.
        self.ipecmd: Path | None = None
        self._programmer_factory = programmer_factory
        self._auto = auto_connect and not simulate
        self._auto_message = ""
        self._last_probe = None
        if simulate:
            self._connect({"profile": "2.06"})

    def _discover(self):
        """Only probe a single matching FTDI using read-only identity requests."""
        try:
            devices = [d for d in list_serial_ports() if (d.vid, d.pid) == (0x0403, 0x6001)]
            if len(devices) != 1:
                self._last_probe = None
                self._auto_message = ("Multiple FTDI adapters. Select the J3 port manually." if devices else
                                      "Waiting for a J3 FTDI adapter. Select other ports manually or use Service for PICkit 3.")
                return
            port = devices[0].device
            # Opening a serial port can toggle modem lines. Don't continuously
            # reopen an unresponsive device while the UI waits for a new cable.
            if self._last_probe == port:
                return
            self._last_probe = port
            self._connect({"port": port, "ack_live": True})
        except (OSError, OpenMaxFireError, ValueError, ImportError) as exc:
            self._auto_message = f"Could not auto-connect. {exc}. Select the port manually to retry."
        else:
            self._auto = False
            self._auto_message = ""

    def _stop_discovery(self):
        self._auto = False
        self._auto_message = ""
        self._last_probe = None

    def _monitor_port(self, settings):
        return _ReadOnlyPort(settings, self._release)

    def _close_serial(self):
        if self.session is not None:
            self.session.close()
        self._release.finish()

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
            key = params.get("profile")
            profile = next((p for p in PROFILES if key in (p.key, p.firmware_version)), None)
            if profile is None:
                raise ValueError("Unknown simulator profile")
            demo = DemoController(profile, clock=time.monotonic)

        self._session_id = str(uuid.uuid4())  # A failed open still retired the previous link.
        self._close_serial()
        self.service = Service(self.directory, release=self._release)
        audit = AuditTrail(metadata={"simulated": demo is not None})
        if demo is None:
            try:
                session = ControllerSession.connect(
                    port, baudrate=baud, transport_factory=self._monitor_port, audit=audit,
                )
            except UnsupportedControllerError:
                # No nearest-version fallback. Retain only an identified read-only endpoint.
                source = detect_controller(port, baudrates=(baud,) if baud else (9600, 19200),
                                           transport_factory=self._monitor_port)
                if source.identity is None or source.profile:
                    raise
                self.service.unknown_serial(source, self._monitor_port)
                self._demo = None
                return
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
        self.service.running(session, demo)

    def _release_for_service(self):
        self._stop_discovery()
        self._demo = None
        self._session_id = str(uuid.uuid4())
        self.service = Service(self.directory, release=self._release)
        self._close_serial()

    def _service_action(self, action, params):
        if action == "service-dependencies":
            _only(params)
            return {"pickit": pickit_dependency(self.ipecmd)}
        if action == "service-open":
            if params.get("ack") is not True or params.get("mode") not in ("pickit", "unknown", "loader"):
                raise PermissionError("Confirm the service connection first.")
            previous = self.service
            current = Service(self.directory, release=self._release)
            current.open(params, ipecmd=self.ipecmd, before_connect=self._release_for_service,
                         programmer_factory=self._programmer_factory)
            # Only a same-port, in-session application capture can accompany
            # a later J3 program read. Never transfer a previous write grant.
            current.pair_settings(previous)
            self.service = current
            return current.status()
        service = self.service
        try:
            result = service.handle(action, params)
        except Exception:
            service.plan = None
            raise
        if action == "service-flash" and service.simulated:
            # Only a verified stock profile can be attached to normal controls.
            if not service.unsupported:
                self._connect({"profile": service.version})
                raw, _ = split_dump(service.image)
                self._demo.service_restart(raw, service.patch)
                service.session, service.demo = self.session, self._demo
                service.port = self.session.connection.port
                self._samples.clear()
                self.service = service
            else:
                self.session.close()
                service.session = service.demo = self._demo = None
                self._session_id = str(uuid.uuid4())
            return service.status()
        return result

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
        if action.startswith("image-"):
            from .image_builder import ImageBuilder
            return ImageBuilder(self.directory).run(action, **params)
        if action in ("info", "ports", "audit", "disconnect"):
            _only(params)
        if action == "connect":
            if params.get("auto") is True:
                _only(params, "auto")
                self._dispatch("disconnect", {})
                self._auto = True
                self._discover()
            else:
                self._stop_discovery()
                self._connect(params)
        elif action == "info" and self._auto:
            self._discover()
        if action.startswith("service-"):
            return self._service_action(action, params)
        session = self.session
        closed = session is None or session.closed
        if action == "disconnect":
            self._stop_discovery()
            if not closed or self.service.mode != "disconnected":
                self._session_id = str(uuid.uuid4())
            self.service = Service(self.directory, release=self._release)
            self._close_serial()
            return {}
        if action in ("info", "connect"):
            info = {"version": __version__, "profiles": [p.to_dict() for p in PROFILES],
                    "identity": None if closed else session.identity.to_dict()}
            if self.service.restricted:
                info.update(identity=None, service=self.service.status())
            elif not closed and session.simulated_backend:
                now = time.monotonic()
                info["history"] = [{**point, "elapsed_seconds": observed - now}
                                   for observed, point in self._samples]
            return info
        if action == "ports":
            return {"ports": [p.to_dict() for p in list_serial_ports()]}
        if self.service.restricted:
            raise PermissionError("Use Service for backups and flashing. Regular controller actions are unavailable.")
        if action == "audit":
            if session is None:
                raise ValueError("No session to export yet.")
            audit = session.audit
            data = audit.to_dict()
            lines = [audit.session_document(), *data["events"]]
            return {"audit": data, "jsonl": "".join(json.dumps(row) + "\n" for row in lines)}
        if action in ("replay", "log"):
            return self.telemetry.handle(None if closed else session, action, params, self.directory)
        if closed:
            if action == "checkout":
                return self.checkout.handle(None, action, params, self.directory)
            raise ValueError(self._auto_message or "Connect to a controller or simulator first")
        if action == "demo":
            if self._demo is None or not session.simulated_backend:
                raise PermissionError("Demo inputs require the simulator")
            self._demo.configure(params)
            return {}
        if action == "control":
            self._prepare_action(session)
            return _control(session, params)
        if action == "check-patch":
            _only(params)
            self._prepare_action(session)
            return detect_firmware_patch(session.client)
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
        with self._lock, Activity(self.directory, action, params, self.service) as activity:
            if self._closed:
                raise RuntimeError("Workspace is closed")
            if not isinstance(action, str):
                raise ValueError("Expected an action name")
            if params.pop("expected_session_id", self._session_id) != self._session_id:
                raise ValueError("Connection changed. Refresh before trying again.")
            response = self._dispatch(action, params)
            session = self.session
            active = session is not None and not session.closed
            if (not self.service.restricted and action in ("demo", "info", "connect", "status") and active
                    and self._demo is not None and session.simulated_backend):
                response.update(demo=asdict(self._demo.inputs), panel_led_mask=self._demo.panel_led_mask)
            connection = {
                "session_id": self._session_id, "connected": active,
                "port": None, "baudrate": None, "timeout": None, "simulated": False,
                "link_status": "disconnected", "profile": None, "profile_key": None,
                "format": None, "read_only": True,
                "auto_connect": self._auto, "auto_message": self._auto_message,
            }
            if active:
                connection.update(session.connection.to_dict(), link_status=session.link_status.value,
                                  profile=session.profile.firmware_version, profile_key=session.profile.key,
                                  format=f"{session.profile.data_format:02X}", read_only=not session.simulated_backend)
            service = self.service
            connection["restricted"] = service.restricted
            if service.restricted:
                connection.update(connected=False, read_only=True, simulated=service.simulated,
                                  profile=service.version or "Unknown", profile_key=None,
                                  port=service.port or "Service", link_status="service",
                                  format=f"{service.format:02X}" if service.format is not None else "—",
                                  baudrate=9600 if service.mode == "loader" else None)
            activity.result(service, response)
            return {**response, "connection": connection,
                    "session_features": None if not active or service.restricted else session_features(session).to_dict()}

    def close(self) -> None:
        with self._lock:
            self._closed = True
            try:
                self._close_serial()
            finally:
                self.telemetry.close()

    def __enter__(self) -> Workspace:
        return self

    def __exit__(self, *args) -> None:
        self.close()
