"""Run `python examples/replay_control.py` from an installed source checkout.

Analyze previously recorded buttons and replies. No serial port, control
session, simulated controller or command executor is involved.
"""

from dataclasses import dataclass, field
from itertools import groupby
import json
from pathlib import Path

from openmaxfire import (
    PROFILES_BY_KEY, ControlSample, RemoteButton, decode_operating_state,
    evaluate_control_step, replay_capture,
)
from openmaxfire.protocol import (
    REMOTE_BUTTON_REGISTER, ResponseLineParser, TelemetryResponse, decode_register_request,
)


LIVE = Path(__file__).resolve().parents[1] / "research" / "live"
EARLY = LIVE / "2026-08-30-fw202-compatibility"
CAPTURES = EARLY / "captures"
SENSORS = EARLY / "j9-j10-startup-test"
LATER = LIVE / "2026-08-30-fw206-compatibility" / "live-qualification"

# Only group captures from the same recorder clock and incident. Keep the
# later passive monitor separate so it cannot turn a prior OFF into a pass.
RECORDINGS = {
    "Aug 23 validation": (
        LIVE / "2026-08-23-fw202-control-faults/validation/traffic.jsonl",
    ),
    "Aug 30 startup": (CAPTURES / "t0c-state-transition-traffic.jsonl",),
    "Aug 30 recovery": (
        CAPTURES / "recovery-off-traffic.jsonl",
        CAPTURES / "post-recovery-off-verification-traffic.jsonl",
    ),
    "J9/J10 startup": (SENSORS / "traffic.jsonl",),
    "J9/J10 recovery": (
        SENSORS / "manual-recovery-off-traffic.jsonl",
        SENSORS / "post-manual-recovery-traffic.jsonl",
    ),
    "J9/J10 later stability check": (SENSORS / "postrun-stability-traffic.jsonl",),
    "Before the unrecorded panel ON": (LATER / "input-matrix-traffic.jsonl",),
    "Panel startup and two remote OFF attempts": (
        LATER / "accidental-on-off-command-traffic.jsonl",
        LATER / "accidental-on-off-monitor-traffic.jsonl",
        LATER / "accidental-on-off-retry-command-traffic.jsonl",
        LATER / "accidental-on-off-retry-monitor-traffic.jsonl",
    ),
    "Cleanup check": (LATER / "post-accidental-start-cleanup-traffic.jsonl",),
    "Later passive observation": (LATER / "checksum-valid-cooldown-traffic.jsonl",),
}


@dataclass
class Interval:
    """One observation window ending before the next button or at EOF."""

    action: str | None = None
    sent_ns: int | None = None
    reads: int = 0
    rx_bytes: int = 0
    first_rx_ns: int | None = None
    states: list[ControlSample] = field(default_factory=list)
    targets: list[ControlSample] = field(default_factory=list)

    def relevant(self, action):
        return self.targets if action in ("up", "down") else self.states


@dataclass
class Recording:
    profile_key: str
    times: dict[int, str]
    windows: list[Interval]

    def baseline(self, index):
        # No cached value can span an intervening button.
        if index == 0:
            return None
        prior = self.windows[index - 1].relevant(self.windows[index].action)
        return prior[-1] if prior else None

    def evaluate(self, index):
        current = self.windows[index]
        if current.action is None:
            raise ValueError("a passive window contains no control step")
        return evaluate_control_step(
            current.action, PROFILES_BY_KEY[self.profile_key], self.baseline(index),
            current.relevant(current.action), sent_ns=current.sent_ns, timed_out=True,
        )


