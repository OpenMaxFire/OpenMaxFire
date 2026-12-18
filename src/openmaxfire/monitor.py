"""Read-only live monitoring and capture replay.

The monitor deliberately sends only controller ``CR`` reads.  It preserves raw
values alongside conservative interpretations so format-specific observations
cannot be mistaken for universal controller semantics.
"""

from __future__ import annotations

import json
import math
import time
from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Mapping, TextIO

from .audit import AuditTrail
from .faults import (
    FORMAT04_INDICATOR_HOLD_SECONDS,
    decode_format04_indicator_mask,
)
from .models import StoveSnapshot, decode_stove_snapshot
from .profiles import PROFILES, PROFILES_BY_KEY, ControllerProfile, TelemetryLayout
from .protocol import (
    TELEMETRY_WORD_PAIRS,
    AddressedResponse,
    ResponseFrame,
    StatusResponse,
    TelemetryResponse,
    combine_telemetry_word,
    parse_response_line,
)
from .transport import JsonlTrafficRecorder


MONITOR_SNAPSHOT_SCHEMA = "openmaxfire.monitor-snapshot.v1"
MONITOR_LOG_SCHEMA = "openmaxfire.monitor-log.v1"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hex_map(prefix: str, values: Mapping[int, int]) -> dict[str, str]:
    return {f"{prefix}{address:02X}": f"{value:02X}" for address, value in sorted(values.items())}


@dataclass(frozen=True, slots=True)
class AlarmObservation:
    """A change in the indicator mask or raw alarm byte, without a diagnosis."""

    source: str
    raw: int
    indicator_mask: int | None
    observed_utc: str | None
    monotonic_ns: int
    after_gap: bool

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class ReplayResult:
    """Summary returned after replaying one serial-capture JSONL file."""

    state: "MonitorState"
    session_metadata: Mapping[str, object]
    traffic_events: int
    rx_chunks: int
    rx_bytes: int
    parsed_frames: int
    malformed_lines: int
    trailing_bytes: bytes
    last_monotonic_ns: int | None

    def typed_snapshot(self) -> StoveSnapshot:
        """Return the final view on the capture's own clock."""

        return self.state.typed_snapshot(now_monotonic_ns=self.last_monotonic_ns or 0)

    def to_dict(self) -> dict[str, object]:
        """Return the replay summary, final typed view and bounded alarm history."""

        return {
            "session_metadata": dict(self.session_metadata),
            "traffic_events": self.traffic_events,
            "rx_chunks": self.rx_chunks,
            "rx_bytes": self.rx_bytes,
            "parsed_frames": self.parsed_frames,
            "malformed_lines": self.malformed_lines,
            "trailing_bytes_hex": self.trailing_bytes.hex().upper(),
            "last_monotonic_ns": self.last_monotonic_ns,
            "snapshot": self.typed_snapshot().to_dict(),
            "alarm_history": [event.to_dict() for event in self.state.alarm_history],
        }


# Identity is session metadata. A changing identity invalidates earlier samples.
_IDENTITY = (0x00, 0x08, 0x0B, 0x0C, 0x0D, 0x0E)
# A conservative gap cutoff. Median adjacent 2.06 cooldown samples are ~257 ms apart.
_MAX_SLOT_GAP_NS = 1_000_000_000
_FORMAT04_WORD_PAIRS = {
    0x0D: "ash level",
    0x10: "feed on raw",
    0x12: "feed off raw",
}


