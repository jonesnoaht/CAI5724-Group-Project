"""Small-fixture tests for concept 11, review-depth relevant-study recall."""

import ast
from pathlib import Path

import pytest

from eval_checks.c11_review_depth_recall import (
    CONCEPT_ID,
    DEFAULT_DEPTHS,
    evaluate,
)


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "eval_checks"
    / "c11_review_depth_recall.py"
)


def payload(**extra):
    body = {
        "profile_id": "CTH-01",
        "saved_store_id": "eligibility-store-fixed",
        "ranking": ["NCT00000001", "NCT00000002", "NCT00000003", "NCT00000004", "NCT00000005", "NCT00000006"],
        "relevant": ["NCT00000001", "NCT00000003", "NCT00000005", "NCT00000099"],
    }
    body.update(extra)
    return body


def assert_no_numeric_recall(result):
    metric = result["metric"]
    assert metric["defined"] is False
    assert metric["deeper_minus_shallower"] is None
    for side in ("shallower", "deeper"):
        assert metric[side]["recall"] is None
        assert not isinstance(metric[side]["recall"], (int, float))

    def walk(obj, key=None):
        if key in {"recall", "deeper_minus_shallower", "value"}:
            assert obj is None
        if isinstance(obj, dict):
            for child_key, child in obj.items():
                walk(child, child_key)
        elif isinstance(obj, list):
            for child in obj:
                walk(child)

    walk(metric)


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
    result = evaluate(payload())
    assert set(result) == {
        "concept_id",
        "status",
        "metric",
        "parameters",
        "provenance",
        "gaps",
    }
    assert result["concept_id"] == CONCEPT_ID == "c11"
    assert result["status"] in {"ok", "gap", "undefined", "failed"}
    assert result["provenance"]["candidates_synthesized"] is False
    assert result["provenance"]["model_calls"] == 0
    assert result["provenance"]["file_writes"] == 0
    assert result["provenance"]["import_time_scans"] == 0


def test_default_depths_keep_counts_identity_and_difference():
    result = evaluate(payload())

    assert DEFAULT_DEPTHS == (1, 5)
    assert result["status"] == "ok"
    assert result["gaps"] == []
    assert result["parameters"]["depths"] == [1, 5]
    assert result["parameters"]["difference"] == "deeper_recall - shallower_recall"
    metric = result["metric"]
    assert metric["name"] == "deeper_minus_shallower_relevant_study_recall"
    assert metric["defined"] is True
    assert metric["denominator"] == 4
    assert metric["shallower"] == {
        "depth": 1,
        "numerator": 1,
        "denominator": 4,
        "inspected": 1,
        "recall": pytest.approx(1 / 4),
    }
    assert metric["deeper"]["depth"] == 5
    assert metric["deeper"]["numerator"] == 3
    assert metric["deeper"]["denominator"] == 4
    assert metric["deeper"]["inspected"] == 5
    assert metric["deeper"]["recall"] == pytest.approx(3 / 4)
    assert metric["numerators"] == {"shallower": 1, "deeper": 3}
    assert metric["deeper_minus_shallower"] == pytest.approx(1 / 2)
    assert result["provenance"]["profile_id"] == "CTH-01"
    assert result["provenance"]["saved_store_id"] == "eligibility-store-fixed"
    assert result["provenance"]["same_ranking"] is True
    assert result["provenance"]["inspected_ids"]["shallower"] == ["NCT00000001"]
    assert result["provenance"]["inspected_ids"]["deeper"] == [
        "NCT00000001",
        "NCT00000002",
        "NCT00000003",
        "NCT00000004",
        "NCT00000005",
    ]


def test_short_ranking_does_not_synthesize_candidates():
    ranking = ["NCT00000001", "NCT00000002"]
    result = evaluate(payload(
        ranking=ranking,
        relevant=["NCT00000001", "NCT00000002", "NCT00000003"],
    ))

    assert result["status"] == "ok"
    assert result["metric"]["deeper"]["depth"] == 5
    assert result["metric"]["deeper"]["inspected"] == 2
    assert result["metric"]["deeper"]["numerator"] == 2
    assert result["metric"]["denominator"] == 3
    assert result["metric"]["deeper"]["recall"] == pytest.approx(2 / 3)
    assert result["metric"]["shallower"]["inspected"] == 1
    assert result["metric"]["shallower"]["numerator"] == 1
    assert result["metric"]["deeper_minus_shallower"] == pytest.approx(1 / 3)
    assert result["provenance"]["inspected_ids"]["deeper"] == ranking
    assert "NCT00000003" not in result["provenance"]["inspected_ids"]["deeper"]
    assert result["provenance"]["candidates_synthesized"] is False


def test_missing_relevance_references_are_a_gap_not_a_numeric_recall():
    omitted = evaluate(payload())
    del_payload = payload()
    del del_payload["relevant"]
    missing = evaluate(del_payload)
    explicit = evaluate(payload(relevant=None))

    for result in (missing, explicit):
        assert result["status"] == "gap"
        assert_no_numeric_recall(result)
        assert result["metric"]["denominator"] is None
        codes = {item["code"] for item in result["gaps"]}
        assert "missing_authored_relevance_references" in codes
        assert result["provenance"]["profile_id"] == "CTH-01"
        assert result["provenance"]["saved_store_id"] == "eligibility-store-fixed"
    assert omitted["status"] == "ok"


