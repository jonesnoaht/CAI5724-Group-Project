"""Loaded vignette profiles stay limited to stated fields."""

from pathlib import Path

from src.loaded_profiles import (
    list_gold_profile_choices,
    list_vignette_choices,
    profile_from_gold_file,
    profile_from_vignette_file,
    source_record_for_gold_file,
)

ROOT = Path(__file__).resolve().parents[1]
VIGNETTES = ROOT / "data" / "vignettes"


def test_cth01_yields_stated_age_sex_and_place():
    profile = profile_from_vignette_file(VIGNETTES / "CTH-01.json")
    assert profile.age == 67
    assert profile.sex == "Female"
    assert profile.location_city == "Glasgow"
    assert profile.location_state == "MT"


def test_vignette_with_no_stated_state_does_not_gain_a_guessed_state():
    profile = profile_from_vignette_file(VIGNETTES / "CTH-03.json")
    assert profile.location_state is None
    assert profile.location_state != "FL"
    assert profile.location_state != "MS"


def test_structured_diagnosis_object_uses_its_stated_cancer_type():
    profile = profile_from_vignette_file(VIGNETTES / "CTH-02.json")
    assert profile.diagnosis == "Non-small cell lung cancer"
    assert profile.location_city == "Albuquerque"
    assert profile.location_state == "NM"


def test_authored_profiles_are_selectable_and_complete():
    from src.patient_schema import missing_required

    choices = list_gold_profile_choices(ROOT)
    assert len(choices) == 15
    for _label, path in choices:
        profile = profile_from_gold_file(path)
        assert profile.source == "authored_vignette"
        assert missing_required(profile) == []
    cth03 = profile_from_gold_file(VIGNETTES / "gold_profiles" / "CTH-03.json")
    assert cth03.age == 63
    assert cth03.sex == "Female"
    assert cth03.location_city == "Greenwood"
    assert cth03.location_state == "MS"
    assert cth03.diagnosis == "Breast cancer, ER+/HER2-"


def test_list_vignette_choices_returns_fifteen_cth_entries():
    choices = list_vignette_choices(ROOT)
    assert len(choices) == 15
    labels = [label for label, _path in choices]
    paths = [path.name for _label, path in choices]
    assert paths == [f"CTH-{index:02d}.json" for index in range(1, 16)]
    assert all(label.startswith("CTH-") for label in labels)
    assert all("gold_profiles" not in str(path) for _label, path in choices)


def test_gold_file_maps_to_editable_fields_and_is_not_rewritten():
    from src.loaded_profiles import editable_record_from_gold_file

    path = VIGNETTES / "gold_profiles" / "CTH-01.json"
    before = path.read_bytes()
    fields = editable_record_from_gold_file(path)
    assert path.read_bytes() == before
    assert fields["demographics"]["age"] == 67
    assert fields["demographics"]["sex"] == "Female"
    assert fields["location"] == {"city": "Glasgow", "state": "MT"}
    assert fields["stage"] == "IVB"
    assert any("levothyroxine" in item for item in fields["medications"])
    assert "password" not in fields
    assert "vignette_id" not in fields
    assert "full_profile" not in fields


def test_gold_profile_source_record_keeps_the_note_and_does_not_fill_intake():
    path = VIGNETTES / "gold_profiles" / "CTH-01.json"
    profile = profile_from_gold_file(path)
    record = source_record_for_gold_file(path)
    assert record["synthetic"] is True
    assert record["vignette_id"] == "CTH-01"
    assert "67 y/o F" in record["patient_notes"]
    assert record["full_profile"]["labs"]["date"] == "2026-10-14"
    assert record["full_profile"]["medications"]
    assert "levothyroxine" not in (profile.prior_therapies or [])
    assert profile.key_labs.get("LVEF_pct") is None