class MonitorState:
    """Latest-value state assembled from addressed and telemetry responses."""

    def __init__(
        self,
        *,
        stale_after: float = 10.0,
        format04_indicator_hold: float = FORMAT04_INDICATOR_HOLD_SECONDS,
        profile: ControllerProfile | None = None,
    ):
        if (
            isinstance(stale_after, bool)
            or not isinstance(stale_after, (int, float))
            or not math.isfinite(stale_after)
        ):
            raise ValueError("stale_after must be a finite number")
        if stale_after <= 0:
            raise ValueError("stale_after must be greater than zero")
        if (
            isinstance(format04_indicator_hold, bool)
            or not isinstance(format04_indicator_hold, (int, float))
            or not math.isfinite(format04_indicator_hold)
        ):
            raise ValueError("format04_indicator_hold must be a finite number")
        if format04_indicator_hold <= 0:
            raise ValueError("format04_indicator_hold must be greater than zero")
        self.stale_after = float(stale_after)
        self.format04_indicator_hold = float(format04_indicator_hold)
        self.profile = profile
        self.controller: dict[int, int] = {}
        self.telemetry: dict[int, int] = {}
        self.status: dict[str, bytes] = {}
        # RX traffic can precede identification by several seconds. Keep
        # the two possible sources separate until CR08 establishes a layout.
        self._alarm_history: dict[int, deque[AlarmObservation]] = {
            0x08: deque(maxlen=256),
            0x13: deque(maxlen=256),
        }
        self.frame_count = 0
        self.addressed_frame_count = 0
        self.telemetry_frame_count = 0
        self.status_frame_count = 0
        self.last_monotonic_ns: int | None = None
        self.last_observed_utc: str | None = None
        self.diagnostic_bytes: dict[int, int] = {}
        self._sample_times: dict[str, int] = {}
        self._latest_sample_address: int | None = None
        self._display_source: str | None = None
        self._telemetry_sweeps: dict[int, int] = {}
        self._sweep = 0
        self._previous_slot: int | None = None
        self._t08_latest_sample_ns: int | None = None
        self._t08_bit_last_on_ns: list[int | None] = [None] * 8

    def discard_incomplete_pairs(self) -> None:
        """Start a new sequence after a receive error or stream interruption."""

        self._previous_slot = None

    def _clear_samples(self) -> None:
        self.controller.clear()
        self.telemetry.clear()
        self.diagnostic_bytes.clear()
        self.status.clear()
        self._sample_times.clear()
        for history in self._alarm_history.values():
            history.clear()
        self._telemetry_sweeps.clear()
        self.discard_incomplete_pairs()
        self._latest_sample_address = None
        self._display_source = None
        self._t08_latest_sample_ns = None
        self._t08_bit_last_on_ns = [None] * 8

    @property
    def alarm_history(self) -> tuple[AlarmObservation, ...]:
        """Up to 256 observed changes in this session, oldest first."""

        profile, _ = self._layout()
        if profile is None:
            return ()
        source = 0x08 if profile.telemetry_layout is TelemetryLayout.FORMAT_04 else 0x13
        return tuple(self._alarm_history[source])

    def _record_alarm(self, address: int, value: int, now: int) -> None:
        history = self._alarm_history[address]
        source = f"T{address:02X}"
        prior = self._sample_times.get(source)
        gap = prior is not None and (now - prior) / 1e9 >= self.stale_after
        early = address == 0x08
        mask = self._format04_indicator_mask() if early else None
        if history and not gap:
            last = history[-1]
            unchanged = mask == last.indicator_mask if early else value == last.raw
            if unchanged:
                return
        history.append(
            AlarmObservation(source, value, mask, self.last_observed_utc, now, gap)
        )

    def _record_slot(self, address: int, observed_ns: int) -> None:
        previous = self._previous_slot
        if (
            previous is None
            or address != previous + 1
            or observed_ns - self._sample_times[f"T{previous:02X}"] >= _MAX_SLOT_GAP_NS
        ):
            self._sweep += 1
        self._telemetry_sweeps[address] = self._sweep
        self._previous_slot = address

    def observe(
        self,
        frame: ResponseFrame,
        *,
        monotonic_ns: int | None = None,
        created_utc: str | None = None,
    ) -> None:
        """Apply one parsed frame without discarding its raw byte values."""

        if not isinstance(frame, (AddressedResponse, TelemetryResponse, StatusResponse)):
            raise TypeError(f"unsupported monitor frame: {type(frame).__name__}")
        observed_ns = time.perf_counter_ns() if monotonic_ns is None else monotonic_ns
        if (
            isinstance(observed_ns, bool)
            or not isinstance(observed_ns, int)
            or observed_ns < 0
        ):
            raise ValueError("monotonic_ns must be a nonnegative integer")
        if self.last_monotonic_ns is not None and observed_ns < self.last_monotonic_ns:
            raise ValueError("monotonic_ns decreased during monitoring")
        self.last_monotonic_ns = observed_ns
        self.last_observed_utc = _utc_now() if created_utc is None else created_utc or None
        self.frame_count += 1

        if isinstance(frame, AddressedResponse):
            self.addressed_frame_count += 1
            if frame.unit == "C" and frame.opcode == "R":
                if (
                    frame.address in _IDENTITY
                    and frame.address in self.controller
                    and self.controller[frame.address] != frame.value
                ):
                    self._clear_samples()
                self.controller[frame.address] = frame.value
                self._sample_times[f"CR{frame.address:02X}"] = observed_ns
            elif frame.unit == "D" and frame.opcode == "W":
                self.diagnostic_bytes[frame.address] = frame.value
                if 0x18 <= frame.address <= 0x1F:
                    self._latest_sample_address = frame.address
                self._sample_times[f"DW{frame.address:02X}"] = observed_ns
            return
        if isinstance(frame, TelemetryResponse):
            self.telemetry_frame_count += 1
            for offset, value in enumerate(frame.values):
                address = frame.index + offset
                if address <= 0xFF:
                    self.telemetry[address] = value
                    if address <= 0x1E:
                        self._record_slot(address, observed_ns)
                    if address in (0x07, 0x20):
                        self._display_source = f"T{address:02X}"
                    if address == 0x08:
                        self._t08_latest_sample_ns = observed_ns
                        for bit in range(8):
                            if value & (1 << bit):
                                self._t08_bit_last_on_ns[bit] = observed_ns
                    if address in (0x08, 0x13):
                        self._record_alarm(address, value, observed_ns)
                    self._sample_times[f"T{address:02X}"] = observed_ns
            return
        if isinstance(frame, StatusResponse):
            self.status_frame_count += 1
            self.status[frame.kind] = frame.payload
            self._sample_times[frame.kind] = observed_ns
            return

    def telemetry_observed_monotonic_ns(self, index: int) -> int | None:
        """Return when a specific telemetry byte was most recently observed.

        Overall snapshot freshness can be advanced by an addressed response or
        an unrelated telemetry field.  State-changing verification therefore
        needs the timestamp for the specific state or selection byte rather than the
        timestamp of the newest frame of any kind.
        """

        if isinstance(index, bool) or not isinstance(index, int):
            raise TypeError("telemetry index must be an integer")
        if not 0 <= index <= 0xFF:
            raise ValueError("telemetry index must be between 0x00 and 0xFF")
        return self._sample_times.get(f"T{index:02X}")

    def _layout(self) -> tuple[ControllerProfile | None, bool]:
        """Return a matching layout and whether the exact identity is known."""

        if self.profile is None and 0x08 not in self.controller:
            return None, False
        if self.profile is not None and PROFILES_BY_KEY.get(self.profile.key) != self.profile:
            return None, False
        candidates = (self.profile,) if self.profile is not None else PROFILES
        for profile in candidates:
            expected = (
                0, profile.data_format, profile.firmware_major, profile.firmware_minor,
                profile.reserved, profile.version_readback,
            )
            if all(self.controller.get(k, v) == v for k, v in zip(_IDENTITY, expected)):
                confirmed = self.profile is not None or all(k in self.controller for k in _IDENTITY)
                return profile, confirmed
        return None, False

    def _freshness(self, now_monotonic_ns: int) -> tuple[float | None, bool]:
        if self.last_monotonic_ns is None:
            return None, True
        age = max(
            0.0,
            (now_monotonic_ns - self.last_monotonic_ns) / 1_000_000_000,
        )
        return age, age >= self.stale_after

    def _format04_indicator_mask(self) -> int | None:
        """Return T08 bits observed recently enough to span a dark flash phase.

        The age calculation uses the latest *observed T08 sample*, not wall
        time.  If serial traffic stops, the overall snapshot becomes stale but
        a previously observed alarm is not falsely reported as cleared.
        """

        if self._t08_latest_sample_ns is None:
            return None
        hold_ns = int(self.format04_indicator_hold * 1_000_000_000)
        mask = 0
        for bit, last_on_ns in enumerate(self._t08_bit_last_on_ns):
            if (
                last_on_ns is not None
                and self._t08_latest_sample_ns - last_on_ns <= hold_ns
            ):
                mask |= 1 << bit
        return mask

    def typed_snapshot(
        self,
        *,
        now_monotonic_ns: int | None = None,
    ) -> StoveSnapshot:
        """Return the profile-driven typed API view of the latest raw state."""

        now_ns = time.perf_counter_ns() if now_monotonic_ns is None else now_monotonic_ns
        if (
            isinstance(now_ns, bool)
            or not isinstance(now_ns, int)
            or now_ns < 0
        ):
            raise ValueError("now_monotonic_ns must be a nonnegative integer")
        if self.last_monotonic_ns is not None and now_ns < self.last_monotonic_ns:
            raise ValueError("snapshot clock precedes the latest observed frame")
        age_seconds, stale = self._freshness(now_ns)
        ages = {
            key: max(0, now_ns - observed) / 1_000_000_000
            for key, observed in self._sample_times.items()
        }
        profile, confirmed = self._layout()
        return decode_stove_snapshot(
            profile,
            self.controller,
            self.telemetry,
            self.status,
            diagnostic_bytes=self.diagnostic_bytes,
            sample_monotonic_ns=self._sample_times,
            sample_age_seconds=ages,
            stale_fields=tuple(key for key, age in ages.items() if age >= self.stale_after),
            fresh=not stale,
            age_seconds=round(age_seconds, 6) if age_seconds is not None else None,
            observed_utc=self.last_observed_utc,
            format04_indicator_mask=self._format04_indicator_mask(),
            format04_indicator_hold_seconds=self.format04_indicator_hold,
            telemetry_sweeps=self._telemetry_sweeps,
            latest_sample_address=self._latest_sample_address,
            profile_confirmed=confirmed,
            display_led_source=self._display_source,
        )

    def _decoded(self, view: StoveSnapshot) -> dict[str, object]:
        """Present the typed values using the monitor's historical JSON keys."""

        decoded: dict[str, object] = {
            "current_heat_level": view.current_heat_level,
            "target_heat_level": view.target_heat_level,
            "measurements": asdict(view.telemetry),
            "thermostat_demand": view.thermostat_demand,
            "thermostat_source": view.thermostat_source,
        }
        if view.flue_log_fields:
            decoded["flue_log_fields"] = asdict(view.flue_log_fields)
        if view.flue_monitor:
            decoded["flue_monitor"] = asdict(view.flue_monitor)
        for name, value in (
            ("panel_buttons", view.panel_buttons),
            ("physical_inputs", view.physical_inputs),
        ):
            if value is not None:
                decoded[name] = {**asdict(value), "raw": f"{value.raw:02X}"}
        if view.thermostat_open is not None:
            decoded["thermostat_open"] = view.thermostat_open
        if view.thermostat_source == "CR06":
            decoded["thermostat_register_raw"] = f"{self.controller[0x06]:02X}"
        if view.operating_state:
            decoded["operating_state"] = asdict(view.operating_state)
        if view.igniter_state:
            decoded["bixcheck_55_igniter_display"] = asdict(view.igniter_state)
        alarms = view.alarms
        if alarms.raw is not None:
            alarm_status: dict[str, object] = {
                "source": alarms.raw_source,
                "raw": f"{alarms.raw:02X}",
                "decoded": False,
                "evidence": "BixCheck displays Alarm mode as raw hexadecimal",
            }
            if alarms.firebox_door_warning is not None:
                alarm_status.update(
                    firebox_door_warning=alarms.firebox_door_warning,
                    decoded_mask="08",
                )
            decoded["alarm_status"] = alarm_status
        if alarms.indicator_active_mask is not None:
            decoded["fault_indicators"] = {
                "source": alarms.indicator_source,
                "instantaneous_raw": f"{alarms.indicator_instantaneous_raw:02X}",
                "active_mask": f"{alarms.indicator_active_mask:02X}",
                "hold_seconds": alarms.indicator_hold_seconds,
                "lights": list(alarms.indicator_lights),
                "fault_code": alarms.fault_code,
                "fault_label": alarms.fault_label,
                "evidence": alarms.fault_evidence,
                "recognized": decode_format04_indicator_mask(alarms.indicator_active_mask).recognized,
            }
            decoded["warning_flash_bits"] = {
                "firebox_door": alarms.firebox_door_warning,
                "ash_drawer": alarms.ash_drawer_warning,
                "feeder_wheel": alarms.feeder_wheel_warning,
            }
        if view.format04_state_candidate:
            decoded["format04_state_candidate"] = asdict(view.format04_state_candidate)
        profile, _ = self._layout()
        if profile and profile.telemetry_layout is TelemetryLayout.FORMAT_04:
            format04: dict[str, object] = {}
            for index, name in (
                (0x03, "fan_trim_raw"),
                (0x04, "feed_trim_raw"),
                (0x06, "firebox_related_raw"),
            ):
                if index in self.telemetry and f"T{index:02X}" not in view.stale_fields:
                    format04[name] = self.telemetry[index]
            if (state_raw := view.telemetry.format04_state_raw) is not None:
                format04.update(
                    state_source="T0C",
                    state_raw=f"{state_raw:02X}",
                    thermostat_open=bool(state_raw & 0x08),
                    thermostat_telemetry_raw=f"{state_raw:02X}",
                )
            if (t09 := view.telemetry.format04_t09_raw) is not None:
                format04.update(
                    t09_nonstate_raw=t09, t09_meaning_unresolved_raw=t09, t09_discriminating=False
                )
            for index, name in ((0x09, "fan_pot_raw"), (0x0A, "feed_pot_raw")):
                if index in self.controller and f"CR{index:02X}" not in view.stale_fields:
                    format04[name] = self.controller[index]
            if format04:
                decoded["format04_live_correlations"] = format04
        return decoded

    def snapshot(
        self,
        *,
        now_monotonic_ns: int | None = None,
        generated_utc: str | None = None,
        source: str = "live",
    ) -> dict[str, object]:
        """Return a lossless latest-value snapshot with freshness diagnostics."""

        view = self.typed_snapshot(now_monotonic_ns=now_monotonic_ns)
        profile, confirmed = self._layout()
        words: dict[str, object] = {}
        pairs = (
            _FORMAT04_WORD_PAIRS
            if profile and profile.telemetry_layout is TelemetryLayout.FORMAT_04
            else TELEMETRY_WORD_PAIRS
        )
        for high_index, label in pairs.items():
            if view.same_sweep(high_index, high_index + 1):
                value = combine_telemetry_word(
                    self.telemetry[high_index], self.telemetry[high_index + 1]
                )
                word: dict[str, object] = {
                    "value": value,
                    "hex": f"{value:04X}",
                }
                if profile:
                    word["label"] = label
                else:
                    word["candidate_label_from_later_formats"] = label
                words[f"T{high_index:02X}/T{high_index + 1:02X}"] = word

        return {
            "schema": MONITOR_SNAPSHOT_SCHEMA,
            "source": source,
            "generated_utc": generated_utc or _utc_now(),
            "last_observed_utc": self.last_observed_utc,
            "fresh": view.fresh,
            "stale": not view.fresh,
            "age_seconds": view.age_seconds,
            "sample_monotonic_ns": dict(view.sample_monotonic_ns),
            "sample_age_seconds": dict(view.sample_age_seconds),
            "stale_fields": list(view.stale_fields),
            "diagnostic_bytes": _hex_map("DW", self.diagnostic_bytes),
            "telemetry_sweeps": {f"T{k:02X}": v for k, v in view.telemetry_sweeps.items()},
            "stale_after_seconds": self.stale_after,
            "profile": profile.to_dict() if profile and confirmed else None,
            "data_format": f"{view.data_format:02X}" if view.data_format is not None else None,
            "frame_counts": {
                "total": self.frame_count,
                "addressed": self.addressed_frame_count,
                "telemetry": self.telemetry_frame_count,
                "status": self.status_frame_count,
            },
            "controller_registers": _hex_map("CR", self.controller),
            "telemetry_bytes": _hex_map("T", self.telemetry),
            "telemetry_words": words,
            "status_payloads": {
                kind: payload.decode("ascii", errors="backslashreplace")
                for kind, payload in sorted(self.status.items())
            },
            "decoded": self._decoded(view),
            "evidence_boundary": (
                "Raw values are preserved. Named format-04 fields use the recovered "
                "2.02 firmware and observations on serial 5215. Light positions "
                "1, 4, 5 and 8 have direct evidence. A pattern alone cannot prove a fault."
                if profile and profile.telemetry_layout is TelemetryLayout.FORMAT_04
                else (
                    "Raw values are preserved. Named format-05/07 telemetry fields and "
                    "conversions come from recovered BixCheck software and firmware paths; "
                    "physical meanings remain bounded by explicit live correlations."
                    if profile and profile.telemetry_layout is TelemetryLayout.BIXCHECK_5
                    else "Raw values are preserved; telemetry meaning is unresolved until "
                    "the controller data format is identified."
                )
            ),
        }


