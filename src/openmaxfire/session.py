"""Unified, presentation-neutral controller session.

The session owns one transport, exact identity/profile negotiation, accumulated
monitor state, and read-only service primitives.  CLI, GUI, and automation
clients can share this layer without reproducing connection or register logic.
"""

from __future__ import annotations

import math
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
from functools import wraps
from typing import Callable, Iterator

from .audit import AuditTrail
from .client import MaxFireClient, StoveIdentity
from .compatibility import (
    PROJECT_CONTACT_EMAIL,
    PROJECT_URL,
    require_supported_profile,
)
from .configuration import ConfigurationImage
from .discovery import DetectionStatus, TransportFactory, detect_controller
from .errors import OpenMaxFireError, SafetyInterlockError, UnsupportedControllerError, VerificationError
from .protocol import AddressedResponse, ResponseFrame
from .faults import FORMAT04_INDICATOR_HOLD_SECONDS
from .models import StoveSnapshot
from .monitor import MonitorState
from .profiles import ControllerCapabilities, ControllerProfile
from .transport import RecordingTransport, SerialSettings, SerialTransport, Transport


class LinkStatus(str, Enum):
    """Outcome of the last session read, independent of retained sample ages."""

    RESPONDING = "responding"
    TIMED_OUT = "timed_out"
    IO_ERROR = "io_error"
    IDENTITY_CHANGED = "identity_changed"
    CLOSED = "closed"


class IdentityChangedError(UnsupportedControllerError, VerificationError):
    """A new session is required before attributing any more samples."""


class _SessionAccess:
    """A workflow may perform its own reads. Competing work must not take its replies."""

    def __init__(self):
        self._lock = threading.Lock()
        self._owner = None

    def acquire(self, *, blocking: bool) -> bool:
        if not self._lock.acquire(blocking=blocking):
            return False
        self._owner = threading.get_ident()
        return True

    def release(self) -> None:
        self._owner = None
        self._lock.release()

    @contextmanager
    def reading(self):
        if self._owner == threading.get_ident():
            yield
            return
        if not self.acquire(blocking=False):
            raise SafetyInterlockError("another controller workflow is in progress")
        try:
            yield
        finally:
            self.release()


def _session_read(method):
    @wraps(method)
    def read(self, *args, **kwargs):
        with self._workflow_lock.reading():
            self._ensure_open()
            try:
                result = method(self, *args, **kwargs)
            except OSError as exc:
                self.monitor.discard_incomplete_pairs()
                self._link_status = (
                    LinkStatus.TIMED_OUT if isinstance(exc, TimeoutError) else LinkStatus.IO_ERROR
                )
                raise
            if not self.closed:
                self._link_status = LinkStatus.RESPONDING
            return result
    return read


@dataclass(frozen=True, slots=True)
class ConnectionInfo:
    port: str
    baudrate: int
    timeout: float
    simulated: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "port": self.port,
            "baudrate": self.baudrate,
            "timeout": self.timeout,
            "simulated": self.simulated,
        }


