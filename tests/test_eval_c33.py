"""Fixture tests for concept 33: visit scope-and-retrieve parity.

Fixtures are test-only. They are not clinical references and they are not
measured corpus results. The check must not open the live store or write a file.
"""

from __future__ import annotations

import ast
from copy import deepcopy
from pathlib import Path

from eval_checks.c33_visit_retrieval_parity import (
    CONCEPT_ID,
    DEFAULT_TOLERANCE,
    INTERFACE_REQUEST,
    METRIC_NAME,
    VISIT_EFFECTIVE_RESULT_LIMIT,
    evaluate,
)


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "eval_checks" / "c33_visit_retrieval_parity.py"
KEYS = {"concept_id", "status", "metric", "parameters", "provenance", "gaps"}
VISIT_OPS = (
    "src.eligibility_store.scope_stored_trials",
    "src.eligibility_store.retrieve_for_profile",
)


def _visit(**overrides):
    record = {
        "provenance": {
            "source": "streamlit_visit",
            "operations": list(VISIT_OPS),
            "store_identity": "fixture-store",
        },
        "input_receipt": {
            "profile_id": "SYN-1",
            "radius_miles": 100,
            "diagnosis": "lung adenocarcinoma",
            "location_city": "Gainesville",
            "location_state": "FL",
            "allowed_nct_ids": ["NCT00000001", "NCT00000002"],
        },
        "scope": {"within_nct_ids": ["NCT00000001", "NCT00000002"]},
        "result_limit": VISIT_EFFECTIVE_RESULT_LIMIT,
        "results": [
            {"nct_id": "NCT00000001", "score": 0.80},
            {"nct_id": "NCT00000002", "score": 0.40},
        ],
    }
    record.update(overrides)
    return record


def _notebook(**overrides):
    record = _visit()
    record["provenance"] = {
        "source": "notebook_evaluation",
        "operations": list(VISIT_OPS),
        "store_identity": "fixture-store",
    }
    record.update(overrides)
    return record


def _pair(**extra):
    payload = {"visit": _visit(), "notebook": _notebook()}
    payload.update(extra)
    return payload


def _assert_contract(result):
    assert set(result) == KEYS
    assert result["concept_id"] == CONCEPT_ID == "c33"
    assert result["status"] in {"ok", "gap", "undefined", "failed"}
    assert isinstance(result["metric"], dict)
    assert isinstance(result["parameters"], dict)
    assert isinstance(result["provenance"], dict)
    assert isinstance(result["gaps"], list)
    assert result["provenance"]["import_time_scans"] == 0
    assert result["provenance"]["file_writes"] == 0
    assert result["provenance"]["model_calls"] == 0
    assert result["provenance"]["store_opened"] is False
    assert result["provenance"]["mock_trial_ranker_treated_as_visit"] is False
    assert result["parameters"]["tolerance"] == result["parameters"].get("tolerance")
    assert result["parameters"]["unit"] == "call"
    assert result["parameters"]["visit_effective_result_limit"] == VISIT_EFFECTIVE_RESULT_LIMIT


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
    assert imported == ["__future__", "math"]
    source = MODULE_PATH.read_text()
    for banned in (
        "sqlite3",
        "import eligibility_store",
        "from src.eligibility_store",
        "from src import eligibility_store",
        "import streamlit",
        "open(",
        "write_text",
        "pathlib",
        "INDEX_PATH",
    ):
        assert banned not in source
    assert "import ranking" not in source


def test_matching_receipts_are_ok_and_count_zero_calls():
    payload = _pair()
    before = deepcopy(payload)
    result = evaluate(payload)
    _assert_contract(result)
    assert payload == before
    assert result["status"] == "ok"
    assert result["gaps"] == []
    assert result["metric"]["name"] == METRIC_NAME
    assert result["metric"]["defined"] is True
    assert result["metric"]["value"] == 0
    assert result["metric"]["numerator"] == 0
    assert result["metric"]["denominator"] == 1
    assert result["metric"]["discrepancies"] == []
    assert result["metric"]["field_discrepancy_count"] == 0
    assert result["parameters"]["tolerance"] == DEFAULT_TOLERANCE == 1e-10
    assert result["provenance"]["mock_trial_ranker"]["present"] is False
    assert result["provenance"]["mock_trial_ranker"]["labeled_separately"] is True


def test_score_within_tolerance_is_not_a_discrepancy():
    notebook = _notebook()
    notebook["results"] = [
        {"nct_id": "NCT00000001", "score": 0.80 + 1e-12},
        {"nct_id": "NCT00000002", "score": 0.40},
    ]
    result = evaluate({"visit": _visit(), "notebook": notebook})
    _assert_contract(result)
    assert result["status"] == "ok"
    assert result["metric"]["value"] == 0


