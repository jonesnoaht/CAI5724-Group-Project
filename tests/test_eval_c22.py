"""Small numeric fixtures for concept 22 theme similarity gap.

These vectors and theme labels are test-only. They are not saved
nomic-embed-text-v1.5 embeddings, not independently authored clinical
themes, and not measured corpus results.
"""

import ast
import math
import sqlite3
from pathlib import Path

import pytest

from eval_checks.c22_theme_similarity_gap import evaluate


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "eval_checks"
    / "c22_theme_similarity_gap.py"
)

ORTHOGONAL = [
    {"id": "a1", "theme": "age", "vector": [3.0, 0.0]},
    {"id": "a2", "theme": "age", "vector": [0.5, 0.0]},
    {"id": "b1", "theme": "marker", "vector": [0.0, 4.0]},
    {"id": "b2", "theme": "marker", "vector": [0.0, 0.25]},
]


def _pair_key(pair):
    return frozenset((pair["left_id"], pair["right_id"]))


def test_within_minus_between_on_orthogonal_themes():
    result = evaluate({"sample_id": "fixture-sample", "criteria": ORTHOGONAL})

    assert result["concept_id"] == "c22"
    assert result["status"] == "ok"
    assert result["gaps"] == []
    assert result["metric"]["name"] == "within_theme_minus_between_theme_mean_cosine"
    assert result["metric"]["value"] == 1.0
    assert result["metric"]["within_mean"] == 1.0
    assert result["metric"]["between_mean"] == 0.0
    assert result["metric"]["numerator"] is None
    assert result["metric"]["denominator"] is None
    assert result["metric"]["within_numerator"] == 2.0
    assert result["metric"]["within_denominator"] == 2
    assert result["metric"]["between_numerator"] == 0.0
    assert result["metric"]["between_denominator"] == 4
    assert result["parameters"]["pair_counts"] == {
        "unordered_nonself": 6,
        "within_theme": 2,
        "between_theme": 4,
    }
    assert result["parameters"]["means"] == {"within_theme": 1.0, "between_theme": 0.0}
    assert result["parameters"]["insufficient_pairs"]["within_theme"] is False
    assert result["parameters"]["insufficient_pairs"]["between_theme"] is False
    assert result["parameters"]["insufficient_groups"] == []
    assert result["parameters"]["sample_reference"] == "fixture-sample"
    assert result["parameters"]["minimum_pairs"] == 1
    assert result["parameters"]["similarity"] == "cosine"
    assert "i < j" in result["parameters"]["pair_enumeration"]
    assert "not inferred" in result["parameters"]["theme_policy"]
    themes = {item["theme"]: item["criterion_ids"] for item in result["parameters"]["theme_references"]}
    assert themes == {"age": ["a1", "a2"], "marker": ["b1", "b2"]}
    assert sum(item["within_pair_count"] for item in result["parameters"]["theme_references"]) == 2
    assert result["provenance"]["live_store"] == "not_accessed"
    assert result["provenance"]["model_calls"] is False
    assert result["provenance"]["file_writes"] is False
    assert result["provenance"]["themes_inferred"] is False
    assert result["provenance"]["ranking"] == "not_modified"
    assert result["provenance"]["expected_vector_identity"] == "nomic-embed-text-v1.5"


def test_pair_accounting_is_unordered_and_excludes_self_pairs():
    result = evaluate({"criteria": ORTHOGONAL})
    pairs = result["parameters"]["pairs"]

    assert len(pairs) == 6
    assert len({_pair_key(pair) for pair in pairs}) == 6
    assert all(pair["left_id"] != pair["right_id"] for pair in pairs)
    assert all(pair["left_index"] < pair["right_index"] for pair in pairs)
    within = [pair for pair in pairs if pair["relation"] == "within_theme"]
    between = [pair for pair in pairs if pair["relation"] == "between_theme"]
    assert len(within) + len(between) == len(pairs)
    assert {_pair_key(pair) for pair in within} == {
        frozenset(("a1", "a2")),
        frozenset(("b1", "b2")),
    }


