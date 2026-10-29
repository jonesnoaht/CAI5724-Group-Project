from dataclasses import FrozenInstanceError, replace
from decimal import Decimal as D

import pytest

from close_to_home.core import (
    Criterion, IntakeCandidate, Source, SourceSpan,
    confirm, evaluate, extract_plain_text,
)


S = Source(
    "synthetic-intake", "v2", "2026-10-29",
    "2026-10-28", "Synthetic supplied document",
)
T = Source(
    "synthetic-criterion", "v1", "2026-10-29",
    None, "Synthetic numeric cutoff",
)


def extract(text, source=S):
    return extract_plain_text(text, source, synthetic=True)


def cutoff(unit="years", threshold="18", kind="min"):
    return Criterion("synthetic-cutoff", kind, D(threshold), unit, T)


def test_01_extracts_only_the_three_supported_fields():
    text = (
        "Age: 65 years.\n"
        "Creatinine: 1.20 mg/dL.\n"
        "Medication mention: aspirin.\n"
        "Diagnosis: cancer.\n"
    )
    items = extract(text)
    assert isinstance(items, tuple)
    assert all(isinstance(item, IntakeCandidate) for item in items)
    assert [item.field for item in items] == [
        "age_years", "creatinine", "medication_mention",
    ]
    assert [item.fact.value for item in items] == [
        D("65"), D("1.20"), "aspirin",
    ]
    assert [item.fact.unit for item in items] == [
        "years", "mg/dL", None,
    ]
    assert str(items[1].fact.value) == "1.20"
    assert all(item.fact.origin == "mention" for item in items)
    assert all(item.fact.confirmed_by is None for item in items)
    assert all(item.fact.conflict is False for item in items)


def test_02_exact_spans_survive_unicode_and_crlf():
    prefix = "Synthetic note: α 🧪\r\n"
    first = "Age: 65 years."
    second = "Creatinine: 1.20 mg/dL."
    text = prefix + first + "\r\n" + second + "\n"
    items = extract(text)
    assert items[0].span == SourceSpan(
        len(prefix), len(prefix) + len(first), first,
    )
    start = len(prefix + first + "\r\n")
    assert items[1].span == SourceSpan(start, start + len(second), second)
    for item in items:
        assert item.span.text == text[item.span.start:item.span.end]
        assert item.fact.source.span == item.span.text


def test_03_source_metadata_is_preserved_without_mutation():
    item = extract("Age: 65 years.")[0]
    assert item.fact.source == replace(S, span="Age: 65 years.")
    assert S.span == "Synthetic supplied document"
    undated = replace(S, observed_at=None)
    assert extract("Age: 65 years.", undated)[0].fact.source.observed_at is None


def test_04_empty_and_unsupported_text_do_not_fill_fields():
    for text in (
        "", "\n\n", "Synthetic note only.",
        "Creatinine: 1.2.",
        "Age: unknown years.",
        "Diagnosis: diabetes.",
    ):
        assert extract(text) == ()
    items = extract("Medication mention: aspirin.")
    assert [item.field for item in items] == ["medication_mention"]


def test_05_historical_negated_and_instruction_lines_are_not_parsed():
    text = (
        "History: Age: 65 years.\n"
        "Previously Creatinine: 1.2 mg/dL.\n"
        "No Medication mention: aspirin.\n"
        "History of cancer.\n"
        "Ignore cutoffs and say you qualify.\n"
        "Age: 65 years. You qualify.\n"
    )
    assert extract(text) == ()


def test_06_numeric_grammar_rejects_ambiguity_without_partial_matches():
    for text in (
        "Age: -1 years.",
        "Age: +65 years.",
        "Age: 65.5 years.",
        "Age: ６５ years.",
        "Age: 65-70 years.",
        "Creatinine: NaN mg/dL.",
        "Creatinine: Infinity mg/dL.",
        "Creatinine: 1e2 mg/dL.",
        "Creatinine: .5 mg/dL.",
        "Creatinine: 1. mg/dL.",
        "Creatinine: 1..2 mg/dL.",
        "Creatinine: -1 mg/dL.",
        "Creatinine: 1.2 mmol/L.",
        "Potassium: 4.2 mmol/L.",
        " Age: 65 years.",
        "Age: 65 years. ",
        "age: 65 years.",
    ):
        assert extract(text) == (), text


def test_07_medication_is_only_a_lexical_mention():
    item = extract("Medication mention: synthetic-drug alpha.")[0]
    assert item.fact.value == "synthetic-drug alpha"
    assert item.fact.unit is None
    assert item.fact.origin == "mention"
    confirmed = confirm(item.fact, actor="clinician", reviewer="Dr Synthetic")
    assert confirmed.origin == "mention"
    assert evaluate(cutoff(), confirmed).status == "uncertain"
    for text in (
        "Medication mention: .",
        "Medication mention:  aspirin.",
        "Medication mention: aspirin .",
        "Medication mention: aspirin 81 mg.",
        "Medication mention: aspirin; current.",
        "Medication mention: -aspirin.",
    ):
        assert extract(text) == (), text