class JsonlMonitorRecorder:
    """Write durable monitor snapshots without silently replacing a session."""

    def __init__(
        self,
        path: str | Path,
        *,
        metadata: Mapping[str, object] | None = None,
        overwrite: bool = False,
    ):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._stream: TextIO = self.path.open(
            "w" if overwrite else "x", encoding="utf-8", newline="\n"
        )
        self._sequence = 0
        self._write(
            {
                "schema": MONITOR_LOG_SCHEMA,
                "event": "session",
                "created_utc": _utc_now(),
                "metadata": dict(metadata or {}),
            }
        )

    def _write(self, event: Mapping[str, object]) -> None:
        self._stream.write(json.dumps(dict(event), sort_keys=True) + "\n")
        self._stream.flush()

    def record(self, snapshot: Mapping[str, object]) -> None:
        self._sequence += 1
        self._write(
            {
                "schema": MONITOR_LOG_SCHEMA,
                "event": "snapshot",
                "sequence": self._sequence,
                "snapshot": dict(snapshot),
            }
        )

    def close(self) -> None:
        if not self._stream.closed:
            self._stream.close()


def format_monitor_summary(snapshot: Mapping[str, object]) -> str:
    """Return a compact human-readable status line for one snapshot."""

    decoded = snapshot.get("decoded")
    decoded = decoded if isinstance(decoded, Mapping) else {}
    physical = decoded.get("physical_inputs")
    physical = physical if isinstance(physical, Mapping) else {}
    format04 = decoded.get("format04_live_correlations")
    format04 = format04 if isinstance(format04, Mapping) else {}
    operating = decoded.get("operating_state")
    operating = operating if isinstance(operating, Mapping) else {}
    candidate = decoded.get("format04_state_candidate")
    candidate = candidate if isinstance(candidate, Mapping) else {}
    warnings = decoded.get("warning_flash_bits")
    warnings = warnings if isinstance(warnings, Mapping) else {}
    alarm = decoded.get("alarm_status")
    alarm = alarm if isinstance(alarm, Mapping) else {}
    fault = decoded.get("fault_indicators")
    fault = fault if isinstance(fault, Mapping) else {}

    freshness = "STALE" if snapshot.get("stale") else "fresh"
    age = snapshot.get("age_seconds")
    age_text = "unknown" if age is None else f"{float(age):.2f}s"
    parts = [
        str(snapshot.get("last_observed_utc") or snapshot.get("generated_utc") or "unknown-time"),
        freshness,
        f"age={age_text}",
    ]
    if operating.get("label"):
        parts.append(f"state={operating['label']}")
    elif candidate.get("code") and candidate.get("code") != "unclassified":
        parts.append(f"state-candidate={candidate['code']}")
    for name in ("current", "target"):
        if (level := decoded.get(f"{name}_heat_level")) is not None:
            parts.append(f"{name}={level}")
    if physical:
        parts.extend(
            (
                "door=" + ("open" if physical.get("firebox_door_open") else "closed"),
                "drawer=" + ("open" if physical.get("ash_drawer_open") else "closed"),
                "fuel=" + ("corn" if physical.get("fuel_a_corn") else "wood"),
            )
        )
    if "thermostat_open" in decoded:
        parts.append("thermostat=" + ("open" if decoded["thermostat_open"] else "closed"))
    elif "thermostat_open" in format04:
        parts.append(
            "thermostat=" + ("open" if format04["thermostat_open"] else "closed")
        )
    if warnings.get("firebox_door") or alarm.get("firebox_door_warning"):
        parts.append("door-warning=on")
    if warnings.get("ash_drawer"):
        parts.append("drawer-warning=on")
    if warnings.get("feeder_wheel"):
        parts.append("feeder-warning=on")
    if fault.get("fault_code"):
        parts.append(f"fault={fault['fault_code']}")
    elif fault.get("lights"):
        lights = ",".join(str(item) for item in fault["lights"])
        parts.append(f"fault-lights={lights}")
    if "fan_pot_raw" in format04:
        parts.append(f"fan-pot={format04['fan_pot_raw']}")
    elif "fan_trim_raw" in format04:
        parts.append(f"fan-trim={format04['fan_trim_raw']}")
    if "feed_pot_raw" in format04:
        parts.append(f"feed-pot={format04['feed_pot_raw']}")
    elif "feed_trim_raw" in format04:
        parts.append(f"feed-trim={format04['feed_trim_raw']}")
    counts = snapshot.get("frame_counts")
    if isinstance(counts, Mapping):
        parts.append(f"frames={counts.get('total', 0)}")
    return " ".join(parts)


