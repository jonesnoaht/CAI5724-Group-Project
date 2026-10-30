import importlib
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal as D

import pytest

from close_to_home.core import (
    Criterion, Source, confirm, evaluate, extract_plain_text,
)


S = Source(
    "synthetic-resolution-note", "v1", "2026-10-30",
    "2026-10-29", "Synthetic supplied document",
)
T = Source(
    "synthetic-resolution-cutoff", "v1", "2026-10-30",
    None, "Synthetic numeric cutoff",
)


def items(text="Age: 65 years.\nAge: 70 years."):
    return extract_plain_text(text, S, synthetic=True)


def resolve(group, chosen=None, **overrides):
    core = importlib.import_module("close_to_home.core")
    options = {
        "chosen": group[0] if chosen is None and group else chosen,
        "actor": "clinician",
        "reviewer": "Dr Synthetic",
        "reason": "Synthetic review selects this documented observation.",
        "synthetic": True,
    }
    options.update(overrides)
    return core.resolve_conflict(group, **options)


def cutoff(unit="years", threshold="68", kind="min"):
    return Criterion("synthetic-cutoff", kind, D(threshold), unit, T)


def changed(group, **fact_changes):
    return (
        replace(group[0], fact=replace(group[0].fact, **fact_changes)),
        *group[1:],
    )


def test_01_resolution_retains_original_evidence_and_new_fact():
    group = items()
    before = tuple(replace(item) for item in group)
    record = resolve(group)
    core = importlib.import_module("close_to_home.core")
    assert isinstance(record, core.ConflictResolution)
    assert record.candidates is group
    assert record.chosen is group[0]
    assert record.reviewer == "Dr Synthetic"
    assert record.reason == (
        "Synthetic review selects this documented observation."
    )
    assert record.resolved is not group[0].fact
    assert record.resolved == replace(
        group[0].fact, confirmed_by="Dr Synthetic", conflict=False,
    )
    assert record.resolved.source is group[0].fact.source
    assert record.chosen.span is group[0].span
    assert group == before
    assert all(item.fact.conflict is True for item in group)
    assert all(item.fact.confirmed_by is None for item in group)


def test_02_either_age_candidate_can_be_judged_without_forcing_success():
    group = items()
    for selected, expected in zip(group, ("not_met", "met")):
        record = resolve(group, chosen=selected)
        finding = evaluate(cutoff(), record.resolved)
        assert finding.status == expected
        assert finding.fact is record.resolved
        assert record.resolved.value == selected.fact.value
    assert all(item.fact.conflict is True for item in group)


def test_03_creatinine_preserves_precision_source_and_maximum_behavior():
    group = items(
        "Creatinine: 1.20 mg/dL.\nCreatinine: 2.4 mg/dL."
    )
    for selected, expected in zip(group, ("met", "not_met")):
        record = resolve(group, chosen=selected)
        assert record.resolved.source is selected.fact.source
        assert record.resolved.unit == "mg/dL"
        assert evaluate(
            cutoff("mg/dL", "2", "max"), record.resolved,
        ).status == expected
    assert str(resolve(group).resolved.value) == "1.20"


def test_04_confirmation_does_not_resolve_originals():
    group = items()
    resolve(group)
    for item in group:
        assert evaluate(cutoff(), item.fact).reason == "Unconfirmed candidate"
        confirmed = confirm(
            item.fact, actor="clinician", reviewer="Earlier clinician",
        )
        assert confirmed.conflict is True
        finding = evaluate(cutoff(), confirmed)
        assert finding.status == "uncertain"
        assert finding.reason == (
            "Conflicting evidence requires explicit resolution"
        )
    confirmed_group = tuple(
        replace(item, fact=confirm(
            item.fact, actor="clinician", reviewer="Earlier clinician",
        ))
        for item in group
    )
    record = resolve(confirmed_group)
    assert record.resolved.confirmed_by == "Dr Synthetic"
    assert all(
        item.fact.confirmed_by == "Earlier clinician"
        and item.fact.conflict is True
        for item in confirmed_group
    )


def test_05_nonclinicians_cannot_resolve_or_confirm():
    group = items()
    for actor in ("voice", "speech", "patient", "typed", "", None):
        with pytest.raises(PermissionError):
            resolve(group, actor=actor)
        with pytest.raises(PermissionError):
            confirm(group[0].fact, actor=actor, reviewer="Dr Synthetic")
    assert all(item.fact.confirmed_by is None for item in group)


