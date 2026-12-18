"""Cross-platform serial transport for the MaxFire J3 research interface."""

from __future__ import annotations

import json
import math
import os
import platform
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Protocol, TextIO


try:
    import termios
except ImportError:  # Windows
    _DRAIN_ERRORS = ()
else:
    _DRAIN_ERRORS = (termios.error,)


class Transport(Protocol):
    def write(self, data: bytes) -> None: ...
    def read(self, size: int = 1) -> bytes: ...
    def close(self) -> None: ...


class TrafficRecorder(Protocol):
    """Minimal sink accepted by :class:`RecordingTransport`."""

    def record(self, direction: str, data: bytes) -> None: ...
    def close(self) -> None: ...


@dataclass(frozen=True, slots=True)
class SerialPortInfo:
    """Portable subset of pyserial's platform-specific port metadata."""

    device: str
    description: str | None = None
    hardware_id: str | None = None
    vid: int | None = None
    pid: int | None = None
    serial_number: str | None = None
    manufacturer: str | None = None
    product: str | None = None
    location: str | None = None

    @property
    def usb_id(self) -> str | None:
        if self.vid is None or self.pid is None:
            return None
        return f"{self.vid:04X}:{self.pid:04X}"

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["usb_id"] = self.usb_id
        return result


def _clean_port_text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _serial_port_info(port: object) -> SerialPortInfo:
    return SerialPortInfo(
        device=str(getattr(port, "device")),
        description=_clean_port_text(getattr(port, "description", None)),
        hardware_id=_clean_port_text(getattr(port, "hwid", None)),
        vid=getattr(port, "vid", None),
        pid=getattr(port, "pid", None),
        serial_number=_clean_port_text(getattr(port, "serial_number", None)),
        manufacturer=_clean_port_text(getattr(port, "manufacturer", None)),
        product=_clean_port_text(getattr(port, "product", None)),
        location=_clean_port_text(getattr(port, "location", None)),
    )


def list_serial_ports() -> list[SerialPortInfo]:
    """Return serial ports using the same API on Windows, Linux, and macOS."""

    from serial.tools import list_ports

    return sorted(
        (_serial_port_info(port) for port in list_ports.comports()),
        key=lambda item: item.device.casefold(),
    )


@dataclass(frozen=True, slots=True)
class SerialSettings:
    port: str
    baudrate: int
    timeout: float = 0.25
    exclusive: bool = False
    dtr: bool = False
    rts: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.port, str) or not self.port.strip():
            raise ValueError("port must be a non-empty serial device name")
        if (
            isinstance(self.baudrate, bool)
            or not isinstance(self.baudrate, int)
            or self.baudrate <= 0
        ):
            raise ValueError("baudrate must be a positive integer")
        if (
            isinstance(self.timeout, bool)
            or not isinstance(self.timeout, (int, float))
            or not math.isfinite(self.timeout)
            or self.timeout <= 0
        ):
            raise ValueError("timeout must be greater than zero")
        if not isinstance(self.exclusive, bool):
            raise TypeError("exclusive must be a boolean")
        if not isinstance(self.dtr, bool):
            raise TypeError("dtr must be a boolean")
        if not isinstance(self.rts, bool):
            raise TypeError("rts must be a boolean")


class SerialTransport:
    """Thin pyserial wrapper for controlled cross-platform bench research.

    BixCheck uses 8N1 and disables hardware and software flow control.
    BixCheck 5.0.21 selects 9,600 baud; 5.5.00/5.5.01 select either
    9,600 or 19,200 baud. Firmware 2.02 on the earlier direct cable and firmware
    2.06 through the target-powered ADuM1201 P0 cable have been live-validated
    at 9,600 baud; callers still choose the rate explicitly because preserved
    later firmware generations have not been live-tested.

    The handle is configured with DTR and RTS inactive before the device is
    opened. Some USB drivers can still glitch modem-control outputs while a
    port opens, closes, enumerates, or disappears, so safety must never depend
    on this software setting. The manual-reset J3 cable physically parks the
    FTDI green RTS# and brown CTS# conductors.
    """

    def __init__(self, settings: SerialSettings):
        import serial

        self.settings = settings
        device = serial.Serial(
            port=None,
            baudrate=settings.baudrate,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=settings.timeout,
            write_timeout=settings.timeout,
            xonxoff=False,
            rtscts=False,
            dsrdtr=False,
            exclusive=True if settings.exclusive and os.name == "posix" else None,
        )
        try:
            device.dtr = settings.dtr
            device.rts = settings.rts
            device.port = settings.port
            device.open()
        except BaseException:
            # Clean up a partially opened handle without allowing a driver's
            # close failure to hide the original setup error.
            try:
                device.close()
            except Exception:
                pass
            raise
        self._serial = device

    def write(self, data: bytes) -> None:
        payload = bytes(data)
        written = self._serial.write(payload)
        if written != len(payload):
            raise OSError(
                f"serial write was incomplete: {written!r} of {len(payload)} bytes"
            )
        try:
            self._serial.flush()
        except _DRAIN_ERRORS as exc:
            # A POSIX hangup can race tcdrain after write returned success.
            # Report uncertain delivery via the existing session I/O path.
            raise OSError(*exc.args) from exc

    def read(self, size: int = 1) -> bytes:
        return self._serial.read(size)

    def read_available(self) -> bytes:
        """Return bytes already buffered by the OS without waiting.

        The live loader uses this only between bounded retries so a delayed
        acknowledgement is retained in the audit instead of silently flushed.
        """

        waiting = int(self._serial.in_waiting)
        return self._serial.read(waiting) if waiting > 0 else b""

    def set_timeout(self, timeout: float) -> None:
        """Adjust the read timeout for a bounded protocol phase."""

        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise ValueError("timeout must be greater than zero")
        self._serial.timeout = float(timeout)
        self.settings = SerialSettings(
            self.settings.port,
            self.settings.baudrate,
            float(timeout),
            self.settings.exclusive,
            self.settings.dtr,
            self.settings.rts,
        )

    def set_baudrate(self, baudrate: int) -> None:
        """Reconfigure an open handle without releasing exclusive ownership."""

        if isinstance(baudrate, bool) or not isinstance(baudrate, int) or baudrate <= 0:
            raise ValueError("baudrate must be a positive integer")
        self._serial.baudrate = baudrate
        actual = int(self._serial.baudrate)
        if actual != baudrate:
            raise OSError(
                f"serial driver selected {actual} baud instead of requested {baudrate}"
            )
        self.settings = SerialSettings(
            self.settings.port,
            baudrate,
            self.settings.timeout,
            self.settings.exclusive,
            self.settings.dtr,
            self.settings.rts,
        )

    def set_break(self, active: bool) -> None:
        """Hold TX at the UART BREAK level until explicitly released."""

        if not isinstance(active, bool):
            raise TypeError("active must be a boolean")
        self._serial.break_condition = active

    def close(self) -> None:
        self._serial.close()