def replay_capture(
    path: str | Path,
    *,
    stale_after: float = 10.0,
    format04_indicator_hold: float = FORMAT04_INDICATOR_HOLD_SECONDS,
    on_snapshot: Callable[[StoveSnapshot], None] | None = None,
    on_frame: Callable[[ResponseFrame], None] | None = None,
) -> ReplayResult:
    """Replay RX chunks from one serial capture or audit, without opening a port.

    Older captures may omit schema tags, timestamps or the session header.
    Decoded snapshots cannot reconstruct the original byte stream.
    For each parsed RX frame, on_frame receives the original response, including
    EEPROM reads omitted from snapshots. Then on_snapshot receives the typed
    view at its recorded timestamp. No sleeping or serial access occurs.
    """

    source = Path(path)
    state = MonitorState(
        stale_after=stale_after,
        format04_indicator_hold=format04_indicator_hold,
    )
    session_metadata: Mapping[str, object] = {}
    traffic_events = 0
    rx_chunks = 0
    rx_bytes = 0
    parsed_frames = 0
    malformed_lines = 0
    buffer = bytearray()
    last_monotonic_ns: int | None = None
    schema: str | None = None
    has_session = False
    previous_ns: int | None = None
    previous_sequence: int | None = None

    with source.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON on line {line_number}") from exc
            if not isinstance(event, dict):
                raise ValueError(f"expected a JSON object on line {line_number}")
            kind = event.get("event")
            if kind == "snapshot" or event.get("schema") in (
                MONITOR_LOG_SCHEMA, MONITOR_SNAPSHOT_SCHEMA
            ):
                raise ValueError(
                    f"decoded monitor snapshot on line {line_number}: replay requires "
                    "a raw serial capture (--traffic-log) or serial audit"
                )
            if "schema" in event:
                declared = event["schema"]
                if declared not in (JsonlTrafficRecorder.SCHEMA, AuditTrail.SCHEMA):
                    raise ValueError(
                        f"unsupported replay schema {declared!r} on line {line_number}"
                    )
                if schema is not None and declared != schema:
                    raise ValueError(f"mixed serial schemas on line {line_number}")
                schema = declared
            if kind == "session":
                if has_session or traffic_events:
                    raise ValueError(f"unexpected session header on line {line_number}")
                has_session = True
                metadata = event.get("metadata", {})
                if not isinstance(metadata, dict):
                    raise ValueError(f"invalid session metadata on line {line_number}")
                session_metadata = metadata
                continue
            if kind != "traffic":
                raise ValueError(f"expected serial traffic on line {line_number}")

            direction = event.get("direction")
            if direction not in ("rx", "tx"):
                raise ValueError(f"invalid traffic direction on line {line_number}")
            if "sequence" in event:
                sequence = event["sequence"]
                if type(sequence) is not int or sequence < 1:
                    raise ValueError(f"invalid traffic sequence on line {line_number}")
                if previous_sequence is not None and sequence != previous_sequence + 1:
                    raise ValueError(f"discontinuous traffic sequence on line {line_number}")
                previous_sequence = sequence
            elif previous_sequence is not None:
                previous_sequence += 1

            event_ns = event.get("monotonic_ns")
            if event_ns is not None:
                if type(event_ns) is not int or event_ns < 0:
                    raise ValueError(f"invalid monotonic_ns on line {line_number}")
                if previous_ns is not None and event_ns < previous_ns:
                    raise ValueError(f"monotonic_ns decreased on line {line_number}")
                previous_ns = event_ns
            try:
                data = bytes.fromhex(event["data_hex"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(
                    f"invalid {direction.upper()} data_hex on line {line_number}"
                ) from exc
            byte_count = event.get("byte_count", len(data))
            if type(byte_count) is not int or byte_count != len(data):
                raise ValueError(f"invalid byte_count on line {line_number}")
            traffic_events += 1
            if direction == "tx":
                # Unanswered requests advance the capture clock without
                # refreshing any RX samples. TX-only files have no RX clock.
                if last_monotonic_ns is not None and event_ns is not None:
                    last_monotonic_ns = event_ns
                continue
            rx_chunks += 1
            rx_bytes += len(data)
            buffer.extend(data)
            if event_ns is not None:
                last_monotonic_ns = event_ns
            created_utc = event.get("created_utc")
            created_text = created_utc if isinstance(created_utc, str) else None

            while True:
                delimiters = [
                    position
                    for marker in (b"\r", b"\n")
                    if (position := buffer.find(marker)) >= 0
                ]
                if not delimiters:
                    break
                end = min(delimiters)
                raw = bytes(buffer[:end])
                del buffer[: end + 1]
                while buffer[:1] in (b"\r", b"\n"):
                    del buffer[:1]
                if not raw:
                    continue
                try:
                    frame = parse_response_line(raw)
                except ValueError:
                    malformed_lines += 1
                    state.discard_incomplete_pairs()
                    continue
                # An untimed capture must not depend on the host's replay speed.
                state.observe(
                    frame, monotonic_ns=last_monotonic_ns or 0, created_utc=created_text or ""
                )
                parsed_frames += 1
                if on_frame is not None:
                    on_frame(frame)
                if on_snapshot is not None:
                    on_snapshot(state.typed_snapshot(now_monotonic_ns=last_monotonic_ns or 0))

    if not traffic_events and not has_session:
        raise ValueError("empty replay input: expected a serial capture or audit")

    return ReplayResult(
        state=state,
        session_metadata=session_metadata,
        traffic_events=traffic_events,
        rx_chunks=rx_chunks,
        rx_bytes=rx_bytes,
        parsed_frames=parsed_frames,
        malformed_lines=malformed_lines,
        trailing_bytes=bytes(buffer),
        last_monotonic_ns=last_monotonic_ns,
    )