def test_06_reviewer_reason_and_synthetic_declaration_are_required():
    group = items()
    for name in ("reviewer", "reason"):
        for value in ("", " \n", None, 7):
            with pytest.raises(ValueError):
                resolve(group, **{name: value})
    for value in (False, None, 1, "true"):
        with pytest.raises(ValueError):
            resolve(group, synthetic=value)
    core = importlib.import_module("close_to_home.core")
    with pytest.raises(TypeError):
        core.resolve_conflict(
            group, chosen=group[0], actor="clinician",
            reviewer="Dr Synthetic", reason="Synthetic review",
        )


def test_07_selection_must_be_an_actual_member_not_a_value_or_copy():
    group = items()
    for chosen in (
        D("67.5"),
        D("90"),
        D("65"),
        replace(group[0]),
        replace(group[0], fact=replace(group[0].fact, value=D("67.5"))),
        items()[0],
    ):
        with pytest.raises(ValueError):
            resolve(group, chosen=chosen)
    core = importlib.import_module("close_to_home.core")
    with pytest.raises(ValueError):
        core.resolve_conflict(
            group, chosen=None, actor="clinician", reviewer="Dr Synthetic",
            reason="Synthetic review", synthetic=True,
        )


def test_08_empty_single_duplicate_and_unflagged_groups_are_rejected():
    group = items()
    duplicate = replace(group[0], span=group[1].span)
    for invalid in (
        (),
        group[:1],
        [*group],
        (None, group[1]),
        (group[0], group[0]),
        (group[0], duplicate),
        items("Age: 65 years.\nAge: 65 years."),
        changed(group, conflict=False),
        changed(group, conflict=1),
    ):
        with pytest.raises(ValueError):
            resolve(invalid, chosen=group[0])


def test_09_cross_field_unsupported_field_and_unit_changes_are_rejected():
    group = items()
    lab = items(
        "Creatinine: 1.2 mg/dL.\nCreatinine: 2.4 mg/dL."
    )
    medications = items(
        "Medication mention: aspirin.\nMedication mention: metformin."
    )
    medications = tuple(
        replace(item, fact=replace(item.fact, conflict=True))
        for item in medications
    )
    for invalid in (
        (group[0], lab[0]),
        group + lab,
        medications,
        tuple(replace(item, field="diagnosis") for item in group),
        changed(group, unit=None),
        changed(group, unit="months"),
    ):
        with pytest.raises(ValueError):
            resolve(invalid)


def test_10_missing_nonfinite_and_unattributed_evidence_is_rejected():
    group = items()
    invalid_groups = [
        changed(group, value=value)
        for value in (None, "65", 65, D("NaN"), D("Infinity"))
    ]
    invalid_groups.extend((
        changed(group, source=None),
        changed(group, source=replace(S, span="Different source text")),
        (replace(group[0], span=None), group[1]),
        (replace(group[0], fact=None), group[1]),
    ))
    for invalid in invalid_groups:
        with pytest.raises(ValueError):
            resolve(invalid)


def test_11_duplicate_mentions_remain_visible_and_records_are_frozen():
    group = items(
        "Age: 65 years.\nAge: 65 years.\nAge: 70 years."
    )
    record = resolve(group, chosen=group[1])
    assert record.candidates is group
    assert len(record.candidates) == 3
    assert record.chosen is group[1]
    assert record.chosen.span.start != group[0].span.start
    for obj, name, value in (
        (record, "reason", "replacement"),
        (record, "candidates", ()),
        (record.resolved, "value", D("99")),
        (record.chosen, "field", "diagnosis"),
        (record.chosen.span, "start", 99),
        (record.resolved.source, "span", "replacement"),
    ):
        with pytest.raises(FrozenInstanceError):
            setattr(obj, name, value)


def test_12_resolution_does_not_bypass_other_evaluator_guards():
    record = resolve(items())
    for criterion, reason in (
        (replace(cutoff(), source=None), "No retrieved eligibility evidence"),
        (replace(cutoff(), kind="prose"), "Unsupported or ambiguous criterion"),
        (replace(cutoff(), unit="months"),
         "Missing units or unsupported conversion"),
        (replace(cutoff(), threshold=D("NaN")),
         "Finite numeric inputs required"),
    ):
        finding = evaluate(criterion, record.resolved)
        assert finding.status == "uncertain"
        assert finding.reason == reason