def test_input_order_does_not_change_the_gap():
    forward = evaluate({"criteria": ORTHOGONAL})
    backward = evaluate({"criteria": list(reversed(ORTHOGONAL))})

    assert backward["status"] == "ok"
    assert backward["metric"]["value"] == forward["metric"]["value"]
    assert backward["parameters"]["pair_counts"] == forward["parameters"]["pair_counts"]
    assert {_pair_key(pair) for pair in backward["parameters"]["pairs"]} == {
        _pair_key(pair) for pair in forward["parameters"]["pairs"]
    }


def test_nontrivial_cosine_gap_matches_hand_calculation():
    result = evaluate(
        {
            "criteria": [
                {"id": "a1", "theme": "age", "vector": [1.0, 0.0]},
                {"id": "a2", "theme": "age", "vector": [1.0, 1.0]},
                {"id": "b1", "theme": "marker", "vector": [0.0, 1.0]},
            ]
        }
    )
    expected = 1 / (2 * math.sqrt(2))

    assert result["status"] == "ok"
    assert result["metric"]["value"] == pytest.approx(expected)
    assert result["metric"]["within_mean"] == pytest.approx(1 / math.sqrt(2))
    assert result["metric"]["between_mean"] == pytest.approx(expected)
    assert result["parameters"]["pair_counts"] == {
        "unordered_nonself": 3,
        "within_theme": 1,
        "between_theme": 2,
    }


def test_same_direction_different_themes_stay_between_theme():
    result = evaluate(
        {
            "criteria": [
                {"id": "a1", "theme": "age", "vector": [1.0, 0.0]},
                {"id": "a2", "theme": "age", "vector": [2.0, 0.0]},
                {"id": "b1", "theme": "marker", "vector": [4.0, 0.0]},
                {"id": "b2", "theme": "marker", "vector": [0.5, 0.0]},
            ]
        }
    )

    assert result["status"] == "ok"
    assert result["metric"]["value"] == 0.0
    assert result["parameters"]["pair_counts"]["within_theme"] == 2
    assert result["parameters"]["pair_counts"]["between_theme"] == 4


def test_theme_equality_is_case_sensitive():
    result = evaluate(
        {
            "criteria": [
                {"id": "a1", "theme": "Age", "vector": [1.0, 0.0]},
                {"id": "a2", "theme": "Age", "vector": [1.0, 0.0]},
                {"id": "b1", "theme": "age", "vector": [1.0, 0.0]},
            ]
        }
    )

    assert result["status"] == "ok"
    assert result["parameters"]["pair_counts"]["within_theme"] == 1
    assert result["parameters"]["pair_counts"]["between_theme"] == 2
    assert result["parameters"]["insufficient_groups"] == ["age"]


def test_negative_gap_is_reported_not_rewritten():
    result = evaluate(
        {
            "criteria": [
                {"id": "a1", "theme": "age", "vector": [1.0, 0.0]},
                {"id": "a2", "theme": "age", "vector": [-1.0, 0.0]},
                {"id": "b1", "theme": "marker", "vector": [0.0, 1.0]},
                {"id": "b2", "theme": "marker", "vector": [0.0, -1.0]},
            ]
        }
    )

    assert result["status"] == "ok"
    assert result["metric"]["value"] == -1.0
    assert result["metric"]["within_mean"] == -1.0
    assert result["metric"]["between_mean"] == 0.0
    assert result["gaps"] == []


