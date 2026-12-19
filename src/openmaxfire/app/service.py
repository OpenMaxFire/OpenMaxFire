"""Exclusive service workflow. Ordinary serial sessions never carry flash frames."""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
import json
import secrets
from struct import unpack
import time

from .. import migration, service_images as images
from ..backup import build_eeprom_backup
from ..client import MaxFireClient
from ..configuration import ConfigurationImage
from ..compatibility import PROJECT_CONTACT_EMAIL
from ..firmware_patch import detect_firmware_patch
from ..j3_service import J3Loader
from ..programmer import Pickit3, ProgrammerFactory, matching_dumps, validate_target, verified_readback
from ..profiles import PROFILES
from ..transport import JsonlTrafficRecorder, RecordingTransport, SerialSettings, SerialTransport, list_serial_ports
from .service_files import Capture, capture, digest, profile_settings


_OMF = images.OMF_LOADERS
_FORMATS = {p.firmware_version: p.data_format for p in PROFILES}
_UNSUPPORTED = (f"Unverified firmware. Only backup and flashing are available. Please email "
                f"{PROJECT_CONTACT_EMAIL} about this version before replacing it. Keep your full backup private.")


def _only(params, *names):
    if params.keys() - set(names):
        raise ValueError("Unexpected service parameter.")


def _port(name):
    if not isinstance(name, str) or name not in {p.device for p in list_serial_ports()}:
        raise ValueError("Choose an available J3 serial port.")
    return name


class SerialRelease:
    """Retain even a temporary probe until its transport actually closes."""

    def __init__(self):
        self.pending = None

    def close(self, transport):
        self.pending = transport
        self.finish()

    def finish(self):
        if self.pending is not None:
            self.pending.close()
            self.pending = None


def _service_port(settings, capture_path):
    if capture_path is None:
        return SerialTransport(settings)
    recorder = JsonlTrafficRecorder(capture_path, metadata={"baudrate": settings.baudrate})
    try:
        return RecordingTransport(SerialTransport(settings), recorder)
    except BaseException:
        recorder.close()
        raise


@contextmanager
def _loader(port, release, *, progress=None, capture_path=None):
    transport = _service_port(SerialSettings(_port(port), 9600, timeout=0.25, exclusive=True),
                              capture_path)
    try:
        yield J3Loader(transport, progress=progress)
    finally:
        release.close(transport)


def _write_app_settings(client, profile, before, after, *, delay):
    """Finish a confirmed OMF-BL update through the identified stock app.

    Never issue loader frames here. Verify the complete source before the
    first write, then change only the reviewed bytes. Never retry a write.
    """
    if (not ConfigurationImage(before).checksum_valid or not ConfigurationImage(after).checksum_valid
            or before[3:0x30] != after[3:0x30] or after[2] != profile.data_format):
        raise ValueError("Invalid J3 settings transition.")

    def check_app():
        if client.identify(request_delay=delay).profile != profile:
            raise ValueError("The running application differs from the planned target.")

    recovered = {}

    def read_all():
        # Only the unchanged 2.71 verification gets one extra AR for the
        # entire scan. Both identity checks and every byte must still match.
        if before == after and profile.firmware_version == "2.71":
            data = bytearray()
            for address in range(256):
                if address:
                    time.sleep(delay)
                try:
                    reply = client.query_register(address, unit="A", max_frames=24)
                except TimeoutError:
                    if recovered:
                        raise
                    time.sleep(delay)
                    reply = client.query_register(address, unit="A", max_frames=24)
                    recovered["settings_recovered_read"] = f"AR{address:02X}"
                data.append(reply.value)
            return bytes(data)
        data = client.read_eeprom(request_delay=delay)
        return bytes(data[i] for i in range(256))

    check_app()
    if read_all() != before:
        raise ValueError("The controller settings differ from the pre-flash backup. No settings sent.")
    check_app()
    if before == after:
        # A same-layout update needs only read commands after handoff.
        return {"settings_bytes_verified": 256, "settings_fields_written": 0,
                "settings_sha256": digest(after), **recovered}
    # Write the layout marker only after the mapped fields have stuck.
    # CW0100 asks this firmware to store its own checksum in A00 and A01.
    changed = [i for i in (*range(0x30, 256), 2) if before[i] != after[i]]
    for i in changed:
        response = client.write_register_verified(i, after[i], unit="A", settle_delay=delay * 3)
        if not response.verified:
            raise ValueError(f"Settings verification failed at A{i:02X}.")
    client.write_register(1, 0, unit="C")
    time.sleep(delay * 10)
    if read_all() != after:
        raise ValueError("The full settings readback or firmware checksum does not match the preview.")
    check_app()
    return {"settings_bytes_verified": 256, "settings_fields_written": len(changed),
            "settings_sha256": digest(after)}


