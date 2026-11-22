"""Pure synthetic conflict-review boundary; no eligibility computation."""

from decimal import Decimal

from .close_to_home.core import (
    ConflictResolution,
    Fact,
    IntakeCandidate,
    Source,
    SourceSpan,
    resolve_conflict,
)


def synthetic_conflict_candidates() -> tuple[IntakeCandidate, ...]:
    candidates = []
    for index, value in enumerate(("45", "47")):
        text = f"Age: {value} years."
        source = Source(
            f"synthetic-conflict-note-{index}",
            "v1",
            "2026-11-05",
            None,
            text,
        )
        candidates.append(IntakeCandidate(
            "age_years",
            Fact(
                Decimal(value), "years", "mention", source,
                conflict=True,
            ),
            SourceSpan(0, len(text), text),
        ))
    return tuple(candidates)


def submit_conflict_review(
    candidates: tuple[IntakeCandidate, ...], *,
    chosen: IntakeCandidate, actor: str, reviewer: str,
    reason: str, synthetic: bool,
) -> ConflictResolution:
    return resolve_conflict(
        candidates,
        chosen=chosen,
        actor=actor,
        reviewer=reviewer,
        reason=reason,
        synthetic=synthetic,
    )