def test_missing_sample_theme_or_vector_is_a_gap():
    missing_sample = [
        evaluate(None),
        evaluate({}),
        evaluate({"criteria": None}),
        evaluate({"criteria": []}),
        evaluate({"statements": ()}),
    ]
    for result in missing_sample:
        assert result["status"] == "gap"
        assert result["metric"]["value"] is None
        assert result["gaps"] == ["missing criterion sample"]
        assert result["parameters"]["similarity"] == "cosine"
        assert result["parameters"]["theme_references"] == []

    missing_theme = evaluate(
        {
            "criteria": [
                {"id": "a1", "theme": "age", "vector": [1.0, 0.0]},
                {"id": "a2", "vector": [1.0, 0.0], "statement": "Age >= 18 years"},
            ]
        }
    )
    assert missing_theme["status"] == "gap"
    assert missing_theme["metric"]["value"] is None
    assert missing_theme["gaps"] == ["missing authored theme: a2"]
    assert missing_theme["parameters"]["theme_references"] == []
    assert missing_theme["parameters"]["pairs"] == []
    assert "Age >= 18 years" not in str(missing_theme)

    blank_theme = evaluate(
        {
            "criteria": [
                {"id": "a1", "theme": "   ", "vector": [1.0, 0.0]},
                {"id": "a2", "theme": "age", "vector": [1.0, 0.0]},
            ]
        }
    )
    assert blank_theme["status"] == "gap"
    assert blank_theme["gaps"] == ["missing authored theme: a1"]

    missing_vector = evaluate(
        {
            "criteria": [
                {"id": "a1", "theme": "age", "vector": [1.0, 0.0]},
                {"id": "a2", "theme": "age", "vector": None},
            ]
        }
    )
    assert missing_vector["status"] == "gap"
    assert missing_vector["gaps"] == ["missing vector: a2"]
    assert missing_vector["metric"]["value"] is None


def test_embedding_derived_themes_are_not_used():
    def explode(*_args, **_kwargs):
        raise AssertionError("inference callable was invoked")

    requested = evaluate({"criteria": ORTHOGONAL, "infer_themes": explode})
    assert requested["status"] == "gap"
    assert requested["gaps"] == ["themes inferred from embeddings are not authored themes"]
    assert requested["metric"]["value"] is None
    assert requested["parameters"]["pairs"] == []
    assert requested["provenance"]["themes_inferred"] is False

    labeled = evaluate(
        {
            "criteria": [
                {
                    "id": "a1",
                    "theme": "cluster-0",
                    "theme_source": "embedding_neighborhood",
                    "vector": [1.0, 0.0],
                },
                {
                    "id": "a2",
                    "theme": "cluster-0",
                    "theme_source": "kmeans",
                    "vector": [1.0, 0.0],
                },
                {
                    "id": "b1",
                    "theme": "cluster-1",
                    "theme_source": "silhouette",
                    "vector": [0.0, 1.0],
                },
                {
                    "id": "b2",
                    "theme": "cluster-1",
                    "label_source": "inferred",
                    "vector": [0.0, 1.0],
                },
            ]
        }
    )
    assert labeled["status"] == "gap"
    assert labeled["metric"]["value"] is None
    assert labeled["parameters"]["theme_references"] == []
    assert labeled["parameters"]["pairs"] == []
    assert "cluster-0" not in str(labeled)
    assert "cluster-1" not in str(labeled)
    assert all("not independently authored" in gap for gap in labeled["gaps"])


def test_insufficient_pairs_are_undefined_not_zero():
    one_theme = evaluate(
        {
            "criteria": [
                {"id": "a1", "theme": "age", "vector": [1.0, 0.0]},
                {"id": "a2", "theme": "age", "vector": [1.0, 0.0]},
                {"id": "a3", "theme": "age", "vector": [1.0, 0.0]},
            ]
        }
    )
    assert one_theme["status"] == "undefined"
    assert one_theme["metric"]["value"] is None
    assert one_theme["metric"]["within_mean"] == 1.0
    assert one_theme["metric"]["between_mean"] is None
    assert one_theme["parameters"]["pair_counts"] == {
        "unordered_nonself": 3,
        "within_theme": 3,
        "between_theme": 0,
    }
    assert one_theme["parameters"]["insufficient_pairs"]["between_theme"] is True
    assert one_theme["parameters"]["insufficient_pairs"]["within_theme"] is False
    assert one_theme["gaps"] == []

    all_singletons = evaluate(
        {
            "criteria": [
                {"id": "a", "theme": "age", "vector": [1.0, 0.0]},
                {"id": "b", "theme": "marker", "vector": [0.0, 1.0]},
                {"id": "c", "theme": "stage", "vector": [1.0, 1.0]},
            ]
        }
    )
    assert all_singletons["status"] == "undefined"
    assert all_singletons["metric"]["value"] is None
    assert all_singletons["metric"]["within_mean"] is None
    assert all_singletons["parameters"]["pair_counts"]["within_theme"] == 0
    assert all_singletons["parameters"]["pair_counts"]["between_theme"] == 3
    assert all_singletons["parameters"]["insufficient_pairs"]["within_theme"] is True
    assert all_singletons["parameters"]["insufficient_groups"] == ["age", "marker", "stage"]


