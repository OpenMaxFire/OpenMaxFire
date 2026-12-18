"""Read-only probes for the v0.11 telemetry audit. From OpenMaxFire root, run with PYTHONPATH=src."""
import collections
import csv
import json
import re
import struct
import zipfile
from pathlib import Path
from openmaxfire.profiles import PROFILES
from openmaxfire.monitor import MonitorState, replay_capture
from openmaxfire.protocol import parse_response_line

root = Path("reverse-engineering")
for v in ["5.0.21", "5.5.00", "5.5.01"]:
    with (root / "bixcheck" / v / "data-elements.csv").open(encoding="utf-8") as f:
        records = [row for row in csv.DictReader(f) if row["table"] == "telemetry"]
    print(v, "telemetry rows", len(records), dict(collections.Counter(row["unit"] for row in records)))

with (root / "firmware/emulation/deep/telemetry-slot-matrix.csv").open(encoding="utf-8") as f:
    records = list(csv.DictReader(f))
for p in PROFILES:
    slots = [row for row in records if row["version"] == p.firmware_version]
    assert all(r["sender_seen"] == "yes" and not r["error"] for r in slots)
    assert [int(row["index"], 16) for row in slots] == list(range(p.telemetry_last_periodic + 1))
    print(p.key, "periodic slots", len(slots))

path = Path("research/live/2026-08-30-fw206-compatibility/live-qualification/checksum-valid-cooldown-traffic.jsonl")
result = replay_capture(path)
s = result.state.typed_snapshot(now_monotonic_ns=result.last_monotonic_ns)
print("2.06 replay", result.parsed_frames, "frames,", result.malformed_lines, "malformed,", len(result.trailing_bytes), "trailing bytes,", s.profile_key, s.operating_state)
with path.open() as f:
    rx = b"".join(bytes.fromhex(event["data_hex"]) for event in map(json.loads, f) if event.get("direction") == "rx")
frames = rx.splitlines()
for prefix in [b"T", b"DW"]:
    counts = collections.Counter(x[:-2].upper().decode() for x in frames if re.fullmatch(prefix + rb"[0-9A-Fa-f]{4}", x))
    print(prefix, sum(counts.values()), "frames, by index", dict(sorted(counts.items())))
print("T14 samples", collections.Counter(x.decode() for x in frames if x.startswith(b"T14")))
print("T09 samples", collections.Counter(x.decode() for x in frames if x.startswith(b"T09")))

print("Separate physical capture of display events")
events_path = path.parent.parent / "initial-identification/cooldown-monitor-traffic.jsonl"
with events_path.open() as f:
    event_rx = b"".join(bytes.fromhex(event["data_hex"]) for event in map(json.loads, f) if event.get("direction") == "rx")
print("T20 samples", collections.Counter(line.decode() for line in event_rx.splitlines() if line.startswith(b"T20")))

print("Synthetic samples below do not come from the stove.")
for p in PROFILES[1:]:
    m = MonitorState(profile=p)
    m.observe(parse_response_line("T1E0A"), monotonic_ns=0)
    print(p.key, "T1E synthetic value", m.typed_snapshot(now_monotonic_ns=1).telemetry.lean_burn_drop_limit)
m = MonitorState(profile=PROFILES[1])
for i, line in enumerate(("T0943", "T0A12", "T0BFF", "DW0501")):
    m.observe(parse_response_line(line), monotonic_ns=i)
print("2.06 view after DW0501", m.snapshot(now_monotonic_ns=4)["frame_counts"], m.snapshot(now_monotonic_ns=4)["controller_registers"], m.snapshot(now_monotonic_ns=4)["status_payloads"])
m.observe(parse_response_line("T0A13"), monotonic_ns=20_000_000_000)
m.observe(parse_response_line("CR0000"), monotonic_ns=20_000_000_001)
s = m.typed_snapshot(now_monotonic_ns=20_000_000_002)
print("mixed word after T0A13", hex(s.telemetry.ash_level), "fresh", s.fresh, "state", s.operating_state, "last T09 ns", m.telemetry_observed_monotonic_ns(9))
m.observe(parse_response_line("T0B00"), monotonic_ns=20_000_000_003)
print("complete word after T0B00", hex(m.typed_snapshot(now_monotonic_ns=20_000_000_004).telemetry.ash_level))

