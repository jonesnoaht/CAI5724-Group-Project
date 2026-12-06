"""Fixture tests for concept 34: effective retrieval-call arguments.

Fixtures are test-only. They are not clinical references and they are not
measured corpus results. The check must not scan a store, call a retrieval
function, or write a file.
"""

from __future__ import annotations

import ast
import json
from copy import deepcopy
from pathlib import Path

from eval_checks.c34_effective_call_arguments import CONCEPT_ID, evaluate


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "eval_checks" / "c34_effective_call_arguments.py"
KEYS = {"concept_id", "status", "metric", "parameters", "provenance", "gaps"}
SCOPED = ["NCT00000001", "NCT00000002"]


def _intended(calls, **extra):
    record = {
        "independent": True,
        "source": "visit_settings",
        "record_id": "intended-visit",
        "calls": calls,
    }
    record.update(extra)
    return record


def _capture(calls, **extra):
    record = {
        "source": "evaluated_calls",
        "record_id": "capture-eval",
        "calls": calls,
    }
    record.update(extra)
    return record


def _call(function, call_id="call-1", **extra):
    record = {"call_id": call_id, "function": function}
    record.update(extra)
    return record


def _inputs(intended_calls, captured_calls, **extra):
    payload = {
        "profile_id": "CTH-01",
        "snapshot_id": "fixture-snapshot",
        "intended_arguments": _intended(intended_calls),
        "call_capture": _capture(captured_calls),
    }
    payload.update(extra)
    return payload


def _assert_contract(result):
    assert set(result) == KEYS
    assert result["concept_id"] == CONCEPT_ID == "c34"
    assert result["status"] in {"ok", "gap", "undefined", "failed"}
    assert isinstance(result["metric"], dict)
    assert isinstance(result["parameters"], dict)
    assert isinstance(result["provenance"], dict)
    assert isinstance(result["gaps"], list)
    assert result["metric"]["name"] == "differing_effective_argument_count"
    assert result["provenance"]["import_time_scans"] == 0
    assert result["provenance"]["file_writes"] == 0
    assert result["provenance"]["model_calls"] == 0
    assert result["provenance"]["adapters_invoked"] is False
    assert result["parameters"]["documented_retrieve_signature_limit_default"] == 24
    assert result["parameters"]["documented_retrieve_effective_result_limit"] == 5
    json.dumps(result)


def _codes(result):
    return {item["code"] for item in result["gaps"]}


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
    assert set(imported) <= {"__future__", "inspect"}
    source = MODULE_PATH.read_text()
    assert "open(" not in source
    assert "write_text" not in source
    assert "pathlib" not in source
    assert "sqlite" not in source
    assert "eligibility_store" not in source.split("DOCUMENTED", 1)[0]


def test_explicit_arguments_that_match_are_not_counted():
    payload = _inputs(
        [
            _call(
                "eligibility_store.rank_ids_within_scope",
                result_limit=3,
                scope=list(SCOPED),
            )
        ],
        [
            _call(
                "eligibility_store.rank_ids_within_scope",
                explicit={
                    "limit": 3,
                    "in_scope_ids": list(reversed(SCOPED)),
                    "similarity_order": list(SCOPED),
                },
            )
        ],
    )
    before = deepcopy(payload)
    result = evaluate(payload)
    _assert_contract(result)
    assert payload == before
    assert result["status"] == "ok"
    assert result["gaps"] == []
    assert result["metric"]["defined"] is True
    assert result["metric"]["value"] == 0
    assert result["metric"]["numerator"] == 0
    assert result["metric"]["denominator"] == 1
    row = result["metric"]["calls"][0]
    assert row["function"] == "eligibility_store.rank_ids_within_scope"
    assert row["intended_result_limit"] == 3
    assert row["effective_result_limit"] == 3
    assert row["result_limit_source"] == "explicit"
    assert row["scope_source"] == "explicit"
    assert row["differs"] is False
    assert row["intended_scope"]["ids"] == SCOPED
    assert row["effective_scope"]["ids"] == SCOPED


def test_omitted_limit_uses_bound_default_and_is_counted():
    payload = _inputs(
        [
            _call(
                "eligibility_store.rank_ids_within_scope",
                result_limit=24,
                scope=["NCT00000001"],
            )
        ],
        [
            _call(
                "eligibility_store.rank_ids_within_scope",
                explicit={"in_scope_ids": ["NCT00000001"], "similarity_order": ["NCT00000001"]},
            )
        ],
    )
    result = evaluate(payload)
    _assert_contract(result)
    assert result["status"] == "ok"
    assert result["gaps"] == []
    assert result["metric"]["value"] == 1
    assert result["metric"]["numerator"] == 1
    assert result["metric"]["denominator"] == 1
    row = result["metric"]["calls"][0]
    assert row["effective_result_limit"] == 5
    assert row["result_limit_source"] == "bound_default"
    assert row["result_limit_differs"] is True
    assert row["scope_differs"] is False
    assert row["signature_default_result_limit"] == 5


