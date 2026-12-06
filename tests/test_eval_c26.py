"""Fixture tests for concept 26 review-set coverage.

Fixtures are synthetic flag/reference pairs. They are not clinical judgments
and they are not read from the eligibility store.
"""

import ast
import builtins
import sqlite3
from pathlib import Path

from eval_checks.c26_review_set_coverage import CONCEPT_ID, evaluate


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "eval_checks"
    / "c26_review_set_coverage.py"
)

_KEYS = {"concept_id", "status", "metric", "parameters", "provenance", "gaps"}


def _flags(*rows):
    return [{"criterion_id": cid, "flag": flag} for cid, flag in rows]


def _refs(*rows):
    return [{"criterion_id": cid, "reference": label} for cid, label in rows]


def _payload(flags, refs, **extra):
    body = {"displayed_flags": flags, "references": refs}
    body.update(extra)
    return body


def _by_id(result):
    return {row["criterion_id"]: row for row in result["metric"]["per_criterion"]}


def test_module_has_no_import_time_work():
    tree = ast.parse(MODULE_PATH.read_text())
    calls = [
        node
        for node in tree.body
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
    ]
    assert calls == []
    imported = [
        alias.name
        for node in tree.body
        if isinstance(node, ast.Import)
        for alias in node.names
    ]
    imported += [
        node.module
        for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module
    ]
    assert imported == ["__future__"]


def test_result_keys_and_concept_id():
    result = evaluate(
        _payload(
            _flags(("age", "met"), ("stage", "uncertain")),
            _refs(("age", "met"), ("stage", "not_met")),
        )
    )
    assert set(result) == _KEYS
    assert result["concept_id"] == CONCEPT_ID == "c26"
    assert result["status"] in {"ok", "gap", "undefined", "failed"}
    assert result["parameters"]["uncertain_preserved"] is True
    assert result["parameters"]["flag_to_retained_states"] == {
        "met": ["met"],
        "not_met": ["not_met"],
        "uncertain": ["met", "not_met"],
    }
    assert result["provenance"]["live_store"] == "not_accessed"
    assert result["provenance"]["file_writes"] == 0
    assert result["provenance"]["model_calls"] == 0
    assert result["provenance"]["import_time_scans"] == 0
    assert result["provenance"]["references_invented"] is False


def test_empirical_coverage_maps_flags_and_preserves_uncertain():
    result = evaluate(
        _payload(
            _flags(
                ("age", "met"),
                ("stage", "not_met"),
                ("biomarker", "uncertain"),
            ),
            _refs(
                ("age", "met"),
                ("stage", "met"),
                ("biomarker", "not_met"),
            ),
        )
    )

    assert result["status"] == "ok"
    assert result["gaps"] == []
    metric = result["metric"]
    assert metric["numerator"] == 2
    assert metric["denominator"] == 3
    assert metric["fraction"] == "2/3"
    assert metric["coverage"] == 2 / 3
    assert metric["defined"] is True
    assert metric["set_sizes"] == [1, 1, 2]

    rows = _by_id(result)
    assert rows["age"]["displayed_flag"] == "met"
    assert rows["age"]["retained_states"] == ["met"]
    assert rows["age"]["set_size"] == 1
    assert rows["age"]["covered"] is True

    assert rows["stage"]["displayed_flag"] == "not_met"
    assert rows["stage"]["retained_states"] == ["not_met"]
    assert rows["stage"]["set_size"] == 1
    assert rows["stage"]["reference"] == "met"
    assert rows["stage"]["covered"] is False

    uncertain = rows["biomarker"]
    assert uncertain["displayed_flag"] == "uncertain"
    assert uncertain["retained_states"] == ["met", "not_met"]
    assert uncertain["set_size"] == 2
    assert uncertain["reference"] == "not_met"
    assert uncertain["covered"] is True
    assert "uncertain" not in uncertain["retained_states"]


def test_all_uncertain_is_covered_without_collapsing_the_flag():
    result = evaluate(
        _payload(
            _flags(("a", "uncertain"), ("b", "uncertain")),
            _refs(("a", "met"), ("b", "not_met")),
        )
    )
    assert result["status"] == "ok"
    assert result["metric"]["numerator"] == 2
    assert result["metric"]["denominator"] == 2
    assert result["metric"]["set_sizes"] == [2, 2]
    assert [row["displayed_flag"] for row in result["metric"]["per_criterion"]] == [
        "uncertain",
        "uncertain",
    ]


def test_missing_reference_artifact_is_a_gap():
    displayed = _flags(("age", "uncertain"), ("stage", "met"))
    for inputs in (
        {"displayed_flags": displayed},
        {"displayed_flags": displayed, "references": None},
        {},
        {"references": _refs(("age", "met"))},
    ):
        result = evaluate(inputs)
        assert result["status"] == "gap"
        assert result["metric"]["numerator"] is None
        assert result["metric"]["denominator"] is None
        assert result["metric"]["coverage"] is None
        assert result["metric"]["defined"] is False
        assert result["gaps"]
        assert result["parameters"]["flag_to_retained_states"]["uncertain"] == [
            "met",
            "not_met",
        ]


def test_per_criterion_missing_reference_is_a_gap_and_flag_is_kept():
    result = evaluate(
        _payload(
            _flags(("age", "met"), ("stage", "uncertain")),
            _refs(("age", "met")),
        )
    )
    assert result["status"] == "gap"
    assert result["metric"]["numerator"] is None
    assert result["metric"]["denominator"] is None
    assert result["metric"]["coverage"] is None
    codes = [item["code"] for item in result["gaps"]]
    assert "missing_authored_reference" in codes
    rows = _by_id(result)
    assert rows["stage"]["displayed_flag"] == "uncertain"
    assert rows["stage"]["retained_states"] == ["met", "not_met"]
    assert rows["stage"]["set_size"] == 2
    assert rows["stage"]["reference"] is None
    assert rows["stage"]["covered"] is None
    assert rows["age"]["displayed_flag"] == "met"
    assert rows["age"]["set_size"] == 1