def test_score_beyond_tolerance_is_one_call_with_field_detail():
    visit_score = 0.80
    notebook_score = visit_score + 2e-10
    visit = _visit()
    visit["results"] = [
        {"nct_id": "NCT00000001", "score": visit_score},
        {"nct_id": "NCT00000002", "score": 0.40},
    ]
    notebook = _notebook()
    notebook["results"] = [
        {"nct_id": "NCT00000001", "score": notebook_score},
        {"nct_id": "NCT00000002", "score": 0.40},
    ]
    result = evaluate({"visit": visit, "notebook": notebook, "tolerance": 1e-10})
    _assert_contract(result)
    assert result["status"] == "failed"
    assert result["gaps"] == []
    assert result["metric"]["defined"] is True
    assert result["metric"]["value"] == 1
    assert result["metric"]["numerator"] == 1
    assert result["metric"]["denominator"] == 1
    assert result["metric"]["field_discrepancy_count"] == 1
    row = result["metric"]["discrepancies"][0]
    assert row["fields"] == ["scores"]
    assert row["detail"]["scores"][0]["nct_id"] == "NCT00000001"
    assert row["detail"]["scores"][0]["absolute_difference"] == abs(notebook_score - visit_score)
    assert row["detail"]["scores"][0]["absolute_difference"] > 1e-10


def test_declared_tolerance_is_recorded_before_the_comparison():
    visit = _visit()
    notebook = _notebook()
    notebook["results"][0] = {"nct_id": "NCT00000001", "score": 0.85}
    difference = abs(0.85 - 0.80)
    within = evaluate({"visit": visit, "notebook": notebook, "tolerance": difference})
    beyond = evaluate({"visit": deepcopy(visit), "notebook": deepcopy(notebook), "tolerance": difference / 2})
    assert within["status"] == "ok"
    assert within["parameters"]["tolerance"] == difference
    assert beyond["status"] == "failed"
    assert beyond["parameters"]["tolerance"] == difference / 2
    assert beyond["metric"]["value"] == 1


def test_result_limit_identity_and_order_differences_are_one_call():
    notebook = _notebook(
        result_limit=10,
        scope={"within_nct_ids": ["NCT00000001", "NCT00000002"]},
        results=[
            {"nct_id": "NCT00000002", "score": 0.40},
            {"nct_id": "NCT00000009", "score": 0.10},
        ],
    )
    result = evaluate({"visit": _visit(), "notebook": notebook})
    _assert_contract(result)
    assert result["status"] == "failed"
    assert result["metric"]["value"] == 1
    assert result["metric"]["denominator"] == 1
    fields = set(result["metric"]["discrepancies"][0]["fields"])
    assert fields == {"result_limit", "identities", "order"}
    detail = result["metric"]["discrepancies"][0]["detail"]
    assert detail["result_limit"] == {"visit": 5, "notebook": 10}
    assert detail["identities"]["only_visit"] == ["NCT00000001"]
    assert detail["identities"]["only_notebook"] == ["NCT00000009"]
    assert detail["order"]["visit"] == ["NCT00000001", "NCT00000002"]
    assert detail["order"]["notebook"] == ["NCT00000002", "NCT00000009"]


def test_order_difference_with_the_same_identities_is_not_an_identity_diff():
    notebook = _notebook(
        results=[
            {"nct_id": "NCT00000002", "score": 0.40},
            {"nct_id": "NCT00000001", "score": 0.80},
        ]
    )
    result = evaluate({"visit": _visit(), "notebook": notebook})
    assert result["status"] == "failed"
    assert result["metric"]["discrepancies"][0]["fields"] == ["order"]


def test_different_input_receipt_and_scope_are_caught():
    notebook = _notebook(
        input_receipt={
            "profile_id": "SYN-1",
            "radius_miles": 250,
            "diagnosis": "lung adenocarcinoma",
            "location_city": "Gainesville",
            "location_state": "FL",
            "allowed_nct_ids": ["NCT00000001"],
        },
        scope={"within_nct_ids": ["NCT00000001"]},
        results=[{"nct_id": "NCT00000001", "score": 0.80}],
    )
    result = evaluate({"visit": _visit(), "notebook": notebook})
    assert result["status"] == "failed"
    fields = set(result["metric"]["discrepancies"][0]["fields"])
    assert "input_receipt" in fields
    assert "scope" in fields
    assert "identities" in fields
    changed = set(result["metric"]["discrepancies"][0]["detail"]["input_receipt"]["changed_keys"])
    assert changed == {"radius_miles", "allowed_nct_ids"}
    assert result["metric"]["value"] == 1


