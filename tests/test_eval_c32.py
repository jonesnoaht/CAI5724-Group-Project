"""Fixture tests for concept 32: profile-result identity across A-B-A-B.

Fixtures are test-only. They are not clinical references and they are not
measured corpus results. The check must not scan a store or write a file.
"""

from __future__ import annotations

import ast
from copy import deepcopy
from pathlib import Path

import pytest

from eval_checks.c32_profile_result_identity import CONCEPT_ID, evaluate


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "eval_checks" / "c32_profile_result_identity.py"

PROFILE_A = "CTH-A"
PROFILE_B = "CTH-B"
KEYS = {"concept_id", "status", "metric", "parameters", "provenance", "gaps"}


def _profile(profile_id, authored=True):
    return {"profile_id": profile_id, "authored": authored}


def _record(nct_id, producer=None, **extra):
    record = {"nct_id": nct_id}
    if producer is not None:
        record["association_provenance"] = {"producing_input": producer}
    record.update(extra)
    return record


def _run(producing_input, records):
    return {"producing_input": producing_input, "results": records}


def _abab(runs=None, **extra):
    payload = {
        "profile_a": _profile(PROFILE_A),
        "profile_b": _profile(PROFILE_B),
        "runs": runs
        if runs is not None
        else [
            _run(PROFILE_A, [_record("NCT00000001", PROFILE_A), _record("NCT00000002", PROFILE_A)]),
            _run(PROFILE_B, [_record("NCT00000001", PROFILE_B), _record("NCT00000003", PROFILE_B)]),
            _run(PROFILE_A, [_record("NCT00000002", PROFILE_A)]),
            _run(PROFILE_B, [_record("NCT00000003", PROFILE_B), _record("NCT00000001", PROFILE_B)]),
        ],
    }
    payload.update(extra)
    return payload


def _assert_contract(result):
    assert set(result) == KEYS
    assert result["concept_id"] == CONCEPT_ID == "c32"
    assert result["status"] in {"ok", "gap", "undefined", "failed"}
    assert isinstance(result["metric"], dict)
    assert isinstance(result["parameters"], dict)
    assert isinstance(result["provenance"], dict)
    assert isinstance(result["gaps"], list)
    assert result["provenance"]["import_time_scans"] == 0
    assert result["provenance"]["file_writes"] == 0
    assert result["provenance"]["model_calls"] == 0
    assert result["provenance"]["relabeled_missing_provenance"] is False
    assert result["provenance"]["nct_overlap_counted_as_stale"] is False
    assert result["parameters"]["expected_sequence"] == ["A", "B", "A", "B"]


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
    source = MODULE_PATH.read_text()
    assert "open(" not in source
    assert "write_text" not in source
    assert "pathlib" not in source
    assert "os." not in source


def test_shared_nct_ids_are_not_stale_and_count_is_zero():
    payload = _abab()
    before = deepcopy(payload)
    result = evaluate(payload)
    _assert_contract(result)
    assert payload == before
    assert result["status"] == "ok"
    assert result["gaps"] == []
    assert result["metric"]["name"] == "inconsistent_association_count"
    assert result["metric"]["defined"] is True
    assert result["metric"]["value"] == 0
    assert result["metric"]["numerator"] == 0
    assert result["metric"]["denominator"] == 7
    assert result["metric"]["inconsistent"] == []
    assert result["metric"]["shared_nct_ids"] == ["NCT00000001"]
    assert result["provenance"]["identical_nct_ids_not_counted_as_stale"] == ["NCT00000001"]
    assert result["provenance"]["sequence"] == [PROFILE_A, PROFILE_B, PROFILE_A, PROFILE_B]
    assert result["provenance"]["claimed_result_counts"] == [2, 2, 1, 2]


