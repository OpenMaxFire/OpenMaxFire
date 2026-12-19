"""Present the shared migration report without inferring missing field values."""


def _value(value):
    return "—" if value is None else str(value)


def settings_sections(migration):
    values = migration.get("values") or {}
    for key, fallback, title in (
        ("reset", "defaulted_fields", "Reset to defaults"),
        ("dropped", "dropped_fields", "Dropped"),
        ("retained", "copied_fields", "Retained"),
    ):
        rows = values.get(key)
        if rows:
            yield title + "    ·    Before → after", [
                f"{row['field']}    {_value(row['before'])} → {_value(row['after'])}" for row in rows
            ]
        elif isinstance(fields := migration.get(fallback, migration.get(key)), (list, tuple)) and fields:
            yield title, list(map(str, fields))
