"""Concept 23: expand a criterion flag to the complete saved wording."""

import html
import inspect
import re

import pytest
import streamlit as st

from src.ui_components import (
    FULL_SAVED_TEXT_ARGUMENT,
    criterion_badge,
    criterion_badge_html,
    criterion_badge_parts,
)

PREVIEW = 60


def _hidden_tail(marker: str) -> str:
    return (
        f" Except if prior therapy within 14 days ({marker}), "
        "unless the washout is complete."
    )


def _same_prefix_pair() -> tuple[str, str, str]:
    prefix = "D" * PREVIEW
    first = prefix + _hidden_tail("e.g., checkpoint inhibitor")
    second = prefix + _hidden_tail("e.g., investigational product")
    return prefix, first, second


def _saved_text(body: str) -> str:
    match = re.search(
        r'class="cth-criterion-saved-text"[^>]*>(.*?)</p>',
        body,
        re.S,
    )
    assert match, body
    return html.unescape(match.group(1))


def _flag_text(body: str) -> str:
    match = re.search(r"<span style=\"[^\"]*\">(.*?)</span>", body, re.S)
    assert match, body
    return html.unescape(match.group(1))


def test_long_text_keeps_the_flag_and_the_hidden_qualifiers():
    prefix, full, _second = _same_prefix_pair()
    parts = criterion_badge_parts("not_met", full, trial_id="NCT00000001")
    again = criterion_badge_parts("not_met", full, trial_id="NCT00000001")

    assert parts["status"] == "not_met"
    assert parts["color"] == "danger"
    assert parts["preview"] == prefix == full[:PREVIEW]
    assert len(parts["preview"]) == PREVIEW
    assert parts["badge_text"] == f"❌ Not Met: {prefix}"
    assert parts["flag_truncated"] is True
    assert parts["wording_hidden_by_flag"] is True
    assert parts["full_saved_text"] == full
    assert parts["full_saved_text"][PREVIEW:] == _hidden_tail("e.g., checkpoint inhibitor")
    assert "e.g., checkpoint inhibitor" in parts["full_saved_text"]
    assert "unless the washout is complete." in parts["full_saved_text"]
    assert "e.g." not in parts["preview"]
    assert "unless" not in parts["preview"]
    assert "Except if" not in parts["preview"]
    assert parts["identity"] != parts["preview"]
    assert parts["identity"] == again["identity"]
    assert parts["identity_token"] == again["identity_token"]


def test_markup_keeps_symbols_inside_qualifiers():
    text = ("E" * PREVIEW) + (
        " Except if ANC < 1.5 & not repeated (e.g., grade 3), unless recovered."
    )
    parts = criterion_badge_parts("uncertain", text)
    assert parts["full_saved_text"] == text
    assert "e.g., grade 3" in parts["full_saved_text"]
    assert "< 1.5" in parts["full_saved_text"]
    assert "&" in parts["full_saved_text"]
    assert "unless recovered." in parts["full_saved_text"]
    assert "e.g." not in parts["preview"]
    rendered = criterion_badge_html(parts)
    assert _saved_text(rendered) == text
    assert "e.g." not in _flag_text(rendered)
    assert "unless" not in _flag_text(rendered)


def test_repeated_labels_keep_separate_wording_and_identity():
    prefix, first, second = _same_prefix_pair()
    left = criterion_badge_parts(
        "uncertain", first, trial_id="NCT1", criterion_id="crit-a"
    )
    right = criterion_badge_parts(
        "uncertain", second, trial_id="NCT1", criterion_id="crit-b"
    )

    assert left["preview"] == right["preview"] == prefix
    assert left["badge_text"] == right["badge_text"]
    assert left["status"] == right["status"] == "uncertain"
    assert left["full_saved_text"] == first
    assert right["full_saved_text"] == second
    assert left["full_saved_text"] != right["full_saved_text"]
    assert left["identity"] != right["identity"]
    assert left["criterion_id"] != right["criterion_id"]
    assert "checkpoint inhibitor" in left["full_saved_text"]
    assert "checkpoint inhibitor" not in right["full_saved_text"]
    assert "investigational product" in right["full_saved_text"]
    assert "unless the washout is complete." in left["full_saved_text"]
    assert "unless the washout is complete." in right["full_saved_text"]


def test_repeated_labels_stay_distinct_without_explicit_ids():
    _prefix, first, second = _same_prefix_pair()
    left = criterion_badge_parts("met", first)
    right = criterion_badge_parts("met", second)
    assert left["preview"] == right["preview"]
    assert left["criterion_id"] is None
    assert left["identity"] != right["identity"]
    assert left["full_saved_text"] != right["full_saved_text"]


