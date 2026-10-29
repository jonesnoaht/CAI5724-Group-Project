from src.honesty_bridge import age_cutoff_status


def test_failed_age_cutoff_is_not_met_and_does_not_invent_met():
    status, evidence = age_cutoff_status(40, "Age >= 50 years")
    assert status == "not_met"
    assert "not an eligibility determination" in evidence


def test_recorded_age_without_an_explicit_cutoff_is_uncertain():
    status, _evidence = age_cutoff_status(40, "Age is recorded in the chart")
    assert status == "uncertain"


def test_missing_age_is_uncertain():
    status, _evidence = age_cutoff_status(None, "Minimum age 18")
    assert status == "uncertain"


def test_minimum_age_wording_fails_a_low_age():
    status, _evidence = age_cutoff_status(16, "Minimum age 18")
    assert status == "not_met"
