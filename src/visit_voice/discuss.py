"""Page discussion adapter. Text and voice share the Navigator kept-trial call."""

from __future__ import annotations


def discuss_kept_trial(
    *,
    session,
    patient_id: str,
    trial_id: str,
    question: str,
    trial,
    criteria,
    confirmed_facts,
    via: str,
    answer_cache=None,
) -> dict:
    """Build the keep receipt and call the discussion API."""
    if via not in ("text", "voice"):
        raise ValueError("via must be text or voice")
    patient_id = (patient_id or "").strip()
    trial_id = (trial_id or "").strip()
    keeper = str(getattr(session, "username", "") or "").strip()
    if not patient_id or not trial_id or not keeper:
        raise PermissionError("A clinician must keep a trial first")
    kept = {
        "patient_id": patient_id,
        "trial_id": trial_id,
        "nct_id": trial_id,
        "kept": True,
        "kept_by": keeper,
        "title": getattr(trial, "title", "") or "",
        "phase": getattr(trial, "phase", None),
        "sponsor": getattr(trial, "sponsor", None),
        "locations": getattr(trial, "locations", None),
        "summary": getattr(trial, "brief_summary", "") or "",
        "eligibility_criteria": getattr(trial, "eligibility_criteria", "") or "",
    }
    from src.visit_discussion.api import answer_kept_trial as discuss

    result = discuss(
        session,
        patient_id,
        trial_id,
        question,
        kept,
        criteria or [],
        confirmed_facts or [],
        answer_cache=answer_cache,
    )
    return {
        "answer": result.answer,
        "sources": [item.text for item in result.citations],
        "trial_id": trial_id,
        "missing": bool(result.missing_info or result.evidence_limited),
        "failed": bool(result.failed),
        "retryable": bool(result.retryable),
        "via": via,
    }
