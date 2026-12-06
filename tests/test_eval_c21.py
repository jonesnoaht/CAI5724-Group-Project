"""Small numeric fixtures for concept 21 cosine scale invariance."""

import sqlite3

import pytest

from eval_checks.c21_cosine_scale_invariance import evaluate


QUERY = [1.0, 0.0]
VECTORS = [
    {"id": "near", "vector": [3.0, 0.1]},
    {"id": "mid", "vector": [1.0, 1.0]},
    {"id": "far", "vector": [0.1, 3.0]},
    {"id": "opposite", "vector": [-2.0, 0.0]},
]


def test_positive_scaling_does_not_change_cosine_rank():
    result = evaluate({"query": QUERY, "vectors": VECTORS})

    assert result["concept_id"] == "c21"
    assert result["status"] == "ok"
    assert result["metric"] == 0
    assert result["gaps"] == []
    assert result["parameters"]["factors"] == [0.5, 2.0]
    assert result["parameters"]["ranked_ids"] == ["near", "mid", "far", "opposite"]
    assert result["parameters"]["changes_by_factor"] == {"0.5": 0, "2.0": 0}
    assert "earlier input index" in result["parameters"]["tie_policy"]
    assert "norm is 0" in result["parameters"]["zero_nonfinite_exclusions"]
    assert result["provenance"]["live_store"] == "not_accessed"
    assert result["provenance"]["model_calls"] is False
    assert result["provenance"]["file_writes"] is False


def test_missing_vectors_are_a_gap():
    for inputs in (None, {}, {"query": QUERY}, {"query": QUERY, "vectors": None}, {"query": QUERY, "vectors": []}):
        result = evaluate(inputs)
        assert result["status"] == "gap"
        assert result["metric"] is None
        assert result["gaps"] == ["missing vectors"]
        assert result["parameters"]["factors"] == [0.5, 2.0]
        assert "tie_policy" in result["parameters"]
        assert "zero_nonfinite_exclusions" in result["parameters"]


def test_missing_query_is_a_gap():
    result = evaluate({"vectors": VECTORS})
    assert result["status"] == "gap"
    assert result["gaps"] == ["missing query vector"]
    assert result["metric"] is None


def test_zero_and_nonfinite_vectors_are_excluded():
    vectors = VECTORS + [
        {"id": "zero", "vector": [0.0, 0.0]},
        {"id": "nan", "vector": [float("nan"), 1.0]},
        {"id": "inf", "vector": [float("inf"), 0.0]},
        {"id": "bools", "vector": [True, False]},
        {"id": "short", "vector": [1.0]},
    ]
    result = evaluate({"query": QUERY, "vectors": vectors})

    assert result["status"] == "ok"
    assert result["metric"] == 0
    reasons = {item["id"]: item["reason"] for item in result["parameters"]["excluded"]}
    assert reasons == {
        "zero": "zero",
        "nan": "nonfinite",
        "inf": "nonfinite",
        "bools": "non_numeric",
        "short": "length_mismatch",
    }
    assert result["parameters"]["ranked_ids"] == ["near", "mid", "far", "opposite"]
    assert result["parameters"]["n_supplied"] == 9
    assert result["parameters"]["n_ranked"] == 4


def test_ties_follow_input_order():
    vectors = [
        {"id": "first", "vector": [4.0, 0.0]},
        {"id": "second", "vector": [0.5, 0.0]},
        {"id": "third", "vector": [0.0, 1.0]},
    ]
    result = evaluate({"query": [1.0, 0.0], "vectors": vectors})

    assert result["status"] == "ok"
    assert result["metric"] == 0
    assert result["parameters"]["ranked_ids"] == ["first", "second", "third"]
    assert result["parameters"]["excluded"] == []


def test_too_few_usable_vectors_are_undefined():
    result = evaluate(
        {
            "query": [0.0, 0.0],
            "vectors": VECTORS,
        }
    )
    assert result["status"] == "undefined"
    assert result["metric"] is None
    assert result["gaps"] == []
    assert result["parameters"]["excluded"][0]["id"] == "query"

    only_zeros = evaluate(
        {
            "query": QUERY,
            "vectors": [{"id": "zero", "vector": [0.0, 0.0]}],
        }
    )
    assert only_zeros["status"] == "undefined"
    assert only_zeros["parameters"]["excluded"][0]["reason"] == "zero"


def test_inputs_are_not_mutated_and_store_is_not_opened(monkeypatch):
    vectors = [
        {"id": "near", "vector": [3.0, 0.1]},
        {"id": "mid", "vector": [1.0, 1.0]},
        {"id": "zero", "vector": [0.0, 0.0]},
    ]
    snapshot = [
        {"id": item["id"], "vector": list(item["vector"])} for item in vectors
    ]

    def refuse_connect(*_args, **_kwargs):
        raise AssertionError("live store was opened")

    monkeypatch.setattr(sqlite3, "connect", refuse_connect)
    result = evaluate(
        {
            "query": [1.0, 0.0],
            "vectors": vectors,
            "index_path": "/tmp/does-not-exist-eligibility.sqlite",
        }
    )

    assert result["status"] == "ok"
    assert result["metric"] == 0
    assert vectors == snapshot
    assert result["provenance"]["mutates_inputs"] is False


def test_malformed_inputs_fail():
    result = evaluate(["not", "a", "mapping"])
    assert result["status"] == "failed"
    assert result["metric"] is None
    assert result["gaps"] == []

    bad_vectors = evaluate({"query": QUERY, "vectors": "near"})
    assert bad_vectors["status"] == "failed"


def test_values_key_and_id_mapping_are_accepted():
    listed = evaluate(
        {
            "query_vector": {"values": [1.0, 0.0]},
            "vectors": [
                {"id": "near", "values": [2.0, 0.0]},
                {"id": "far", "embedding": [0.0, 2.0]},
            ],
        }
    )
    mapped = evaluate(
        {
            "query": [1.0, 0.0],
            "vectors": {"near": [2.0, 0.0], "far": [0.0, 2.0]},
        }
    )
    assert listed["status"] == "ok"
    assert listed["parameters"]["ranked_ids"] == ["near", "far"]
    assert mapped["status"] == "ok"
    assert mapped["metric"] == 0
    assert mapped["parameters"]["ranked_ids"] == ["near", "far"]


def test_contract_keys_on_every_status():
    samples = [
        evaluate({"query": QUERY, "vectors": VECTORS}),
        evaluate(None),
        evaluate({"query": [0.0, 0.0], "vectors": VECTORS}),
        evaluate(1),
    ]
    assert [item["status"] for item in samples] == ["ok", "gap", "undefined", "failed"]
    for item in samples:
        assert set(item) == {
            "concept_id",
            "status",
            "metric",
            "parameters",
            "provenance",
            "gaps",
        }
        assert item["status"] in {"ok", "gap", "undefined", "failed"}
