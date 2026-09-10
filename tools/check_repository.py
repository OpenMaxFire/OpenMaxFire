#!/usr/bin/env python3
"""Validate the complete repository worktree without opening hardware.

The checker intentionally uses only the Python standard library so it can run
in a fresh checkout before the package or optional tooling is installed.
"""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import io
import json
import re
import subprocess
import sys
import tomllib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote


MARKDOWN_LINK = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
PRIVATE_HOME_PATH = re.compile(
    r"(?:/" + r"home/[^/\s\"']+/|/" + r"Users/[^/\s\"']+/|"
    r"[A-Za-z]:\\+Users\\+[^\\\s\"']+\\+)"
)
TEXT_SUFFIXES = {
    "",
    ".asm",
    ".cfg",
    ".csv",
    ".gitignore",
    ".hex",
    ".ini",
    ".java",
    ".json",
    ".jsonl",
    ".lock",
    ".md",
    ".py",
    ".sh",
    ".toml",
    ".ts",
    ".tsx",
    ".txt",
    ".yaml",
    ".yml",
}
DISALLOWED_TRACKED_PARTS = {
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "node_modules",
}


@dataclass(frozen=True, slots=True)
class RepositoryCheckReport:
    repository_files: int
    json_files: int
    jsonl_files: int
    jsonl_records: int
    csv_files: int
    python_files: int
    markdown_files: int
    markdown_links: int
    manifest_entries: int

    def to_dict(self) -> dict[str, int]:
        return {
            "repository_files": self.repository_files,
            "json_files": self.json_files,
            "jsonl_files": self.jsonl_files,
            "jsonl_records": self.jsonl_records,
            "csv_files": self.csv_files,
            "python_files": self.python_files,
            "markdown_files": self.markdown_files,
            "markdown_links": self.markdown_links,
            "manifest_entries": self.manifest_entries,
        }


def _repository_files(root: Path) -> tuple[Path, ...]:
    result = subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "-z",
        ],
        check=True,
        capture_output=True,
    )
    return tuple(sorted({
        root / item.decode("utf-8", errors="strict")
        for item in result.stdout.split(b"\0")
        if item
    }))


