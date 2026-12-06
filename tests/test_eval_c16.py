"""Small-fixture tests for concept 16 wording-set agreement.

Fixtures are synthetic id sets, not clinical references or corpus measurements.
"""

import ast
from pathlib import Path

from eval_checks.c16_wording_set_agreement import (
    evaluate,
    query_variant_embed_handoff,
)


def _record(variant_id, result_ids, **extra):
    row = {
        "variant_id": variant_id,
        "result_ids": list(result_ids),
        "diagnosis": "lung",
        "location": "Gainesville",
        "facts": ["age 62"],
        "store": "snapshot-1",
        "ranking": "current",
    }
    row.update(extra)
    return row


def _inputs(paraphrases=None, **extra):
    if paraphrases is None:
        paraphrases = [
            _record("p1", ["A", "B", "C", "D", "E"], wording="pulmonary carcinoma near Gainesville"),
            _record("p2", ["A", "B", "C", "F", "G"], wording="NSCLC around Gainesville"),
            _record("p3", ["F", "G", "H", "I", "J"], wording="lung malignancy by Gainesville"),
        ]
    data = {
        "original": _record("original", ["A", "B", "C", "D", "E"], wording="lung cancer near Gainesville"),
        "paraphrases": paraphrases,
        "provenance": {
            "source_profile_id": "synthetic-profile-1",
            "snapshot_id": "snapshot-1",
            "model_identity": "nomic-embed-text-v1.5",
            "vector_identity": "supplied-id-sets",
        },
    }
    data.update(extra)
    return data


def test_full_repetition_accounting_uses_jaccard_against_original():
    result = evaluate(_inputs())

    assert result["concept_id"] == 16
    assert result["status"] == "ok"
    metric = result["metric"]
    assert metric["set_size"] == 5
    assert metric["variant_identifiers"] == ["original", "p1", "p2", "p3"]
    assert [row["variant_id"] for row in metric["individual_agreements"]] == ["p1", "p2", "p3"]
    assert metric["individual_agreements"][0]["numerator"] == 5
    assert metric["individual_agreements"][0]["denominator"] == 5
    assert metric["individual_agreements"][1]["numerator"] == 3
    assert metric["individual_agreements"][1]["denominator"] == 7
    assert metric["individual_agreements"][2]["agreement"] == 0.0
    assert metric["numerator"] == 10
    assert metric["denominator"] == 21
    assert metric["mean"] == metric["value"] == 10 / 21
    assert metric["range"] == 1.0
    assert metric["comparison_count"] == 3
    assert result["parameters"]["repetition_kind"] == "wording"
    assert result["parameters"]["repetition_label"] == "wording repetitions"
    assert result["parameters"]["comparator"] == "original_wording"
    assert result["parameters"]["recorded_before_scoring"] is True
    assert result["provenance"]["embedding_invoked"] is False
    assert result["gaps"] == []


def test_order_does_not_change_jaccard_and_ranks_beyond_set_size_are_excluded():
    paraphrases = [
        _record("p1", ["E", "D", "C", "B", "A", "Z"]),
    ]
    result = evaluate(_inputs(paraphrases, top_set_size=5))

    assert result["status"] == "ok"
    row = result["metric"]["individual_agreements"][0]
    assert row["agreement"] == 1.0
    assert row["variant_ids"] == ["E", "D", "C", "B", "A"]
    assert "Z" not in row["variant_ids"]
    assert result["metric"]["set_size"] == 5


def test_default_top_set_size_is_five():
    original = _record("original", ["A", "B", "C", "D", "E", "F"])
    paraphrase = _record("p1", ["A", "B", "C", "D", "E", "G"])
    result = evaluate({"original": original, "paraphrases": [paraphrase]})

    assert result["status"] == "ok"
    assert result["parameters"]["top_set_size"] == 5
    assert result["metric"]["set_size"] == 5
    assert result["metric"]["mean"] == 1.0


def test_fixed_facts_match_is_recorded():
    result = evaluate(_inputs())

    assert result["status"] == "ok"
    assert result["provenance"]["fixed"]["diagnosis"] == "lung"
    assert result["provenance"]["fixed"]["location"] == "Gainesville"
    assert result["provenance"]["fixed"]["facts"] == ["age 62"]
    assert result["provenance"]["fixed"]["store"] == "snapshot-1"
    assert result["provenance"]["fixed"]["ranking"] == "current"
    assert result["discrepancies"] == []


def test_changed_location_is_failed_and_agreement_is_preserved():
    paraphrases = [
        _record("p1", ["A", "B", "C", "D", "E"], location="Miami"),
    ]
    result = evaluate(_inputs(paraphrases))

    assert result["status"] == "failed"
    assert result["metric"]["mean"] == 1.0
    assert result["discrepancies"][0]["field"] == "location"
    observed = {item["variant_id"]: item["value"] for item in result["discrepancies"][0]["observed"]}
    assert observed["original"] == "Gainesville"
    assert observed["p1"] == "Miami"


