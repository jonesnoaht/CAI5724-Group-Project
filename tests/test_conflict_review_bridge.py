from dataclasses import replace
from decimal import Decimal
import importlib
import sys

import pytest


@pytest.fixture
def api():
    return importlib.import_module("src.conflict_review_bridge")


@pytest.fixture
def group(api):
    return api.synthetic_conflict_candidates()


def submit(api, group, **overrides):
    kwargs = {
        "actor": "clinician",
        "reviewer": "Synthetic clinician",
        "reason": "Reviewed the synthetic source quotations.",
        "synthetic": True,
    }
    if "chosen" not in overrides:
        kwargs["chosen"] = group[0]
    kwargs.update(overrides)
    return api.submit_conflict_review(group, **kwargs)


def test_adapter_is_importable(api):
    assert callable(api.submit_conflict_review)


def test_adapter_import_does_not_load_streamlit():
    before = set(sys.modules)
    importlib.import_module("src.conflict_review_bridge")
    added = set(sys.modules) - before
    assert not any(
        name == "streamlit" or name.startswith("streamlit.")
        for name in added
    )


def test_fixture_is_deterministic_and_attributed(api, group):
    assert isinstance(group, tuple)
    assert len(group) == 2
    assert group == api.synthetic_conflict_candidates()
    assert group is not api.synthetic_conflict_candidates()
    assert {item.fact.value for item in group} == {
        Decimal("45"), Decimal("47")
    }
    for item in group:
        assert item.field == "age_years"
        assert item.fact.unit == "years"
        assert item.fact.origin == "mention"
        assert item.fact.conflict is True
        assert item.fact.confirmed_by is None
        assert item.fact.source.identifier.startswith("synthetic-")
        assert item.fact.source.span == item.span.text
        assert item.span.end - item.span.start == len(item.span.text)


@pytest.mark.parametrize("index", [0, 1])
def test_resolution_retains_original_objects_and_evidence(api, group, index):
    before = tuple(
        (item, item.fact, item.fact.source, item.span) for item in group
    )
    result = submit(api, group, chosen=group[index])
    assert result.candidates is group
    assert result.chosen is group[index]
    assert result.reviewer == "Synthetic clinician"
    assert result.reason == "Reviewed the synthetic source quotations."
    assert result.resolved is not group[index].fact
    assert result.resolved == replace(
        group[index].fact,
        confirmed_by="Synthetic clinician",
        conflict=False,
    )
    assert result.resolved.source is group[index].fact.source
    for item, original in zip(group, before):
        assert item is original[0]
        assert item.fact is original[1]
        assert item.fact.source is original[2]
        assert item.span is original[3]
        assert item.fact.conflict is True
        assert item.fact.confirmed_by is None


def test_adapter_forwards_actual_objects_without_normalization(
    api, group, monkeypatch
):
    calls = []
    sentinel = object()

    def fake(candidates, **kwargs):
        calls.append((candidates, kwargs))
        return sentinel

    monkeypatch.setattr(api, "resolve_conflict", fake)
    result = submit(
        api, group, chosen=group[1],
        reviewer=" Reviewer ", reason=" Reason ",
    )
    assert result is sentinel
    assert len(calls) == 1
    candidates, kwargs = calls[0]
    assert candidates is group
    assert kwargs["chosen"] is group[1]
    assert kwargs == {
        "chosen": group[1],
        "actor": "clinician",
        "reviewer": " Reviewer ",
        "reason": " Reason ",
        "synthetic": True,
    }


@pytest.mark.parametrize("actor", ["speech", "patient", "", None])
def test_non_clinician_cannot_resolve(api, group, actor):
    with pytest.raises(PermissionError):
        submit(api, group, actor=actor)


@pytest.mark.parametrize("reviewer", ["", " \t", None])
def test_reviewer_required(api, group, reviewer):
    with pytest.raises(ValueError, match="identified clinician"):
        submit(api, group, reviewer=reviewer)


@pytest.mark.parametrize("reason", ["", " \t", None])
def test_reason_required(api, group, reason):
    with pytest.raises(ValueError, match="resolution reason"):
        submit(api, group, reason=reason)