def test_provenance_naming_the_other_profile_is_counted_once():
    runs = [
        _run(PROFILE_A, [_record("NCT00000001", PROFILE_A)]),
        _run(
            PROFILE_B,
            [
                _record("NCT00000001", PROFILE_B),
                _record("NCT00000009", PROFILE_A),
            ],
        ),
        _run(PROFILE_A, [_record("NCT00000001", PROFILE_A)]),
        _run(PROFILE_B, [_record("NCT00000009", PROFILE_A), _record("NCT00000004", PROFILE_B)]),
    ]
    result = evaluate(_abab(runs))
    _assert_contract(result)
    assert result["status"] == "ok"
    assert result["metric"]["value"] == 2
    assert result["metric"]["numerator"] == 2
    assert result["metric"]["denominator"] == 6
    assert result["metric"]["shared_nct_ids"] == ["NCT00000001"]
    claimed = {(row["run_index"], row["nct_id"], row["claimed_producer"]) for row in result["metric"]["inconsistent"]}
    assert claimed == {
        (1, "NCT00000009", PROFILE_A),
        (3, "NCT00000009", PROFILE_A),
    }
    assert all(row["producing_input"] == PROFILE_B for row in result["metric"]["inconsistent"])
    assert "NCT00000001" not in {row["nct_id"] for row in result["metric"]["inconsistent"]}


def test_slot_labels_and_profile_ids_are_the_same_producer():
    runs = [
        _run("A", [_record("NCT00000001", PROFILE_A)]),
        _run(PROFILE_B, [_record("NCT00000001", "B")]),
        _run("profile_a", [_record("NCT00000002", "A")]),
        _run("profile_b", [_record("NCT00000002", PROFILE_B)]),
    ]
    result = evaluate(_abab(runs))
    _assert_contract(result)
    assert result["status"] == "ok"
    assert result["metric"]["value"] == 0
    assert set(result["metric"]["shared_nct_ids"]) == {"NCT00000001", "NCT00000002"}


def test_contradictory_bound_identity_is_inconsistent_even_when_nct_matches():
    runs = [
        _run(PROFILE_A, [_record("NCT00000001", PROFILE_A)]),
        _run(
            PROFILE_B,
            [
                _record(
                    "NCT00000001",
                    PROFILE_B,
                    bound_profile_id=PROFILE_A,
                )
            ],
        ),
        _run(PROFILE_A, [_record("NCT00000008", PROFILE_A)]),
        _run(PROFILE_B, [_record("NCT00000008", PROFILE_B)]),
    ]
    result = evaluate(_abab(runs))
    _assert_contract(result)
    assert result["status"] == "ok"
    assert result["metric"]["value"] == 1
    row = result["metric"]["inconsistent"][0]
    assert row["run_index"] == 1
    assert row["nct_id"] == "NCT00000001"
    assert row["reason"] == "bound_profile_disagrees_with_producing_input"


def test_missing_association_provenance_is_a_gap_not_a_relabeled_zero():
    runs = [
        _run(PROFILE_A, [_record("NCT00000001", PROFILE_A)]),
        _run(PROFILE_B, [_record("NCT00000001")]),
        _run(PROFILE_A, [_record("NCT00000001", PROFILE_A)]),
        _run(PROFILE_B, [_record("NCT00000001", PROFILE_B)]),
    ]
    result = evaluate(_abab(runs))
    _assert_contract(result)
    assert result["status"] == "gap"
    assert result["metric"]["defined"] is False
    assert result["metric"]["value"] is None
    assert result["metric"]["numerator"] is None
    assert result["metric"]["denominator"] is None
    assert result["metric"]["value"] != 0
    assert result["metric"]["inconsistent"] == []
    codes = {item["code"] for item in result["gaps"]}
    assert codes == {"missing_association_provenance"}
    assert result["gaps"][0]["run_index"] == 1
    assert result["gaps"][0]["nct_id"] == "NCT00000001"
    assert result["provenance"]["relabeled_missing_provenance"] is False
    assert "producing_input" not in runs[1]["results"][0].get("association_provenance", {})


def test_empty_provenance_object_is_missing_not_consistent():
    runs = [
        _run(PROFILE_A, [_record("NCT00000001", PROFILE_A)]),
        _run(PROFILE_B, [{"nct_id": "NCT00000007", "association_provenance": {}}]),
        _run(PROFILE_A, [_record("NCT00000001", PROFILE_A)]),
        _run(PROFILE_B, [_record("NCT00000007", PROFILE_B)]),
    ]
    result = evaluate(_abab(runs))
    assert result["status"] == "gap"
    assert result["metric"]["value"] is None
    assert {item["code"] for item in result["gaps"]} == {"missing_association_provenance"}


def test_missing_producing_input_is_not_inferred_from_position():
    runs = _abab()["runs"]
    del runs[2]["producing_input"]
    result = evaluate(_abab(runs))
    _assert_contract(result)
    assert result["status"] == "gap"
    assert result["metric"]["value"] is None
    assert {item["code"] for item in result["gaps"]} == {"missing_producing_input"}
    assert result["gaps"][0]["run_index"] == 2
    assert result["provenance"]["sequence_inferred_from_position"] is False