def test_trial_switch_uses_the_new_trial_wording():
    prefix, first, second = _same_prefix_pair()
    before = criterion_badge_parts(
        "not_met",
        prefix,
        full_saved_text=first,
        trial_id="NCT00000001",
        criterion_id="histology",
    )
    after = criterion_badge_parts(
        "not_met",
        prefix,
        full_saved_text=second,
        trial_id="NCT00000002",
        criterion_id="histology",
    )

    assert before["preview"] == after["preview"] == prefix
    assert before["badge_text"] == after["badge_text"]
    assert before["status"] == after["status"] == "not_met"
    assert before["full_saved_text"] == first
    assert after["full_saved_text"] == second
    assert before["identity"] != after["identity"]
    assert "NCT00000001" in before["identity"]
    assert "NCT00000002" in after["identity"]
    assert "NCT00000001" not in after["identity"]
    assert "checkpoint inhibitor" in before["full_saved_text"]
    assert "checkpoint inhibitor" not in after["full_saved_text"]
    assert "investigational product" in after["full_saved_text"]
    assert "e.g." not in after["preview"]


def test_omitted_full_saved_text_does_not_invent_a_hidden_tail():
    prefix, first, _second = _same_prefix_pair()
    parts = criterion_badge_parts("not_met", prefix, trial_id="NCT00000001")
    assert parts["full_saved_text"] == prefix
    assert parts["wording_hidden_by_flag"] is False
    assert "e.g." not in parts["full_saved_text"]
    assert parts["full_saved_text"] != first


def test_existing_call_signature_still_renders(monkeypatch):
    captured = []

    def _markdown(body, unsafe_allow_html=False):
        captured.append((body, unsafe_allow_html))

    monkeypatch.setattr(st, "markdown", _markdown)
    signature = inspect.signature(criterion_badge)
    assert list(signature.parameters)[:2] == ["status", "text"]
    assert FULL_SAVED_TEXT_ARGUMENT == "full_saved_text"
    argument = signature.parameters[FULL_SAVED_TEXT_ARGUMENT]
    assert argument.default is None
    assert argument.kind is inspect.Parameter.KEYWORD_ONLY

    _prefix, full, _second = _same_prefix_pair()
    assert criterion_badge("met", full) is None
    assert len(captured) == 1
    rendered, unsafe = captured[0]
    assert unsafe is True
    assert _flag_text(rendered) == f"✅ Met: {full[:PREVIEW]}"
    assert _saved_text(rendered) == full
    assert "unless the washout is complete." in _saved_text(rendered)
    assert "unless" not in _flag_text(rendered)
    assert "var(--cth-success)" in rendered
    assert 'data-flag-status="met"' in rendered


def test_repeated_label_render_keeps_each_wording(monkeypatch):
    captured = []
    monkeypatch.setattr(
        st,
        "markdown",
        lambda body, unsafe_allow_html=False: captured.append(body),
    )
    _prefix, first, second = _same_prefix_pair()
    criterion_badge("uncertain", first, trial_id="NCT1", criterion_id="crit-a")
    criterion_badge("uncertain", second, trial_id="NCT1", criterion_id="crit-b")
    assert _flag_text(captured[0]) == _flag_text(captured[1])
    assert "Uncertain" in _flag_text(captured[0])
    assert _saved_text(captured[0]) == first
    assert _saved_text(captured[1]) == second
    assert "checkpoint inhibitor" not in captured[1]


def test_trial_switch_render_does_not_keep_the_previous_wording(monkeypatch):
    captured = []
    monkeypatch.setattr(
        st,
        "markdown",
        lambda body, unsafe_allow_html=False: captured.append(body),
    )
    prefix, first, second = _same_prefix_pair()
    criterion_badge(
        "not_met",
        prefix,
        full_saved_text=first,
        trial_id="NCT00000001",
        criterion_id="histology",
    )
    criterion_badge(
        "not_met",
        prefix,
        full_saved_text=second,
        trial_id="NCT00000002",
        criterion_id="histology",
    )
    assert _flag_text(captured[0]) == f"❌ Not Met: {prefix}"
    assert _flag_text(captured[1]) == f"❌ Not Met: {prefix}"
    assert _saved_text(captured[0]) == first
    assert _saved_text(captured[1]) == second
    assert "checkpoint inhibitor" not in captured[1]
    assert 'data-trial-id="NCT00000002"' in captured[1]
    assert 'data-flag-status="not_met"' in captured[1]
    assert "var(--cth-danger)" in captured[1]


def test_full_saved_text_is_not_a_third_positional():
    with pytest.raises(TypeError):
        criterion_badge("met", "Age >= 18", "Age >= 18 except if the cutoff was misread.")