def test_two_calls_count_only_the_discrepant_call():
    clean = {"call_id": "clean", "visit": _visit(), "notebook": _notebook()}
    dirty_notebook = _notebook(result_limit=24)
    dirty = {"call_id": "dirty", "visit": _visit(), "notebook": dirty_notebook}
    result = evaluate({"calls": [clean, dirty]})
    _assert_contract(result)
    assert result["status"] == "failed"
    assert result["metric"]["numerator"] == 1
    assert result["metric"]["denominator"] == 2
    assert result["metric"]["value"] == 1
    assert result["metric"]["discrepancies"][0]["call_id"] == "dirty"
    assert result["metric"]["discrepancies"][0]["fields"] == ["result_limit"]


def test_empty_call_list_is_undefined():
    result = evaluate({"calls": []})
    _assert_contract(result)
    assert result["status"] == "undefined"
    assert result["gaps"] == []
    assert result["metric"]["defined"] is False
    assert result["metric"]["value"] is None
    assert result["metric"]["denominator"] == 0
    assert result["metric"]["numerator"] is None


def test_both_empty_result_lists_match_when_receipts_match():
    visit = _visit(results=[], scope={"within_nct_ids": []}, input_receipt={
        "profile_id": "SYN-1",
        "radius_miles": 100,
        "diagnosis": "lung adenocarcinoma",
        "location_city": "Gainesville",
        "location_state": "FL",
        "allowed_nct_ids": [],
    })
    notebook = _notebook(results=[], scope={"within_nct_ids": []}, input_receipt=deepcopy(visit["input_receipt"]))
    result = evaluate({"visit": visit, "notebook": notebook})
    assert result["status"] == "ok"
    assert result["metric"]["value"] == 0
    assert result["metric"]["denominator"] == 1


def test_missing_visit_provenance_is_a_gap_not_a_pass_from_two_stub_copies():
    stub = {
        "result_limit": 5,
        "scope": {"within_nct_ids": ["NCT00000001"]},
        "results": [{"nct_id": "NCT00000001", "score": 0.5}],
        "input_receipt": {"profile_id": "SYN-1", "radius_miles": 100},
    }
    copied = deepcopy(stub)
    result = evaluate({"visit": stub, "notebook": copied})
    _assert_contract(result)
    assert result["status"] == "gap"
    assert result["metric"]["defined"] is False
    assert result["metric"]["value"] is None
    assert result["metric"]["value"] != 0
    codes = {item["code"] for item in result["gaps"]}
    assert "missing_visit_provenance" in codes
    assert any(item["detail"] == INTERFACE_REQUEST for item in result["gaps"])
    assert "scope_stored_trials" in INTERFACE_REQUEST
    assert "retrieve_for_profile" in INTERFACE_REQUEST


def test_same_object_alias_is_a_gap_even_with_visit_labels():
    record = _visit()
    record["provenance"] = {
        "source": "streamlit_visit",
        "operations": list(VISIT_OPS),
        "store_identity": "fixture-store",
    }
    result = evaluate({"visit": record, "notebook": record})
    _assert_contract(result)
    assert result["status"] == "gap"
    assert result["metric"]["defined"] is False
    assert result["metric"]["value"] is None
    assert {item["code"] for item in result["gaps"]} >= {"stub_alias"}


def test_notebook_labeled_as_the_visit_is_not_an_independent_evaluation():
    result = evaluate({"visit": _visit(), "notebook": _visit()})
    assert result["status"] == "gap"
    assert result["metric"]["value"] is None
    assert "notebook_not_an_evaluation" in {item["code"] for item in result["gaps"]}


def test_mock_trial_ranker_is_not_the_visit():
    mock = {
        "provenance": {"source": "mock_trial_ranker", "operations": ["src.ranking.TrialRanker.rank"]},
        "result_limit": 5,
        "results": [{"nct_id": "NCT99999999", "score": 1.0}],
        "input_receipt": {"profile_id": "SYN-1", "radius_miles": 100},
        "scope": {"within_nct_ids": ["NCT99999999"]},
    }
    result = evaluate({"visit": mock, "notebook": _notebook()})
    _assert_contract(result)
    assert result["status"] == "gap"
    assert result["metric"]["defined"] is False
    assert result["provenance"]["mock_trial_ranker_treated_as_visit"] is False
    assert result["provenance"]["mock_trial_ranker"]["labeled_separately"] is True
    assert result["provenance"]["mock_trial_ranker"]["source"] == "mock_trial_ranker"
    assert "mock_trial_ranker_is_not_the_visit" in {item["code"] for item in result["gaps"]}


