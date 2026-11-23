"""Visit information-architecture contract for the Close to Home rebuild."""

from src.patient_schema import PatientProfile, missing_required
from src.visit_ia import (
    PAGE_OPTIONS,
    WORKSPACE_TABS,
    conflict_tab_needs_attention,
    conflict_tab_status,
    discussion_allowed,
    missing_matching_inputs,
    ranking_ready,
    source_modal_may_mutate,
)


def test_empty_profile_is_not_ranking_ready():
    profile = PatientProfile()
    assert missing_matching_inputs(profile) == missing_required(profile)
    assert missing_matching_inputs(profile)
    assert ranking_ready(profile) is False


def test_required_fields_make_a_profile_ranking_ready():
    profile = PatientProfile(
        age=62,
        sex="Female",
        diagnosis="non-small cell lung cancer",
        location_city="Gainesville",
        location_state="FL",
    )
    assert missing_matching_inputs(profile) == []
    assert ranking_ready(profile) is True


def test_search_radius_alone_does_not_make_a_profile_ranking_ready():
    profile = PatientProfile(search_radius_miles=25)
    assert ranking_ready(profile) is False
    assert "search_radius_miles" not in missing_matching_inputs(profile)
    assert missing_matching_inputs(profile) == missing_required(profile)


def test_conflict_tab_status_covers_import_and_scan_states():
    assert (
        conflict_tab_status(record_imported=False, conflict_count=None)
        == "No record imported"
    )
    assert (
        conflict_tab_status(record_imported=False, conflict_count=4)
        == "No record imported"
    )
    assert (
        conflict_tab_status(record_imported=True, conflict_count=None)
        == "Review pending"
    )
    assert (
        conflict_tab_status(record_imported=True, conflict_count=0)
        == "No detected conflicts"
    )
    assert (
        conflict_tab_status(record_imported=True, conflict_count=2)
        == "Conflicts detected"
    )


def test_attention_is_true_only_for_conflicts_detected():
    assert conflict_tab_needs_attention("Conflicts detected") is True
    for status in (
        "No record imported",
        "Review pending",
        "No detected conflicts",
        "conflicts detected",
        "",
    ):
        assert conflict_tab_needs_attention(status) is False


def test_discussion_requires_exactly_one_non_empty_id():
    assert discussion_allowed(["NCT00000001"]) is True
    assert discussion_allowed([]) is False
    assert discussion_allowed(["NCT00000001", "NCT00000002"]) is False
    assert discussion_allowed([""]) is False


def test_source_modal_may_not_mutate():
    assert source_modal_may_mutate() is False


def test_matching_is_a_page_option_not_a_workspace_tab():
    assert "Matching" in PAGE_OPTIONS
    assert "Matching" not in WORKSPACE_TABS
    assert WORKSPACE_TABS == ("Records", "Conflict review")
