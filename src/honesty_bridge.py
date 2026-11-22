"""Numeric cutoff bridge from the Streamlit ranker to the honesty kernel.

A failed numeric cutoff is not_met. Similarity does not override that.
An unparsed cutoff stays uncertain. This module does not remove a trial.
"""

from __future__ import annotations

import re
from decimal import Decimal

from .close_to_home.core import Criterion, Fact, Source, evaluate

_TYPED = Source(
    "synthetic-typed-profile",
    "v1",
    "2026-10-28",
    None,
    "typed profile value",
)


def age_cutoff_status(age: int | None, criterion_text: str) -> tuple[str, str] | None:
    """Return a kernel status when the sentence states an age cutoff.

    None means the sentence has no parseable age cutoff. The caller must
    not mark that sentence met merely because an age was recorded.
    """
    text = criterion_text.lower()
    if "age" not in text:
        return None
    kind, threshold = _parse_age_cutoff(text)
    if kind is None or threshold is None:
        if age is None:
            return "uncertain", "Patient age not provided."
        return "uncertain", "Age cutoff is not explicit, so it is not marked met."
    fact = None
    if age is not None:
        fact = Fact(
            Decimal(age),
            "years",
            "typed",
            _TYPED,
            "typed-profile",
            False,
        )
    source = Source(
        "synthetic-eligibility-text",
        "v1",
        "2026-10-28",
        None,
        criterion_text.strip() or "age cutoff",
    )
    finding = evaluate(
        Criterion("synthetic-age-cutoff", kind, threshold, "years", source),
        fact,
    )
    note = (
        "Numeric comparison only. This is not an eligibility determination "
        "and it does not remove the trial."
    )
    return finding.status, f"{finding.reason}. {note}"


def _parse_age_cutoff(text: str) -> tuple[str | None, Decimal | None]:
    named_min = re.search(r"(?:minimum|min\.?)\s+age\s*(?:of\s*)?(\d+)", text)
    if named_min:
        return "min", Decimal(named_min.group(1))
    minimum = re.search(
        r"age\s*(?:>=|≥|at least|minimum(?:\s+of)?)\s*(\d+)",
        text,
    )
    if minimum:
        return "min", Decimal(minimum.group(1))
    greater = re.search(r"age\s*>\s*(\d+)", text)
    if greater:
        return "min", Decimal(greater.group(1)) + 1
    maximum = re.search(
        r"age\s*(?:<=|≤|at most|maximum(?:\s+of)?)\s*(\d+)",
        text,
    )
    if maximum:
        return "max", Decimal(maximum.group(1))
    lesser = re.search(r"age\s*<\s*(\d+)", text)
    if lesser:
        return "max", Decimal(lesser.group(1)) - 1
    return None, None
