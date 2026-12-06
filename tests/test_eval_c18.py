"""Small-fixture tests for concept 18, the stable NCT-ID reference check."""

import ast
from pathlib import Path

import pytest

from eval_checks.c18_stable_order_reference import (
    CONCEPT_ID,
    DEFAULT_REVIEW_DEPTH,
    evaluate,
)


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "eval_checks"
    / "c18_stable_order_reference.py"
)


def studies(*nct_ids, incomplete=()):
    rows = []
    for nct_id in nct_ids:
        row = {"nct_id": nct_id}
        if nct_id in incomplete:
            row["complete"] = False
        rows.append(row)
    return rows


def relevance(*pairs):
    return [{"nct_id": nct_id, "relevant": relevant} for nct_id, relevant in pairs]


def payload(nct_ids, similarity_order, pairs, **extra):
    body = {
        "scoped_studies": studies(*nct_ids),
        "similarity_order": list(similarity_order),
        "relevance_references": relevance(*pairs),
    }
    body.update(extra)
    return body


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
    result = evaluate(payload(
        ["NCT00000002", "NCT00000001"],
        ["NCT00000001", "NCT00000002"],
        [("NCT00000001", True), ("NCT00000002", False)],
        review_depth=1,
    ))
    assert set(result) == {
        "concept_id",
        "status",
        "metric",
        "parameters",
        "provenance",
        "gaps",
    }
    assert result["concept_id"] == CONCEPT_ID == "c18"
    assert result["status"] in {"ok", "gap", "undefined", "failed"}
    assert result["provenance"]["candidates_synthesized"] is False


def test_default_depth_is_five_and_similarity_beats_nct_order():
    nct_ids = [f"NCT0000000{index}" for index in range(1, 8)]
    relevant = {"NCT00000006", "NCT00000007", "NCT00000003"}
    similarity = [
        "NCT00000006",
        "NCT00000007",
        "NCT00000003",
        "NCT00000001",
        "NCT00000002",
        "NCT00000004",
        "NCT00000005",
    ]
    pairs = [(nct_id, nct_id in relevant) for nct_id in nct_ids]
    result = evaluate(payload(nct_ids, similarity, pairs))

    assert DEFAULT_REVIEW_DEPTH == 5
    assert result["status"] == "ok"
    assert result["parameters"]["review_depth"] == 5
    assert result["metric"]["similarity_numerator"] == 3
    assert result["metric"]["reference_numerator"] == 1
    assert result["metric"]["denominator"] == 3
    assert result["metric"]["similarity_minus_reference_recall"] == pytest.approx(2 / 3)
    assert result["metric"]["similarity_recall"] == pytest.approx(1)
    assert result["metric"]["reference_recall"] == pytest.approx(1 / 3)
    assert result["provenance"]["reference_order_nct_ids"] == sorted(nct_ids)
    assert result["provenance"]["similarity_top_nct_ids"] == similarity[:5]
    assert result["gaps"] == []


def test_reference_can_beat_similarity_at_a_shorter_depth():
    nct_ids = ["NCT00000005", "NCT00000001", "NCT00000003", "NCT00000002", "NCT00000004"]
    pairs = [
        ("NCT00000005", True),
        ("NCT00000001", True),
        ("NCT00000003", False),
        ("NCT00000002", True),
        ("NCT00000004", False),
    ]
    similarity = ["NCT00000004", "NCT00000003", "NCT00000005", "NCT00000001", "NCT00000002"]
    result = evaluate(payload(nct_ids, similarity, pairs, review_depth=1))

    assert result["status"] == "ok"
    assert result["metric"]["similarity_numerator"] == 0
    assert result["metric"]["reference_numerator"] == 1
    assert result["metric"]["denominator"] == 3
    assert result["metric"]["similarity_minus_reference_recall"] == pytest.approx(-1 / 3)
    assert result["provenance"]["reference_top_nct_ids"] == ["NCT00000001"]


def test_equal_recall_when_depth_covers_the_scoped_set():
    nct_ids = ["NCT00000003", "NCT00000001", "NCT00000002"]
    pairs = [(nct_id, True) for nct_id in nct_ids]
    result = evaluate(payload(nct_ids, list(reversed(nct_ids)), pairs, review_depth=5))

    assert result["status"] == "ok"
    assert result["metric"]["similarity_numerator"] == 3
    assert result["metric"]["reference_numerator"] == 3
    assert result["metric"]["denominator"] == 3
    assert result["metric"]["similarity_minus_reference_recall"] == 0
    assert result["provenance"]["reference_order_nct_ids"] == [
        "NCT00000001",
        "NCT00000002",
        "NCT00000003",
    ]