def replay(paths: tuple[Path, ...]) -> Recording:
    """Validate each archive, then recover the timing of TX and individual RX bytes."""

    identities = set()
    for path in paths:
        capture = replay_capture(path)
        if capture.malformed_lines or capture.trailing_bytes:
            raise ValueError(f"incomplete or malformed recording in {path.name}")
        if capture.rx_bytes:
            identities.add(capture.typed_snapshot().profile_key)
    if len(identities) != 1 or None in identities:
        raise ValueError("expected a single confirmed controller profile")
    profile = PROFILES_BY_KEY[identities.pop()]
    state, target = (0x0C, 0x0B) if profile.data_format == 4 else (0x09, 0x14)
    current = Interval()
    result = Recording(profile.key, {}, [current])
    previous_ns = -1
    for path in paths:
        parser = ResponseLineParser()
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                if not line.strip():
                    continue
                event = json.loads(line)
                if event["event"] == "session":
                    continue
                ns = event.get("monotonic_ns")
                if type(ns) is not int or ns < previous_ns or not event.get("created_utc"):
                    raise ValueError("missing timestamps or unordered capture clocks")
                previous_ns = ns
                data = bytes.fromhex(event["data_hex"])
                if event["direction"] == "tx":
                    request = decode_register_request(data)
                    if request.opcode == "R":
                        current.reads += 1
                        continue
                    if (request.unit, request.address) != ("C", REMOTE_BUTTON_REGISTER):
                        raise ValueError("unexpected non-button write")
                    if parser.pending:
                        raise ValueError("partial reply straddles a button")
                    current = Interval(RemoteButton(request.value).name.lower(), ns)
                    result.windows.append(current)
                    result.times[ns] = event["created_utc"]
                    continue
                if data and current.first_rx_ns is None:
                    current.first_rx_ns = ns
                current.rx_bytes += len(data)
                for frame in parser.feed(data):
                    if not isinstance(frame, TelemetryResponse):
                        continue
                    for slot, value in enumerate(frame.values, frame.index):
                        if slot in (state, target):
                            group = current.states if slot == state else current.targets
                            group.append(ControlSample(ns, slot, value))
                            result.times[ns] = event["created_utc"]
    return result


def describe(recording: Recording) -> list[str]:
    """Report observations separately from the common verifier's decisions."""

    lines = []
    # Group OFF attempts with no state readings, still evaluating each one.
    def group_key(item):
        index, window = item
        return None if window.action == "off" and not window.states else index

    for _, entries in groupby(enumerate(recording.windows), key=group_key):
        group = list(entries)
        index, window = group[0]
        if len(group) > 1:
            outcomes = {recording.evaluate(i).outcome.value for i, _ in group}
            lines.append(
                f"{recording.times[window.sent_ns]} to {recording.times[group[-1][1].sent_ns]} "
                f"{len(group)} OFF attempts  {', '.join(sorted(outcomes))}"
            )
            lines.append(f"  No state sample. Total RX bytes={sum(w.rx_bytes for _, w in group)}")
            continue
        if window.action:
            step = recording.evaluate(index)
            before = step.before
            age = f"{(window.sent_ns - before.monotonic_ns) / 1e9:.3f}s" if before else "missing"
            lines.append(
                f"{recording.times[window.sent_ns]} {window.action.upper()} "
                f"{step.outcome.value}  baseline age={age}"
            )
            if window.action == "on":
                later = recording.windows[index:]
                first = next((i for i, w in enumerate(later) if w.first_rx_ns is not None), None)
                if first is not None:
                    delay = (later[first].first_rx_ns - window.sent_ns) / 1e9
                    lines.append(f"  First recorded RX after {delay:.3f}s. Intervening buttons={first}")
        elif not window.rx_bytes:
            continue
        if not window.reads and not window.rx_bytes:
            lines.append("  No polling or received bytes in this window.")
        elif not window.states:
            lines.append(f"  No state sample. Reads={window.reads}  RX bytes={window.rx_bytes}")
        elif window.action == "off" and all(
            decode_operating_state(sample.value).phase not in ("off", "cooldown")
            for sample in window.states
        ):
            lines.append("  No shutdown observed in this window.")
        for label, samples in groupby(window.states, lambda s: decode_operating_state(s.value).label):
            group = list(samples)
            start = recording.times[group[0].monotonic_ns]
            end = recording.times[group[-1].monotonic_ns]
            if len(group) == 1:
                lines.append(f"  {label} (one sample) {start}")
            else:
                lines.append(f"  {label} ({len(group)} samples) {start} to {end}")
        if window.targets:
            levels = [(s.value & 7) + 1 for s in window.targets]
            lines.append("  Selected level " + " -> ".join(str(n) for n, _ in groupby(levels)))
    return lines


def main():
    print("Recorded observations only. Separate recordings can contain gaps.")
    print("Accepted means shutdown was observed. A later Off reading is reported separately.")
    for name, paths in RECORDINGS.items():
        recording = replay(paths)
        print(f"\n{name} ({recording.profile_key})")
        print("\n".join(describe(recording)))


if __name__ == "__main__":
    main()