def test_empty_sets_are_undefined():
    paraphrases = [_record("p1", [])]
    result = evaluate(_inputs(paraphrases, original=_record("original", [])))

    assert result["status"] == "undefined"
    row = result["metric"]["individual_agreements"][0]
    assert row["numerator"] == 0
    assert row["denominator"] == 0
    assert row["agreement"] is None
    assert result["metric"]["mean"] is None
    assert result["metric"]["value"] is None
    assert result["metric"]["denominator"] == 0


def test_empty_versus_nonempty_is_zero_not_undefined():
    paraphrases = [_record("p1", [])]
    result = evaluate(_inputs(paraphrases))

    assert result["status"] == "ok"
    row = result["metric"]["individual_agreements"][0]
    assert row["numerator"] == 0
    assert row["denominator"] == 5
    assert row["agreement"] == 0.0


def test_explicit_empty_paraphrase_set_has_empty_denominator():
    result = evaluate(_inputs(paraphrases=[]))

    assert result["status"] == "undefined"
    assert result["metric"]["denominator"] == 0
    assert result["metric"]["mean"] is None
    assert result["gaps"] == []


def test_missing_prespecified_paraphrases_remain_a_gap():
    paraphrases = [_record("p1", ["A", "B", "C", "D", "E"])]
    result = evaluate(_inputs(paraphrases, prespecified_variant_ids=["p1", "p2"]))

    assert result["status"] == "gap"
    assert result["metric"]["mean"] is None
    assert any(gap["code"] == "missing_paraphrases" and "p2" in gap["detail"] for gap in result["gaps"])
    assert "p2" in result["metric"]["variant_identifiers"]
    assert result["provenance"]["embedding_invoked"] is False


def test_omitted_paraphrase_key_is_a_gap():
    result = evaluate({"original": _record("original", ["A"])})

    assert result["status"] == "gap"
    assert result["gaps"][0]["code"] == "missing_paraphrases"


def test_missing_result_ids_are_a_gap_not_an_implicit_retrieval():
    called = []

    def retrieve(record):
        called.append(record)
        return ["A"]

    paraphrases = [{"variant_id": "p1", "wording": "same facts, other words"}]
    result = evaluate(_inputs(paraphrases, retrieve=retrieve, embed=retrieve))

    assert result["status"] == "gap"
    assert called == []
    assert result["provenance"]["retrieve_invoked"] is False
    assert any(gap["code"] == "missing_result_ids" for gap in result["gaps"])


def test_no_implicit_model_call_when_id_sets_are_supplied():
    called = []

    def embed(*args, **kwargs):
        called.append((args, kwargs))
        raise AssertionError("embedding model called")

    result = evaluate(_inputs(embed=embed, embedder=embed, model_call=embed, retrieve=embed))

    assert called == []
    assert result["status"] == "ok"
    assert result["provenance"]["embedding_invoked"] is False
    assert result["provenance"]["model_identity"] == "nomic-embed-text-v1.5"


def test_whole_store_embedding_stops_at_callable_handoff():
    called = []

    def embed(*args, **kwargs):
        called.append("embed")
        return ["A", "B", "C", "D", "E"]

    result = evaluate(_inputs(embed_whole_store=True, embed=embed))
    handoff = query_variant_embed_handoff({"embed": embed})

    assert result["status"] == "gap"
    assert called == []
    assert result["provenance"]["embedding_invoked"] is False
    assert result["gaps"][0]["code"] == "whole_store_embedding_not_run"
    assert result["gaps"][0]["handoff"]["executed"] is False
    assert handoff["executed"] is False
    assert handoff["embedding_invoked"] is False
    assert handoff["whole_store"] is False


def test_cutoff_tie_is_recorded_without_adding_the_tied_id():
    original = _record(
        "original",
        [
            {"id": "A", "score": 0.9},
            {"id": "B", "score": 0.8},
            {"id": "C", "score": 0.5},
            {"id": "D", "score": 0.5},
        ],
    )
    paraphrase = _record("p1", ["A", "B", "C"])
    result = evaluate({"original": original, "paraphrases": [paraphrase], "top_set_size": 3})

    assert result["status"] == "ok"
    row = result["metric"]["individual_agreements"][0]
    assert row["original_ids"] == ["A", "B", "C"]
    assert row["original_tie_at_cutoff"] is True
    assert row["tie_at_cutoff"] is False
    assert "D" not in row["original_ids"]


def test_module_import_has_no_model_or_file_write_imports():
    source = Path(evaluate.__code__.co_filename).read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert imported.isdisjoint(
        {
            "sentence_transformers",
            "requests",
            "urllib",
            "wandb",
            "numpy",
            "navigator_client",
            "eligibility_store",
            "openai",
        }
    )