def _relative(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _read_utf8(root: Path, path: Path, errors: list[str]) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        errors.append(f"{_relative(root, path)}: invalid UTF-8: {exc}")
        return None


def _check_json(root: Path, path: Path, text: str, errors: list[str]) -> None:
    try:
        json.loads(text)
    except json.JSONDecodeError as exc:
        errors.append(f"{_relative(root, path)}:{exc.lineno}: invalid JSON: {exc.msg}")


def _check_jsonl(
    root: Path, path: Path, text: str, errors: list[str]
) -> int:
    records = 0
    for line_number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        records += 1
        try:
            json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(
                f"{_relative(root, path)}:{line_number}: invalid JSONL record: {exc.msg}"
            )
    return records


def _check_csv(root: Path, path: Path, text: str, errors: list[str]) -> None:
    try:
        rows = list(csv.reader(io.StringIO(text, newline="")))
    except csv.Error as exc:
        errors.append(f"{_relative(root, path)}: invalid CSV: {exc}")
        return
    widths = {len(row) for row in rows if row}
    if len(widths) > 1:
        errors.append(
            f"{_relative(root, path)}: inconsistent CSV row widths {sorted(widths)}"
        )


def _markdown_destination(raw: str) -> str:
    value = raw.strip()
    if value.startswith("<") and ">" in value:
        return value[1 : value.index(">")]
    return value.split(maxsplit=1)[0]


def _check_markdown_links(
    root: Path, path: Path, text: str, errors: list[str]
) -> int:
    count = 0
    for match in MARKDOWN_LINK.finditer(text):
        destination = _markdown_destination(match.group(1))
        if not destination or destination.startswith("#"):
            continue
        if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", destination):
            continue
        count += 1
        relative_target = unquote(destination.split("#", 1)[0].split("?", 1)[0])
        if not relative_target:
            continue
        target = (
            root / relative_target.lstrip("/")
            if relative_target.startswith("/")
            else path.parent / relative_target
        )
        if not target.exists():
            errors.append(
                f"{_relative(root, path)}: missing Markdown target {destination!r}"
            )
    return count


def _check_python(root: Path, path: Path, text: str, errors: list[str]) -> None:
    try:
        ast.parse(text, filename=_relative(root, path))
    except SyntaxError as exc:
        errors.append(
            f"{_relative(root, path)}:{exc.lineno}: invalid Python: {exc.msg}"
        )


def _check_toml(root: Path, path: Path, text: str, errors: list[str]) -> None:
    try:
        tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        errors.append(f"{_relative(root, path)}: invalid TOML: {exc}")


def _check_package_version(root: Path, errors: list[str]) -> None:
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    project = pyproject.get("project", {})
    if "version" not in project.get("dynamic", []):
        errors.append("pyproject.toml: project version must be dynamic")
    version_attr = (
        pyproject.get("tool", {})
        .get("setuptools", {})
        .get("dynamic", {})
        .get("version", {})
        .get("attr")
    )
    if version_attr != "openmaxfire._version.__version__":
        errors.append("pyproject.toml: package version is not sourced from _version.py")
    version_text = (root / "src/openmaxfire/_version.py").read_text(encoding="utf-8")
    match = re.fullmatch(
        r'\s*"""[^\n]*"""\s*__version__\s*=\s*"(\d+\.\d+\.\d+)"\s*',
        version_text,
    )
    if match is None:
        errors.append("src/openmaxfire/_version.py: expected a semantic __version__")


def _check_hash_manifest(root: Path, errors: list[str]) -> int:
    manifest = root / "preservation/SHA256SUMS.txt"
    entries = 0
    for line_number, line in enumerate(manifest.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        entries += 1
        try:
            expected, relative = line.split(maxsplit=1)
        except ValueError:
            errors.append(f"preservation/SHA256SUMS.txt:{line_number}: malformed entry")
            continue
        target = root / relative.strip()
        if not target.is_file():
            errors.append(f"preservation/SHA256SUMS.txt:{line_number}: missing {relative}")
            continue
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual != expected:
            errors.append(
                f"preservation/SHA256SUMS.txt:{line_number}: checksum mismatch for {relative}"
            )
    return entries


def run_checks(root: Path) -> RepositoryCheckReport:
    root = root.resolve()
    files = _repository_files(root)
    errors: list[str] = []
    counts: Counter[str] = Counter()
    jsonl_records = 0
    markdown_links = 0

    for path in files:
        relative = path.relative_to(root)
        if not path.is_file():
            errors.append(f"{relative.as_posix()}: repository file is missing")
            continue
        if DISALLOWED_TRACKED_PARTS.intersection(relative.parts):
            errors.append(f"{relative.as_posix()}: generated cache is present")

        suffix = path.suffix.casefold()
        if suffix not in TEXT_SUFFIXES and path.name not in {"LICENSE", "SHA256SUMS"}:
            continue
        text = _read_utf8(root, path, errors)
        if text is None:
            continue
        if PRIVATE_HOME_PATH.search(text):
            errors.append(f"{relative.as_posix()}: contains a workstation home path")
        if suffix == ".json":
            counts["json"] += 1
            _check_json(root, path, text, errors)
        elif suffix == ".jsonl":
            counts["jsonl"] += 1
            jsonl_records += _check_jsonl(root, path, text, errors)
        elif suffix == ".csv":
            counts["csv"] += 1
            _check_csv(root, path, text, errors)
        elif suffix == ".py":
            counts["python"] += 1
            _check_python(root, path, text, errors)
        elif suffix == ".toml":
            _check_toml(root, path, text, errors)
        if suffix == ".md":
            counts["markdown"] += 1
            markdown_links += _check_markdown_links(root, path, text, errors)

    _check_package_version(root, errors)
    manifest_entries = _check_hash_manifest(root, errors)
    if errors:
        raise ValueError("repository validation failed:\n- " + "\n- ".join(errors))
    return RepositoryCheckReport(
        repository_files=len(files),
        json_files=counts["json"],
        jsonl_files=counts["jsonl"],
        jsonl_records=jsonl_records,
        csv_files=counts["csv"],
        python_files=counts["python"],
        markdown_files=counts["markdown"],
        markdown_links=markdown_links,
        manifest_entries=manifest_entries,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="repository root (default: inferred from this script)",
    )
    parser.add_argument("--json", action="store_true", help="emit a JSON summary")
    args = parser.parse_args(argv)
    try:
        report = run_checks(args.repo_root)
    except (OSError, subprocess.CalledProcessError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report.to_dict(), indent=2, sort_keys=True))
    else:
        details = report.to_dict()
        print(
            "Repository checks passed: "
            + ", ".join(f"{key.replace('_', '-')}={value}" for key, value in details.items())
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
