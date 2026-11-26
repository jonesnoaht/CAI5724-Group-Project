"""Isolated Streamlit form for explicitly reviewing synthetic conflicts."""

import streamlit as st

from .close_to_home.core import Source, extract_plain_text
from .conflict_review_audit_export import format_conflict_review_audit_export
from .conflict_review_bridge import (
    submit_conflict_review,
    synthetic_conflict_candidates,
)


_GROUP_KEY = "conflict_review_ui_candidates_v1"
_RESULT_KEY = "conflict_review_ui_resolution_v1"


def reset_conflict_review_session(session_state):
    session_state.pop(_RESULT_KEY, None)
    return None


def _label(candidate):
    if candidate is None:
        return "Select an original candidate"
    return (
        f"{candidate.fact.value} {candidate.fact.unit}"
        f" — {candidate.fact.source.identifier}"
    )


def _show_candidate(candidate):
    fact = candidate.fact
    source = fact.source
    st.write(f"Value: {fact.value}")
    st.write(f"Unit: {fact.unit or 'none'}")
    st.write(f"Source: {source.identifier}")
    st.write(f"Span: {candidate.span.start}–{candidate.span.end}")
    st.text(candidate.span.text)


def _note_age_conflicts(text: str):
    if not text or not str(text).strip():
        return ()
    source = Source("uploaded-note", "session", "session", None, str(text)[:120])
    try:
        found = extract_plain_text(str(text), source, synthetic=True)
    except (TypeError, ValueError):
        return ()
    ages = tuple(
        item for item in found if item.field == "age_years" and item.fact.conflict
    )
    values = {item.fact.value for item in ages}
    return ages if len(values) > 1 else ()


def render_conflict_review_panel():
    st.subheader("Clinician conflict review — synthetic demonstration")
    st.warning(
        "Synthetic fixtures only. This records an asserted reviewer identity; "
        "it does not authenticate a clinician. Resolving a fact does not "
        "determine trial eligibility."
    )
    st.caption(
        "Speech cannot control this panel. Reviews are session-local, not a "
        "durable clinical audit record."
    )

    note_candidates = _note_age_conflicts(
        st.session_state.get("uploaded_notes_text", "")
    )
    if note_candidates:
        st.session_state[_GROUP_KEY] = note_candidates
        st.caption("These candidates come from the uploaded note.")
    elif _GROUP_KEY not in st.session_state:
        st.session_state[_GROUP_KEY] = synthetic_conflict_candidates()
        st.caption(
            "Fixture pair only. No age conflict was found in the note."
        )
    else:
        st.caption(
            "Fixture pair only. No age conflict was found in the note."
        )
    candidates = st.session_state[_GROUP_KEY]

    st.write("Original evidence — remains conflicting after review")
    for candidate in candidates:
        _show_candidate(candidate)

    with st.form("conflict_review_form_v1"):
        chosen = st.selectbox(
            "Original candidate to use for the derived fact",
            options=(None,) + candidates,
            index=0,
            format_func=_label,
            key="conflict_review_ui_choice_v1",
        )
        reviewer = st.text_input(
            "Reviewer identity (required)",
            key="conflict_review_ui_reviewer_v1",
        )
        reason = st.text_area(
            "Reason for choosing this evidence (required)",
            key="conflict_review_ui_reason_v1",
        )
        submitted = st.form_submit_button("Record conflict review")

    if submitted:
        if chosen is None:
            st.error("Select an original candidate. No new review was recorded.")
        else:
            try:
                resolution = submit_conflict_review(
                    candidates,
                    chosen=chosen,
                    actor="clinician",
                    reviewer=reviewer,
                    reason=reason,
                    synthetic=True,
                )
            except (ValueError, PermissionError) as error:
                st.error(f"No new review was recorded: {error}")
            else:
                st.session_state[_RESULT_KEY] = resolution
                st.success(
                    "Conflict review recorded for this session only. "
                    "Original evidence remains unchanged."
                )

    if st.session_state.get(_RESULT_KEY) is not None:
        if st.button("Reset last accepted synthetic review", key="conflict_review_ui_reset_v1"):
            reset_conflict_review_session(st.session_state)

    resolution = st.session_state.get(_RESULT_KEY)
    if resolution is not None:
        try:
            export_text = format_conflict_review_audit_export(
                resolution, synthetic=True,
            )
        except (ValueError, TypeError) as error:
            st.error(f"No review export is available: {error}")
            return
        st.write("Last accepted review — not unsaved form edits")
        st.write(f"Value: {resolution.resolved.value}")
        st.write(f"Unit: {resolution.resolved.unit or 'none'}")
        st.write(f"Source: reviewer {resolution.reviewer}")
        st.write(f"Span: reason recorded in this session")
        st.write(f"Reason: {resolution.reason}")
        st.write("Chosen original evidence")
        _show_candidate(resolution.chosen)
        st.write("Derived fact — separate from the conflicting originals")
        st.write(f"Value: {resolution.resolved.value}")
        st.write(f"Unit: {resolution.resolved.unit or 'none'}")
        st.write(f"Source: confirmed by {resolution.resolved.confirmed_by}")
        st.write("Span: derived from the chosen original, not a new chart fact")
        st.info(
            "No trial eligibility was determined. This result has not "
            "changed intake values, trial ranking, or trial selection."
        )
        st.caption(
            "Download the last accepted synthetic review, not unsaved edits. "
            "The downloaded copy is a session artifact, not a clinical record "
            "or an eligibility determination."
        )
        st.download_button(
            "Download last accepted synthetic review",
            data=export_text,
            file_name="synthetic-conflict-review.txt",
            mime="text/plain; charset=utf-8",
            key="conflict_review_ui_download_v1",
        )
