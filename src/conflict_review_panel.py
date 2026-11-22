"""Isolated Streamlit form for explicitly reviewing synthetic conflicts."""

import streamlit as st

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
    st.write({
        "field": candidate.field,
        "value": str(fact.value),
        "unit": fact.unit,
        "origin": fact.origin,
        "conflict": fact.conflict,
        "confirmed_by": fact.confirmed_by,
        "source_identifier": source.identifier,
        "source_version": source.version,
        "retrieved_at": source.retrieved_at,
        "observed_at": source.observed_at,
        "span_start": candidate.span.start,
        "span_end_exclusive": candidate.span.end,
    })
    st.text(candidate.span.text)


def render_conflict_review_panel():
    st.subheader("Clinician conflict review — synthetic demonstration")
    st.warning(
        "Synthetic fixtures only. This records an asserted reviewer identity; "
        "it does not authenticate a clinician. Resolving a fact does not "
        "determine trial eligibility."
    )
    st.caption(
        "This panel is separate from typed intake and trial ranking. "
        "Speech cannot control it. Reviews are session-local, not a "
        "durable clinical audit record."
    )

    if _GROUP_KEY not in st.session_state:
        st.session_state[_GROUP_KEY] = synthetic_conflict_candidates()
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
        st.write({
            "reviewer": resolution.reviewer,
            "reason": resolution.reason,
        })
        st.write("Chosen original evidence")
        _show_candidate(resolution.chosen)
        st.write("Derived fact — separate from the conflicting originals")
        st.write({
            "value": str(resolution.resolved.value),
            "unit": resolution.resolved.unit,
            "origin": resolution.resolved.origin,
            "confirmed_by": resolution.resolved.confirmed_by,
            "conflict": resolution.resolved.conflict,
        })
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