@pytest.mark.parametrize("synthetic", [False, None, 1, "true"])
def test_only_literal_synthetic_true_is_accepted(api, group, synthetic):
    with pytest.raises(ValueError, match="synthetic fixtures only"):
        submit(api, group, synthetic=synthetic)


@pytest.mark.parametrize("kind", ["clone", "value", "label", "none", "other"])
def test_selection_must_be_an_existing_object(api, group, kind):
    choices = {
        "clone": replace(group[0]),
        "value": group[0].fact.value,
        "label": group[0].span.text,
        "none": None,
        "other": api.synthetic_conflict_candidates()[0],
    }
    with pytest.raises(ValueError, match="existing candidate"):
        submit(api, group, chosen=choices[kind])


@pytest.mark.parametrize("kind", ["list", "empty", "singleton", "invalid"])
def test_requires_immutable_conflict_group(api, group, kind):
    groups = {
        "list": list(group),
        "empty": (),
        "singleton": (group[0],),
        "invalid": (group[0], object()),
    }
    with pytest.raises(ValueError, match="immutable conflict group"):
        submit(api, groups[kind], chosen=group[0])


@pytest.mark.parametrize(
    "defect",
    [
        "mixed_field", "not_conflicting", "wrong_unit", "no_source",
        "no_span", "quotation_mismatch", "nonfinite", "nonnumeric",
        "invalid_fact",
    ],
)
def test_invalid_evidence_is_rejected(api, group, defect):
    item = group[1]
    mutations = {
        "mixed_field": replace(item, field="creatinine"),
        "not_conflicting": replace(
            item, fact=replace(item.fact, conflict=False)
        ),
        "wrong_unit": replace(
            item, fact=replace(item.fact, unit="mg/dL")
        ),
        "no_source": replace(
            item, fact=replace(item.fact, source=None)
        ),
        "no_span": replace(item, span=None),
        "quotation_mismatch": replace(
            item,
            fact=replace(
                item.fact,
                source=replace(item.fact.source, span="Different quotation"),
            ),
        ),
        "nonfinite": replace(
            item, fact=replace(item.fact, value=Decimal("NaN"))
        ),
        "nonnumeric": replace(
            item, fact=replace(item.fact, value="47")
        ),
        "invalid_fact": replace(item, fact=None),
    }
    bad_group = (group[0], mutations[defect])
    with pytest.raises(ValueError, match="Invalid conflicting"):
        submit(api, bad_group)


def test_equal_values_do_not_make_a_conflict(api, group):
    second = replace(
        group[1], fact=replace(group[1].fact, value=group[0].fact.value)
    )
    with pytest.raises(ValueError, match="distinct conflicting values"):
        submit(api, (group[0], second))


def test_unsupported_field_is_rejected(api, group):
    unsupported = tuple(
        replace(item, field="medication_mention") for item in group
    )
    with pytest.raises(ValueError, match="Unsupported conflict field"):
        submit(api, unsupported)


def test_creatinine_is_supported_by_the_unchanged_kernel(api):
    from src.close_to_home.core import Fact, IntakeCandidate, Source, SourceSpan

    items = []
    for index, value in enumerate(("1.1", "1.4")):
        text = f"Creatinine: {value} mg/dL."
        source = Source(
            f"synthetic-creatinine-{index}", "v1", "2026-11-05",
            None, text,
        )
        items.append(IntakeCandidate(
            "creatinine",
            Fact(Decimal(value), "mg/dL", "mention", source, conflict=True),
            SourceSpan(0, len(text), text),
        ))
    candidates = tuple(items)
    result = submit(api, candidates, chosen=candidates[1])
    assert result.chosen is candidates[1]
    assert result.resolved.value == Decimal("1.4")
    assert all(item.fact.conflict is True for item in candidates)


def test_failed_attempt_does_not_change_prior_resolution(api, group):
    accepted = submit(api, group)
    with pytest.raises(ValueError):
        submit(api, group, chosen=group[1], reason="")
    assert accepted.chosen is group[0]
    assert accepted.reason == "Reviewed the synthetic source quotations."
    assert all(item.fact.conflict is True for item in group)


def test_result_does_not_contain_trial_or_eligibility_state(api, group):
    from dataclasses import fields

    result = submit(api, group)
    assert {field.name for field in fields(result)} == {
        "candidates", "chosen", "reviewer", "reason", "resolved"
    }