def _apply_after_commit(port, version, before, after, *, release=None, capture_path=None):
    profile = next(p for p in PROFILES if p.firmware_version == version)
    # Remain silent through the loader's startup window. Reopen the same
    # exclusive endpoint at the target application's own UART rate.
    time.sleep(2.25)
    settings = SerialSettings(_port(port), profile.baudrates[0], timeout=1.5, exclusive=True)
    client = MaxFireClient(_service_port(settings, capture_path))
    try:
        # Startup latency varies.
        # The 2.06 bench application can be silent well past the loader
        # window. Retry only CR00, with both a time limit and an attempt cap.
        deadline = time.monotonic() + 48
        for attempt in range(16):
            try:
                client.query_register(0, max_frames=8)
                break
            except TimeoutError:
                if attempt == 15 or time.monotonic() >= deadline:
                    raise TimeoutError("New application did not answer. No settings sent.")
                time.sleep(1.5)
        return _write_app_settings(client, profile, before, after, delay=0.025)
    finally:
        (release or SerialRelease()).close(client)


@dataclass(frozen=True)
class _Plan:
    summary: dict
    image: bytes
    port: str | None
    settings: bytes | None = None


def _preserved(before, after, origin, note):
    return {
        "origin": origin, "source_format": before[2] if before else None,
        "target_format": after[2] if after else None, "safe": before is not None and before == after,
        "copied": 0, "defaulted": 0, "dropped": 0,
        "changed_bytes": sum(x != y for x, y in zip(before or b"", after or b"")),
        "source_sha256": digest(before) if before else None,
        "result_sha256": digest(after) if after else None, "warnings": [note],
    }


def _supplied(params):
    if "supplied" not in params:
        return None
    text = params["supplied"]
    if not isinstance(text, str) or not text.isascii() or not 0 < len(text) <= 524288:
        raise ValueError("Choose an Intel HEX file of at most 512 KiB.")
    return text.encode("ascii")


def plan_replacement(base, operation, loader, supplied, *, simulated):
    """Build a loader-only or restore result without a device or write grant."""
    if operation == "bootloader":
        target = images.compose_loader(base, loader, supplied=supplied, simulated=simulated)
        note = ("Only the bootloader changes. PICkit writes a reconstructed image and checks all sections. "
                "The logical application and EEPROM stay unchanged.")
    elif operation == "restore":
        if supplied is None:
            raise ValueError("Select the controller.hex file from a full backup.")
        target = images.compose_restore(base, supplied, simulated=simulated)
        note = ("Restore the saved application, loader and all settings. The current IDs and configuration "
                "are retained. Check calibration before use.")
    else:
        raise ValueError("Expected a bootloader change or restore")
    info = images.inspect_dump(target)
    before, after = images.split_dump(base)[0], images.split_dump(target)[0]
    if operation == "bootloader" and (before != after or info["loader"] != loader
                                     or images.logical_application(base) != images.logical_application(target)):
        raise ValueError("Bootloader-only plan would change the application or settings.")
    report = _preserved(before, after, operation, note)
    return target, info, report


def startup_warnings(version, loader):
    if version in _FORMATS and loader == "omf11":
        return ["Bench only. The emulator shows differences in the startup ADC selection "
                "or timing with v1.1. Serial replies do not verify sensor behavior."]
    return []


def plan_settings(raw, version, *, simulated, verified):
    """Use the same versioned mapping for offline and connected changes."""
    mapping = None
    if not simulated and verified:
        mapping = migration.model115_bench_migration(raw, _FORMATS[version], target_version=version)
        if mapping is not None:
            # Keep historical analysis possible with redacted identities.
            # Only a real layout change requires a matchable restore identity.
            migration.require_physical_serial(raw)
    return mapping or migration.migrate_settings(raw, images.template(version)), mapping


