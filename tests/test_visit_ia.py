"""Visit information-architecture contract for the Close to Home rebuild."""

import pytest

from src.patient_schema import PatientProfile, missing_required
from src.visit_ia import (
    PAGE_OPTIONS,
    WORKSPACE_TABS,
    authored_search_radius,
    conflict_tab_needs_attention,
    conflict_tab_status,
    criterion_agreement_tally,
    decision_trace_lines,
    evidence_coverage_lines,
    evidence_key_lines,
    field_source_comparison,
    duplicate_trial_identity_count,
    discussion_allowed,
    radius_decision_discrepancy,
    match_empty_reason,
    matching_input_changes,
    matching_input_receipt,
    missing_matching_inputs,
    ranking_ready,
    scope_recall,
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


def test_authored_radius_is_a_search_setting_in_range():
    assert authored_search_radius(1000) == 1000
    assert authored_search_radius(9) is None
    assert authored_search_radius(None) is None


def test_empty_match_names_the_real_gap():
    assert "No trials are loaded" in match_empty_reason(
        loaded=0, same_type=0, within_radius=0, radius=100
    )
    assert "None list this cancer type" in match_empty_reason(
        loaded=33, same_type=0, within_radius=0, radius=100
    )
    reason = match_empty_reason(
        loaded=33,
        same_type=6,
        within_radius=0,
        radius=100,
        closest_id="NCT06345729",
        closest_miles=188.4,
    )
    assert "100 miles" in reason
    assert "NCT06345729" in reason
    assert match_empty_reason(
        loaded=33, same_type=6, within_radius=1, radius=1000
    ) == ""


def test_corpus_empty_does_not_ask_for_vignette_trials():
    reason = match_empty_reason(
        loaded=0, same_type=0, within_radius=0, radius=1000, source="corpus"
    )
    assert "vignette" not in reason.lower() or "not a request to load vignette" in reason


def test_decision_trace_names_the_four_steps_this_search_used():
    lines = decision_trace_lines(
        nct_id="NCT1",
        diagnosis="Non-small cell lung cancer, adenocarcinoma",
        diagnosis_listed=True,
        title="Lung adenocarcinoma study",
        condition="Non-small cell lung cancer",
        site_name="UF Health, Gainesville, FL",
        site_open_us=True,
        distance_miles=12.4,
        radius_miles=100,
        similarity=0.81,
        rank_position=1,
        ranked_count=5,
        in_scope_count=8,
    )
    assert lines[0].startswith("1. Saved diagnosis:")
    assert "listed in the title or condition" in lines[0]
    assert "Lung adenocarcinoma study" in lines[0]
    assert lines[1] == "2. Open U.S. site: UF Health, Gainesville, FL."
    assert "12.4 miles is inside the 100 mile" in lines[2]
    assert "position 1 of 5 shown" in lines[3]
    assert "wording closeness" in lines[3]


def test_duplicate_trial_identity_count_ignores_a_unique_returned_set():
    result = duplicate_trial_identity_count(["NCT1", "NCT2", "NCT1"])
    assert result["returned_rows"] == 3
    assert result["unique_trials"] == 2
    assert result["duplicate_rows"] == 1
    assert result["duplicated_ids"] == ["NCT1"]
    assert duplicate_trial_identity_count(["NCT1", "NCT2"])["duplicate_rows"] == 0


def test_radius_decision_discrepancy_names_both_directions():
    result = radius_decision_discrepancy({"NCT1", "NCT2"}, {"NCT2", "NCT3"})
    assert result["visit_kept_outside_independent"] == 1
    assert result["independent_kept_visit_left_out"] == 1
    assert result["visit_only_ids"] == ["NCT1"]
    assert result["independent_only_ids"] == ["NCT3"]


def test_matching_input_receipt_keeps_the_search_snapshot():
    lines = matching_input_receipt(
        {
            "age": 67,
            "sex": "Female",
            "diagnosis": "Non-small cell lung cancer, adenocarcinoma",
            "location_city": "Glasgow",
            "location_state": "MT",
            "radius_miles": 1000,
        }
    )
    assert "Age: 67" in lines
    assert "Search radius: 1000 miles" in lines
    assert matching_input_changes(
        {"age": 67, "sex": "Female", "radius_miles": 1000},
        {"age": 68, "sex": "Female", "radius_miles": 1000},
    ) == ["age"]


def test_field_source_comparison_marks_disagreement_and_omission():
    rows = {
        row["field"]: row["mark"]
        for row in field_source_comparison(
            {
                "age": 67,
                "sex": "Female",
                "diagnosis": "Non-small cell lung cancer, adenocarcinoma",
                "location_city": "Glasgow",
                "location_state": "MT",
            },
            {
                "age": 62,
                "sex": "",
                "diagnosis": "Non-small cell lung cancer, adenocarcinoma",
                "location_city": "Glasgow",
                "location_state": "MT",
            },
        )
    }
    assert rows["Age"] == "disagreement"
    assert rows["Sex"] == "omitted on one side"
    assert rows["Diagnosis"] == "same"


def test_evidence_key_keeps_three_output_kinds_apart():
    groups = evidence_key_lines(
        facts=["NCT1", "Lung adenocarcinoma study"],
        decisions=["Similarity 0.81 is wording closeness."],
        discussion=None,
    )
    assert [name for name, _lines in groups] == [
        "Saved study facts",
        "Computed matching decisions",
        "Generated discussion text",
    ]
    assert groups[0][1] == ["NCT1", "Lung adenocarcinoma study"]
    assert groups[2][1] == ["No discussion text is stored for this trial."]


def test_evidence_coverage_names_the_profile_store_and_checks():
    lines = evidence_coverage_lines(
        profile_id="CTH-01",
        store_fingerprint="abc123",
        checks=["diagnosis listed in title or condition", "radius in miles"],
    )
    assert lines[0] == "Synthetic profile: CTH-01"
    assert "abc123" in lines[1]
    assert "diagnosis listed in title or condition" in lines[2]
    assert "radius in miles" in lines[2]


def test_scope_recall_keeps_the_counts_and_an_undefined_zero():
    result = scope_recall({"NCT1", "NCT2"}, {"NCT1", "NCT2", "NCT3"})
    assert result["numerator"] == 2
    assert result["denominator"] == 3
    assert result["fraction"] == "2/3"
    empty = scope_recall(set(), set())
    assert empty["fraction"] == "undefined"
    assert empty["denominator"] == 0


def test_criterion_agreement_skips_an_unchecked_flag():
    result = criterion_agreement_tally(
        [("met", "met"), ("not_met", "uncertain"), ("met", None)]
    )
    assert result["agree"] == 1
    assert result["checked"] == 2
    assert result["fraction"] == "1/2"
    assert criterion_agreement_tally([("met", None)])["fraction"] == "undefined"


def test_visit_export_names_a_missing_section():
    from src.visit_ia import visit_export_text

    text = visit_export_text([
        ("Saved profile", ["diagnosis: recorded"]),
        ("Kept trial", []),
    ])
    assert "diagnosis: recorded" in text
    assert "Kept trial\nnot stored" in text
    assert "already downloaded" in text


def test_criterion_review_keeps_the_original_status():
    from src.visit_ia import record_criterion_review

    recorded = record_criterion_review(
        status="not_met",
        text="Age >= 18 years.",
        reviewer="Dr Synthetic",
        reason="The chart age is below the cutoff.",
    )
    assert recorded["original_status"] == "not_met"
    assert recorded["original_text"] == "Age >= 18 years."
    assert recorded["reviewer"] == "Dr Synthetic"
    with pytest.raises(ValueError):
        record_criterion_review(
            status="not_met",
            text="Age >= 18 years.",
            reviewer="Dr Synthetic",
            reason=" ",
        )


def test_note_question_returns_only_a_captured_sentence():
    from src.visit_ia import note_span_answer

    note = "The patient is 62 years old. Creatinine was 1.4 mg/dL."
    found = note_span_answer(note, "What was the creatinine?", {})
    assert "1.4 mg/dL" in found["answer"]
    missing = note_span_answer(note, "What was the biopsy result?", {})
    assert missing["answer"] == "That sentence was not captured."
    saved = note_span_answer(
        "Age is 70 years.",
        "What is the age?",
        {"age": "62"},
    )
    assert saved["answer"].startswith("Saved age: 62.")
    assert "70" in saved["answer"]


def test_confirmed_summary_does_not_copy_the_note():
    from src.visit_ia import confirmed_visit_summary

    lines = confirmed_visit_summary(
        {"diagnosis": "lung adenocarcinoma", "age": "62"},
        "A study of lung adenocarcinoma",
        "",
    )
    text = "\n".join(lines)
    assert "lung adenocarcinoma" in text
    assert "age: 62" in text
    assert "Kept trial summary: not stored" in text
    assert "historical mention" not in text
    assert "biopsy" not in text


def test_captioned_replay_uses_the_checked_answer():
    from src.visit_ia import captioned_replay

    replay = captioned_replay("Randomization assigns participants by chance.")
    assert replay["status"] == "ok"
    assert replay["captions"] == replay["spoken"]
    assert captioned_replay("  ")["status"] == "gap"


def test_cutoff_sentences_stay_in_separate_groups():
    from src.visit_ia import eligibility_word_groups

    groups = eligibility_word_groups([
        "Histologically confirmed disease is required.",
        "Histologically confirmed disease must be documented.",
        "Age >= 18 years.",
        "Age >= 65 years.",
    ])
    numbered = [group for group in groups if any(char.isdigit() for text in group for char in text)]
    assert len(numbered) == 2
    assert all(len(group) == 1 for group in numbered)
    shared = [group for group in groups if len(group) > 1]
    assert shared and "Histologically" in shared[0][0]


def test_front_door_does_not_answer_or_transcribe():
    from src.visit_ia import front_door_receipt

    receipt = front_door_receipt(
        typed="Clinic note text",
        chart_name="note.pdf",
        photo_name="bottle.jpg",
    )
    assert receipt["typed"] == "Clinic note text"
    assert receipt["chart_name"] == "note.pdf"
    assert receipt["photo_name"] == "bottle.jpg"
    assert receipt["photo_transcribed"] is False
    assert receipt["answers_patient"] is False


def test_fhir_patient_read_uses_structured_fields_only():
    import json
    from pathlib import Path
    from src.visit_ia import fhir_patient_read

    payload = json.loads(
        Path("data/external-synthetic/cancer-patient-jenny-m.json").read_text(encoding="utf-8")
    )
    read = fhir_patient_read(payload)
    assert read["saved"] is False
    assert read["fields"]["name"] == "Jenny M"
    assert read["fields"]["gender"] == "female"
    assert read["fields"]["birthDate"] == "1965-01-01"
    assert "Generated Narrative" not in read["fields"]["name"]
    assert fhir_patient_read({"resourceType": "Observation"})["status"] == "gap"
