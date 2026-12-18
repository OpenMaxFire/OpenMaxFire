"""Compare the current offline app with the four 0.13 simulator observations.

From the checkout root, use PYTHONPATH=src python3 -B docs/reviews/controls/verify_snapshot.py.
No device selection, live serial permissions or physical transports are used.
"""

import csv
import io
from pathlib import Path

from openmaxfire._version import __version__
from openmaxfire.app.log_presets import log_presets
from openmaxfire.app.workspace import Workspace


def observe(profile: str, preset: str) -> dict[str, str]:
    """Run the workbook's short control and diagnostic sequence in memory."""
    with Workspace() as workspace:
        connection = workspace.run("connect", profile=profile)["connection"]
        if not connection["simulated"] or connection["profile"] != profile:
            raise RuntimeError("Expected the requested simulator")
        fields = workspace.run("settings")["fields"]
        columns = log_presets(profile)[preset]
        workspace.run("log", operation="start", format="csv", fields=columns)
        workspace.run("status")
        workspace.run("log", operation="stop")
        export = workspace.run("log", operation="export")
        header, *rows = csv.reader(io.StringIO(export["text"]))
        if header != columns or not rows:
            raise ValueError(f"Missing data or incorrect columns for {profile}")
        outcomes = {}
        for button in ("up", "down", "off", "on"):
            response = workspace.run("control", command=button, apply=True)
            outcomes[button.capitalize()] = response["result"]["outcome"]
        checkout = workspace.run("checkout", mode="simulate", apply=True)["counts"]
        return {
            "Format": connection["format"],
            "Schema fields": str(len(fields)),
            "Editable": str(sum(f["editable"] for f in fields)),
            "Columns": str(len(header)),
            "Data rows": str(len(rows)),
            **outcomes,
            "Pass": str(checkout["pass"]),
            "Fail": str(checkout["fail"]),
            "Indeterminate": str(checkout["indeterminate"]),
            "Not run": str(checkout["not_run"]),
        }


def main() -> None:
    with Path(__file__).with_name("simulator.csv").open(encoding="utf-8", newline="") as source:
        records = list(csv.DictReader(source))
    if [row["Firmware"] for row in records] != ["2.02", "2.06", "2.70", "2.71"]:
        raise ValueError("Expected all four firmware profiles in order")
    for row in records:
        profile = row["Firmware"]
        actual = observe(profile, row["CSV preset"])
        columns = set(row) - {"Firmware", "CSV preset", "BixCheck"}
        if actual.keys() != columns:
            raise ValueError(f"Unexpected columns for {profile}: {actual.keys() ^ columns}")
        for name, value in actual.items():
            if row[name] != value:
                raise ValueError(f"{profile} {name}: expected {row[name]!r}, observed {value!r}")
        print(f"OpenMaxFire {__version__} matched the 0.13 simulator snapshot for {profile}")


if __name__ == "__main__":
    main()