def test_singleton_group_is_reported_when_other_pairs_exist():
    result = evaluate(
        {
            "criteria": [
                {"id": "a1", "theme": "age", "vector": [1.0, 0.0]},
                {"id": "a2", "theme": "age", "vector": [1.0, 0.0]},
                {"id": "a3", "theme": "age", "vector": [1.0, 0.0]},
                {"id": "b1", "theme": "marker", "vector": [0.0, 1.0]},
            ]
        }
    )

    assert result["status"] == "ok"
    assert result["parameters"]["pair_counts"] == {
        "unordered_nonself": 6,
        "within_theme": 3,
        "between_theme": 3,
    }
    assert result["parameters"]["insufficient_groups"] == ["marker"]
    marker = next(item for item in result["parameters"]["theme_references"] if item["theme"] == "marker")
    assert marker["insufficient_within_pairs"] is True
    assert marker["within_pair_count"] == 0


def test_unusable_vectors_are_excluded_not_treated_as_missing():
    result = evaluate(
        {
            "criteria": ORTHOGONAL
            + [
                {"id": "zero", "theme": "age", "vector": [0.0, 0.0]},
                {"id": "nan", "theme": "marker", "vector": [float("nan"), 1.0]},
                {"id": "bools", "theme": "age", "vector": [True, False]},
                {"id": "wide", "theme": "marker", "vector": [0.0, 1.0, 0.0]},
            ]
        }
    )

    assert result["status"] == "ok"
    assert result["metric"]["value"] == 1.0
    assert result["parameters"]["pair_counts"]["unordered_nonself"] == 6
    reasons = {item["id"]: item["reason"] for item in result["parameters"]["excluded"]}
    assert reasons == {
        "zero": "zero",
        "nan": "nonfinite",
        "bools": "non_numeric",
        "wide": "length_mismatch",
    }
    assert result["gaps"] == []


def test_exclusions_that_remove_every_pair_are_undefined():
    result = evaluate(
        {
            "criteria": [
                {"id": "a1", "theme": "age", "vector": [1.0, 0.0]},
                {"id": "a2", "theme": "age", "vector": [0.0, 0.0]},
                {"id": "b1", "theme": "marker", "vector": [float("inf"), 0.0]},
            ]
        }
    )

    assert result["status"] == "undefined"
    assert result["metric"]["value"] is None
    assert result["gaps"] == []
    assert {item["id"] for item in result["parameters"]["excluded"]} == {"a2", "b1"}


def test_mapping_form_uses_authored_themes_and_existing_vectors():
    result = evaluate(
        {
            "sample_id": "mapped-sample",
            "sample_ids": ["a1", "a2", "b1", "b2"],
            "themes": {
                "a1": "age",
                "a2": "age",
                "b1": "marker",
                "b2": "marker",
            },
            "vectors": {
                "a1": [3.0, 0.0],
                "a2": [0.5, 0.0],
                "b1": [0.0, 4.0],
                "b2": [0.0, 0.25],
            },
            "vector_identity": "nomic-embed-text-v1.5",
            "snapshot_id": "snap-fixture",
            "source_profile_id": "fixture-profile",
        }
    )

    assert result["status"] == "ok"
    assert result["metric"]["value"] == 1.0
    assert result["parameters"]["sample_reference"] == "mapped-sample"
    assert result["provenance"]["vector_identity"] == "nomic-embed-text-v1.5"
    assert result["provenance"]["snapshot_id"] == "snap-fixture"
    assert result["provenance"]["source_profile_id"] == "fixture-profile"
    assert "vector_identity" not in result["provenance"]["absent"]


def test_mapping_form_missing_id_is_a_gap():
    result = evaluate(
        {
            "sample_ids": ["a1", "a2"],
            "themes": {"a1": "age"},
            "vectors": {"a1": [1.0, 0.0], "a2": [1.0, 0.0]},
        }
    )

    assert result["status"] == "gap"
    assert result["gaps"] == ["missing authored theme: a2"]
    assert result["metric"]["value"] is None


