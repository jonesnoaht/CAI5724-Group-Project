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
