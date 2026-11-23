"""Visit information-architecture gates for the Close to Home screen.

Wave 1 imports these names from ``src.visit_ia``. This module does not
import Streamlit and does not invent clinical fields.
"""

from __future__ import annotations

from .patient_schema import missing_required

PAGE_OPTIONS = ("Patient workspace", "Matching", "About & Safety")
WORKSPACE_TABS = ("Records", "Conflict review")


def missing_matching_inputs(profile) -> list[str]:
    """Return missing_required(profile). Do not treat search radius as an input."""
    return missing_required(profile)


def ranking_ready(profile) -> bool:
    """True only when missing_matching_inputs(profile) is empty."""
    return not missing_matching_inputs(profile)


def conflict_tab_status(*, record_imported: bool, conflict_count: int | None) -> str:
    """No record imported | Review pending | No detected conflicts | Conflicts detected.

    conflict_count is None when a record exists but has not been scanned.
    """
    if not record_imported:
        return "No record imported"
    if conflict_count is None:
        return "Review pending"
    if conflict_count > 0:
        return "Conflicts detected"
    return "No detected conflicts"


def conflict_tab_needs_attention(status: str) -> bool:
    """True only for the exact string Conflicts detected."""
    return status == "Conflicts detected"


def discussion_allowed(selected_trial_ids: list[str]) -> bool:
    """True only when the list has exactly one non-empty id."""
    return len(selected_trial_ids) == 1 and bool(selected_trial_ids[0])


def source_modal_may_mutate() -> bool:
    """Always False. Closing or opening the source modal must not change state."""
    return False