def test_omitted_retrieve_scope_binds_unrestricted_default():
    payload = _inputs(
        [
            _call(
                "eligibility_store.retrieve_for_profile",
                result_limit=5,
                scope=["NCT00000001"],
            )
        ],
        [
            _call(
                "eligibility_store.retrieve_for_profile",
                explicit={"profile": "supplied"},
            )
        ],
    )
    result = evaluate(payload)
    _assert_contract(result)
    assert result["status"] == "ok"
    assert result["metric"]["value"] == 1
    row = result["metric"]["calls"][0]
    assert row["effective_result_limit"] == 5
    assert row["result_limit_source"] == "documented_wrapper"
    assert row["effective_scope"]["kind"] == "unrestricted"
    assert row["scope_source"] == "bound_default"
    assert row["scope_differs"] is True
    assert row["signature_default_result_limit"] == 24
    assert row["explicit_result_limit"] is None


def test_documented_wrapper_overrides_explicit_retrieve_limit():
    payload = _inputs(
        [
            _call(
                "eligibility_store.retrieve_for_profile",
                result_limit=24,
                scope=list(SCOPED),
            )
        ],
        [
            _call(
                "eligibility_store.retrieve_for_profile",
                explicit={"limit": 24, "allowed_nct_ids": list(SCOPED)},
            )
        ],
    )
    result = evaluate(payload)
    _assert_contract(result)
    assert result["status"] == "ok"
    assert result["metric"]["value"] == 1
    row = result["metric"]["calls"][0]
    assert row["function"] == "eligibility_store.retrieve_for_profile"
    assert row["intended_result_limit"] == 24
    assert row["effective_result_limit"] == 5
    assert row["explicit_result_limit"] == 24
    assert row["result_limit_source"] == "documented_wrapper"
    assert row["scope_differs"] is False
    assert result["parameters"]["documented_retrieve_effective_result_limit"] == 5


def test_supplied_wrapper_override_replaces_outer_limit():
    payload = _inputs(
        [
            _call(
                "eligibility_store.rank_ids_within_scope",
                result_limit=5,
                scope=list(SCOPED),
            )
        ],
        [
            _call(
                "eligibility_store.rank_ids_within_scope",
                explicit={"limit": 5, "in_scope_ids": list(SCOPED)},
                wrapper={
                    "function": "fixture.cap",
                    "result_limit": 1,
                },
            )
        ],
    )
    result = evaluate(payload)
    _assert_contract(result)
    assert result["status"] == "ok"
    assert result["metric"]["value"] == 1
    row = result["metric"]["calls"][0]
    assert row["effective_result_limit"] == 1
    assert row["result_limit_source"] == "wrapper"
    assert row["wrapper_function"] == "fixture.cap"
    assert row["scope_differs"] is False


def test_unavailable_effective_scope_is_a_gap_not_a_match():
    payload = _inputs(
        [
            _call(
                "eligibility_store.scope_stored_trials",
                result_limit=None,
                scope={"radius_miles": 50},
            )
        ],
        [
            _call(
                "eligibility_store.scope_stored_trials",
                explicit={"profile": "supplied"},
            )
        ],
    )
    result = evaluate(payload)
    _assert_contract(result)
    assert result["status"] == "gap"
    assert "unavailable_effective_scope" in _codes(result)
    assert result["metric"]["defined"] is False
    assert result["metric"]["value"] is None
    assert result["metric"]["value"] != 0
    assert result["provenance"]["equality_from_one_record"] is False


def test_missing_call_capture_is_a_gap():
    payload = {
        "intended_arguments": _intended(
            [_call("eligibility_store.rank_ids_within_scope", result_limit=5, scope=["NCT00000001"])]
        )
    }
    result = evaluate(payload)
    _assert_contract(result)
    assert result["status"] == "gap"
    assert "missing_call_capture" in _codes(result)
    assert result["metric"]["defined"] is False
    assert result["metric"]["value"] is None


def test_missing_intended_arguments_is_a_gap():
    payload = {
        "call_capture": _capture(
            [
                _call(
                    "eligibility_store.rank_ids_within_scope",
                    explicit={"limit": 5, "in_scope_ids": ["NCT00000001"]},
                )
            ]
        )
    }
    result = evaluate(payload)
    _assert_contract(result)
    assert result["status"] == "gap"
    assert "missing_independent_intended_arguments" in _codes(result)
    assert result["metric"]["defined"] is False
    assert result["metric"]["value"] is None


def test_same_record_is_not_reported_as_equality():
    record = _capture(
        [
            _call(
                "eligibility_store.rank_ids_within_scope",
                result_limit=5,
                scope=["NCT00000001"],
                explicit={"limit": 5, "in_scope_ids": ["NCT00000001"]},
            )
        ]
    )
    result = evaluate({"intended_arguments": record, "call_capture": record})
    _assert_contract(result)
    assert result["status"] == "gap"
    assert "equality_from_one_record" in _codes(result)
    assert result["metric"]["defined"] is False
    assert result["metric"]["value"] is None
    assert result["provenance"]["equality_from_one_record"] is True