def test_zero_denominator_is_undefined():
    result = evaluate(payload(relevant=[]))

    assert result["status"] == "undefined"
    assert result["gaps"] == []
    assert_no_numeric_recall(result)
    assert result["metric"]["denominator"] == 0
    assert result["metric"]["shallower"]["numerator"] == 0
    assert result["metric"]["deeper"]["numerator"] == 0
    assert result["metric"]["shallower"]["denominator"] == 0
    assert result["metric"]["deeper"]["inspected"] == 5
    assert result["provenance"]["profile_id"] == "CTH-01"
    assert result["provenance"]["saved_store_id"] == "eligibility-store-fixed"


def test_both_depths_use_the_same_current_ranking():
    ranking = ["NCT00000002", "NCT00000001", "NCT00000003"]
    result = evaluate(payload(
        ranking=ranking,
        relevant=["NCT00000001"],
        depths=[1, 5],
    ))

    assert result["status"] == "ok"
    assert result["metric"]["shallower"]["numerator"] == 0
    assert result["metric"]["deeper"]["numerator"] == 1
    assert result["metric"]["denominator"] == 1
    assert result["provenance"]["inspected_ids"]["shallower"] == ["NCT00000002"]
    assert result["provenance"]["inspected_ids"]["deeper"] == ranking
    assert result["metric"]["deeper_minus_shallower"] == pytest.approx(1)

    reversed_ranking = list(reversed(ranking))
    reversed_result = evaluate(payload(
        ranking=reversed_ranking,
        relevant=["NCT00000001"],
        depths=[5, 1],
    ))
    assert reversed_result["parameters"]["depths"] == [1, 5]
    assert reversed_result["metric"]["shallower"]["numerator"] == 0
    assert reversed_result["metric"]["deeper"]["numerator"] == 1
    assert reversed_result["provenance"]["inspected_ids"]["shallower"] == ["NCT00000003"]
    assert reversed_result["provenance"]["inspected_ids"]["deeper"] == reversed_ranking


def test_study_past_the_deeper_depth_is_not_inspected():
    result = evaluate(payload())
    assert result["metric"]["deeper"]["numerator"] == 3
    assert "NCT00000006" not in result["provenance"]["inspected_ids"]["deeper"]


def test_duplicate_ranking_rows_count_once_and_do_not_pad():
    result = evaluate(payload(
        ranking=["NCT00000001", "NCT00000001", "NCT00000001", "NCT00000001", "NCT00000001"],
        relevant=["NCT00000001", "NCT00000002"],
    ))

    assert result["status"] == "ok"
    assert result["metric"]["denominator"] == 2
    assert result["metric"]["deeper"]["inspected"] == 5
    assert result["metric"]["deeper"]["numerator"] == 1
    assert result["metric"]["deeper"]["recall"] == pytest.approx(1 / 2)
    assert result["provenance"]["inspected_ids"]["deeper"] == ["NCT00000001"] * 5


def test_custom_depths_replace_the_defaults():
    result = evaluate(payload(depths=[2, 4]))

    assert result["status"] == "ok"
    assert result["parameters"]["depths"] == [2, 4]
    assert result["metric"]["shallower"]["depth"] == 2
    assert result["metric"]["shallower"]["inspected"] == 2
    assert result["metric"]["shallower"]["numerator"] == 1
    assert result["metric"]["deeper"]["depth"] == 4
    assert result["metric"]["deeper"]["numerator"] == 2
    assert result["metric"]["deeper"]["inspected"] == 4


def test_missing_identity_is_a_gap_and_is_not_invented():
    without_profile = payload()
    del without_profile["profile_id"]
    without_store = payload()
    del without_store["saved_store_id"]

    profile_result = evaluate(without_profile)
    store_result = evaluate(without_store)

    assert profile_result["status"] == "gap"
    assert store_result["status"] == "gap"
    assert_no_numeric_recall(profile_result)
    assert_no_numeric_recall(store_result)
    assert profile_result["provenance"]["profile_id"] is None
    assert profile_result["provenance"]["saved_store_id"] == "eligibility-store-fixed"
    assert store_result["provenance"]["saved_store_id"] is None
    assert {item["code"] for item in profile_result["gaps"]} == {"missing_profile_identity"}
    assert {item["code"] for item in store_result["gaps"]} == {"missing_saved_store_identity"}


def test_invalid_inputs_fail_without_a_numeric_recall():
    not_mapping = evaluate(["NCT00000001"])
    string_ranking = evaluate(payload(ranking="NCT00000001"))
    bad_depths = evaluate(payload(depths=[1]))
    bool_depth = evaluate(payload(depths=[True, 5]))

    for result in (not_mapping, string_ranking, bad_depths, bool_depth):
        assert result["status"] == "failed"
        assert_no_numeric_recall(result)
        assert result["gaps"]
