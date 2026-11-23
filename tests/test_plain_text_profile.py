"""Plain-text mentions fill only the facts the parser actually states."""

from src.patient_schema import PatientProfile
from src.plain_text_profile import apply_plain_text_mentions, conflict_groups_from_text


def test_conflicting_ages_form_a_review_group_and_a_single_age_does_not():
    groups = conflict_groups_from_text("Age: 45 years.\nAge: 47 years.\n")
    assert len(groups) == 1
    assert len(groups[0]) == 2
    assert conflict_groups_from_text("Age: 65 years.\n") == ()
    profile = apply_plain_text_mentions(PatientProfile(), "Age: 65 years.\n")
    assert profile.age == 65
    assert profile.sex is None
    assert profile.diagnosis is None
    assert profile.prior_therapies == []


def test_conflicting_ages_stay_blank():
    text = "Age: 45 years.\nAge: 47 years.\n"
    profile = apply_plain_text_mentions(PatientProfile(age=45), text)
    assert profile.age is None


def test_medication_mention_is_not_a_prior_therapy():
    profile = apply_plain_text_mentions(
        PatientProfile(),
        "Medication mention: aspirin.\n",
    )
    assert profile.prior_therapies == []


def test_creatinine_mention_is_a_lab_only_when_that_key_is_empty():
    filled = apply_plain_text_mentions(PatientProfile(), "Creatinine: 1.20 mg/dL.\n")
    assert filled.key_labs["creatinine_mg_dL"] == "1.20"
    kept = apply_plain_text_mentions(
        PatientProfile(key_labs={"creatinine_mg_dL": "0.8"}),
        "Creatinine: 1.20 mg/dL.\n",
    )
    assert kept.key_labs["creatinine_mg_dL"] == "0.8"
