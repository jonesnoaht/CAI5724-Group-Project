"""Fixture tests for concept 14 preprocessing-group leakage.

These fixtures are test-only. They are not independently authored clinical
references and they are not measured corpus results.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

from eval_checks.c14_preprocessing_group_leakage import CONCEPT_ID, evaluate

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "eval_checks" / "c14_preprocessing_group_leakage.py"


def provenance(**overrides):
    base = {
        "held_out_partition_id": "fixture-held-out",
        "development_partition_id": "fixture-development",
        "snapshot_identity": "fixture-snapshot",
        "store_identity": "fixture-store",
        "ranker_identity": "fixture-current-ranker",
        "embedding_identity": "nomic-embed-text-v1.5",
        "ranking_inputs": {"score": "raw cosine", "executed": False},
        "held_out_groups": ["fixture-profile-b", "fixture-profile-c"],
        "development_groups": ["fixture-profile-a"],
    }
    base.update(overrides)
    return base


def bookkeeping(**overrides):
    base = {
        "inspected": True,
        "inspection_source": "fixture inspection, not a live store scan",
        "derivation_records": [],
    }
    base.update(overrides)
    return base


def test_clean_development_only_fit_is_zero():
    result = evaluate(provenance(bookkeeping=bookkeeping(
        absence={
            "evaluation_normalization": "present",
            "score_bin_boundaries": "absent",
        },
        derivation_records=[{
            "record_id": "fixture-norm",
            "kind": "evaluation_normalization",
            "role": "fit",
            "provenance": "documented",
            "fitting_groups": ["fixture-profile-a"],
            "applied_to_evaluation": True,
        }],
    )))
    assert result["concept_id"] == CONCEPT_ID == 14
    assert result["status"] == "ok"
    assert result["finding"] == "clean"
    assert result["metric"]["value"] == 0
    assert result["metric"]["numerator"] == 0
    assert result["metric"]["denominator"] == 2
    assert result["metric"]["certified"] is True
    assert result["parameters"]["clean_count_required"] == 0
    assert result["overlapping_groups"] == []
    assert result["derivation_records"][0]["record_id"] == "fixture-norm"
    assert result["derivation_records"][0]["overlapping_held_out_groups"] == []
    assert result["gaps"] == []
    assert "disjoint" in result["statement"]


def test_leaky_score_bins_return_overlap_and_fail():
    result = evaluate(provenance(bookkeeping=bookkeeping(
        absence={
            "evaluation_normalization": "absent",
            "score_bin_boundaries": "present",
        },
        derivation_records=[{
            "record_id": "fixture-bins",
            "kind": "score_bin_boundaries",
            "role": "fit",
            "provenance": "documented",
            "fitting_groups": ["fixture-profile-b"],
        }],
    )))
    assert result["status"] == "failed"
    assert result["finding"] == "leaky"
    assert result["metric"]["value"] == 1
    assert result["metric"]["numerator"] == 1
    assert result["metric"]["certified"] is True
    assert result["overlapping_groups"] == [{
        "group_id": "fixture-profile-b",
        "source_profile_id": "fixture-profile-b",
        "kinds": ["score_bin_boundaries"],
        "derivation_record_ids": ["fixture-bins"],
    }]
    assert result["derivation_records"][0]["overlapping_held_out_groups"] == [
        "fixture-profile-b"
    ]
    assert "requires 0" in result["statement"]


def test_leaky_kinds_count_distinct_held_out_groups():
    result = evaluate(provenance(bookkeeping=bookkeeping(
        absence={
            "evaluation_normalization": "present",
            "score_bin_boundaries": "present",
        },
        derivation_records=[
            {
                "record_id": "fixture-norm",
                "kind": "normalization",
                "role": "fit",
                "provenance": "documented",
                "fitting_groups": ["fixture-profile-b", "fixture-profile-b"],
            },
            {
                "record_id": "fixture-bins",
                "kind": "score_bins",
                "role": "fit",
                "provenance": "documented",
                "fitting_groups": ["fixture-profile-b", "fixture-profile-c"],
            },
        ],
    )))
    assert result["status"] == "failed"
    assert result["metric"]["value"] == 2
    assert [item["group_id"] for item in result["overlapping_groups"]] == [
        "fixture-profile-b",
        "fixture-profile-c",
    ]
    kinds = result["overlapping_groups"][0]["kinds"]
    assert kinds == ["evaluation_normalization", "score_bin_boundaries"]


def test_documented_not_used_is_zero_and_distinct_from_clean():
    result = evaluate(provenance(bookkeeping=bookkeeping(
        absence={
            "evaluation_normalization": "present",
            "score_bin_boundaries": "absent",
        },
        derivation_records=[{
            "record_id": "fixture-unused-norm",
            "kind": "evaluation_normalization",
            "role": "not_used",
            "provenance": "documented",
            "fitting_groups": [],
            "statement": "Scaler was documented and not fit.",
        }],
    )))
    assert result["status"] == "ok"
    assert result["finding"] == "documented_not_used"
    assert result["metric"]["value"] == 0
    assert result["overlapping_groups"] == []
    assert result["derivation_records"][0]["role"] == "not_used"
    assert "not used" in result["statement"]
    assert "disjoint" not in result["statement"]
    assert "missing metadata" not in result["statement"]


def test_unknown_provenance_is_gap_not_zero():
    result = evaluate(provenance(bookkeeping=bookkeeping(
        absence={
            "evaluation_normalization": "present",
            "score_bin_boundaries": "absent",
        },
        derivation_records=[{
            "record_id": "fixture-unknown-norm",
            "kind": "evaluation_normalization",
            "role": "fit",
            "provenance": "unknown",
            "fitting_groups": ["fixture-profile-a"],
        }],
    )))
    assert result["status"] == "gap"
    assert result["finding"] == "unknown_provenance"
    assert result["metric"]["value"] is None
    assert result["metric"]["certified"] is False
    assert result["metric"]["numerator"] is None
    assert any(item["code"] == "unknown_provenance" for item in result["gaps"])
    assert "not a zero" in result["statement"]


def test_unknown_fitting_groups_are_not_zero():
    result = evaluate(provenance(bookkeeping=bookkeeping(
        derivation_records=[{
            "record_id": "fixture-null-fit",
            "kind": "score_bin_boundaries",
            "role": "fit",
            "provenance": "documented",
            "fitting_groups": None,
        }],
    )))
    assert result["status"] == "gap"
    assert result["metric"]["value"] is None
    assert result["finding"] == "unknown_provenance"


def test_no_transformation_zero_comes_from_inspected_bookkeeping():
    result = evaluate(provenance(bookkeeping=bookkeeping(
        absence={
            "evaluation_normalization": "absent",
            "score_bin_boundaries": "absent",
        },
        derivation_records=[],
    )))
    assert result["status"] == "ok"
    assert result["finding"] == "no_transformation"
    assert result["metric"]["value"] == 0
    assert result["metric"]["numerator"] == 0
    assert result["metric"]["denominator"] == 2
    assert result["overlapping_groups"] == []
    assert result["derivation_records"] == []
    assert "no evaluation-side normalization" in result["statement"]
    assert "inspected bookkeeping" in result["statement"]
    assert "not on missing metadata" in result["statement"]
    assert result["provenance"]["embedding_identity"] == "nomic-embed-text-v1.5"
    assert result["provenance"]["bookkeeping_inspected"] is True


def test_missing_bookkeeping_is_not_a_zero():
    payload = provenance()
    result = evaluate(payload)
    assert result["status"] == "gap"
    assert result["finding"] == "missing_bookkeeping"
    assert result["metric"]["value"] is None
    assert result["overlapping_groups"] == []
    assert "not a zero" in result["statement"]


def test_uninspected_bookkeeping_is_not_a_zero():
    result = evaluate(provenance(bookkeeping=bookkeeping(inspected=False, absence={
        "evaluation_normalization": "absent",
        "score_bin_boundaries": "absent",
    })))
    assert result["status"] == "gap"
    assert result["finding"] == "missing_bookkeeping"
    assert result["metric"]["value"] is None


def test_omitted_absence_is_not_a_zero():
    result = evaluate(provenance(bookkeeping=bookkeeping(derivation_records=[])))
    assert result["status"] == "gap"
    assert result["finding"] == "unknown_provenance"
    assert result["metric"]["value"] is None
    assert result["metric"]["numerator"] is None


def test_empty_held_out_is_undefined_not_a_clean_zero():
    result = evaluate(provenance(
        held_out_groups=[],
        bookkeeping=bookkeeping(absence={
            "evaluation_normalization": "absent",
            "score_bin_boundaries": "absent",
        }),
    ))
    assert result["status"] == "undefined"
    assert result["finding"] == "empty_held_out"
    assert result["metric"]["denominator"] == 0
    assert result["metric"]["value"] is None
    assert result["metric"]["certified"] is False
    assert "undefined" in result["statement"]


def test_variant_of_held_out_profile_counts_once():
    result = evaluate(provenance(
        held_out_groups=[{
            "group_id": "fixture-profile-b",
            "source_profile_id": "fixture-profile-b",
            "variant_ids": ["fixture-profile-b-paraphrase"],
        }],
        development_groups=["fixture-profile-a"],
        bookkeeping=bookkeeping(
            absence={
                "evaluation_normalization": "present",
                "score_bin_boundaries": "absent",
            },
            derivation_records=[{
                "record_id": "fixture-norm",
                "kind": "evaluation_normalization",
                "role": "fit",
                "provenance": "documented",
                "fitting_groups": [
                    "fixture-profile-b-paraphrase",
                    "fixture-profile-b",
                ],
            }],
        ),
    ))
    assert result["status"] == "failed"
    assert result["metric"]["value"] == 1
    assert result["metric"]["denominator"] == 1
    assert result["overlapping_groups"][0]["group_id"] == "fixture-profile-b"


def test_development_variant_does_not_count_as_held_out():
    result = evaluate(provenance(
        development_groups=[{
            "group_id": "fixture-profile-a",
            "variant_ids": ["fixture-profile-a-paraphrase"],
        }],
        bookkeeping=bookkeeping(
            absence={
                "evaluation_normalization": "present",
                "score_bin_boundaries": "absent",
            },
            derivation_records=[{
                "record_id": "fixture-norm",
                "kind": "evaluation_normalization",
                "role": "fit",
                "provenance": "documented",
                "fitting_groups": ["fixture-profile-a-paraphrase"],
            }],
        ),
    ))
    assert result["status"] == "ok"
    assert result["finding"] == "clean"
    assert result["metric"]["value"] == 0


def test_unmapped_fitting_identity_is_a_gap():
    result = evaluate(provenance(bookkeeping=bookkeeping(
        derivation_records=[{
            "record_id": "fixture-norm",
            "kind": "evaluation_normalization",
            "role": "fit",
            "provenance": "documented",
            "fitting_groups": ["fixture-profile-not-in-partitions"],
        }],
    )))
    assert result["status"] == "gap"
    assert result["finding"] == "unknown_provenance"
    assert result["metric"]["value"] is None


def test_not_used_with_fitting_groups_is_a_contradiction():
    result = evaluate(provenance(bookkeeping=bookkeeping(
        derivation_records=[{
            "record_id": "fixture-unused",
            "kind": "score_bin_boundaries",
            "role": "not_used",
            "provenance": "documented",
            "fitting_groups": ["fixture-profile-b"],
        }],
    )))
    assert result["status"] == "gap"
    assert result["finding"] == "bookkeeping_contradiction"
    assert result["metric"]["value"] is None
    assert result["metric"]["certified"] is False
    assert result["overlapping_groups"] == []


def test_absence_flag_contradicts_fit_record():
    result = evaluate(provenance(bookkeeping=bookkeeping(
        absence={
            "evaluation_normalization": "absent",
            "score_bin_boundaries": "absent",
        },
        derivation_records=[{
            "record_id": "fixture-norm",
            "kind": "evaluation_normalization",
            "role": "fit",
            "provenance": "documented",
            "fitting_groups": ["fixture-profile-a"],
        }],
    )))
    assert result["status"] == "gap"
    assert result["finding"] == "bookkeeping_contradiction"
    assert result["metric"]["value"] is None


def test_missing_provenance_blocks_certified_zero():
    payload = provenance(bookkeeping=bookkeeping(absence={
        "evaluation_normalization": "absent",
        "score_bin_boundaries": "absent",
    }))
    del payload["snapshot_identity"]
    result = evaluate(payload)
    assert result["status"] == "gap"
    assert result["finding"] == "missing_provenance"
    assert result["metric"]["value"] is None
    assert result["metric"]["certified"] is False


def test_non_mapping_inputs_are_a_gap():
    result = evaluate(None)
    assert result["status"] == "gap"
    assert result["finding"] == "invalid_input"
    assert result["metric"]["value"] is None
    assert result["concept_id"] == 14


def test_adapter_is_not_called_and_result_is_json():
    called = []

    def adapter():
        called.append("called")

    result = evaluate(provenance(
        adapter=adapter,
        retrieve=adapter,
        bookkeeping=bookkeeping(absence={
            "evaluation_normalization": "absent",
            "score_bin_boundaries": "absent",
        }),
    ))
    assert called == []
    assert result["status"] == "ok"
    json.dumps(result)


def test_import_does_not_scan_or_write():
    tree = ast.parse(MODULE_PATH.read_text(encoding="utf-8"))
    assert isinstance(tree.body[0], ast.Expr)
    for node in tree.body[1:]:
        assert isinstance(node, (
            ast.Import,
            ast.ImportFrom,
            ast.Assign,
            ast.AnnAssign,
            ast.FunctionDef,
            ast.ClassDef,
        ))
    source = MODULE_PATH.read_text(encoding="utf-8")
    assert "sqlite" not in source
    assert "open(" not in source
    assert "embed_texts" not in source