print("Static vendor package checks. No executable is launched.")
def pe_sections(image):
    hdr = struct.unpack_from("<I", image, 0x3c)[0]
    n = struct.unpack_from("<H", image, hdr + 6)[0]
    opt_size = struct.unpack_from("<H", image, hdr + 20)[0]
    image_base = struct.unpack_from("<I", image, hdr + 24 + 28)[0]
    for i in range(n):
        at = hdr + 24 + opt_size + 40*i
        title, size, rva, raw_size, file_offset = struct.unpack_from("<8sIIII", image, at)
        yield title.rstrip(b"\0").decode(), (image_base + rva, image[file_offset:file_offset+raw_size])

def verify_records(name, image):
    v, scale, fmt = {
        "BixCheck_5021.exe": ("5.0.21", 0x44044c, 0x4403f2),
        "BixCheck_080206.exe": ("5.5.00", 0x443fe4, 0x443f8a),
        "BixCheck_080315.exe": ("5.5.01", 0x444fe4, 0x444f8a),
    }[name]
    parts = dict(pe_sections(image))
    base, data = parts[".data"]
    rb, ro = parts[".rdata"]
    tb, text = parts[".text"]
    directory = root / "bixcheck" / v
    with (directory / "data-elements.csv").open(encoding="utf-8") as f:
        telemetry = [row for row in csv.DictReader(f) if row["table"] == "telemetry"]
    for r in telemetry:
        i = int(r["section_offset"], 0)
        assert data[i+1:i+33].split(b"\0")[0].decode() == r["label"]
        assert chr(data[i+0x48]) == r["unit"] and data[i+0x49] == int(r["address"])
    keys = [hex(base + int(telemetry[i]["section_offset"], 0) + 0x49) for i in (0,11,19)]
    special = {"5.0.21": 0x43d7a1, "5.5.00": 0x440b61, "5.5.01": 0x440cc1}[v]
    index = (special-int(keys[0],16))//88
    assert data[special-base] == int(telemetry[index]["address"])
    print(v, "LED redirect comparison references row", index, telemetry[index]["label"], hex(data[special-base]))
    floats = tuple(struct.unpack_from("<f", ro, scale-rb+i)[0] for i in (0,24,28))
    assert floats == (60.,255.,30.)
    assert ro[fmt-rb:].split(b"\0")[0] == b"%u: %+0.1f %c"
    count = 0
    for line in (directory / "telemetry-core.asm").read_text().splitlines():
        parts = line.strip().split("\t")
        if len(parts) < 2 or not parts[0].endswith(":") or not parts[0][:-1].isalnum():
            continue
        raw = bytes.fromhex(parts[1])
        pos = int(parts[0][:-1],16)-tb
        assert text[pos:pos+len(raw)] == raw
        count += len(raw)
    print(v, len(telemetry), "table labels and addresses checked. Row 0,11,19 address bytes", keys, "trim factors", floats, "preserved assembly bytes checked", count)

for z in sorted(Path("preservation/original/vendor-packages").glob("*.zip")):
    with zipfile.ZipFile(z) as package:
        for name in package.namelist():
            if name.lower().endswith(".exe"):
                exe = package.read(name)
                verify_records(name, exe)
                print(name, "signed one-decimal trim formats", exe.count(b"%u: %+0.1f %c"), exe.count(b"%u, %+0.1f"))

print("Synthetic samples below do not come from the stove.")
for p in PROFILES[1:]:
    m = MonitorState(profile=p)
    for line in ("T0943", "T1406", "T027F", "T0380", "T0700", "T2002"):
        m.observe(parse_response_line(line), monotonic_ns=10_000)
    s = m.typed_snapshot(now_monotonic_ns=10_001)
    print(p.key, "current, target, flag_mode", s.current_heat_level, s.target_heat_level, s.telemetry.flag_mode, "fan/feed trims", s.telemetry.fan_trim_percent, s.telemetry.feed_trim_percent, "display, event", s.telemetry.display_led_raw, s.telemetry_bytes[32])
    counts = 0
    for raw in range(256):
        m.observe(parse_response_line(f"T02{raw:02X}"), monotonic_ns=10_002 + raw)
        typed = m.typed_snapshot(now_monotonic_ns=10_002 + raw)
        counts += (f"{typed.telemetry.fan_trim_percent:.1f}" != f"{raw * 60 / 255 - 30:.1f}")
    print("integer differences from vendor one-decimal trim", counts)