def test_nct_order_is_stable_ascending_and_ignores_input_order():
    forward = ["NCT00000002", "NCT00000001", "NCT00000003"]
    backward = list(reversed(forward))
    pairs = [(nct_id, nct_id != "NCT00000003") for nct_id in forward]
    first = evaluate(payload(forward, forward, pairs, review_depth=2))
    second = evaluate(payload(backward, backward, pairs, review_depth=2))

    assert first["provenance"]["reference_order_nct_ids"] == [
        "NCT00000001",
        "NCT00000002",
        "NCT00000003",
    ]
    assert second["provenance"]["reference_order_nct_ids"] == first["provenance"]["reference_order_nct_ids"]
    assert first["metric"]["reference_numerator"] == second["metric"]["reference_numerator"] == 2


def test_case_differences_are_the_same_study_without_new_candidates():
    result = evaluate({
        "scoped_studies": [{"nct_id": " nct00000002 "}, {"nct_id": "NCT00000001"}],
        "similarity_order": ["NCT00000001", "nct00000002"],
        "relevance_references": relevance(
            ("NCT00000001", True),
            ("NCT00000002", False),
        ),
        "review_depth": 1,
    })
    assert result["status"] == "ok"
    assert result["provenance"]["scoped_nct_ids"] == ["NCT00000002", "NCT00000001"]
    assert result["metric"]["denominator"] == 1
    assert result["metric"]["similarity_numerator"] == 1
    assert result["metric"]["reference_numerator"] == 1


def test_zero_depth_has_a_defined_zero_delta():
    result = evaluate(payload(
        ["NCT00000001", "NCT00000002"],
        ["NCT00000002", "NCT00000001"],
        [("NCT00000001", True), ("NCT00000002", False)],
        review_depth=0,
    ))
    assert result["status"] == "ok"
    assert result["metric"]["similarity_numerator"] == 0
    assert result["metric"]["reference_numerator"] == 0
    assert result["metric"]["denominator"] == 1
    assert result["metric"]["similarity_minus_reference_recall"] == 0


def test_no_relevant_studies_is_undefined_not_a_filled_recall():
    result = evaluate(payload(
        ["NCT00000002", "NCT00000001"],
        ["NCT00000002", "NCT00000001"],
        [("NCT00000002", False), ("NCT00000001", False)],
    ))
    assert result["status"] == "undefined"
    assert result["metric"]["similarity_numerator"] == 0
    assert result["metric"]["reference_numerator"] == 0
    assert result["metric"]["denominator"] == 0
    assert result["metric"]["similarity_minus_reference_recall"] is None
    assert result["metric"]["similarity_recall"] is None
    assert result["gaps"] == []


def test_incomplete_candidate_is_a_gap_and_is_not_synthesized():
    result = evaluate({
        "scoped_studies": [
            {"nct_id": "NCT00000001"},
            {"incomplete": True},
        ],
        "similarity_order": ["NCT00000001"],
        "relevance_references": relevance(("NCT00000001", True)),
    })
    assert result["status"] == "gap"
    assert {item["code"] for item in result["gaps"]} >= {"incomplete_scoped_candidates"}
    assert result["metric"]["similarity_numerator"] is None
    assert result["metric"]["denominator"] is None
    assert result["provenance"]["candidates_synthesized"] is False
    assert "NCT00000002" not in str(result["provenance"])


def test_missing_similarity_order_is_not_replaced_by_nct_order():
    result = evaluate({
        "scoped_studies": studies("NCT00000002", "NCT00000001"),
        "relevance_references": relevance(
            ("NCT00000001", True),
            ("NCT00000002", True),
        ),
    })
    assert result["status"] == "gap"
    assert any(item["code"] == "incomplete_scoped_candidates" for item in result["gaps"])
    assert "reference_order_nct_ids" not in result["provenance"]
    assert result["metric"]["similarity_minus_reference_recall"] is None


def test_partial_similarity_order_does_not_gain_the_missing_study():
    supplied = ["NCT00000003", "NCT00000001"]
    result = evaluate({
        "scoped_studies": studies("NCT00000001", "NCT00000002", "NCT00000003"),
        "similarity_order": supplied,
        "relevance_references": relevance(
            ("NCT00000001", True),
            ("NCT00000002", True),
            ("NCT00000003", False),
        ),
    })
    assert result["status"] == "gap"
    assert result["provenance"]["supplied_similarity_order"] == supplied
    assert "NCT00000002" not in result["provenance"]["supplied_similarity_order"]
    assert result["metric"]["similarity_numerator"] is None


