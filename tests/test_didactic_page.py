"""Matching-page readings for concepts 19, 25, 27, 35, 36, 37, 38, and 39."""

import inspect
from pathlib import Path

import pytest

import streamlit_app as app


def test_similarity_margin_is_selected_minus_the_next_displayed_candidate():
    displayed = [("NCT1", 0.5), ("NCT2", 0.9), ("NCT3", 0.2)]
    following = app.following_displayed_similarity(displayed, "NCT1")
    reading = app.similarity_margin_reading(0.5, following)
    assert following == 0.9
    assert reading["available"] is True
    assert reading["margin"] == 0.5 - 0.9
    assert "similarity units" in reading["label"]


def test_similarity_margin_unavailable_when_no_following_candidate_exists():
    assert app.following_displayed_similarity([("NCT1", 0.4)], "NCT1") is None
    assert app.following_displayed_similarity([("NCT1", 0.4)], "NCT9") is None
    reading = app.similarity_margin_reading(0.4, None)
    assert reading["available"] is False
    assert reading["margin"] is None
    assert "unavailable" in reading["label"]
    assert "no following displayed candidate" in reading["label"]


def test_review_budget_excess_is_a_nonnegative_integer_gap_over_uncertain_flags():
    over = app.review_budget_excess(5, 2)
    assert over["budget"] == 2
    assert over["uncertain"] == 5
    assert over["excess"] == 3
    assert app.review_budget_excess(1, 4)["excess"] == 0
    assert app.review_budget_excess(3, 0)["excess"] == 3
    assert "All criterion evidence stays visible" in over["label"]
    with pytest.raises(ValueError):
        app.review_budget_excess(1, -1)


def test_allowlisted_preview_uses_only_diagnosis_and_saved_nct_identity():
    narrative = "unrestricted narrative that must not be copied"
    preview = app.allowlisted_match_preview(
        diagnosis="lung adenocarcinoma",
        nct_id="NCT00000001",
        narrative=narrative,
    )
    assert preview["allowlist"] == list(app.ALLOWLISTED_PREVIEW_FIELDS)
    assert preview["allowlist"] == ["diagnosis_used_in_matching", "nct_id"]
    assert preview["diagnosis_used_in_matching"] == "lung adenocarcinoma"
    assert preview["nct_id"] == "NCT00000001"
    assert "narrative" not in preview
    assert narrative not in repr(preview)
    assert "st." not in inspect.getsource(app.allowlisted_match_preview)
    gap = app.allowlisted_match_preview(diagnosis="", nct_id="NCT00000001", narrative=narrative)
    assert gap["available"] is False
    assert "gap" in gap["gap"]
    assert narrative not in repr(gap)
    assert gap["allowlist"] == ["diagnosis_used_in_matching", "nct_id"]


def test_distance_distribution_requires_the_full_population_on_the_summary():
    missing = app.in_scope_distance_distribution(
        {"within_radius": 5, "shown": 5, "closest_miles": 12.0}
    )
    assert missing["available"] is False
    assert "displayed cards are not that population" in missing["gap"]
    miles = 12.3456789
    population = app.in_scope_distance_distribution(
        {
            "in_scope_site_miles": [
                {"nct_id": "NCT1", "miles": miles},
                {"nct_id": "NCT2", "miles": None},
            ]
        }
    )
    assert population["available"] is True
    assert population["study_count"] == 2
    assert population["miles"] == [miles, None]
    assert "study count" in population["label"].lower()
    assert "Miles" in population["label"]
    assert repr(miles) in population["label"]
    assert "unavailable" in population["label"]
    empty = app.in_scope_distance_distribution({"in_scope_site_miles": []})
    assert empty["available"] is True
    assert empty["study_count"] == 0
    assert "In-scope study count: 0" in empty["label"]


def test_store_fingerprint_binding_displays_the_receipt_sha256_only():
    stored = "ab" * 32
    bound = app.stored_run_fingerprint_binding({"coverage": {"store_fingerprint": stored}})
    assert bound["available"] is True
    assert bound["sha256"] == stored
    assert stored in bound["label"]
    assert "not a new hash" in bound["label"]
    gap = app.stored_run_fingerprint_binding({"coverage": {"store_fingerprint": ""}})
    assert gap["available"] is False
    assert "gap" in gap["gap"]
    assert app.stored_run_fingerprint_binding({"coverage": {"store_fingerprint": "AB" * 32}})["available"] is False
    source = inspect.getsource(app.stored_run_fingerprint_binding)
    assert "hashlib" not in source
    assert "_store_fingerprint" not in source
    assert "INDEX_PATH" not in source


