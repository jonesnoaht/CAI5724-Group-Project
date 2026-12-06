"""Numeric fixtures for concept 31 cosine arithmetic reference."""

import ast
import json
import math
import sqlite3
from pathlib import Path

from eval_checks.c31_cosine_arithmetic_reference import CONCEPT_ID, evaluate

MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "eval_checks"
    / "c31_cosine_arithmetic_reference.py"
)

PAIRS = [
    {"id": "parallel", "query": [3.0, 0.0], "statement": [1.0, 0.0]},
    {"id": "orthogonal", "query": [1.0, 0.0], "statement": [0.0, 4.0]},
    {"id": "opposite", "query": [2.0, 0.0], "statement": [-1.0, 0.0]},
    {"id": "angled", "query": [1.0, 1.0], "statement": [1.0, 0.0]},
]


def reference_cosine(query, statement):
    """Independent cosine: dot product divided by the product of vector norms."""
    dot = sum(left * right for left, right in zip(query, statement))
    query_norm = math.sqrt(sum(component * component for component in query))
    statement_norm = math.sqrt(sum(component * component for component in statement))
    return dot / (query_norm * statement_norm)


def matching_similarity(query, statement):
    return reference_cosine(query, statement)


def dot_product_adapter(query, statement):
    """Deliberately omits division by the product of the norms."""
    return sum(left * right for left, right in zip(query, statement))


def test_matching_similarity_reports_zero_max_absolute_difference():
    result = evaluate({"pairs": PAIRS, "similarity": matching_similarity})

    assert result["concept_id"] == CONCEPT_ID == "c31"
    assert result["status"] == "ok"
    assert result["metric"] == 0.0
    assert result["gaps"] == []
    assert result["parameters"]["excluded"] == []
    assert result["parameters"]["n_compared"] == 4
    assert result["parameters"]["max_absolute_difference"] == 0.0
    assert "dot product divided by the product of vector norms" in result["parameters"]["reference"]
    assert result["provenance"]["live_store"] == "not_accessed"
    assert result["provenance"]["file_writes"] is False
    assert result["provenance"]["model_calls"] is False
    assert result["provenance"]["mutates_inputs"] is False


def test_discrepant_adapter_reports_maximum_absolute_difference():
    result = evaluate({"pairs": PAIRS, "adapter": dot_product_adapter})

    assert result["status"] == "failed"
    assert result["gaps"] == []
    assert result["metric"] == 2.0
    assert result["parameters"]["max_absolute_difference"] == 2.0
    assert result["parameters"]["n_compared"] == 4
    by_id = {
        item["id"]: item["absolute_difference"]
        for item in result["parameters"]["absolute_differences"]
    }
    assert by_id["parallel"] == 2.0
    assert by_id["orthogonal"] == 0.0
    assert by_id["opposite"] == 1.0
    assert by_id["angled"] == abs(1.0 - reference_cosine([1.0, 1.0], [1.0, 0.0]))


def test_missing_pairs_are_a_gap_and_do_not_call_the_adapter():
    calls = []

    def adapter(query, statement):
        calls.append((query, statement))
        return 1.0

    samples = (
        None,
        {},
        {"similarity": adapter},
        {"adapter": adapter, "pairs": None},
        {"similarity": adapter, "pairs": []},
        {"similarity": adapter, "pairs": ()},
    )
    for inputs in samples:
        result = evaluate(inputs)
        assert result["status"] == "gap"
        assert result["metric"] is None
        assert "missing pairs" in result["gaps"]
        assert "dot product divided by the product of vector norms" in result["parameters"]["reference"]
    assert calls == []


def test_missing_similarity_function_is_a_gap():
    result = evaluate({"pairs": PAIRS})

    assert result["status"] == "gap"
    assert result["metric"] is None
    assert result["gaps"] == ["missing similarity function"]


def test_unusable_vectors_are_excluded_and_do_not_change_the_difference():
    calls = []

    def adapter(query, statement):
        calls.append([list(query), list(statement)])
        return matching_similarity(query, statement)

    pairs = PAIRS + [
        {"id": "zero_query", "query": [0.0, 0.0], "statement": [1.0, 0.0]},
        {"id": "zero_statement", "query": [1.0, 0.0], "statement": [0.0, 0.0]},
        {"id": "nan_query", "query": [float("nan"), 1.0], "statement": [1.0, 0.0]},
        {"id": "inf_statement", "query": [1.0, 0.0], "statement": [float("inf"), 0.0]},
        {"id": "bools", "query": [True, False], "statement": [1.0, 0.0]},
        {"id": "empty", "query": [], "statement": [1.0, 0.0]},
        {"id": "short", "query": [1.0], "statement": [1.0, 0.0]},
        {"id": "text", "query": "near", "statement": [1.0, 0.0]},
    ]
    result = evaluate({"pairs": pairs, "similarity": adapter})

    assert result["status"] == "ok"
    assert result["metric"] == 0.0
    assert result["parameters"]["n_compared"] == 4
    assert result["parameters"]["n_supplied"] == 12
    reasons = {
        (item["id"], item["side"]): item["reason"]
        for item in result["parameters"]["excluded"]
    }
    assert reasons[("zero_query", "query")] == "zero"
    assert reasons[("zero_statement", "statement")] == "zero"
    assert reasons[("nan_query", "query")] == "nonfinite"
    assert reasons[("inf_statement", "statement")] == "nonfinite"
    assert reasons[("bools", "query")] == "non_numeric"
    assert reasons[("empty", "query")] == "empty"
    assert reasons[("short", "pair")] == "length_mismatch"
    assert reasons[("text", "query")] == "not_a_vector"
    assert len(calls) == 4


