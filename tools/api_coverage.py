"""Inventory named public non-flashing library entry points in a coverage.py JSON report."""

import argparse
import ast
import csv
import json
from pathlib import Path


SOURCE = Path(__file__).resolve().parents[1] / "src/openmaxfire"
EXCLUDED = {
    "cli", "firmware", "firmware_catalog", "flashing", "loader", "manual_flash",
    "pickit", "preservation", "runtime_safety",
}
SIMULATOR_EXCLUSIONS = {
    "SimulatedLoaderFaults", "SimulatedLoaderTransport", "SimulatedFlashSessionTransport",
}


def public_names(source):
    """Source definitions only. Exclude private, nested, generated and special methods."""
    functions = (ast.FunctionDef, ast.AsyncFunctionDef)
    for node in ast.parse(source.read_text(encoding="utf-8")).body:
        if isinstance(node, functions) and not node.name.startswith("_"):
            yield node.name
        if not isinstance(node, ast.ClassDef) or node.name.startswith("_"):
            continue
        if any(isinstance(base, ast.Name) and base.id == "Protocol" for base in node.bases):
            # Structural interfaces with ellipsis bodies have no executable implementation.
            continue
        if source.stem == "simulator" and node.name in SIMULATOR_EXCLUSIONS:
            continue
        for method in node.body:
            if isinstance(method, functions) and not method.name.startswith("_"):
                yield node.name + "." + method.name


def inventory(report):
    records = {
        Path(name).name: item["functions"] for name, item in report["files"].items()
        if Path(name).parent.name == "openmaxfire"
    }
    for path in sorted(SOURCE.glob("*.py")):
        if path.stem in EXCLUDED or path.stem.startswith("_"):
            continue
        for name in public_names(path):
            entry = records.get(path.name, {}).get(name)
            if entry is None:
                raise ValueError(f"missing coverage record for {path.stem}.{name}")
            measurement = entry["summary"]
            yield {
                "module": path.stem, "entry_point": name, "statements": measurement["num_statements"],
                "executed": measurement["covered_lines"], "missing_lines": " ".join(
                    str(line) for line in entry["missing_lines"]
                ),
            }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("coverage", type=Path, help="JSON report with per-function data")
    parser.add_argument("--csv", type=Path, help="write a new entry point inventory")
    args = parser.parse_args()
    rows = list(inventory(json.loads(args.coverage.read_text(encoding="utf-8"))))
    if args.csv:
        with args.csv.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    missing = [r for r in rows if r["executed"] == 0]
    print("Public entry points reached", len(rows) - len(missing), "of", len(rows))
    print("Statements executed inside these definitions", sum(r["executed"] for r in rows),
          "of", sum(r["statements"] for r in rows))
    if missing:
        for row in missing:
            print("Unreached", row["module"], row["entry_point"])
        raise SystemExit(1)
