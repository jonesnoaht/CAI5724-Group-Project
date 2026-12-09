"""Grounded Q&A: full trial text, supplied patient records, optional dictionary."""

from pathlib import Path

import pytest

from src.clinicaltrials_client import TrialRecord
from src.qa_agent import QAAgent


ELIGIBILITY = (
    "Inclusion criteria: age 18 years or older and egfr at least 45 mL/min. "
    + ("Further eligibility language that must remain in the cited passage. " * 8)
    + "ENDSENTINEL"
)
assert len(ELIGIBILITY) > 200

STORED_RANDOMIZATION = (
    "A method that assigns people to groups by chance, stored verbatim."
)
INVENTED_RANDOMIZATION = "assigns people to groups by chance"
OTHER_TERM_DEFINITION = "Treatment with drugs that kill cancer cells."
PATIENT_REFUSAL = (
    "I can only share information about the trials your care team has selected"
)


def _trial(**overrides) -> TrialRecord:
    fields = dict(
        nct_id="NCT00001111",
        title="Widget study",
        condition="widgetopathy",
        brief_summary=(
            "A summary of widgetumab that does not mention the lab cutoff. "
            + ("Summary padding. " * 20)
        ),
        eligibility_criteria=ELIGIBILITY,
        phase="Phase 2",
        sponsor="Northwind Partners",
        locations=[{"facility": "Widget Hospital", "city": "Gainesville", "state": "FL"}],
        contacts=[{"name": "Coordinator", "phone": "352-555-0100"}],
        url="https://clinicaltrials.gov/study/NCT00001111",
    )
    fields.update(overrides)
    return TrialRecord(**fields)


def _agent(provider: str = "mock") -> QAAgent:
    return QAAgent(llm_provider=provider)


def test_short_word_question_is_grounded_in_full_eligibility_passage():
    trial = _trial()
    result = _agent().answer("What age and egfr?", [trial], "")

    assert result.grounded is True
    assert result.missing_info is False
    assert result.source_nct_id == trial.nct_id
    assert result.source_passage == ELIGIBILITY
    assert ELIGIBILITY in result.answer
    assert "ENDSENTINEL" in result.source_passage
    assert "ENDSENTINEL" in result.answer
    assert "based on the available information" not in result.answer.lower()
    assert trial.brief_summary not in result.source_passage


def test_short_word_question_grounds_when_trial_is_a_dict():
    trial = _trial()
    result = _agent().answer("What age and egfr?", [trial.to_dict()], "")

    assert result.grounded is True
    assert result.missing_info is False
    assert result.source_nct_id == "NCT00001111"
    assert result.source_passage == ELIGIBILITY
    assert ELIGIBILITY in result.answer


def test_question_absent_from_supplied_texts_is_missing_info():
    trial = _trial()
    history = {
        "profile": "hobbies include gardening",
        "notes": "unrelated chart note about knitting",
        "form_values": {"favorite_color": "blue"},
        "explanations": {"plain": "a kept-trial explanation about widgets"},
        "pdf_text_layer": "scanned header with no matching token",
        "pdf_ocr": "ocr line about weather",
    }
    result = _agent().answer(
        "What is the zyxwvu protocol dose?",
        [trial],
        history,
        dictionary={"Chemotherapy": OTHER_TERM_DEFINITION},
    )

    assert result.missing_info is True
    assert result.grounded is False
    assert result.source_nct_id is None
    assert ELIGIBILITY not in result.answer
    assert OTHER_TERM_DEFINITION not in result.answer
    assert "zyxwvu" not in result.answer.lower() or "don't have enough" in result.answer.lower()


def test_dictionary_term_returns_stored_definition():
    result = _agent().answer(
        "What does randomization mean?",
        [_trial()],
        "",
        dictionary={"Randomization": STORED_RANDOMIZATION},
    )

    assert result.grounded is True
    assert result.missing_info is False
    assert result.source_nct_id is None
    assert STORED_RANDOMIZATION in result.source_passage
    assert STORED_RANDOMIZATION in result.answer
    assert "Randomization" in result.source_passage
    assert INVENTED_RANDOMIZATION != result.answer


def test_longer_dictionary_term_wins():
    short = "SHORT_TRIAL_DEF"
    long = "LONG_CLINICAL_TRIAL_DEF"
    result = _agent().answer(
        "What is a clinical trial?",
        [],
        "",
        dictionary={"trial": short, "clinical trial": long},
    )

    assert result.grounded is True
    assert result.source_nct_id is None
    assert long in result.source_passage
    assert long in result.answer
    assert short not in result.answer
    assert short not in result.source_passage


def test_missing_dictionary_does_not_invent_definition():
    result = _agent().answer(
        "What does randomization mean?",
        [_trial()],
        "",
        dictionary=None,
    )

    assert result.missing_info is True
    assert result.grounded is False
    assert result.source_nct_id is None
    assert STORED_RANDOMIZATION not in result.answer
    assert INVENTED_RANDOMIZATION not in result.answer.lower()
    assert "research study" not in result.answer.lower()


def test_absent_dictionary_term_does_not_invent_or_borrow_another_definition():
    result = _agent().answer(
        "What does randomization mean?",
        [],
        "",
        dictionary={"Chemotherapy": OTHER_TERM_DEFINITION},
    )

    assert result.missing_info is True
    assert result.grounded is False
    assert OTHER_TERM_DEFINITION not in result.answer
    assert INVENTED_RANDOMIZATION not in result.answer.lower()


