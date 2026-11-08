"""Loaded vignette profiles stay limited to stated fields."""

from pathlib import Path

from src.loaded_profiles import list_vignette_choices, profile_from_vignette_file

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


def test_list_vignette_choices_returns_fifteen_cth_entries():
    choices = list_vignette_choices(ROOT)
    assert len(choices) == 15
    labels = [label for label, _path in choices]
    paths = [path.name for _label, path in choices]
    assert paths == [f"CTH-{index:02d}.json" for index in range(1, 16)]
    assert all(label.startswith("CTH-") for label in labels)
    assert all("gold_profiles" not in str(path) for _label, path in choices)