def test_malformed_inputs_fail():
    assert evaluate(1)["status"] == "failed"
    assert evaluate(["not", "a", "mapping"])["status"] == "failed"
    assert evaluate({"criteria": "age"})["status"] == "failed"
    assert evaluate({"criteria": [1, 2]})["status"] == "failed"
    duplicate = evaluate(
        {
            "criteria": [
                {"id": "a1", "theme": "age", "vector": [1.0, 0.0]},
                {"id": "a1", "theme": "marker", "vector": [0.0, 1.0]},
            ]
        }
    )
    assert duplicate["status"] == "failed"
    assert "duplicate criterion id" in duplicate["parameters"]["reason"]
    assert duplicate["metric"]["value"] is None
    assert duplicate["gaps"] == []

    ambiguous = evaluate({"criteria": ORTHOGONAL, "statements": ORTHOGONAL})
    assert ambiguous["status"] == "failed"

    wrong_identity = evaluate(
        {"criteria": ORTHOGONAL, "vector_identity": "text-embedding-3-small"}
    )
    assert wrong_identity["status"] == "failed"
    assert wrong_identity["metric"]["value"] is None
    assert "nomic-embed-text-v1.5" in wrong_identity["parameters"]["reason"]


def test_inputs_are_not_mutated_and_callables_and_store_are_not_used(monkeypatch):
    criteria = [
        {"id": "a1", "theme": "age", "vector": [3.0, 0.0]},
        {"id": "a2", "theme": "age", "vector": [0.5, 0.0]},
        {"id": "b1", "theme": "marker", "vector": [0.0, 4.0]},
        {"id": "b2", "theme": "marker", "vector": [0.0, 0.25]},
    ]
    snapshot = [
        {"id": item["id"], "theme": item["theme"], "vector": list(item["vector"])}
        for item in criteria
    ]

    def explode(*_args, **_kwargs):
        raise AssertionError("callable invoked")

    def refuse_connect(*_args, **_kwargs):
        raise AssertionError("live store was opened")

    monkeypatch.setattr(sqlite3, "connect", refuse_connect)
    result = evaluate(
        {
            "criteria": criteria,
            "embed": explode,
            "rank": explode,
            "retrieve": explode,
            "cluster": explode,
            "index_path": "/tmp/does-not-exist-eligibility.sqlite",
        }
    )

    assert result["status"] == "ok"
    assert result["metric"]["value"] == 1.0
    assert criteria == snapshot
    assert result["provenance"]["mutates_inputs"] is False
    assert result["provenance"]["live_store"] == "not_accessed"


def test_contract_keys_on_every_status():
    samples = [
        evaluate({"criteria": ORTHOGONAL}),
        evaluate(None),
        evaluate(
            {
                "criteria": [
                    {"id": "a1", "theme": "age", "vector": [1.0, 0.0]},
                    {"id": "a2", "theme": "age", "vector": [1.0, 0.0]},
                ]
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
        assert item["concept_id"] == "c22"
        assert item["status"] in {"ok", "gap", "undefined", "failed"}
        assert item["parameters"]["minimum_pairs"] == 1
        assert item["parameters"]["expected_vector_identity"] == "nomic-embed-text-v1.5"
        assert "pair_counts" in item["parameters"]
        assert "means" in item["parameters"]
        assert "insufficient_pairs" in item["parameters"]
        assert "_metric_parts" not in item["parameters"]


def test_import_has_no_model_store_or_file_write():
    source = MODULE_PATH.read_text()
    tree = ast.parse(source)
    imported = []
    called = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.append(node.module or "")
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            raise AssertionError("import-time call")
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name):
                called.append(func.id)
            elif isinstance(func, ast.Attribute):
                called.append(func.attr)
    banned_imports = (
        "navigator",
        "eligibility_store",
        "sentence_transformers",
        "sqlite3",
        "ranking",
    )
    joined = " ".join(imported)
    for name in banned_imports:
        assert name not in joined
    for name in ("open", "connect", "embed_texts", "urlopen", "walk"):
        assert name not in called
    assert "def evaluate(" in source
    assert "kmeans" not in source.lower() or "kmeans" in source
    assert "silhouette" in source