def test_one_combined_call_record_is_not_a_match():
    result = evaluate(
        {
            "calls": [
                {
                    "function": "eligibility_store.rank_ids_within_scope",
                    "result_limit": 5,
                    "effective_result_limit": 5,
                    "scope": ["NCT00000001"],
                    "effective_scope": ["NCT00000001"],
                }
            ]
        }
    )
    _assert_contract(result)
    assert result["status"] == "gap"
    assert "equality_from_one_record" in _codes(result)
    assert result["metric"]["value"] is None


def test_explicit_empty_capture_has_an_undefined_denominator():
    payload = _inputs([], [])
    result = evaluate(payload)
    _assert_contract(result)
    assert result["status"] == "undefined"
    assert result["gaps"] == []
    assert result["metric"]["defined"] is False
    assert result["metric"]["denominator"] == 0
    assert result["metric"]["numerator"] is None
    assert result["metric"]["value"] is None


def test_captured_calls_without_intended_pairs_are_a_gap():
    payload = _inputs(
        [],
        [
            _call(
                "eligibility_store.rank_ids_within_scope",
                explicit={"limit": 5, "in_scope_ids": ["NCT00000001"]},
            )
        ],
    )
    result = evaluate(payload)
    _assert_contract(result)
    assert result["status"] == "gap"
    assert "missing_independent_intended_arguments" in _codes(result)
    assert result["metric"]["value"] is None


def test_mismatch_count_is_preserved_across_calls():
    payload = _inputs(
        [
            _call(
                "eligibility_store.rank_ids_within_scope",
                call_id="match",
                result_limit=5,
                scope=["NCT00000001"],
            ),
            _call(
                "eligibility_store.rank_ids_within_scope",
                call_id="differ",
                result_limit=5,
                scope=["NCT00000009"],
            ),
        ],
        [
            _call(
                "eligibility_store.rank_ids_within_scope",
                call_id="match",
                explicit={"limit": 5, "in_scope_ids": ["NCT00000001"]},
            ),
            _call(
                "eligibility_store.rank_ids_within_scope",
                call_id="differ",
                explicit={"limit": 5, "in_scope_ids": ["NCT00000001"]},
            ),
        ],
    )
    result = evaluate(payload)
    _assert_contract(result)
    assert result["status"] == "ok"
    assert result["metric"]["value"] == 1
    assert result["metric"]["numerator"] == 1
    assert result["metric"]["denominator"] == 2
    by_id = {row["call_id"]: row for row in result["metric"]["calls"]}
    assert by_id["match"]["differs"] is False
    assert by_id["differ"]["differs"] is True
    assert by_id["differ"]["scope_differs"] is True
    assert by_id["differ"]["result_limit_differs"] is False


def test_adapter_defaults_are_bound_without_calling_the_adapter():
    def fixture_retrieve(profile, limit=8, allowed_nct_ids=None):
        raise AssertionError("adapter was invoked")

    payload = _inputs(
        [
            _call("fixture.retrieve", result_limit=8, scope=["NCT00000001"]),
        ],
        [
            _call("fixture.retrieve", explicit={"allowed_nct_ids": ["NCT00000001"]}),
        ],
        adapters={"fixture.retrieve": fixture_retrieve},
    )
    result = evaluate(payload)
    _assert_contract(result)
    assert result["status"] == "ok"
    assert result["metric"]["value"] == 0
    assert result["metric"]["calls"][0]["effective_result_limit"] == 8
    assert result["metric"]["calls"][0]["result_limit_source"] == "bound_default"
    assert result["provenance"]["adapters_invoked"] is False
    assert result["provenance"]["signatures_source"] == "supplied_adapter"


def test_adapter_default_that_differs_is_counted():
    def fixture_retrieve(profile, limit=8, allowed_nct_ids=None):
        raise AssertionError("adapter was invoked")

    payload = _inputs(
        [_call("fixture.retrieve", result_limit=5, scope=["NCT00000001"])],
        [_call("fixture.retrieve", explicit={"allowed_nct_ids": ["NCT00000001"]})],
        adapters={"fixture.retrieve": fixture_retrieve},
    )
    result = evaluate(payload)
    _assert_contract(result)
    assert result["status"] == "ok"
    assert result["metric"]["value"] == 1
    assert result["metric"]["calls"][0]["effective_result_limit"] == 8
    assert result["metric"]["calls"][0]["intended_result_limit"] == 5


def test_invalid_inputs_fail():
    result = evaluate(None)
    _assert_contract(result)
    assert result["status"] == "failed"
    assert "invalid_inputs" in _codes(result)
    assert result["metric"]["defined"] is False


def test_derived_intended_arguments_are_not_independent():
    payload = _inputs(
        [
            _call(
                "eligibility_store.rank_ids_within_scope",
                result_limit=5,
                scope=["NCT00000001"],
            )
        ],
        [
            _call(
                "eligibility_store.rank_ids_within_scope",
                explicit={"limit": 5, "in_scope_ids": ["NCT00000001"]},
            )
        ],
    )
    payload["intended_arguments"]["derived_from"] = "call_capture"
    payload["intended_arguments"]["independent"] = False
    result = evaluate(payload)
    _assert_contract(result)
    assert result["status"] == "gap"
    assert "equality_from_one_record" in _codes(result)
    assert result["metric"]["value"] is None