def test_separate_mock_result_does_not_change_a_matching_visit_comparison():
    mock = {
        "provenance": {"source": "mock_trial_ranker"},
        "results": [{"nct_id": "NCT99999999", "score": 0.01}],
        "result_limit": 10,
    }
    payload = _pair(mock_trial_ranker=mock)
    before = deepcopy(payload)
    result = evaluate(payload)
    assert payload == before
    assert result["status"] == "ok"
    assert result["metric"]["value"] == 0
    assert result["provenance"]["mock_trial_ranker"]["present"] is True
    assert result["provenance"]["mock_trial_ranker"]["labeled_separately"] is True
    assert result["provenance"]["mock_trial_ranker"]["treated_as_visit"] is False
    assert result["provenance"]["mock_trial_ranker"]["compared_as_visit"] is False


def test_notebook_mock_ranker_is_a_discrepancy_not_a_visit():
    mock = _notebook()
    mock["provenance"] = {
        "source": "mock_trial_ranker",
        "operations": ["src.ranking.TrialRanker.rank"],
        "store_identity": "fixture-store",
    }
    result = evaluate({"visit": _visit(), "notebook": mock})
    _assert_contract(result)
    assert result["status"] == "failed"
    assert result["metric"]["value"] == 1
    assert "operations" in result["metric"]["discrepancies"][0]["fields"]
    assert result["provenance"]["mock_trial_ranker"]["labeled_separately"] is True
    assert result["provenance"]["mock_trial_ranker_treated_as_visit"] is False


def test_wrong_shared_limit_is_not_a_pass_against_the_visit_configuration():
    visit = _visit(result_limit=24)
    notebook = _notebook(result_limit=24)
    result = evaluate({"visit": visit, "notebook": notebook})
    assert result["status"] == "failed"
    assert result["metric"]["value"] == 1
    assert "visit_effective_result_limit" in result["metric"]["discrepancies"][0]["fields"]


def test_missing_visit_evidence_names_the_interface():
    result = evaluate({})
    _assert_contract(result)
    assert result["status"] == "gap"
    assert result["metric"]["defined"] is False
    assert any(item["detail"] == INTERFACE_REQUEST for item in result["gaps"])
    assert "streamlit_app._render_matching_body" in INTERFACE_REQUEST


def test_supplied_retrieve_callable_is_not_invoked():
    called = []

    def retrieve(*_args, **_kwargs):
        called.append("retrieve")
        return []

    result = evaluate({"retrieve": retrieve, "scope_stored_trials": retrieve})
    assert called == []
    assert result["status"] == "gap"
    assert result["provenance"]["store_opened"] is False
    assert result["provenance"]["callables_invoked"] == 0


def test_malformed_inputs_fail():
    result = evaluate(["not", "a", "mapping"])
    _assert_contract(result)
    assert result["status"] == "failed"
    assert result["metric"]["defined"] is False
    assert result["gaps"][0]["code"] == "invalid_inputs"


def test_nonfinite_score_is_failed_not_within_tolerance():
    notebook = _notebook()
    notebook["results"] = [
        {"nct_id": "NCT00000001", "score": float("nan")},
        {"nct_id": "NCT00000002", "score": 0.40},
    ]
    result = evaluate({"visit": _visit(), "notebook": notebook, "tolerance": 1.0})
    assert result["status"] == "failed"
    assert result["metric"]["defined"] is False
    assert result["metric"]["value"] is None
    assert "nonfinite_score" in {item["code"] for item in result["gaps"]}


def test_duplicate_identity_is_failed():
    visit = _visit(
        results=[
            {"nct_id": "NCT00000001", "score": 0.8},
            {"nct_id": "NCT00000001", "score": 0.7},
        ]
    )
    result = evaluate({"visit": visit, "notebook": _notebook()})
    assert result["status"] == "failed"
    assert "duplicate_trial_identity" in {item["code"] for item in result["gaps"]}


def test_scope_id_order_does_not_count_as_a_scope_discrepancy():
    notebook = _notebook(scope={"within_nct_ids": ["NCT00000002", "NCT00000001"]})
    result = evaluate({"visit": _visit(), "notebook": notebook})
    assert result["status"] == "ok"
    assert result["metric"]["value"] == 0


def test_bool_tolerance_is_invalid():
    result = evaluate(_pair(tolerance=True))
    assert result["status"] == "failed"
    assert result["gaps"][0]["code"] == "invalid_inputs"
