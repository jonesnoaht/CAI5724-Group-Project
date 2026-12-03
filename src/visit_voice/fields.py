"""Labeled record fields. Not a JSON dump."""

from __future__ import annotations


def flatten_record(value, prefix: str = "") -> list[tuple[str, str]]:
    """Return (label, text) rows for an authored record."""
    rows: list[tuple[str, str]] = []
    if isinstance(value, dict):
        for key in value:
            child = f"{prefix}{key}."
            rows.extend(flatten_record(value[key], child))
        return rows
    if isinstance(value, list):
        if all(isinstance(item, str) for item in value):
            rows.append((prefix.rstrip("."), ", ".join(value)))
            return rows
        for index, item in enumerate(value):
            rows.extend(flatten_record(item, f"{prefix}{index}."))
        return rows
    text = "" if value is None else str(value)
    rows.append((prefix.rstrip("."), text))
    return rows