def _display_bytes(data: bytes) -> str:
    return "".join(
        chr(value) if 0x20 <= value <= 0x7E else f"\\x{value:02X}"
        for value in data
    )


class JsonlTrafficRecorder:
    """Durable per-read/per-write serial transcript with monotonic timing."""

    SCHEMA = "openmaxfire.serial-capture.v1"

    def __init__(
        self,
        path: str | Path,
        *,
        metadata: Mapping[str, object] | None = None,
        overwrite: bool = False,
        durable: bool = False,
    ):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._stream: TextIO = self.path.open(
            "w" if overwrite else "x", encoding="utf-8", newline="\n"
        )
        self._sequence = 0
        self.durable = durable
        self._write(
            {
                "schema": self.SCHEMA,
                "event": "session",
                "created_utc": datetime.now(timezone.utc).isoformat(),
                "platform": platform.platform(),
                "python": sys.version.split()[0],
                "metadata": dict(metadata or {}),
            }
        )

    def _write(self, event: Mapping[str, object]) -> None:
        self._stream.write(json.dumps(dict(event), sort_keys=True) + "\n")
        self._stream.flush()
        if self.durable:
            os.fsync(self._stream.fileno())

    def record(self, direction: str, data: bytes) -> None:
        if direction not in ("tx", "rx"):
            raise ValueError("direction must be 'tx' or 'rx'")
        if not data:
            return
        self._sequence += 1
        self._write(
            {
                "schema": self.SCHEMA,
                "event": "traffic",
                "sequence": self._sequence,
                "created_utc": datetime.now(timezone.utc).isoformat(),
                "monotonic_ns": time.perf_counter_ns(),
                "direction": direction,
                "byte_count": len(data),
                "data_hex": data.hex(" ").upper(),
                "data_ascii": _display_bytes(data),
            }
        )

    def close(self) -> None:
        if not self._stream.closed:
            self._stream.close()


class RecordingTransport:
    """Transport decorator that records exact TX/RX chunks without altering them."""

    def __init__(
        self,
        transport: Transport,
        recorder: TrafficRecorder,
        *,
        close_transport: bool = True,
        diagnostic_errors: list[str] | None = None,
    ):
        self.transport = transport
        self.recorder = recorder
        self.close_transport = close_transport
        self.diagnostic_errors = diagnostic_errors

    def _record(self, direction: str, data: bytes) -> None:
        try:
            self.recorder.record(direction, data)
        except (OSError, RuntimeError, ValueError) as exc:
            if self.diagnostic_errors is None:
                raise
            message = f"traffic recorder: {type(exc).__name__}: {exc}"
            if message not in self.diagnostic_errors and len(self.diagnostic_errors) < 20:
                self.diagnostic_errors.append(message)

    @property
    def settings(self):
        return getattr(self.transport, "settings", None)

    def write(self, data: bytes) -> None:
        endpoint = self.transport
        self._record("tx", data)
        if self.transport is not endpoint:
            raise OSError("recording transport changed during transmission")
        endpoint.write(data)

    def read(self, size: int = 1) -> bytes:
        data = self.transport.read(size)
        self._record("rx", data)
        return data

    def read_available(self) -> bytes:
        reader = getattr(self.transport, "read_available", None)
        data = bytes(reader()) if reader is not None else b""
        self._record("rx", data)
        return data

    def set_timeout(self, timeout: float) -> None:
        setter = getattr(self.transport, "set_timeout", None)
        if setter is None:
            raise AttributeError("underlying transport cannot change timeout")
        setter(timeout)

    def set_baudrate(self, baudrate: int) -> None:
        setter = getattr(self.transport, "set_baudrate", None)
        if setter is None:
            raise AttributeError("underlying transport cannot change baudrate")
        setter(baudrate)

    def set_break(self, active: bool) -> None:
        setter = getattr(self.transport, "set_break", None)
        if setter is None:
            raise AttributeError("underlying transport cannot control UART BREAK")
        setter(active)

    def close(self) -> None:
        try:
            if self.close_transport:
                self.transport.close()
        finally:
            try:
                self.recorder.close()
            except (OSError, RuntimeError, ValueError) as exc:
                if self.diagnostic_errors is None:
                    raise
                message = f"traffic recorder close: {type(exc).__name__}: {exc}"
                if (
                    message not in self.diagnostic_errors
                    and len(self.diagnostic_errors) < 20
                ):
                    self.diagnostic_errors.append(message)