def test_selected_site_comparison_uses_unrounded_stored_miles_and_receipt_radius():
    miles = 10.123456789
    reading = app.selected_site_radius_comparison(
        {"radius": 100, "inputs": {"radius_miles": 100}},
        miles,
    )
    assert reading["available"] is True
    assert reading["miles"] == miles
    assert reading["radius"] == 100
    assert reading["inside"] is True
    assert str(miles) in reading["label"]
    assert "Radius: 100 miles" in reading["label"]
    assert "<=" in reading["label"]
    outside = app.selected_site_radius_comparison(
        {"radius": 5, "inputs": {"radius_miles": 5}},
        miles,
    )
    assert outside["inside"] is False
    assert ">" in outside["label"]
    assert app.selected_site_radius_comparison({"radius": 100}, None)["available"] is False
    mismatch = app.selected_site_radius_comparison(
        {"radius": 100, "inputs": {"radius_miles": 50}},
        miles,
    )
    assert mismatch["available"] is False
    source = inspect.getsource(app.selected_site_radius_comparison)
    assert "nearest_site" not in source
    assert "haversine" not in source


def test_criterion_status_counts_keep_unexpected_names_separate():
    counts = app.criterion_status_counts(
        ["met", "met", "not_met", "uncertain", "maybe", "uncertain"]
    )
    assert counts["met"] == 2
    assert counts["not_met"] == 1
    assert counts["uncertain"] == 2
    assert counts["unexpected"] == {"maybe": 1}
    assert "met: 2" in counts["label"]
    assert "not_met: 1" in counts["label"]
    assert "uncertain: 2" in counts["label"]
    assert "Unexpected status names: maybe (1)" in counts["label"]


def test_session_review_note_is_keyed_by_profile_and_trial_and_stays_session_only():
    note = app.session_review_note(
        profile_id="gold-1",
        trial_id="NCT9",
        criterion_identity="Age >= 18",
        intended_follow_up="Ask the oncologist",
    )
    assert note["session_only"] is True
    assert note["profile_id"] == "gold-1"
    assert note["trial_id"] == "NCT9"
    assert "Session-only" in note["label"]
    assert "authored profile" in note["label"]
    assert "discussion" in note["label"]
    notes = {}
    app.store_session_review_note(notes, note)
    assert notes == {
        "gold-1": {
            "NCT9": {
                "criterion_identity": "Age >= 18",
                "intended_follow_up": "Ask the oncologist",
                "session_only": True,
            }
        }
    }
    gap = app.session_review_note(
        profile_id="",
        trial_id="NCT9",
        criterion_identity="Age >= 18",
        intended_follow_up="Ask the oncologist",
    )
    assert gap["available"] is False
    unchanged = {}
    assert app.store_session_review_note(unchanged, gap) == {}
    source = inspect.getsource(app.session_review_note) + inspect.getsource(app.store_session_review_note)
    render = inspect.getsource(app._render_session_review_note)
    assert "save_profile" not in source
    assert "discussion_answer" not in source
    assert "save_profile" not in render
    assert "discussion_answer" not in render


def test_matching_page_keeps_shipped_didactics_and_wires_the_readings():
    page = Path(app.__file__).read_text(encoding="utf-8")
    body = inspect.getsource(app._render_matching_body)
    assert "Decision trace" in page
    assert "Search inputs" in page
    assert "Evidence key" in page
    assert "Evidence coverage" in page
    assert "Independently checked criteria that agree" in page
    assert "_render_search_readings" in body
    assert "_render_decision_trace" in body
    assert "_render_evidence_key" in body
    assert "_render_selected_readings" in body
    assert "failed_flags + other_flags" in body
    assert '"in_scope_site_miles"' in page
    selected = inspect.getsource(app._render_selected_readings)
    assert "nearest_site" not in selected
    assert "_store_fingerprint" not in selected
    assert "distance_miles" in selected
    assert "allowlisted_match_preview" in selected
