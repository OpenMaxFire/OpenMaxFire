"""Local PICkit 3 adapter for the PIC16F877A using MPLAB X 6.20 IPECMD.

The caller owns the durable backup and operation confirmation. This adapter
also compares that backup against a fresh read before any program command.
The only optional power setting is 5.0 V for a separately confirmed socket.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from importlib.resources import files
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp
import tomllib
from typing import Protocol

from .backup import save_json_document
from .firmware import FirmwareImage, FirmwareImageError
from .pickit import serialize_intel_hex
from .configuration import ConfigurationImage
from .profiles import PROFILES
from .service_images import LOADERS, check_records, fixture_origin, inspect_dump, parse_dump


class Programmer(Protocol):
    """Local full-chip programmer. Never infer power mode from a failed read."""

    @property
    def power_5v(self) -> bool: ...

    def read(self) -> bytes:
        """Acquire a new complete Intel HEX export."""
        ...

    def program(self, image: bytes, *, expected_backup: bytes) -> bytes:
        """Re-read the backup, program once and return an independent full read."""
        ...


class ProgrammerFactory(Protocol):
    """Supplied by a trusted local caller only, never by a web request."""

    def __call__(self, *, power_5v: bool) -> Programmer: ...


class ProgrammerError(ValueError):
    """A user-facing programmer, validation or readback failure."""


class IpecmdNotFound(ProgrammerError):
    """No configured path and no standard MPLAB X IPE installation."""


_IPE = tomllib.loads(files("openmaxfire").joinpath("dependencies.toml").read_text(encoding="utf-8"))["pickit3"]
_LAUNCHERS = ("ipecmd.exe",) if os.name == "nt" else ("ipecmd.sh", "ipecmd")


def _ipe_config_path() -> Path:
    """Store executable choices outside portable bundles and controller workspaces."""
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", ""))
        if not base.is_absolute():
            base = Path.home() / ".config"
    if not base.is_absolute():
        raise ProgrammerError("Cannot locate the account configuration folder.")
    return base / "openmaxfire" / "ipe.json"


def _default_ipecmd_paths() -> tuple[Path, ...]:
    # Only look in the vendor's 6.20 installation. Never search the working
    # directory, PATH, downloaded files or newer versions without PICkit 3.
    if os.name == "nt":
        programs = os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles") or r"C:\Program Files"
        base = Path(programs) / "Microchip" / "MPLABX"
    else:
        base = Path("/Applications" if sys.platform == "darwin" else "/opt") / "microchip" / "mplabx"
    folder = base / ("v" + _IPE["version"]) / "mplab_platform" / "mplab_ipe"
    return tuple(folder / name for name in _LAUNCHERS)


def _check_ipecmd(path: Path) -> Path:
    if not path.is_absolute() or path.name.lower() not in ("ipecmd", "ipecmd.sh", "ipecmd.exe"):
        raise ProgrammerError("Choose the full path to Microchip's ipecmd.sh, ipecmd or ipecmd.exe.")
    if not path.is_file():
        raise ProgrammerError(f"IPECMD file not found: {path}")
    if not os.access(path, os.X_OK):
        raise ProgrammerError(f"IPECMD is not executable by this user: {path}")
    # Recognize the vendor layout. A custom path alone cannot prove version.
    if path.parent.name.lower() == "mplab_ipe" and path.parent.parent.name.lower() == "mplab_platform":
        release = re.fullmatch(r"v(\d+)\.(\d+)", path.parents[2].name, re.I)
        if release and tuple(map(int, release.groups())) > tuple(map(int, _IPE["version"].split("."))):
            raise ProgrammerError(f"MPLAB X {release[0]} dropped PICkit 3 support. Choose IPE {_IPE['version']}.")
    return path


def _resolve_ipe(path: Path) -> Path:
    """Accept the chosen installation, platform, IPE folder or exact launcher."""
    if not path.is_absolute():
        raise ProgrammerError("Choose the full path to the MPLAB X IPE folder or launcher.")
    if path.is_dir():
        version = "v" + _IPE["version"]
        platform_ipe = Path("mplab_platform") / "mplab_ipe"
        for folder in (path, path / "mplab_ipe", path / platform_ipe, path / version / platform_ipe):
            for name in _LAUNCHERS:
                candidate = folder / name
                if candidate.is_file():
                    return _check_ipecmd(candidate)
        raise ProgrammerError(f"No IPECMD launcher in this folder. Select {version} or mplab_ipe.")
    if path.name.lower() not in _LAUNCHERS:
        raise ProgrammerError(f"Choose the installed MPLAB X IPE folder or {_LAUNCHERS[0]} for this system.")
    return _check_ipecmd(path)


def save_ipecmd(path: Path) -> Path:
    """Save only a validated, explicit local choice, never an API-provided path."""
    try:
        launcher = _resolve_ipe(path.expanduser())
        config = _ipe_config_path()
        config.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        save_json_document({"ipecmd": str(launcher)}, config, overwrite=True)
    except (OSError, RuntimeError) as exc:
        raise ProgrammerError(f"Could not save the MPLAB X IPE location. {exc}") from exc
    return launcher


def _saved_ipecmd() -> Path | None:
    config = _ipe_config_path()
    try:
        if not config.exists():
            return None
        if config.is_symlink() or not config.is_file() or config.stat().st_size > 65536:
            raise ValueError
        saved = json.loads(config.read_text(encoding="utf-8"))["ipecmd"]
        if not isinstance(saved, str) or "\x00" in saved:
            raise ValueError
    except (KeyError, ValueError, TypeError, OSError) as exc:
        raise ProgrammerError("Cannot read the saved IPE location. Choose the installation folder again.") from exc
    return _check_ipecmd(Path(saved))


def find_ipecmd(selected: Path | None = None) -> Path:
    """Resolve a trusted local launcher without starting IPE or probing USB."""
    if selected is not None:
        # A bound session uses one exact executable, never a directory search.
        return _check_ipecmd(selected)
    configured = os.environ.get("OPENMAXFIRE_IPECMD")
    if configured:
        try:
            return _resolve_ipe(Path(configured))
        except ProgrammerError as exc:
            raise ProgrammerError(f"Check or unset OPENMAXFIRE_IPECMD. {exc}") from exc
    try:
        saved = _saved_ipecmd()
    except ProgrammerError:
        # A standard reinstall can repair a stale choice without editing the preference.
        if not any(path.is_file() for path in _default_ipecmd_paths()):
            raise
    else:
        if saved:
            return saved
    for path in _default_ipecmd_paths():
        if path.is_file():
            return _check_ipecmd(path)
    raise IpecmdNotFound(
        f"IPECMD not found. Install {_IPE['name']} {_IPE['version']} or set OPENMAXFIRE_IPECMD "
        "to the full path of its launcher. Run service setup-pickit for help."
    )


def pickit_dependency(selected: Path | None = None) -> dict:
    """Check local prerequisites only. Never launch IPE, touch USB or fetch a URL."""
    url = _IPE["installers"].get(sys.platform, "")
    if sys.platform == "linux" and platform.machine().lower() not in ("x86_64", "amd64"):
        url = ""
    steps = {
        "linux": "Extract the .tar and run Microchip’s installer.",
        "darwin": "Open the .dmg and run Microchip’s installer.",
        "win32": "Run Microchip’s .exe installer.",
    }
    instructions = (steps[sys.platform] if url else "Check Microchip’s archive for a compatible installer.")
    instructions += " Select MPLAB IPE and PIC16 device support, then check again."
    result = {"name": _IPE["name"], "version": _IPE["version"], "archive_url": _IPE["archive_url"],
              "download_url": url, "instructions": instructions}
    try:
        path = find_ipecmd(selected)
    except ProgrammerError as exc:
        return {**result, "found": False, "message": str(exc), "missing": isinstance(exc, IpecmdNotFound)}
    return {**result, "found": True, "message": f"IPECMD found at {path}", "missing": False}


def _parse(data: bytes) -> FirmwareImage:
    try:
        parsed = parse_dump(data)
        check_records(data, parsed)
        return parsed
    except FirmwareImageError as exc:
        raise ProgrammerError(str(exc)) from exc


def _same_chip(a: FirmwareImage, b: FirmwareImage) -> bool:
    # The read-only device ID contains the silicon revision. IPE exports can
    # omit it. It identifies a chip type, never a unique physical controller.
    return (a.configuration_word == b.configuration_word
            and a.user_id_words == b.user_id_words
            and (a.device_id_word is None or b.device_id_word is None
                 or a.device_id_word == b.device_id_word))


def _same_contents(a: FirmwareImage, b: FirmwareImage) -> bool:
    return (_same_chip(a, b) and a.program_words == b.program_words
            and a.eeprom_words == b.eeprom_words)


def verified_readback(expected: bytes, fresh: bytes, original: bytes) -> bool:
    """A writable image can omit silicon ID. Compare both actual reads too."""
    read = _parse(fresh)
    return _same_contents(_parse(expected), read) and _same_chip(_parse(original), read)


def matching_dumps(a: bytes, b: bytes) -> bool:
    """Compare all writable sections, ignoring HEX layout and EEPROM padding."""
    return _same_contents(_parse(a), _parse(b))


def validate_target(image: bytes, expected_backup: bytes) -> tuple[FirmwareImage, FirmwareImage]:
    """Backend-independent checks, before granting a full-chip programming plan."""
    expected = _parse(expected_backup)
    planned = _parse(image)
    info = inspect_dump(image)
    if (not info["version"] or not info["loader_valid"] or info["loader"] not in LOADERS
            or info["patch"]):
        raise ProgrammerError("External programming requires a verified stock application and a recognized loader.")
    if fixture_origin(image, planned):
        raise ProgrammerError("Do not program a simulation or archived reference image.")
    settings = bytes(planned.eeprom_words[i] for i in range(256))
    original = bytes(expected.eeprom_words[i] for i in range(256))
    layout = next(p.data_format for p in PROFILES if p.firmware_version == info["version"])
    if (settings[2] != layout or not ConfigurationImage(settings).checksum_valid
            or settings[3:0x30] != original[3:0x30]):
        raise ProgrammerError("Target identity, EEPROM checksum or application layout mismatch.")
    if not _same_chip(planned, expected):
        raise ProgrammerError("The image changes the device ID, user IDs or configuration.")
    return expected, planned


def _writable_hex(image: FirmwareImage) -> bytes:
    # Re-encode only validated writable words. In particular, never ask IPE
    # to program the read-only silicon ID at 0x2006 or pass through comments.
    memory = dict(image.intel_hex.memory)
    for address in (0x400C, 0x400D):
        memory.pop(address, None)
    for address in range(0x4201, 0x4400, 2):
        memory[address] = 0
    return serialize_intel_hex(memory).encode("ascii")


# Some IPECMD failures have returned zero *and* a trailing success message.
_FAILURE = re.compile(
    r"\b(?:fail(?:ed|ure)?|abort(?:ed)?|errors?|exception|fatal|invalid|unable|"
    r"mismatch|cannot|unsuccessful|timed out|not found|not detected|not connected|"
    r"not supported|not successful|no tool|code protected|unknown (?:option|argument)|"
    r"could not detect target voltage|overcurrent|overload)\b", re.IGNORECASE,
)
_POWER_ENABLED = re.compile(r"programmer to target power is enabled\b", re.IGNORECASE)
_VDD_SETTING = re.compile(r"\bVDD\s*[:=]\s*([^\s]+)", re.IGNORECASE)
_NO_VDD = re.compile(r"could not detect target voltage|(?:target\s+)?VDD (?:is )?(?:not detected|not found|missing)"
                     r"|no (?:target )?VDD (?:detected|found)|target voltage (?:is )?not detected", re.IGNORECASE)


def _power_error(output: str, power_5v: bool) -> str | None:
    # IPECMD may emit a success line even when a different setting was used.
    for line in output.splitlines():
        if not _POWER_ENABLED.search(line):
            continue
        if not power_5v:
            return "Unexpected PICkit power output. Unplug PICkit USB before changing connections."
        for setting in _VDD_SETTING.findall(line):
            if not re.fullmatch(r"5(?:[.,]0+)?(?:V|volts)?\.?", setting, re.IGNORECASE):
                return "IPECMD reported a different supply voltage. Unplug PICkit USB before changing connections."
    if _NO_VDD.search(output):
        if power_5v:
            return "No target VDD detected with 5.0 V requested. Unplug PICkit USB before checking the socket."
        return ("No target VDD detected. With all power disconnected, check the VDD and ground contacts. "
                "Never combine power supplies.")
    return None


_SUCCESS = {
    "read": re.compile(r"(?im)^\s*(?:Read successfully|Read succeeded|Operation succeeded)\.?\s*$"),
    "program": re.compile(
        r"(?im)^\s*(?:Program succeeded|Programming/Verify complete|"
        r"Programming succeeded|Programming successful)\.?\s*$"
    ),
}

_DENIED = re.compile(r"LIBUSB_ERROR_ACCESS|permission denied|access is denied", re.IGNORECASE)
_SERIAL = re.compile(
    r"(?i)(?:\bs\.?\s*(?:no|n)\b\.?|\bserial\s*(?:number|no\.?)\b|\bserial(?=\s*[:=#])|(?<!\S)-TS)"
    r"\s*[:=#]?\s*[\w.-]+"
)


def _diagnostic_lines(output: str, serial: str | None) -> list[str]:
    """Bound locally displayed output and omit HEX data and known identifiers."""
    lines = []
    for raw in output.splitlines():
        line = re.sub(r"\x1b\[[0-9;]*[a-zA-Z]", "", raw)
        line = " ".join("".join(c if c.isprintable() else " " for c in line).split())
        if not line or re.search(r":[0-9a-fA-F]{10,}", line) or re.fullmatch(r"[-=*]+", line):
            continue
        if serial:
            line = line.replace(serial, "[serial]")
        line = _SERIAL.sub("[serial]", line)
        line = re.sub(r"(?i)(?:/(?:home|users)/|[a-z]:\\users\\)[^/\\\s]+", "[home]", line)
        lines.append(line[:320])
    return lines


class IpecmdFailure(ProgrammerError):
    """Keep diagnostics available in memory. Only operation and code go to the journal."""

    def __init__(self, action: str, code: int, output: str, serial: str | None, *, detail: str | None = None):
        self.action, self.code = action, code
        # Exit codes vary by tool. Classify from positive diagnostic text
        # only. Neither a selected setpoint nor an LED measures target VDD.
        self.category = ("usb-access" if _DENIED.search(output) else
                         "power-mode" if detail and _POWER_ENABLED.search(output) and not _NO_VDD.search(output) else
                         "missing-vdd" if _NO_VDD.search(output) else "tool")
        lines = _diagnostic_lines(output, serial)
        if _DENIED.search(output):
            detail = "Access denied. Check Microchip USB access rules and file permissions for your user."
        elif not detail:
            errors = [line for line in lines if _FAILURE.search(line)]
            useful = [line for line in errors if line.lower().rstrip(".") not in
                      ("operation failed", "connection failed", "read failed", "program failed")]
            if errors:
                detail = (useful or errors)[0]
            elif not lines:
                detail = "IPECMD returned no diagnostic text."
            elif code and _SUCCESS[action].search(output):
                detail = "IPECMD reported success but returned a failure code."
            else:
                detail = "No confirmed success. " + lines[-1]
        super().__init__(f"PICkit 3 {action} failed (IPECMD exit {code}). {detail[:149]}")
        self.report = "\n".join(lines[:12] + ["…"] + lines[-48:] if len(lines) > 60 else lines)

    @staticmethod
    def from_exception(exc: BaseException) -> IpecmdFailure | None:
        # A programming failure may be wrapped by both the adapter and the service.
        for _ in range(4):
            if isinstance(exc, IpecmdFailure):
                return exc
            if exc.__cause__ is None:
                break
            exc = exc.__cause__
        return None


class Pickit3:
    """Bind a trusted local IPECMD installation. Construction never probes USB."""

    def __init__(self, executable: str | Path, *, serial: str | None = None, power_5v: bool = False,
                 evidence: Path | None = None):
        # Explicit native callers only. Raw logs and exports may contain identifiers.
        self._evidence = evidence
        path = _check_ipecmd(Path(executable))
        if type(power_5v) is not bool:
            raise ProgrammerError("Choose external power or PICkit 3 socket power.")
        if serial is not None and not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", serial):
            raise ProgrammerError("Invalid PICkit 3 serial number.")
        self._serial = serial
        # The Microchip shell launcher sources ../etc/mplab_ipe.conf relative
        # to the process working directory, even when given an absolute path.
        self._launcher_dir = None
        if os.name == "posix" and path.name == "ipecmd.sh":
            sibling_config = path.parent.parent / "etc" / "mplab_ipe.conf"
            self._launcher_dir = path.parent if sibling_config.is_file() else path.resolve().parent
        self._command = [str(path), "-P16F877A", "-TPPK3"]
        if serial:
            self._command.append("-TS" + serial)
        if power_5v:
            self._command.append("-W5.0")

    @property
    def power_5v(self) -> bool:
        return "-W5.0" in self._command

    @classmethod
    def from_environment(cls, *, executable: Path | None = None, power_5v: bool = False) -> Pickit3:
        return cls(find_ipecmd(executable),
                   power_5v=power_5v,
                   serial=os.environ.get("OPENMAXFIRE_PICKIT_SERIAL") or None)

    @contextmanager
    def _operation(self, action: str):
        prefix = "omf-" + action + "-"
        if self._evidence is None:
            with TemporaryDirectory(prefix=prefix) as folder:
                yield Path(folder)
        else:
            # Keep partial output even when validation fails. Never reuse a file.
            yield Path(mkdtemp(prefix=prefix, dir=self._evidence))

    def _run(self, action: str, folder: Path) -> None:
        # Keep both HEX files in per-operation private storage. Resolve paths
        # from the child process only, never change the GUI's working directory.
        cwd = self._launcher_dir or folder
        work = folder.resolve() if self._launcher_dir else Path(".")
        args = {
            "read": ["-GF" + str(work / "read.hex")],
            "program": ["-F" + str(work / "write.hex"), "-M", "-Y"],
        }[action]
        if self._evidence is not None:
            meta = {"start": datetime.now(timezone.utc).isoformat(), "action": action,
                    "command": self._command + args, "cwd": str(cwd)}
            (folder / "request.json").write_text(json.dumps(meta), encoding="utf-8")
        try:
            result = subprocess.run(
                self._command + args, cwd=cwd, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, shell=False,
                timeout=180, check=False,
            )
        except subprocess.TimeoutExpired as exc:
            if self._evidence is not None:
                (folder / "timeout.log").write_bytes(exc.stdout or b"")
            raise ProgrammerError(
                f"PICkit 3 {action} timed out. Check IPECMD and the target before retrying."
            ) from exc
        except OSError as exc:
            raise ProgrammerError("Could not start MPLAB X 6.20 IPECMD.") from exc
        if self._evidence is not None:
            (folder / "raw.log").write_bytes(result.stdout)
            end = {"end": datetime.now(timezone.utc).isoformat(), "exit": result.returncode}
            (folder / "result.json").write_text(json.dumps(end), encoding="utf-8")
        log = result.stdout.decode("utf-8", errors="replace")
        power_error = _power_error(log, self.power_5v)
        if (power_error or result.returncode or _DENIED.search(log) or _FAILURE.search(log)
                or not _SUCCESS[action].search(log)):
            raise IpecmdFailure(action, result.returncode, log, self._serial, detail=power_error)

    def read(self) -> bytes:
        """Read and validate a fresh full dump, preserving the programmer export."""
        try:
            with self._operation("read") as folder:
                self._run("read", folder)
                output = folder / "read.hex"
                if output.is_symlink() or not output.is_file() or output.stat().st_size > 524288:
                    raise ProgrammerError("IPECMD did not export a valid full HEX file.")
                data = output.read_bytes()
        except OSError as exc:
            raise ProgrammerError("Could not collect the IPECMD export.") from exc
        _parse(data)
        return data

    def program(self, image: bytes, *, expected_backup: bytes) -> bytes:
        """Verify the prior backup, program once, then compare a separate read."""
        expected, planned = validate_target(image, expected_backup)
        payload = _writable_hex(planned)
        current = _parse(self.read())
        if not _same_contents(expected, current) or not _same_chip(planned, current):
            raise ProgrammerError("The PIC no longer matches the backup. Back up this controller again.")
        try:
            with self._operation("program") as folder:
                (folder / "write.hex").write_bytes(payload)
                self._run("program", folder)
            after = self.read()
            actual = _parse(after)
            if (not _same_contents(planned, actual) or not _same_chip(expected, actual)
                    or not _same_chip(current, actual)):
                raise ProgrammerError("The full readback differs from the selected image.")
        except (OSError, ProgrammerError) as exc:
            raise ProgrammerError(
                f"Programming may be incomplete. Keep the original backup. {exc}"
            ) from exc
        return after
