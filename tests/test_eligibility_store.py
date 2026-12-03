"""Eligibility statement splitting and numeric override. No network."""

from src.eligibility_store import apply_numeric_override, split_statements
from src.patient_schema import PatientProfile


def test_split_keeps_reviewable_statements():
    text = """
    Inclusion Criteria:
    * Age >= 18 years
    * Histologically confirmed non-small cell lung cancer
    Exclusion Criteria:
    * Prior osimertinib is excluded if documented
    """
    statements = split_statements(text)
    assert any("Age >= 18 years" in item for item in statements)
    assert any("non-small cell lung cancer" in item for item in statements)
    assert all(item.lower() not in {"inclusion criteria", "exclusion criteria"} for item in statements)


def test_abbreviation_period_does_not_cut_the_criterion():
    text = (
        "Must have a known EGFR activating mutation status (e.g., EGFR Exon 19 deletions, "
        "T790M, or Exon 21 L858R)."
    )
    statements = split_statements(text)
    assert len(statements) == 1
    assert "e.g., EGFR Exon 19 deletions" in statements[0]
    assert not any(item.strip() in {"g", "(e"} or item.endswith("(e") for item in statements)


def test_statement_split_keeps_the_tail():
    lines = "\n".join(f"Criterion number {i} is long enough to keep" for i in range(45))
    statements = split_statements(lines)
    assert len(statements) == 45
    assert "Criterion number 44 is long enough to keep" in statements


def test_failed_age_cutoff_cannot_be_marked_met():
    profile = PatientProfile(age=16)
    status, evidence, is_numeric = apply_numeric_override(
        profile,
        "Age >= 18 years",
        "met",
        "The reviewer said met.",
    )
    assert status == "not_met"
    assert is_numeric is True
    assert "eligibility determination" in evidence


def test_passing_age_does_not_erase_reviewer_not_met():
    profile = PatientProfile(age=67)
    status, evidence, is_numeric = apply_numeric_override(
        profile,
        "Age >= 18 years and documented EGFR exon 19 deletion",
        "not_met",
        "The reviewer said not met.",
    )
    assert status == "not_met"
    assert evidence == "The reviewer said not met."
    assert is_numeric is False


def test_unparsed_age_blocks_met_and_keeps_not_met():
    profile = PatientProfile(age=67)
    blocked, evidence, is_numeric = apply_numeric_override(
        profile,
        "Patients of any age may enroll",
        "met",
        "The reviewer said met.",
    )
    assert blocked == "uncertain"
    assert is_numeric is True
    assert "not marked met" in evidence
    kept, kept_evidence, kept_numeric = apply_numeric_override(
        profile,
        "Patients of any age may enroll",
        "not_met",
        "The reviewer said not met.",
    )
    assert kept == "not_met"
    assert kept_evidence == "The reviewer said not met."
    assert kept_numeric is False


def test_solid_tumor_label_is_not_the_saved_diagnosis():
    from types import SimpleNamespace

    from src.eligibility_store import lists_saved_diagnosis

    profile = PatientProfile(
        diagnosis="Non-small cell lung cancer, adenocarcinoma",
        cancer_type="lung",
    )
    assert lists_saved_diagnosis(
        profile, SimpleNamespace(condition="Solid Tumors", title="A basket study")
    ) is False
    assert lists_saved_diagnosis(
        profile, SimpleNamespace(condition="Non-Small Cell Lung Cancer", title="EGFR study")
    ) is True
    assert lists_saved_diagnosis(
        profile, SimpleNamespace(condition="Small Cell Lung Cancer", title="SCLC study")
    ) is False
    assert lists_saved_diagnosis(
        profile, SimpleNamespace(condition="Lung Adenocarcinoma", title="EGFR study")
    ) is True
    assert lists_saved_diagnosis(
        profile, SimpleNamespace(condition="Advanced solid tumor", title="EGFR lung adenocarcinoma")
    ) is True
    sclc_profile = PatientProfile(diagnosis="Small cell lung cancer", cancer_type="lung")
    assert lists_saved_diagnosis(
        sclc_profile, SimpleNamespace(condition="Non-Small Cell Lung Cancer", title="NSCLC study")
    ) is False
    assert lists_saved_diagnosis(
        sclc_profile, SimpleNamespace(condition="Small Cell Lung Cancer", title="SCLC study")
    ) is True


def test_heading_with_colon_is_not_a_statement():
    statements = split_statements("Inclusion Criteria:\nAge >= 18 years and documented disease")
    assert all(not item.lower().startswith("inclusion criteria") for item in statements)
    assert any("Age >= 18 years" in item for item in statements)
    from src.navigator_client import retryable_http_status

    assert retryable_http_status(502) is True
    assert retryable_http_status(401) is False
    from src.eligibility_store import rank_ids_within_scope

    ordered = rank_ids_within_scope(
        ["NCT-FAR", "NCT-FAR", "NCT-NEAR", "NCT-OTHER"],
        {"NCT-NEAR"},
        limit=5,
    )
    assert ordered == ["NCT-NEAR"]