class Service:
    """A connection-local backup receipt and a single-use programming plan."""

    def __init__(self, directory: Path, *, release: SerialRelease | None = None):
        self.release = release or SerialRelease()
        self.directory = directory
        self.mode = self.phase = "disconnected"
        self.loader = "unknown"
        self.version = self.patch = self.format = self.port = None
        self.unsupported = False
        self.message = "Connect to a controller, use the simulator or select a PICkit 3."
        self.session = self.demo = self.programmer = None
        self.image = self.pending = self._awaiting_readback = None
        self.receipt: Capture | None = None
        self.plan: _Plan | None = None
        self.path = self.backup_kind = None
        self._paired: Capture | None = None
        self._paired_version = None
        self._patch_checked = False
        self._raw_source = None
        self._result = None

    @property
    def restricted(self):
        return self.unsupported or self.phase in ("programmer", "bootloader")

    @property
    def simulated(self):
        return self.mode == "sim"

    @property
    def power_5v(self):
        return self.mode == "pickit" and self.programmer.power_5v is True

    def running(self, session, demo):
        self.session, self.demo = session, demo
        self.mode = "sim" if demo is not None else "serial"
        self.phase = "application"
        self.version = session.profile.firmware_version
        self.format = session.profile.data_format
        self.port = session.connection.port
        self.message = ("Simulated controller. No hardware will be written." if self.simulated else
                        "J3 application mode. Use a PICkit 3 for a complete backup.")
        if self.simulated:
            self.loader, self.patch = "stock", 0

    def unknown_serial(self, detection, factory):
        self.mode, self.phase = "serial", "application"
        self.unsupported = True
        self.port = detection.port
        self.version = detection.identity.firmware_version
        self.format = detection.identity.data_format
        self._raw_source = detection, factory
        self.message = _UNSUPPORTED

    def _read_image(self, image):
        info = images.inspect_dump(image)
        self.version, self.loader = info["version"], info["loader"]
        self.format = info["format"]
        self.patch = info["patch"] or (0 if self.version else None)
        self.unsupported = not self.version or not info["loader_valid"] or _FORMATS.get(self.version) != self.format
        self.image = image

    def open(self, params, *, ipecmd: Path | None = None, before_connect=None,
             programmer_factory: ProgrammerFactory | None = None):
        """Check the request, then retire serial activity before binding any programmer."""
        mode = params.get("mode")
        extra = {"loader": ("port",), "pickit": ("power_5v", "socket_only")}
        _only(params, "mode", "ack", *extra.get(mode, ()))
        if params.get("ack") is not True:
            raise PermissionError("Confirm the selected service connection first.")
        if mode == "pickit":
            power = params.get("power_5v", False)
            if type(power) is not bool or params.get("socket_only", False) is not power:
                raise PermissionError("Confirm a removed PIC in an isolated socket with no other supply for 5.0 V.")
        if before_connect is not None:
            before_connect()
        self.release.finish()
        if mode == "pickit":
            programmer = (Pickit3.from_environment(executable=ipecmd, power_5v=power)
                          if programmer_factory is None else programmer_factory(power_5v=power))
            if programmer.power_5v is not power:
                raise PermissionError("Programmer power mode differs from the explicit selection.")
        if mode == "unknown":
            self._read_image(images.demo_image("2.73"))
            self.mode, self.phase, self.version = "sim", "application", "2.73"
            self.message = "Simulated 2.73. " + _UNSUPPORTED
        elif mode == "pickit":
            self._read_image(programmer.read())
            self.programmer = programmer
            label = "PICkit 3" if programmer_factory is None else "External programmer"
            self.mode, self.phase, self.port = "pickit", "programmer", label
            self.message = _UNSUPPORTED if self.unsupported else f"{label} identified the image. Save a full backup next."
        elif mode == "loader":
            with _loader(params.get("port"), self.release) as device:
                detected = device.identify()
            self.mode, self.phase, self.port = mode, "bootloader", params["port"]
            self.loader = detected
            self.message = ("OMF-BL v1.1 detected. A J3 program backup needs a fresh bootloader window."
                            if detected == "omf11" else
                            "Loader identified over J3. Use PICkit 3 to read the full controller image.")
        else:
            raise ValueError("Choose a service connection.")

    def pair_settings(self, previous):
        if (self.mode == "loader" and self.loader == "omf11" and previous.mode == "serial"
                and previous.port == self.port and previous._paired and not previous.unsupported):
            self._paired, self._paired_version = previous._paired, previous.version

    def _backup_program(self):
        if self.loader != "omf11" or self.mode not in ("loader", "sim"):
            raise PermissionError("Select the J3 bootloader with OMF-BL v1.1 installed first.")
        settings = None
        if self.simulated:
            from .service_sim import simulate_readback
            original = self._sim_image()
            raw = simulate_readback(images.program_bytes(original))
            settings = profile_settings(images.split_dump(original)[0], self.version, True)
        else:
            with _loader(self.port, self.release) as device:
                raw = device.read_program()
        info = images.inspect_program(raw)
        if self._paired:
            if self._paired_version == info["version"] and info["loader_valid"]:
                self._paired.validate()
                settings = json.loads((self._paired.path / "settings.json").read_bytes())
            else:
                self._paired = None
        saved = capture(self.directory, simulated=self.simulated, program=raw, settings=settings)
        self.version, self.patch = info["version"], info["patch"] or (0 if info["version"] else None)
        self.format = saved.settings[2] if saved.settings else None
        self.unsupported = (not self.version or not info["loader_valid"]
                            or (self.format is not None and self.format != _FORMATS.get(self.version)))
        saved.journal("program-read", {
            "simulated": self.simulated, "matching_reads": 2, "words": 8192,
            "program_sha256": digest(raw), "application_valid": info["loader_valid"],
            "settings_paired": saved.settings is not None,
        })
        self.receipt, self.path, self.backup_kind = saved, str(saved.path), saved.kind
        self.message = ("Both J3 reads matched. Firmware and bootloader saved. "
                        + ("Settings included from the application. " if settings else "Settings unavailable. ")
                        + "Configuration and user IDs require J5.")
        if not info["loader_valid"]:
            self.message += " The saved application failed validation. Keep this copy for diagnosis only."
        if self.unsupported:
            self.message += " " + _UNSUPPORTED

    def _sim_image(self):
        if self.image is None:
            self.image = images.demo_image(self.version)
        if self.demo is not None:
            raw = self.demo.image().raw
            if raw != images.split_dump(self.image)[0]:
                self.image = images.replace_settings(self.image, raw)
        return self.image

    def _serial_settings(self):
        if self._raw_source is None:
            return self.session.configuration_backup_document()
        # An unsupported unit gets no typed controller, control verbs or writes.
        detection, factory = self._raw_source
        port, baud = detection.port, detection.baudrate
        client = MaxFireClient(factory(SerialSettings(port, baud, exclusive=True)))
        try:
            if client.identify() != detection.identity:
                raise ValueError("Controller changed before the settings backup.")
            raw = client.read_eeprom()
            if client.identify() != detection.identity:
                raise ValueError("Controller changed during the settings backup.")
            return build_eeprom_backup(detection.identity, raw, port=port, baudrate=baud)
        finally:
            client.close()

    def _backup(self, params):
        _only(params, "kind")
        if self.pending is not None:
            raise PermissionError("Use Detect for a PICkit readback before starting a new backup.")
        kind = params.get("kind", {"serial": "settings", "loader": "program"}.get(self.mode, "full"))
        self.plan = self.receipt = None
        self._result = None
        if kind == "program":
            return self._backup_program()
        if kind not in ("settings", "full") or self.mode in ("loader", "disconnected"):
            raise ValueError("Use the application for settings or PICkit 3 for a full backup.")
        if kind == "settings":
            if self.phase == "bootloader":
                raise PermissionError("Use a full image backup in bootloader mode.")
            if self.unsupported and self.mode != "serial":
                raise PermissionError("Preserve all memory with a full backup of this unverified version.")
            if self.mode == "pickit":
                self._read_image(self.programmer.read())
                if self.unsupported:
                    self.receipt = None
                    raise ValueError("Controller changed. Make a new full backup.")
                # A full read already happened. Keep all sections rather than discard them.
                kind = "full"
            else:
                self._paired = None
                raw = self._serial_settings()
                saved = capture(self.directory, simulated=self.simulated, settings=raw)
                self.path, self.backup_kind = str(saved.path), saved.kind
                if self.mode == "serial":
                    self._paired = saved
                self.message = ("Settings saved. For OMF-BL v1.1, select the J3 bootloader on this port "
                                "and back up the program next. Otherwise use a full PICkit backup.")
                return
        if self.mode == "serial":
            raise PermissionError("J3 can back up settings only. Use J5 with a PICkit 3 for full memory.")
        self.receipt = None
        if self.mode == "pickit":
            fresh = self.programmer.read()
            same = self.image is None or matching_dumps(self.image, fresh)
            self._read_image(fresh)
            if not same:
                self.pending = None
                raise ValueError("Controller contents changed. Review the new identity and back up again.")
        else:
            self._sim_image()
        self.receipt = capture(self.directory, simulated=self.simulated, image=self.image)
        self.path, self.backup_kind = str(self.receipt.path), self.receipt.kind
        self.message = "Full controller, bootloader and settings saved and verified."
        if self.unsupported:
            self.message += " " + _UNSUPPORTED

    def _detect(self):
        if self.mode == "pickit":
            readback = self.programmer.read()
            if self.pending is None and self.image is not None and not matching_dumps(self.image, readback):
                self._result = None
            if self.receipt and not matching_dumps(readback, self.receipt.image):
                self.receipt = self.plan = None
            if self.receipt:
                readback = self.receipt.image  # Same decoded words, potentially different HEX formatting.
            self._read_image(readback)
            if self.pending is not None:
                filename = self._awaiting_readback.archive_hex("observed", readback)
                verified = verified_readback(self.pending, readback, self._awaiting_readback.image)
                self._awaiting_readback.journal("readback", {
                    "matched": verified, "readback_sha256": digest(readback), "file": filename,
                    "expected_sha256": digest(self.pending),
                })
                self._awaiting_readback = self.pending = None
                self._result["independent_readback_verified"] = verified
                if not verified:
                    self.message = "J3 readback differs from the expected image. Keep the controller out of service."
                    raise ValueError(self.message)
                self._result.update(settings_verification="verified", settings_bytes_verified=256,
                                    program_words_compared=8192, readback_file=filename,
                                    readback_sha256=digest(readback))
                self.message = "PICkit 3 readback matched the entire planned J3 image."
                if self.unsupported:
                    self.message += " " + _UNSUPPORTED
            else:
                self.message = _UNSUPPORTED if self.unsupported else "Read application and bootloader with PICkit 3."
        elif self.mode == "loader":
            with _loader(self.port, self.release) as device:
                detected = device.identify()
                if detected != self.loader:
                    self.receipt = self.plan = self._paired = None
                    self.version = self.patch = self.format = None
                self.loader = detected
            self.message = "J3 bootloader identified."
        elif self.phase == "bootloader":
            self.message = "Simulated loader window active."
        elif self.session and not self.session.closed:
            probe = detect_firmware_patch(self.session.client)
            self._patch_checked = True
            self.patch = probe["version"] if probe["status"] == "detected" else (
                0 if probe["status"] == "absent" else None)
            self.message = probe["message"]
        else:
            raise ValueError("Connect to a controller first.")

    def _can_enter(self):
        return bool(self.simulated and self.demo and not self.unsupported
                    and self.phase == "application" and self.loader in _OMF and self.patch == 1
                    and self.demo.service_cold())

    def _enter(self, params):
        _only(params, "power_cycle")
        cycle = params.get("power_cycle", False)
        if type(cycle) is not bool or not self.simulated or self.phase != "application":
            raise PermissionError("Software entry needs a simulated cold reference. For hardware, detect the bootloader window.")
        if not cycle and not self._can_enter():
            raise PermissionError("Software entry requires simulated patch v1, OMF-BL and a cold, idle controller.")
        self.phase = "bootloader"
        self.message = ("Simulated power-on window." if cycle else
                        "Simulated cold check passed. OMF-BL opened without a power cycle.")

    def _require_backup(self):
        receipt = self.receipt
        if receipt is None or self.mode not in ("sim", "pickit", "loader"):
            raise PermissionError("Save a controller backup in this connection before flashing.")
        try:
            receipt.validate()
            if receipt.program is not None:
                if self.mode not in ("loader", "sim") or self.loader != "omf11":
                    raise ValueError("J3 backup needs the original OMF-BL v1.1 connection.")
                if self.simulated:
                    current = self._sim_image()
                    if (images.program_bytes(current) != receipt.program
                            or (receipt.settings is not None and images.split_dump(current)[0] != receipt.settings)):
                        raise ValueError("Program or settings changed after backup.")
            elif receipt.image is None or receipt.image != (self._sim_image() if self.simulated else self.image):
                raise ValueError("Settings or controller changed after backup. Back up again.")
        except (ValueError, OSError):
            self.receipt = self.plan = None
            raise
        return receipt

    def _make_plan(self, operation, version, loader, route, patch, target, report, *,
                   update_format=False, supplied=None, port=None, blocker="", settings=None):
        if route == "j5" and target and not blocker and not self.simulated:
            validate_target(target, self.receipt.image)
        report["warnings"].extend(startup_warnings(version, loader))
        nonce = secrets.token_hex(3).upper()
        label = {"bootloader": "BOOTLOADER " + loader, "restore": "RESTORE " + version}.get(operation, version)
        self.plan = _Plan({
            "operation": operation, "version": version, "loader": loader, "route": route, "patch": patch,
            "update_format": update_format, "allowed": bool(target) and not blocker,
            "blocker": blocker, "migration": report, "backup_kind": self.receipt.kind,
            "token": secrets.token_hex(24) if target else "",
            "confirm": f"FLASH {label} {nonce}" if target else "",
            "sha256": digest(target) if target else "", "port": port,
            "source": "file" if supplied else "catalog",
            "supplied_sha256": digest(supplied) if supplied else None,
        }, target, port, settings)
        self.message = blocker or "Review the target and settings before confirming. No write has started."

    def _j5_plan(self, operation, params, base):
        # A programmer may erase the whole part. Rebuild from this controller's
        # complete backup even when only the logical loader region changes.
        supplied = _supplied(params)
        _only(params, "operation", "route", "supplied", *(("loader",) if operation == "bootloader" else ()))
        target, info, report = plan_replacement(
            base, operation, params.get("loader"), supplied, simulated=self.simulated)
        self._make_plan(operation, info["version"], info["loader"], "j5", bool(info["patch"]),
                        target, report, supplied=supplied)

    def _preview(self, params):
        self.plan = None
        receipt = self._require_backup()
        base = receipt.image
        route = params.get("route")
        operation = params.get("operation", "firmware" if route == "j3" else "image")
        if route not in ("j3", "j5") or operation not in ("firmware", "image", "bootloader", "restore"):
            raise ValueError("Choose a service operation and route.")
        if route == "j3" and self.power_5v:
            raise PermissionError("J3 is unavailable while the PICkit 3 supplies power to an isolated socket.")
        if route == "j3" and operation != "firmware":
            raise PermissionError("J3 updates only the application. Bootloader and full images require J5.")
        if route == "j5" and base is None:
            raise PermissionError("J5 needs a complete PICkit backup including configuration and IDs.")
        if operation in ("bootloader", "restore"):
            return self._j5_plan(operation, params, base)
        _only(params, "operation", "version", "loader", "route", "patch", "port",
              "supplied", "settings_backup", "update_format")
        version = params.get("version")
        loader = params.get("loader", self.loader if operation == "firmware" else None)
        patch = params.get("patch", False)
        if (not isinstance(version, str) or version not in (*_FORMATS, "custom")
                or loader not in ("stock", *_OMF) or type(patch) is not bool):
            raise ValueError("Choose a supported version, loader and patch.")
        port = None
        if route == "j3" and not self.simulated:
            if self.mode == "loader" and params.get("port", self.port) != self.port:
                raise PermissionError("Use the J3 port that captured this program.")
            port = _port(params.get("port", self.port if self.mode == "loader" else None))
        elif "port" in params:
            raise ValueError("A serial port applies only to physical J3 updates.")
        supplied = _supplied(params)
        custom = version == "custom"
        if supplied and not custom and images.inspect_supplied(supplied) != version:
            raise ValueError("The supplied image must match the selected verified application.")
        raw = receipt.settings
        # The simulator retains a virtual controller for checking precisely
        # which sections changed. Never manufacture configuration or IDs for J3.
        if base is None and self.simulated:
            base = self._sim_image()
            raw = images.split_dump(base)[0]
        update_format = params.get("update_format", not custom and raw is not None)
        if type(update_format) is not bool:
            raise ValueError("Update settings format must be on or off.")
        if not update_format and "settings_backup" in params:
            raise ValueError("Enable Update settings format to use a settings backup.")
        if custom:
            if self.loader not in _OMF or route != "j3" or loader != self.loader or patch or "settings_backup" in params:
                raise PermissionError("Custom firmware requires J3 with the installed OMF-BL. "
                                      "Leave the patch and settings replacement off.")
            if supplied is None or update_format:
                raise ValueError("Supply a complete custom application HEX and preserve settings.")
        blocker = ""
        if operation == "firmware" and loader != self.loader:
            blocker = ("J3 cannot change the resident bootloader. Select J5." if route == "j3" else
                       "Firmware only keeps the installed loader. Choose firmware + bootloader to change it.")
        elif patch and (loader not in _OMF or not self.simulated):
            blocker = "Patch v1 requires the simulated cold reference and OMF-BL."
        bench_mapping = None
        if raw is None:
            report = _preserved(None, None, "program-only",
                                "This read contains no EEPROM. Settings remain untouched and unverified. "
                                "Check the stored format and calibration before operation.")
            current_format = _FORMATS.get(self.version)
            if update_format or "settings_backup" in params or (
                    not custom and current_format is not None and current_format != _FORMATS[version]):
                blocker = ("Changing settings format needs a fresh settings backup from the running application "
                           "on this port before J3 backup, or a full J5 backup.")
            elif not custom and current_format is None:
                report["warnings"].append("Recovery from an unidentified program. Verify settings before use.")
            converted = migration.SettingsMigration(b"", report)
        elif custom:
            converted = migration.SettingsMigration(raw, _preserved(raw, raw, "custom-preserve",
                "Custom code is unverified. The loader preserves EEPROM but the application may use "
                "it differently. Normal controls will be unavailable."))
        elif "settings_backup" in params:
            saved = params["settings_backup"]
            if not isinstance(saved, str) or not 0 < len(saved) <= 524288:
                raise ValueError("Choose a saved settings JSON file of at most 512 KiB.")
            converted = migration.migrate_with_backup(raw, saved, version, simulated=self.simulated)
        else:
            converted, bench_mapping = plan_settings(
                raw, version, simulated=self.simulated, verified=not self.unsupported)
        if blocker or custom or raw is None:
            pass
        elif not update_format and converted.data != raw:
            blocker = "This firmware needs a different layout. Enable Update settings format to continue."
        elif (route == "j3" and not self.simulated and converted.data != raw
              and (self.unsupported or raw[3:0x30] != converted.data[3:0x30]
                   or not ConfigurationImage(raw).checksum_valid)):
            blocker = "J3 settings changes require a verified source, checksum and unchanged identity. Use J5."
        elif not self.simulated and not converted.report["safe"] and bench_mapping is None:
            blocker = (f"Select this controller's verified {version} settings.json (format {_FORMATS[version]:02X}). "
                       "The example conversion cannot be programmed. A saved backup replaces all 256 bytes.")
        elif self.unsupported and not self.simulated and converted.report.get("origin") != "saved-backup":
            if (converted.data != raw or converted.report["outside_editor_limits"]
                    or (self.version in _FORMATS and _FORMATS[self.version] != raw[2])):
                blocker = "Unverified settings. Supply this controller's verified target settings backup."
            converted.report["warnings"].append(
                "Unverified source firmware. Check retained settings and calibration before operation.")
        target = b""
        if not blocker:
            if base is None:
                target = images.compose_program(receipt.program, version, supplied=supplied)
                actual = images.inspect_program(target)
            else:
                target = (images.compose_custom(base, supplied) if custom else
                          images.compose_image(base, version, loader, patch, converted.data,
                                               simulated=self.simulated, supplied=supplied))
                actual = images.inspect_dump(target)
                if images.split_dump(target)[0] != converted.data:
                    raise ValueError("Composed image changed the planned settings.")
            if (actual["version"] != (None if custom else version) or actual["loader"] != loader
                    or not actual["loader_valid"] or bool(actual["patch"]) != patch):
                raise ValueError("Composed image failed independent checks.")
        report = deepcopy(converted.report)
        if target and route == "j3" and raw is not None and converted.data != raw:
            report["warnings"].append(
                ("Stock J3 sends the new settings after the application, before leaving the loader."
                 if loader == "stock" else
                 "After OMF-BL commits, keep J3 connected while the new application converts settings.")
            )
            report["warnings"].append(
                "Firmware and settings are separate writes. Interruption can leave mismatched settings. "
                "Check the stored format and calibration after restart.")
        if target and route == "j3" and self.mode == "pickit":
            # Complete the J5 check before starting J3 traffic. J3 has no
            # per-chip identifier, so never claim to authenticate the handover.
            if not matching_dumps(base, self.programmer.read()):
                self.receipt = None
                raise ValueError("The controller no longer matches the backup. Nothing was sent over J3.")
            report["warnings"].append(
                "J5 readback matched. Keep the same target. J3 cannot identify the individual chip. "
                "Both cables may stay attached if the isolated fixture permits. Finish PICkit operations "
                "and ensure reset is released before starting J3 traffic.")
        if target and route == "j3" and loader == "omf11":
            report["warnings"].append(
                "Use a fresh OMF-BL v1.1 window when confirming. J3 compares the program with the "
                "backup before writing and reads it back after commit. Keep the same controller connected.")
        self._make_plan(operation, version, loader, route, patch, target, report, update_format=update_format,
                        supplied=supplied, port=port, blocker=blocker, settings=converted.data or None)

    def _program_j3(self, plan, receipt):
        p = plan.summary
        partial = receipt.program is not None
        before, after = receipt.settings, plan.settings
        change = before is not None and before != after
        check_settings = p["loader"] in _OMF and (
            change or (partial and before is not None and p["version"] != "custom"))
        application_trace = receipt.path / "j3-application.jsonl"
        if check_settings and (application_trace.exists() or application_trace.is_symlink()):
            raise FileExistsError("An application trace already exists. Keep it and make a fresh backup.")
        extra = {"settings_change": (before, after)} if change and p["loader"] == "stock" else {}
        if p["loader"] == "omf11":
            extra["expected_program"] = receipt.program if partial else images.program_bytes(receipt.image)
        if partial:
            words = unpack("<8192H", plan.image)
            application = words[0x1E84:0x1E88] + words[4:0x1E80]
        else:
            application = images.logical_application(plan.image)
        trace = receipt.path / "j3-loader.jsonl"
        if not partial and p["loader"] == "omf11":
            # After a J5 read, separate startup observation from the actual
            # transfer. Preserve both sessions and keep all transfer checks.
            if trace.exists() or trace.is_symlink():
                raise FileExistsError("A loader trace already exists. Keep it and make a fresh backup.")
            with _loader(plan.port, self.release, capture_path=receipt.path / "j3-startup.jsonl") as probe:
                probe.confirm_v11_window()
        with receipt.progress() as progress, _loader(
                plan.port, self.release, progress=progress, capture_path=trace) as device:
            result = device.program(p["loader"], application, **extra)
        if p["loader"] == "omf11":
            expected = digest(plan.image if partial else images.program_bytes(plan.image))
            if not result.get("program_readback_verified") or result.get("program_sha256") != expected:
                raise ValueError("J3 program readback did not match the complete plan.")
        self._result = {"simulated": False, **result,
                        "settings_verification": "unavailable" if before is None else "unverified",
                        "settings_bytes_verified": 0, "settings_backed_up": before is not None}
        if not partial:
            self.pending = plan.image
            self._awaiting_readback = receipt
        self.image = None
        self.version = self.patch = self.format = None
        receipt.journal("firmware-committed", self._result)
        if check_settings:
            # The loader cannot see EEPROM. Verify both identity and the
            # complete source settings in the new app before any settings write.
            self._result.update(_apply_after_commit(
                plan.port, p["version"], before, after, release=self.release,
                capture_path=application_trace))
            self._result.update(settings_verification="verified", application_identity_verified=True)
        if partial:
            info = images.inspect_program(plan.image)
            self.version, self.patch = info["version"], info["patch"] or (0 if info["version"] else None)
            self.unsupported = not bool(self.version)
            verified = self._result["settings_verification"] == "verified"
            self.format = after[2] if verified else None
            self.message = ("J3 readback matched all 8,192 program words. " +
                            ("Application identity and all 256 settings bytes verified." if verified else
                             "Settings unverified. Check the application and EEPROM after restart."))
            if recovered := self._result.get("settings_recovered_read"):
                self.message += f" {recovered} matched on the second read."
            if self.unsupported:
                self.message += " " + _UNSUPPORTED
        else:
            self.message = ("J3 transfer complete. Stop J3 traffic before using Detect for the independent "
                            "PICkit readback. The bootloader cannot verify the entire controller.")

    def _write(self, params):
        _only(params, "token", "confirm", "ack")
        receipt = self._require_backup()
        plan = self.plan
        if plan is None or not plan.summary["allowed"]:
            raise PermissionError("Preview a compatible flash first.")
        p = plan.summary
        if params.get("ack") is not True or params.get("token") != p["token"] or params.get("confirm") != p["confirm"]:
            raise PermissionError("The confirmation must exactly match the current preview.")
        if (digest(plan.image) != p["sha256"] or (plan.settings is not None
                and digest(plan.settings) != p["migration"]["result_sha256"])):
            raise ValueError("The target changed. Make a fresh preview.")
        # Consume authorization before the first side effect. A timeout can mean
        # the device changed even when the host never received an acknowledgement.
        self.plan = self.receipt = self._paired = None
        self.path = str(receipt.path)
        record = {k: v for k, v in p.items() if k not in ("token", "confirm")}
        receipt.validate()
        record.pop("port", None)
        record.update(simulated=self.simulated, backup_manifest_sha256=digest(receipt.manifest))
        if self.mode == "pickit":
            record["power_5v"] = self.power_5v
        if p["route"] == "j5" and not self.simulated:
            record["planned_file"] = receipt.archive_hex("planned", plan.image)
        receipt.journal("intent", record)
        self._result = None
        try:
            if self.simulated:
                details = {}
                if p["route"] == "j3":
                    from .service_sim import simulate_transfer
                    entry = "already-in-loader" if self.phase == "bootloader" else "simulated-power-cycle"
                    self.phase = "bootloader"
                    with receipt.progress() as progress:
                        details = simulate_transfer(receipt.image or self._sim_image(), plan.image, p, progress=progress)
                    details["entry"] = entry
                self._read_image(plan.image)
                self.phase = "application"
                self.message = "Simulation complete. Application, loader and settings matched the plan."
                if details:
                    self.message += " Compared all 8,192 program words after the virtual J3 transfer."
                if self.unsupported:
                    self.message += " " + _UNSUPPORTED
                self._result = {"simulated": True, "verified": True, **details}
            elif p["route"] == "j5":
                fresh = self.programmer.program(plan.image, expected_backup=receipt.image)
                filename = receipt.archive_hex("observed", fresh)
                if not verified_readback(plan.image, fresh, receipt.image):
                    raise ValueError("Programmer readback did not match the plan.")
                self._read_image(fresh)
                self.message = f"{self.port} readback matched the complete image. Check calibration before use."
                self._result = {"simulated": False, "independent_readback_verified": True,
                                "program_words_compared": 8192, "settings_bytes_verified": 256,
                                "readback_file": filename, "readback_sha256": digest(fresh), "program_sha256": digest(images.program_bytes(fresh))}
            else:
                self._program_j3(plan, receipt)
            self._result.update(operation=p["operation"], route=p["route"], loader=p["loader"],
                                version=p["version"], target_sha256=p["sha256"])
        except Exception as exc:
            self.message = ("Firmware acknowledged, settings unverified. Keep the backup and verify before retrying."
                            if self.pending is not None or self._result is not None else
                            "Write unverified. Keep the backup and read the controller again before any retry.")
            if not self.simulated:
                self.image = self.version = self.patch = self.format = None
                self.loader = "unknown"
            try:
                receipt.journal("unverified", {"error_type": type(exc).__name__,
                    "operation": p["operation"], "route": p["route"], "step": getattr(exc, "step", None),
                    "acknowledged": getattr(exc, "acknowledged", None),
                    "firmware_result": self._result})
            except OSError:
                pass
            raise OSError(f"{self.message} {exc}") from exc
        try:
            receipt.journal("result", self._result)
        except OSError:
            self.message += " Could not save the result journal. Do not repeat the update."

    def status(self):
        # An acknowledged application can coexist with the earlier EEPROM.
        # Only a full read supplies independent evidence for both versions.
        expected = _FORMATS.get(self.version)
        warning = ""
        if (self.mode == "pickit" and self.image is not None and self.unsupported
                and expected is not None and self.format is not None and self.format != expected):
            warning = (f"Firmware {self.version} expects EEPROM {expected:02X}. "
                       f"J5 read format {self.format:02X}. Keep the controller out of service. "
                       "Save a new full backup, then use Restore with this controller's verified backup.")
        return {
            "mode": self.mode, "simulated": self.simulated, "phase": self.phase,
            "power_5v": self.power_5v,
            "version": self.version, "loader": self.loader, "patch": self.patch, "format": self.format,
            "unsupported": self.unsupported, "layout_warning": warning,
            "message": self.message.replace(_UNSUPPORTED, warning) if warning else self.message,
            "verification_pending": self.pending is not None, "backup_path": self.path,
            "backup_kind": self.backup_kind, "port": self.port,
            "settings_available": bool(self._paired or (self.receipt and self.receipt.settings is not None)),
            "can_backup": self.pending is None and (self.mode in ("sim", "serial", "pickit")
                           or (self.mode == "loader" and self.loader == "omf11")),
            "can_flash": self.receipt is not None, "can_enter": self._can_enter(),
            "can_cycle": self.simulated and self.phase == "application" and not self.unsupported,
            "plan": deepcopy(self.plan.summary) if self.plan else None, "result": deepcopy(self._result),
        }

    def handle(self, action, params):
        if action != "service-info":
            self.release.finish()
        verification = action == "service-detect" and self.pending is not None
        if self.unsupported and not verification and action not in (
            "service-info", "service-backup", "service-plan", "service-flash"
        ):
            raise PermissionError(_UNSUPPORTED)
        if action == "service-info":
            _only(params)
            if self.mode == "serial" and not self._patch_checked and not self.unsupported:
                self._detect()
        elif action == "service-backup":
            self._backup(params)
        elif action == "service-detect":
            _only(params)
            self._detect()
        elif action == "service-enter":
            self._enter(params)
        elif action == "service-plan":
            self._preview(params)
        elif action == "service-flash":
            self._write(params)
        else:
            raise ValueError("Unknown service action.")
        return self.status()