def test_missing_result_records_are_not_treated_as_an_empty_claim():
    runs = _abab()["runs"]
    del runs[0]["results"]
    result = evaluate(_abab(runs))
    assert result["status"] == "gap"
    assert result["metric"]["value"] is None
    assert result["metric"]["value"] != 0
    assert {item["code"] for item in result["gaps"]} == {"missing_result_records"}


def test_explicit_empty_claims_are_undefined_not_a_certified_zero():
    runs = [_run(PROFILE_A, []), _run(PROFILE_B, []), _run(PROFILE_A, []), _run(PROFILE_B, [])]
    result = evaluate(_abab(runs))
    _assert_contract(result)
    assert result["status"] == "undefined"
    assert result["gaps"] == []
    assert result["metric"]["defined"] is False
    assert result["metric"]["value"] is None
    assert result["metric"]["numerator"] is None
    assert result["metric"]["denominator"] == 0
    assert result["provenance"]["claimed_result_counts"] == [0, 0, 0, 0]


def test_unauthored_profile_is_a_gap_and_is_not_synthesized():
    result = evaluate(_abab(profile_b=_profile(PROFILE_B, authored=False)))
    _assert_contract(result)
    assert result["status"] == "gap"
    assert result["metric"]["value"] is None
    assert {item["code"] for item in result["gaps"]} == {"profile_not_authored"}
    assert result["provenance"]["profiles_synthesized"] is False


def test_absent_profile_is_a_gap():
    payload = _abab()
    del payload["profile_a"]
    result = evaluate(payload)
    assert result["status"] == "gap"
    assert result["metric"]["value"] is None
    assert {item["code"] for item in result["gaps"]} == {"missing_authored_profile"}


def test_wrong_sequence_fails_and_is_not_reordered():
    runs = [
        _run(PROFILE_A, [_record("NCT00000001", PROFILE_A)]),
        _run(PROFILE_A, [_record("NCT00000001", PROFILE_A)]),
        _run(PROFILE_B, [_record("NCT00000001", PROFILE_B)]),
        _run(PROFILE_B, [_record("NCT00000001", PROFILE_B)]),
    ]
    result = evaluate(_abab(runs))
    _assert_contract(result)
    assert result["status"] == "failed"
    assert result["metric"]["value"] is None
    assert {item["code"] for item in result["gaps"]} == {"sequence_not_abab"}
    assert result["provenance"]["sequence_reordered"] is False


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        {"profile_a": _profile(PROFILE_A), "profile_b": _profile(PROFILE_B), "runs": {}},
        _abab(
            [
                _run(PROFILE_A, [_record("NCT00000001", PROFILE_A)]),
                _run(PROFILE_B, [_record("NCT00000001", PROFILE_B)]),
                _run(PROFILE_A, [_record("NCT00000001", PROFILE_A)]),
            ]
        ),
        _abab(profile_a=_profile(PROFILE_A), profile_b=_profile(PROFILE_A)),
    ],
)
def test_malformed_payload_fails_without_a_zero(payload):
    result = evaluate(payload)
    _assert_contract(result)
    assert result["status"] == "failed"
    assert result["metric"]["value"] is None
    assert result["metric"]["defined"] is False
    assert result["gaps"]


def test_same_profile_repeat_is_consistent_with_that_input():
    runs = [
        _run(PROFILE_A, [_record("NCT00000005", PROFILE_A)]),
        _run(PROFILE_B, [_record("NCT00000006", PROFILE_B)]),
        _run(PROFILE_A, [_record("NCT00000005", PROFILE_A)]),
        _run(PROFILE_B, [_record("NCT00000006", PROFILE_B)]),
    ]
    result = evaluate(_abab(runs))
    assert result["status"] == "ok"
    assert result["metric"]["value"] == 0
    assert result["metric"]["shared_nct_ids"] == []


def test_evaluate_does_not_open_files(monkeypatch):
    def _boom(*_args, **_kwargs):
        raise AssertionError("evaluate opened a file")

    monkeypatch.setattr("builtins.open", _boom)
    result = evaluate(_abab())
    assert result["status"] == "ok"
    assert result["provenance"]["file_writes"] == 0
