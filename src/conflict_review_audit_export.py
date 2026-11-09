"""Deterministic text export of one accepted synthetic session review."""

import json
from dataclasses import asdict, replace
from decimal import Decimal

from .close_to_home.core import ConflictResolution
from .conflict_review_bridge import synthetic_conflict_candidates


def format_conflict_review_audit_export(resolution, *, synthetic):
    if synthetic is not True:
        raise ValueError("Only synthetic review exports are supported")
    if not isinstance(resolution, ConflictResolution):
        raise ValueError("A completed ConflictResolution is required")
    if resolution.candidates != synthetic_conflict_candidates():
        raise ValueError("Only the panel's approved synthetic fixtures are supported")
    if (
        not isinstance(resolution.reviewer, str)
        or not resolution.reviewer.strip()
        or not isinstance(resolution.reason, str)
        or not resolution.reason.strip()
    ):
        raise ValueError("A completed reviewer and reason are required")
    chosen_index = next(
        (
            index for index, candidate in enumerate(resolution.candidates)
            if candidate is resolution.chosen
        ),
        None,
    )
    if chosen_index is None:
        raise ValueError("Chosen evidence must be an original candidate")
    expected = replace(
        resolution.chosen.fact,
        confirmed_by=resolution.reviewer,
        conflict=False,
    )
    if resolution.resolved != expected:
        raise ValueError("The derived fact must match the completed review")

    def encode(value):
        if isinstance(value, Decimal):
            return str(value)
        raise TypeError(f"Unsupported export value: {type(value).__name__}")

    record = {
        "schema_version": 1,
        "artifact": "synthetic-conflict-review",
        "notices": [
            "Synthetic fixtures only.",
            "Session artifact; not a clinical record or durable clinical audit trail.",
            "Not an eligibility determination.",
            "Reviewer identity is asserted, not authenticated.",
            "Original conflicting evidence remains unchanged.",
        ],
        "candidates": [
            asdict(candidate) for candidate in resolution.candidates
        ],
        "chosen_candidate_index": chosen_index,
        "reviewer": resolution.reviewer,
        "reason": resolution.reason,
        "resolved": asdict(resolution.resolved),
    }
    return json.dumps(
        record, ensure_ascii=False, indent=2, allow_nan=False, default=encode,
    ) + "\n"