def test_patient_role_refuses_other_trial_and_does_not_add_a_trial():
    trial = _trial()
    result = _agent().answer(
        "Can you tell me about the other trial?",
        [trial],
        {"notes": "age 70 egfr 48"},
        user_role="patient",
        dictionary={"trial": "A research study."},
    )

    assert result.grounded is False
    assert result.source_nct_id is None
    assert PATIENT_REFUSAL in result.answer
    assert trial.nct_id not in result.answer
    assert trial.title not in result.answer
    assert ELIGIBILITY not in result.answer
    assert "A research study." not in result.answer
    assert "age 70" not in result.answer


@pytest.mark.parametrize(
    "phrase",
    ["other trial", "another study", "different trial", "all trials"],
)
def test_patient_role_refuses_each_unselected_trial_phrase(phrase):
    trial = _trial()
    result = _agent().answer(
        f"Please show me the {phrase} options",
        [trial],
        "",
        user_role="patient",
    )

    assert PATIENT_REFUSAL in result.answer
    assert result.source_nct_id is None
    assert trial.nct_id not in result.answer
    assert ELIGIBILITY not in result.answer


def test_clinician_role_is_not_refused_for_other_trial():
    result = _agent().answer(
        "Can you tell me about the other trial?",
        [_trial()],
        "",
        user_role="clinician",
    )

    assert PATIENT_REFUSAL not in result.answer


def test_saved_field_named_in_the_question_wins_over_trial_text():
    trial = _trial()
    notes = "Old note mentions age 70 from a prior visit. " + ("note padding. " * 20)
    history = {
        "notes": notes,
        "profile": "profile says age 70",
        "form_values": {"egfr": "48"},
    }
    result = _agent().answer("What egfr is saved?", [trial], history)

    assert result.grounded is True
    assert result.missing_info is False
    assert result.source_nct_id is None
    assert "48" in result.source_passage
    assert "48" in result.answer
    assert ELIGIBILITY not in result.source_passage
    assert notes not in result.source_passage


def test_patient_history_dict_searches_every_supplied_text():
    ocr = "Platelet count was 90. " + ("ocr padding. " * 30)
    history = {
        "profile": "gardening",
        "notes": "knitting",
        "form_values": {"favorite_color": "blue"},
        "explanations": {"plain": "widget explanation"},
        "pdf_text_layer": "header only",
        "pdf_ocr": ocr,
    }
    result = _agent().answer("What platelet count was recorded?", [], history)

    assert result.grounded is True
    assert result.missing_info is False
    assert result.source_passage == ocr
    assert ocr in result.answer
    assert "knitting" not in result.source_passage


def test_legacy_patient_history_string_is_searched_in_full():
    history = (
        "The chart notes egfr of 50 and nothing else about labs. "
        + ("history padding. " * 30)
    )
    assert len(history) > 200
    result = _agent().answer("What egfr was recorded?", [], history)

    assert result.grounded is True
    assert result.missing_info is False
    assert result.source_passage == history
    assert history in result.answer
    assert not result.source_passage.endswith("...")


def test_sponsor_and_location_fields_are_quoted_in_full():
    sponsor = "Acme Oncology Partners " + ("sponsor detail. " * 20)
    trial = _trial(sponsor=sponsor)
    result = _agent().answer("Who is Acme?", [trial], "")

    assert result.grounded is True
    assert result.source_passage == sponsor
    assert sponsor in result.answer
    assert result.source_nct_id == trial.nct_id

    location_result = _agent().answer("Is there a site in Gainesville?", [trial], "")
    assert location_result.grounded is True
    assert "Gainesville" in location_result.source_passage
    assert "Widget Hospital" in location_result.source_passage
    assert location_result.source_nct_id == trial.nct_id


def test_non_mock_provider_uses_the_same_grounded_answer():
    trial = _trial()
    result = _agent("live").answer("What age and egfr?", [trial], "")

    assert result.source_passage == ELIGIBILITY
    assert result.grounded is True
    assert result.source_nct_id == trial.nct_id


def test_other_supplied_patient_keys_are_searched_without_reading_files():
    notes = "Metformin 500 mg daily. " + ("note padding. " * 20)
    ocr = "Platelet count was 90. " + ("ocr padding. " * 20)
    history = {
        "uploaded_notes_text": notes,
        "explanation": "widget explanation only",
        "pdf_reads": {"scan_ocr": ocr},
    }
    notes_result = _agent().answer("What metformin dose is recorded?", [], history)
    assert notes_result.grounded is True
    assert notes_result.source_passage == notes
    assert notes in notes_result.answer

    ocr_result = _agent().answer("What platelet count was recorded?", [], history)
    assert ocr_result.grounded is True
    assert ocr in ocr_result.source_passage
    assert ocr in ocr_result.answer


def test_does_not_read_other_patients_vignette_files():
    vignette = Path("data/vignettes/CTH-01.json")
    if not vignette.exists():
        pytest.skip("vignette fixture is not in this worktree")
    text = vignette.read_text(encoding="utf-8")
    # A token that exists only in another patient's file, not in the arguments.
    token = "CTH-01"
    assert token in text
    result = _agent().answer(f"What does the file say about {token}?", [], "")

    assert result.missing_info is True
    assert result.grounded is False
    assert text not in result.answer
    assert text not in result.source_passage