def test_zero_denominator_is_undefined_not_zero():
    result = evaluate({"displayed_flags": [], "references": []})
    assert result["status"] == "undefined"
    assert result["gaps"] == []
    assert result["metric"]["numerator"] == 0
    assert result["metric"]["denominator"] == 0
    assert result["metric"]["coverage"] is None
    assert result["metric"]["fraction"] == "undefined"
    assert result["metric"]["defined"] is False
    assert result["metric"]["set_sizes"] == []
    assert result["metric"]["per_criterion"] == []


def test_empty_references_with_displayed_flags_are_gaps_not_undefined():
    result = evaluate(
        _payload(_flags(("age", "uncertain")), [])
    )
    assert result["status"] == "gap"
    assert result["status"] != "undefined"
    assert result["metric"]["coverage"] is None
    assert result["metric"]["denominator"] is None
    rows = _by_id(result)
    assert rows["age"]["displayed_flag"] == "uncertain"
    assert rows["age"]["set_size"] == 2


def test_malformed_inputs_fail_without_rewriting_flags():
    bad_payload = evaluate(["met", "not_met"])
    assert bad_payload["status"] == "failed"
    assert bad_payload["metric"]["numerator"] is None
    assert bad_payload["metric"]["denominator"] is None
    assert bad_payload["gaps"]

    bad_flag = evaluate(
        _payload(
            _flags(("age", "maybe"), ("stage", True)),
            _refs(("age", "met"), ("stage", "not_met")),
        )
    )
    assert bad_flag["status"] == "failed"
    assert bad_flag["metric"]["coverage"] is None
    rows = _by_id(bad_flag)
    assert rows["age"]["displayed_flag"] == "maybe"
    assert rows["age"]["retained_states"] is None
    assert rows["stage"]["displayed_flag"] is True

    bad_reference = evaluate(
        _payload(
            _flags(("age", "uncertain")),
            _refs(("age", "uncertain")),
        )
    )
    assert bad_reference["status"] == "failed"
    assert _by_id(bad_reference)["age"]["displayed_flag"] == "uncertain"
    assert _by_id(bad_reference)["age"]["retained_states"] == ["met", "not_met"]
    assert _by_id(bad_reference)["age"]["covered"] is None


def test_aliases_and_separate_id_maps_pair_without_reordering_flags():
    listed = evaluate(
        {
            "flags": [
                {"id": "age", "status": "Not Met"},
                {"id": "marker", "displayed": "uncertain"},
            ],
            "authored_references": {
                "marker": "met",
                "age": "not met",
            },
        }
    )
    mapped = evaluate(
        {
            "criteria": [
                {"criterion_id": "age", "flag": "not-met", "reference": "not_met"},
                {"criterion_id": "marker", "flag": "uncertain", "label": "met"},
            ]
        }
    )
    assert listed["status"] == "ok"
    assert mapped["status"] == "ok"
    assert listed["metric"]["numerator"] == 2
    assert listed["metric"]["denominator"] == 2
    assert listed["metric"]["set_sizes"] == [1, 2]
    assert [row["criterion_id"] for row in listed["metric"]["per_criterion"]] == [
        "age",
        "marker",
    ]
    assert mapped["metric"]["set_sizes"] == [1, 2]
    assert mapped["metric"]["fraction"] == "2/2"


def test_inputs_are_not_mutated_and_store_is_not_opened(monkeypatch):
    flags = _flags(("age", "uncertain"), ("stage", "met"))
    refs = _refs(("age", "not_met"), ("stage", "met"))
    snapshot_flags = [dict(row) for row in flags]
    snapshot_refs = [dict(row) for row in refs]

    def refuse_connect(*_args, **_kwargs):
        raise AssertionError("live store was opened")

    def refuse_open(*_args, **_kwargs):
        raise AssertionError("file was opened")

    monkeypatch.setattr(sqlite3, "connect", refuse_connect)
    monkeypatch.setattr(builtins, "open", refuse_open)
    result = evaluate(
        {
            "displayed_flags": flags,
            "references": refs,
            "index_path": "/tmp/does-not-exist-eligibility.sqlite",
        }
    )

    assert result["status"] == "ok"
    assert result["metric"]["numerator"] == 2
    assert result["metric"]["set_sizes"] == [2, 1]
    assert flags == snapshot_flags
    assert refs == snapshot_refs
    assert result["provenance"]["mutates_inputs"] is False


def test_duplicate_ids_fail_and_unpaired_reference_is_a_gap():
    duplicate = evaluate(
        _payload(
            _flags(("age", "met"), ("age", "not_met")),
            _refs(("age", "met")),
        )
    )
    assert duplicate["status"] == "failed"

    extra_reference = evaluate(
        _payload(
            _flags(("age", "met")),
            _refs(("age", "met"), ("stage", "not_met")),
        )
    )
    assert extra_reference["status"] == "gap"
    assert extra_reference["metric"]["coverage"] is None
    assert any(
        item["code"] == "missing_displayed_flag" and item.get("criterion_id") == "stage"
        for item in extra_reference["gaps"]
    )
    assert _by_id(extra_reference)["age"]["displayed_flag"] == "met"
    assert _by_id(extra_reference)["age"]["set_size"] == 1