def test_all_unusable_pairs_are_undefined():
    calls = []

    def adapter(query, statement):
        calls.append(1)
        return 0.0

    result = evaluate(
        {
            "pairs": [
                {"id": "zero", "query": [0.0, 0.0], "statement": [1.0, 2.0]},
                {"id": "broken", "query": [float("nan"), 1.0], "statement": [1.0, 0.0]},
            ],
            "similarity": adapter,
        }
    )

    assert result["status"] == "undefined"
    assert result["metric"] is None
    assert result["gaps"] == []
    assert result["parameters"]["n_compared"] == 0
    assert {item["id"] for item in result["parameters"]["excluded"]} == {"zero", "broken"}
    assert calls == []


def test_malformed_inputs_fail_without_a_difference():
    not_a_mapping = evaluate(["not", "a", "mapping"])
    assert not_a_mapping["status"] == "failed"
    assert not_a_mapping["metric"] is None
    assert not_a_mapping["gaps"] == []

    bad_pairs = evaluate({"pairs": "parallel", "similarity": matching_similarity})
    assert bad_pairs["status"] == "failed"
    assert bad_pairs["metric"] is None

    bad_adapter = evaluate({"pairs": PAIRS, "adapter": "cosine"})
    assert bad_adapter["status"] == "failed"
    assert bad_adapter["metric"] is None


def test_adapter_exception_and_nonfinite_score_fail():
    def explodes(query, statement):
        raise RuntimeError("adapter broke")

    exploded = evaluate({"pairs": PAIRS[:1], "similarity": explodes})
    assert exploded["status"] == "failed"
    assert exploded["metric"] is None
    assert "similarity_failed" in exploded["parameters"]["reason"]
    assert "parallel" in exploded["parameters"]["reason"]

    def not_finite(query, statement):
        return float("nan")

    nonfinite = evaluate({"pairs": PAIRS[:1], "similarity_fn": not_finite})
    assert nonfinite["status"] == "failed"
    assert nonfinite["metric"] is None
    assert "similarity_not_finite" in nonfinite["parameters"]["reason"]


def test_inputs_are_not_mutated_and_the_store_is_not_opened(monkeypatch):
    pairs = [
        {"id": "parallel", "query": [3.0, 0.0], "statement": [1.0, 0.0]},
        {"id": "zero", "query": [0.0, 0.0], "statement": [1.0, 0.0]},
    ]
    snapshot = [
        {
            "id": item["id"],
            "query": list(item["query"]),
            "statement": list(item["statement"]),
        }
        for item in pairs
    ]

    def refuse_connect(*_args, **_kwargs):
        raise AssertionError("live store was opened")

    def mutating_adapter(query, statement):
        query[0] = 99.0
        statement.append(5.0)
        return 1.0

    monkeypatch.setattr(sqlite3, "connect", refuse_connect)
    result = evaluate(
        {
            "pairs": pairs,
            "similarity": mutating_adapter,
            "index_path": "/tmp/does-not-exist-eligibility.sqlite",
        }
    )

    assert result["status"] == "ok"
    assert result["metric"] == 0.0
    assert pairs == snapshot
    assert result["parameters"]["excluded"][0]["id"] == "zero"


def test_integer_components_and_tuple_pairs_match_the_reference():
    listed = evaluate(
        {
            "pairs": [([1, 0], [2, 0]), ([0, 1], [1, 0])],
            "similarity": matching_similarity,
        }
    )
    mapped = evaluate(
        {
            "query_vector": [1.0, 0.0],
            "pairs": {
                "near": {"query_vector": {"values": [2, 0]}, "statement_vector": [4, 0]},
                "far": {"query": {"embedding": [0, 3]}, "statement": {"vector": [3, 0]}},
            },
            "similarity": matching_similarity,
        }
    )

    assert listed["status"] == "ok"
    assert listed["metric"] == 0.0
    assert listed["parameters"]["n_compared"] == 2
    assert mapped["status"] == "ok"
    assert mapped["metric"] == 0.0
    assert [item["id"] for item in mapped["parameters"]["absolute_differences"]] == [
        "near",
        "far",
    ]


def test_within_tolerance_passes_and_beyond_tolerance_fails():
    def offset(query, statement):
        return matching_similarity(query, statement) + 0.25

    within = evaluate({"pairs": PAIRS[:1], "similarity": offset, "tolerance": 0.25})
    beyond = evaluate({"pairs": PAIRS[:1], "similarity": offset, "tolerance": 0.125})

    assert within["status"] == "ok"
    assert within["metric"] == 0.25
    assert beyond["status"] == "failed"
    assert beyond["metric"] == 0.25
    assert beyond["parameters"]["tolerance"] == 0.125


def test_contract_keys_and_json_on_every_status():
    samples = [
        evaluate({"pairs": PAIRS, "similarity": matching_similarity}),
        evaluate(None),
        evaluate(
            {
                "pairs": [{"query": [0.0, 0.0], "statement": [1.0, 0.0]}],
                "similarity": matching_similarity,
            }
        ),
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
        assert item["concept_id"] == "c31"
        assert item["status"] in {"ok", "gap", "undefined", "failed"}
        json.dumps(item)


def test_import_does_not_scan_or_write():
    source = MODULE_PATH.read_text()
    tree = ast.parse(source)
    imported = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.append(node.module or "")
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            raise AssertionError("import-time call")
    banned = (
        "navigator",
        "eligibility_store",
        "sentence_transformers",
        "sqlite3",
        "pathlib",
        "os",
        "wandb",
    )
    joined = " ".join(imported)
    for name in banned:
        assert name not in joined
    assert "def evaluate(" in source
    assert "dot product divided by the product of vector norms" in source
