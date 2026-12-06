"""Fixture checks for concept 12 partition-group overlap.

These fixtures demonstrate the check. They are not authored clinical
references and they are not measured corpus results.
"""

import ast
import importlib.util
from pathlib import Path

MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "eval_checks"
    / "c12_partition_group_overlap.py"
)


def _load():
    spec = importlib.util.spec_from_file_location(
        "c12_partition_group_overlap", MODULE_PATH
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {MODULE_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


evaluate = _load().evaluate


def _groups():
    return [
        {"variant_id": "variant-a", "source_profile_id": "profile-a"},
        {"variant_id": "variant-a-para", "source_profile_id": "profile-a"},
        {"variant_id": "variant-b", "source_profile_id": "profile-b"},
    ]


def _partition(development, held_out, partition_id="proposed-1"):
    return {
        "partition_id": partition_id,
        "development_id": "dev-1",
        "held_out_id": "hold-1",
        "development": development,
        "held_out": held_out,
    }


def test_module_exposes_evaluate_without_cross_leaf_imports():
    tree = ast.parse(MODULE_PATH.read_text(encoding="utf-8"))
    imported = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.append(node.module or "")
    assert set(imported) <= {"__future__", "collections.abc"}
    assert "collections.abc" in imported
    assert callable(evaluate)


def test_overlap_counts_split_source_profile_once():
    result = evaluate(
        {
            "source_groups": _groups(),
            "partitions": [_partition(["variant-a"], ["variant-a-para", "variant-b"])],
            "context": {
                "snapshot_identity": "snapshot-fixture",
                "store_identity": "store-fixture",
                "ranker_identity": "current-ranker",
            },
        }
    )
    assert result["concept_id"] == "12"
    assert result["status"] == "ok"
    assert result["metric"]["numerator"] == 1
    assert result["metric"]["denominator"] == 2
    assert result["metric"]["value"] == 0.5
    assert result["overlapping_identities"] == [
        {
            "source_profile_id": "profile-a",
            "partition_id": "proposed-1",
            "development_id": "dev-1",
            "held_out_id": "hold-1",
            "development_variants": ["variant-a"],
            "held_out_variants": ["variant-a-para"],
        }
    ]
    assert result["partition_identifiers"] == [
        {
            "partition_id": "proposed-1",
            "development_id": "dev-1",
            "held_out_id": "hold-1",
        }
    ]
    assert result["independent_profile_counts"]["overall"] == 2
    assert result["independent_profile_counts"]["overlapping"] == 1
    assert result["independent_profile_counts"]["held_out_comparison_supported"] is False
    assert result["provenance"]["source_profile_ids"] == ["profile-a", "profile-b"]
    assert result["provenance"]["snapshot_identity"] == "snapshot-fixture"
    assert result["provenance"]["historical_partition_invented"] is False
    assert result["gaps"] == []


def test_clean_partition_reports_zero_shared_groups():
    result = evaluate(
        {
            "source_groups": _groups(),
            "partitions": [
                _partition(["variant-a", "variant-a-para"], ["variant-b"])
            ],
        }
    )
    assert result["status"] == "ok"
    assert result["metric"]["numerator"] == 0
    assert result["metric"]["denominator"] == 2
    assert result["metric"]["value"] == 0
    assert result["overlapping_identities"] == []
    assert result["independent_profile_counts"]["overall"] == 2
    assert result["independent_profile_counts"]["by_partition"][0][
        "development_profile_count"
    ] == 1
    assert result["independent_profile_counts"]["by_partition"][0][
        "held_out_profile_count"
    ] == 1
    assert result["independent_profile_counts"]["held_out_comparison_supported"] is True
    assert result["provenance"]["snapshot_identity"] is None
    assert result["gaps"] == []


def test_missing_source_groups_remain_a_gap():
    result = evaluate({"partitions": [_partition(["variant-a"], ["variant-b"])]})
    assert result["status"] == "gap"
    assert result["metric"]["numerator"] is None
    assert result["metric"]["denominator"] is None
    assert result["overlapping_identities"] == []
    assert result["partition_identifiers"] == []
    assert {gap["code"] for gap in result["gaps"]} == {"missing_source_groups"}
    assert result["gaps"][0]["inputs_needed"] == ["source_groups"]
    assert result["provenance"]["historical_partition_invented"] is False


def test_missing_partitions_do_not_invent_a_historical_partition():
    result = evaluate({"source_groups": _groups()})
    assert result["status"] == "gap"
    assert result["overlapping_identities"] == []
    assert result["partition_identifiers"] == []
    assert result["provenance"]["partition_identifiers"] == []
    assert result["provenance"]["historical_partition_invented"] is False
    assert result["gaps"][0]["code"] == "missing_partitions"
    assert "historical partition" in result["gaps"][0]["detail"]
    assert result["gaps"][0]["inputs_needed"] == ["partitions"]
    assert "proposed-1" not in str(result)


def test_unmapped_partition_variant_remains_a_gap():
    result = evaluate(
        {
            "source_groups": [
                {"variant_id": "variant-a", "source_profile_id": "profile-a"}
            ],
            "partitions": [
                _partition(["variant-a"], ["variant-a-para"])
            ],
        }
    )
    assert result["status"] == "gap"
    assert result["metric"]["numerator"] is None
    assert result["overlapping_identities"] == []
    assert result["gaps"][0]["code"] == "missing_variant_mapping"
    assert result["gaps"][0]["variant_ids"] == ["variant-a-para"]
    assert result["provenance"]["historical_partition_invented"] is False


def test_empty_partition_membership_is_undefined():
    result = evaluate(
        {
            "source_groups": _groups(),
            "partitions": [_partition([], [])],
        }
    )
    assert result["status"] == "undefined"
    assert result["metric"]["numerator"] == 0
    assert result["metric"]["denominator"] == 0
    assert result["metric"]["value"] is None
    assert result["independent_profile_counts"]["overall"] == 0
    assert result["independent_profile_counts"]["in_source_groups"] == 2
    assert result["gaps"] == []


def test_variant_listed_on_both_sides_fails():
    result = evaluate(
        {
            "source_groups": _groups(),
            "partitions": [_partition(["variant-a"], ["variant-a", "variant-b"])],
        }
    )
    assert result["status"] == "failed"
    assert result["metric"]["numerator"] is None
    assert result["violations"][0]["code"] == "variant_on_both_sides"
    assert result["violations"][0]["variant_ids"] == ["variant-a"]
    assert result["gaps"] == []


def test_conflicting_source_profile_association_fails():
    result = evaluate(
        {
            "source_groups": [
                {"variant_id": "variant-a", "source_profile_id": "profile-a"},
                {"variant_id": "variant-a", "source_profile_id": "profile-b"},
            ],
            "partitions": [_partition(["variant-a"], ["variant-b"])],
        }
    )
    assert result["status"] == "failed"
    assert result["violations"][0]["code"] == "conflicting_source_profile"
    assert result["violations"][0]["variant_id"] == "variant-a"
    assert result["violations"][0]["source_profile_ids"] == ["profile-a", "profile-b"]


def test_result_contract_keys():
    result = evaluate({})
    assert set(result) >= {
        "concept_id",
        "status",
        "metric",
        "parameters",
        "provenance",
        "gaps",
    }
    assert result["status"] in {"ok", "gap", "undefined", "failed"}
    assert "numerator" in result["metric"]
    assert "denominator" in result["metric"]