def test_extra_similarity_id_is_not_added_to_the_scoped_set():
    result = evaluate({
        "scoped_studies": studies("NCT00000001"),
        "similarity_order": ["NCT00000001", "NCT00000009"],
        "relevance_references": relevance(("NCT00000001", True)),
    })
    assert result["status"] == "gap"
    assert result["provenance"]["scoped_nct_ids"] == ["NCT00000001"]
    assert result["metric"]["denominator"] is None


def test_missing_authored_relevance_is_a_gap():
    result = evaluate({
        "scoped_studies": studies("NCT00000001", "NCT00000002"),
        "similarity_order": ["NCT00000001", "NCT00000002"],
    })
    assert result["status"] == "gap"
    assert result["gaps"][0]["code"] == "missing_authored_relevance_references"
    assert result["metric"]["denominator"] is None
    assert result["metric"]["similarity_numerator"] is None


def test_scoped_study_without_a_judgment_is_not_assumed_relevant():
    result = evaluate({
        "scoped_studies": studies("NCT00000001", "NCT00000002"),
        "similarity_order": ["NCT00000002", "NCT00000001"],
        "relevance_references": relevance(("NCT00000001", True)),
    })
    assert result["status"] == "gap"
    assert any(item["code"] == "missing_authored_relevance_references" for item in result["gaps"])
    assert result["metric"]["denominator"] is None


def test_unauthored_label_does_not_count_and_does_not_fill_the_gap():
    result = evaluate({
        "scoped_studies": studies("NCT00000001"),
        "similarity_order": ["NCT00000001"],
        "relevance_references": [{
            "nct_id": "NCT00000001",
            "relevant": True,
            "authored": False,
        }],
    })
    assert result["status"] == "gap"
    assert any(item["code"] == "missing_authored_relevance_references" for item in result["gaps"])
    assert result["metric"]["similarity_numerator"] is None


def test_authored_reference_outside_scope_is_not_added():
    result = evaluate({
        "scoped_studies": studies("NCT00000001"),
        "similarity_order": ["NCT00000001"],
        "relevance_references": relevance(
            ("NCT00000001", True),
            ("NCT00000008", True),
        ),
    })
    assert result["status"] == "gap"
    assert any(item["code"] == "incomplete_scoped_candidates" for item in result["gaps"])
    assert result["provenance"]["scoped_nct_ids"] == ["NCT00000001"]
    assert "NCT00000008" not in result["provenance"]["scoped_nct_ids"]


def test_nonboolean_relevance_is_a_gap_rather_than_a_guess():
    result = evaluate({
        "scoped_studies": studies("NCT00000001"),
        "similarity_order": ["NCT00000001"],
        "relevance_references": [{"nct_id": "NCT00000001", "relevant": "eligible"}],
    })
    assert result["status"] == "gap"
    assert result["gaps"][0]["code"] == "missing_authored_relevance_references"
    assert result["metric"]["denominator"] is None


def test_malformed_inputs_fail_without_raising():
    failed = [
        evaluate(None),
        evaluate(["NCT00000001"]),
        evaluate({
            "scoped_studies": studies("NCT00000001"),
            "similarity_order": ["NCT00000001"],
            "relevance_references": relevance(("NCT00000001", True)),
            "review_depth": -1,
        }),
        evaluate({
            "scoped_studies": studies("NCT00000001"),
            "similarity_order": ["NCT00000001"],
            "relevance_references": relevance(("NCT00000001", True)),
            "review_depth": True,
        }),
        evaluate({
            "scoped_studies": "NCT00000001",
            "similarity_order": ["NCT00000001"],
            "relevance_references": relevance(("NCT00000001", True)),
        }),
        evaluate({
            "scoped_studies": studies("NCT00000001", "NCT00000001"),
            "similarity_order": ["NCT00000001"],
            "relevance_references": relevance(("NCT00000001", True)),
        }),
    ]
    assert [item["status"] for item in failed] == ["failed"] * len(failed)
    for item in failed:
        assert item["concept_id"] == "c18"
        assert item["metric"]["similarity_minus_reference_recall"] is None
        assert item["provenance"]["candidates_synthesized"] is False


def test_inputs_are_not_mutated():
    inputs = payload(
        ["NCT00000002", "NCT00000001"],
        ["NCT00000002", "NCT00000001"],
        [("NCT00000002", True), ("NCT00000001", False)],
    )
    snapshot = repr(inputs)
    evaluate(inputs)
    assert repr(inputs) == snapshot
