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


def authored_search_radius(miles) -> int | None:
    """A search setting from an authored file, or None when the file did not give one in range."""
    try:
        value = int(miles)
    except (TypeError, ValueError):
        return None
    if value < 10 or value > 3000:
        return None
    return value


def match_empty_reason(
    *,
    loaded: int,
    same_type: int,
    within_radius: int,
    radius: int,
    closest_id: str | None = None,
    closest_miles: float | None = None,
    source: str = "loaded",
) -> str:
    """Say why the match list is empty. A radius miss is not a missing trial load."""
    if loaded <= 0:
        if source == "corpus":
            return (
                "The local recruiting index has no stored studies. "
                "Matching was not run, and this is not a request to load vignette trials."
            )
        return (
            "No trials are loaded. Load the vignette trials on this page, "
            "then run matching again."
        )
    if same_type <= 0:
        return f"{loaded} trials are loaded. None list this cancer type."
    if within_radius <= 0:
        message = (
            "No loaded trials for this cancer type have an enrolling site within "
            f"{radius} miles."
        )
        if closest_id and closest_miles is not None:
            message += f" The closest is {closest_id}, about {closest_miles:.0f} miles."
        return message
    return ""
