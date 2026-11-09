"""Intake checks against local vignettes and downloaded fictional samples."""

import json
from pathlib import Path

from src.intake import IntakeExtractor

ROOT = Path(__file__).resolve().parents[1]
VIGNETTES = ROOT / "data" / "vignettes"
EXTERNAL = ROOT / "data" / "external-synthetic"


def extract(text: str):
    return IntakeExtractor(provider="mock").extract(text)


def test_cth01_narrative_fills_required_fields_that_are_written():
    notes = json.loads((VIGNETTES / "CTH-01.json").read_text())["patient_notes"]
    profile = extract(notes)
    assert profile.age == 67
    assert profile.sex == "Female"
    assert profile.location_city == "Glasgow"
    assert profile.location_state == "MT"
    assert profile.cancer_type == "lung"
    assert "EGFR mutation" in profile.biomarkers
    assert profile.performance_status == "1"
    assert profile.missing_fields == []
    assert profile.source == "mock"


def test_jenny_m_referral_does_not_invent_a_state():
    notes = (EXTERNAL / "jenny-m-referral.txt").read_text()
    profile = extract(notes)
    assert profile.age == 55
    assert profile.sex == "Female"
    assert profile.cancer_type == "breast"
    assert "HER2 negative" in profile.biomarkers
    assert profile.performance_status == "0"
    assert profile.location_state is None
    assert "location_state" in profile.missing_fields


def test_ccd_plain_text_extracts_place_and_leaves_age_missing():
    notes = (EXTERNAL / "eve-betterhalf-summary.txt").read_text()
    profile = extract(notes)
    assert profile.location_city == "Beaverton"
    assert profile.location_state == "OR"
    assert profile.age is None
    assert "age" in profile.missing_fields
    assert "diagnosis" in profile.missing_fields


def test_empty_note_does_not_fill_required_fields():
    profile = extract("Follow up as scheduled.")
    assert profile.age is None
    assert profile.sex is None
    assert profile.diagnosis is None
    assert set(profile.missing_fields) == {
        "age",
        "sex",
        "diagnosis",
        "location_city",
        "location_state",
    }


def test_colonoscopy_does_not_set_colorectal_cancer():
    profile = extract("Colonoscopy in 2019 was normal.")
    assert profile.cancer_type is None
    assert profile.diagnosis is None


def test_psa_not_drawn_does_not_set_prostate_cancer():
    profile = extract("prostate-specific antigen not drawn.")
    assert profile.cancer_type is None
    assert profile.diagnosis is None


def test_unknown_primary_does_not_invent_lung_cancer():
    profile = extract("Adenocarcinoma of unknown primary.")
    assert profile.cancer_type is None
    assert profile.diagnosis is None


def test_incidental_lung_word_does_not_set_lung_cancer():
    profile = extract("The word lung appears in this sentence. No malignancy.")
    assert profile.cancer_type is None
    assert profile.diagnosis is None


def test_brother_is_male_does_not_set_patient_sex():
    profile = extract("The patient's brother is male.")
    assert profile.sex is None


def test_hyphenated_year_old_and_age_years_fill_age():
    assert extract("67-year-old patient seen today.").age == 67
    assert extract("Age: 67 years.").age == 67


def test_lives_in_city_comma_state_fills_place():
    profile = extract("Lives in Glasgow, MT")
    assert profile.location_city == "Glasgow"
    assert profile.location_state == "MT"