class ControllerSession:
    """One identified controller connection and its accumulated typed state."""

    def __init__(
        self,
        client: MaxFireClient,
        identity: StoveIdentity,
        profile: ControllerProfile,
        connection: ConnectionInfo,
        *,
        stale_after: float = 10.0,
        format04_indicator_hold: float = FORMAT04_INDICATOR_HOLD_SECONDS,
        audit: AuditTrail | None = None,
    ):
        if require_supported_profile(identity) != profile:
            raise ValueError("identity does not exactly match the supplied profile")
        self.client = client
        self.identity = identity
        self.profile = profile
        self.connection = connection
        self.monitor = MonitorState(
            stale_after=stale_after,
            format04_indicator_hold=format04_indicator_hold,
            profile=profile,
        )
        self._identity_bytes = dict(zip((0, 8, 11, 12, 13, 14), (
            identity.probe, identity.data_format, identity.firmware_major,
            identity.firmware_minor, identity.reserved, identity.version_readback,
        )))
        self.client.frame_observer = self._observe
        self.client.on_stream_gap = self.monitor.discard_incomplete_pairs
        self.audit = audit
        self._closed = False
        self._transport_released = False
        self._link_status = LinkStatus.RESPONDING
        self._workflow_lock = _SessionAccess()
        self._last_control_monotonic: float | None = None

    @classmethod
    def from_client(
        cls,
        client: MaxFireClient,
        *,
        port: str,
        baudrate: int,
        timeout: float = 0.35,
        request_delay: float = 0.0,
        stale_after: float = 10.0,
        format04_indicator_hold: float = FORMAT04_INDICATOR_HOLD_SECONDS,
        audit: AuditTrail | None = None,
    ) -> "ControllerSession":
        """Identify an already-open client and take ownership of it."""

        try:
            if audit is not None:
                client.transport = RecordingTransport(client.transport, audit)
            SerialSettings(port, baudrate, timeout)
            identity = client.identify(request_delay=request_delay)
            profile = require_supported_profile(identity)
            connection = ConnectionInfo(
                port=port, baudrate=baudrate, timeout=float(timeout),
                simulated=_is_simulated_transport(client.transport),
            )
            return cls(
                client, identity, profile, connection, stale_after=stale_after,
                format04_indicator_hold=format04_indicator_hold, audit=audit,
            )
        except BaseException:
            try:
                client.close()
            except Exception:
                pass
            raise

    @classmethod
    def connect(
        cls,
        port: str,
        *,
        baudrate: int | None = None,
        baudrates: tuple[int, ...] = (9600, 19200),
        timeout: float = 0.35,
        request_delay: float = 0.10,
        stale_after: float = 10.0,
        format04_indicator_hold: float = FORMAT04_INDICATOR_HOLD_SECONDS,
        transport_factory: TransportFactory = SerialTransport,
        audit: AuditTrail | None = None,
    ) -> "ControllerSession":
        """Open an exact baud or safely detect it using identity reads only."""

        try:
            expected = None
            selected_baud = baudrate
            if selected_baud is None:
                detection = detect_controller(
                    port,
                    baudrates=baudrates,
                    timeout=timeout,
                    request_delay=request_delay,
                    transport_factory=transport_factory,
                )
                if detection.status is DetectionStatus.NO_RESPONSE:
                    raise OpenMaxFireError(f"no supported controller responded on {port}")
                if detection.status is DetectionStatus.UNSUPPORTED:
                    assert detection.identity is not None
                    require_supported_profile(detection.identity)
                    raise AssertionError("unsupported detection unexpectedly passed policy")
                assert detection.baudrate is not None
                selected_baud = detection.baudrate
                expected = detection.identity
            settings = SerialSettings(
                port=port,
                baudrate=selected_baud,
                timeout=timeout,
            )
            client = MaxFireClient(transport_factory(settings))
        except BaseException:
            if audit is not None:
                audit.close()
            raise
        session = cls.from_client(
            client,
            port=port,
            baudrate=selected_baud,
            timeout=timeout,
            request_delay=request_delay,
            stale_after=stale_after,
            format04_indicator_hold=format04_indicator_hold,
            audit=audit,
        )

        if expected is not None and session.identity != expected:
            session._identity_changed()
        return session

    @classmethod
    def simulated(
        cls,
        profile: ControllerProfile | str = "fw271-format07",
        *,
        allow_writes: bool = False,
        stale_after: float = 10.0,
        format04_indicator_hold: float = FORMAT04_INDICATOR_HOLD_SECONDS,
        controller: object | None = None,
        audit: AuditTrail | None = None,
    ) -> "ControllerSession":
        """Create a session over the public in-memory simulator."""

        from .simulator import SimulatedController, SimulatedTransport

        if controller is None:
            simulated = SimulatedController(profile, allow_writes=allow_writes)
        elif isinstance(controller, SimulatedController):
            simulated = controller
        else:
            raise TypeError("controller must be a SimulatedController")
        selected = simulated.profile
        return cls.from_client(
            MaxFireClient(SimulatedTransport(simulated)),
            port="SIM0",
            baudrate=selected.baudrates[0],
            timeout=0.01,
            stale_after=stale_after,
            format04_indicator_hold=format04_indicator_hold,
            audit=audit,
        )

    @property
    def capabilities(self) -> ControllerCapabilities:
        return self.profile.capabilities

    @property
    def simulated_backend(self) -> bool:
        return self.connection.simulated and _is_simulated_transport(self.client.transport)

    @property
    def closed(self) -> bool:
        return self._closed

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("controller session is closed")

    @property
    def link_status(self) -> LinkStatus:
        return self._link_status

    def _identity_changed(self) -> None:
        self.close()
        self._link_status = LinkStatus.IDENTITY_CHANGED
        raise IdentityChangedError(
            "controller identity changed. Open a new session. If unexpected, contact "
            f"{PROJECT_CONTACT_EMAIL} or visit {PROJECT_URL}."
        )

    def _observe(self, frame: ResponseFrame) -> None:
        if (isinstance(frame, AddressedResponse) and frame.unit == "C" and frame.opcode == "R"
                and frame.address in self._identity_bytes
                and frame.value != self._identity_bytes[frame.address]):
            self._identity_changed()
        self.monitor.observe(frame)

    @_session_read
    def refresh_identity(self, *, request_delay: float = 0.0) -> StoveIdentity:
        identity = self.client.identify(request_delay=request_delay)
        if identity != self.identity:
            self._identity_changed()
        return identity

    @_session_read
    def read_register(self, address: int, *, unit: str = "C",
                      on_frame: Callable[[ResponseFrame], None] | None = None) -> int:
        return self.client.query_register(address, unit=unit, max_frames=128, on_frame=on_frame).value

    @_session_read
    def poll_snapshot(
        self,
        *,
        request_delay: float = 0.0,
        first: int = 0x00,
        last: int = 0x0E,
        on_frame: Callable[[ResponseFrame], None] | None = None,
    ) -> StoveSnapshot:
        """Poll C-space while ingesting every interleaved telemetry frame."""

        if (
            isinstance(first, bool)
            or not isinstance(first, int)
            or isinstance(last, bool)
            or not isinstance(last, int)
            or not 0 <= first <= last <= 0x0E
        ):
            raise ValueError("controller poll range must be within CR00-CR0E")
        if (
            isinstance(request_delay, bool)
            or not isinstance(request_delay, (int, float))
            or not math.isfinite(request_delay)
            or request_delay < 0
        ):
            raise ValueError("request_delay must be finite and nonnegative")
        for address in range(first, last + 1):
            self.read_register(address, on_frame=on_frame)
            if request_delay and address < last:
                time.sleep(request_delay)
        return self.monitor.typed_snapshot()

    def iter_snapshots(
        self,
        *,
        interval: float = 1.0,
        cycles: int | None = None,
        request_delay: float = 0.0,
    ) -> Iterator[StoveSnapshot]:
        """Yield typed snapshots for presentation-neutral subscriptions."""

        if (
            isinstance(interval, bool)
            or not isinstance(interval, (int, float))
            or not math.isfinite(interval)
            or interval < 0
        ):
            raise ValueError("interval must be finite and nonnegative")
        if cycles is not None and (
            isinstance(cycles, bool) or not isinstance(cycles, int) or cycles < 1
        ):
            raise ValueError("cycles must be a positive integer or None")
        completed = 0
        while cycles is None or completed < cycles:
            yield self.poll_snapshot(request_delay=request_delay)
            completed += 1
            if interval and (cycles is None or completed < cycles):
                time.sleep(interval)

    def _read_verified_eeprom(self, request_delay: float) -> dict[int, int]:
        # Format alone cannot distinguish the two 07 controllers.
        self.refresh_identity(request_delay=request_delay)
        values = self.client.read_eeprom(request_delay=request_delay)
        self.refresh_identity(request_delay=request_delay)
        return values

    @_session_read
    def read_configuration_image(self, *, request_delay: float = 0.0) -> ConfigurationImage:
        values = self._read_verified_eeprom(request_delay)
        return ConfigurationImage(
            ConfigurationImage.from_mapping(values).raw, source_profile_key=self.profile.key
        )

    @_session_read
    def configuration_backup_document(
        self,
        *,
        request_delay: float = 0.0,
    ) -> dict[str, object]:
        """Return a lossless document bracketed by exact controller identity checks."""

        from .backup import build_eeprom_backup

        values = self._read_verified_eeprom(request_delay)
        return build_eeprom_backup(
            self.identity, values, port=self.connection.port, baudrate=self.connection.baudrate,
        )

    def claim_control_window(self, minimum_interval: float) -> None:
        """Enforce an in-session lower bound between normal-control writes."""

        if (
            isinstance(minimum_interval, bool)
            or not isinstance(minimum_interval, (int, float))
            or not math.isfinite(minimum_interval)
            or minimum_interval < 0
        ):
            raise ValueError("minimum_interval must be finite and nonnegative")
        now = time.perf_counter()
        if (
            self._last_control_monotonic is not None
            and now - self._last_control_monotonic < minimum_interval
        ):
            raise SafetyInterlockError("normal-control rate limit has not elapsed")
        self._last_control_monotonic = now

    def close(self) -> None:
        if not self._closed:
            self.client.frame_observer = None
            self.client.on_stream_gap = None
            self._closed = True
            self._link_status = LinkStatus.CLOSED
        # A failed close retires this session, but cannot certify that the
        # OS handle was released. A later explicit switch must finish closing.
        if not self._transport_released:
            self.client.close()
            self._transport_released = True

    def __enter__(self) -> "ControllerSession":
        self._ensure_open()
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()


def _is_simulated_transport(transport: Transport) -> bool:
    from .simulator import SimulatedTransport

    current: object = transport
    while isinstance(current, RecordingTransport):
        current = current.transport
    return isinstance(current, SimulatedTransport)