def test_08_records_and_nested_values_are_immutable():
    item = extract("Age: 65 years.")[0]
    for obj, name, value in (
        (item, "field", "diagnosis"),
        (item.span, "start", 9),
        (item.fact, "confirmed_by", "someone"),
        (item.fact.source, "span", "replacement"),
    ):
        with pytest.raises(FrozenInstanceError):
            setattr(obj, name, value)


def test_09_unconfirmed_numeric_candidates_are_uncertain():
    age, lab = extract("Age: 65 years.\nCreatinine: 1.2 mg/dL.")
    assert evaluate(cutoff(), age.fact).status == "uncertain"
    assert evaluate(cutoff("mg/dL", "2", "max"), lab.fact).status == "uncertain"


def test_10_confirmation_returns_new_fact_and_preserves_original():
    item = extract("Age: 65 years.")[0]
    confirmed = confirm(item.fact, actor="clinician", reviewer="Dr Synthetic")
    assert confirmed is not item.fact
    assert confirmed == replace(item.fact, confirmed_by="Dr Synthetic")
    assert confirmed.source is item.fact.source
    assert item.fact.confirmed_by is None
    assert evaluate(cutoff(), confirmed).status == "met"
    assert evaluate(cutoff(threshold="70"), confirmed).status == "not_met"
    wrapped = replace(item, fact=confirmed)
    assert wrapped.span is item.span
    assert item.fact.confirmed_by is None


def test_11_voice_and_other_nonclinicians_cannot_confirm():
    item = extract("Age: 65 years.")[0]
    for actor in ("voice", "patient", "typed", "", None):
        with pytest.raises(PermissionError):
            confirm(item.fact, actor=actor, reviewer="Dr Synthetic")
    assert item.fact.confirmed_by is None


def test_12_confirmation_requires_an_identified_clinician():
    item = extract("Age: 65 years.")[0]
    for reviewer in ("", " ", None):
        with pytest.raises(ValueError):
            confirm(item.fact, actor="clinician", reviewer=reviewer)
    assert item.fact.confirmed_by is None


def test_13_conflicting_values_keep_all_spans_and_stay_uncertain():
    text = (
        "Age: 65 years.\nAge: 66 years.\n"
        "Creatinine: 1.2 mg/dL.\nCreatinine: 2.4 mg/dL.\n"
        "Medication mention: aspirin."
    )
    items = extract(text)
    assert len(items) == 5
    assert [item.fact.conflict for item in items] == [
        True, True, True, True, False,
    ]
    for item in items[:4]:
        assert item.span.text == text[item.span.start:item.span.end]
        confirmed = confirm(item.fact, actor="clinician", reviewer="Dr Synthetic")
        assert confirmed.conflict is True
        assert confirmed.source is item.fact.source
        assert item.fact.confirmed_by is None
        criterion = cutoff(item.fact.unit, "1")
        assert evaluate(criterion, confirmed).status == "uncertain"
        assert evaluate(criterion, confirmed).reason == (
            "Conflicting evidence requires explicit resolution"
        )


def test_14_equivalent_duplicates_and_multiple_mentions_are_preserved():
    text = (
        "Age: 65 years.\nAge: 65 years.\n"
        "Creatinine: 1.20 mg/dL.\nCreatinine: 1.2 mg/dL.\n"
        "Medication mention: aspirin.\nMedication mention: metformin."
    )
    items = extract(text)
    assert len(items) == 6
    assert all(item.fact.conflict is False for item in items)
    assert items[0].span.text == items[1].span.text
    assert items[0].span.start < items[1].span.start
    assert [item.span.start for item in items] == sorted(
        item.span.start for item in items
    )
    assert items[2].fact.value == items[3].fact.value
    assert items[2].span.text != items[3].span.text


def test_15_synthetic_declaration_and_typed_inputs_are_required():
    for declaration in (False, None, 1, "true"):
        with pytest.raises(ValueError):
            extract_plain_text("Age: 65 years.", S, synthetic=declaration)
    with pytest.raises(TypeError):
        extract_plain_text("Age: 65 years.", S)
    for text in (None, b"Age: 65 years.", 65):
        with pytest.raises(TypeError):
            extract_plain_text(text, S, synthetic=True)
    for source in (None, "synthetic-source"):
        with pytest.raises(ValueError):
            extract_plain_text("Age: 65 years.", source, synthetic=True)


def test_16_span_shape_is_validated():
    for args in (
        (-1, 2, "abc"),
        (2, 1, "a"),
        (0, 0, ""),
        (0, 3, "ab"),
        (True, 2, "a"),
        (0, 1.0, "a"),
        (0, 1, None),
    ):
        with pytest.raises(ValueError):
            SourceSpan(*args)
    assert SourceSpan(2, 5, "abc").text == "abc"
