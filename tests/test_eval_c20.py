"""Fixture tests for concept 20. No live embedding."""

import ast
import copy
from pathlib import Path

from eval_checks.c20_statement_omission_rank import MODEL_IDENTITY, evaluate


def _base(**overrides):
    inputs = {
        "profile_id": "CTH-01",
        "snapshot_id": "fixture-snapshot",
        "selected_trial_id": "NCT00000001",
        "omitted_statement": {
            "id": "n1",
            "text": "Interested in a trial that targets the C797S change.",
        },
        "narrative_statements": [
            {"id": "n1", "text": "Interested in a trial that targets the C797S change."},
            {"id": "n2", "text": "ECOG 1."},
        ],
        "scoping_fields": {
            "diagnosis": "lung adenocarcinoma",
            "cancer_type": "lung",
            "location_city": "Glasgow",
            "location_state": "MT",
            "search_radius_miles": 1000,
        },
        "candidate_ids": ["NCT00000001", "NCT00000002", "NCT00000003"],
        "original_profile": {
            "profile_id": "CTH-01",
            "diagnosis": "lung adenocarcinoma",
            "cancer_type": "lung",
            "location_city": "Glasgow",
            "location_state": "MT",
            "search_radius_miles": 1000,
            "narrative": "Interested in a trial that targets the C797S change. ECOG 1.",
        },
        "model_identity": MODEL_IDENTITY,
        "original_order": ["NCT00000001", "NCT00000002", "NCT00000003"],
        "new_order": ["NCT00000002", "NCT00000001", "NCT00000003"],
    }
    inputs.update(overrides)
    return inputs


def test_displacement_is_new_rank_minus_original_rank():
    result = evaluate(_base())
    assert result["concept_id"] == "20"
    assert result["status"] == "ok"
    assert result["metric"]["original_rank"] == 1
    assert result["metric"]["new_rank"] == 2
    assert result["metric"]["displacement"] == 1
    assert result["metric"]["numerator"] == 1
    assert result["metric"]["denominator"] == 1
    assert result["metric"]["omitted_statement_id"] == "n1"
    assert result["gaps"] == []
    assert set(result) == {
        "concept_id",
        "status",
        "metric",
        "parameters",
        "provenance",
        "gaps",
    }


def test_zero_displacement_stays_a_measurement():
    result = evaluate(_base(new_order=["NCT00000001", "NCT00000003", "NCT00000002"]))
    assert result["status"] == "ok"
    assert result["metric"]["displacement"] == 0


def test_reports_omitted_statement_identifier():
    result = evaluate(_base())
    assert result["metric"]["omitted_statement_id"] == "n1"
    assert result["parameters"]["omitted_statement_id"] == "n1"
    assert result["provenance"]["omitted_statement_id"] == "n1"
    assert result["provenance"]["labeled_variant"]["statement_ids"] == ["n2"]
    assert result["provenance"]["model_identity"] == MODEL_IDENTITY
    assert result["provenance"]["source_profile_id"] == "CTH-01"


def test_original_inputs_are_not_mutated():
    inputs = _base()
    before = copy.deepcopy(inputs)
    evaluate(inputs)
    assert inputs == before
    assert inputs["original_profile"]["narrative"].startswith("Interested")
    assert [row["id"] for row in inputs["narrative_statements"]] == ["n1", "n2"]


def test_missing_declared_omission_is_a_gap():
    inputs = _base()
    del inputs["omitted_statement"]
    result = evaluate(inputs)
    assert result["status"] == "gap"
    assert result["metric"]["displacement"] is None
    assert any(item.startswith("missing_omission:") for item in result["gaps"])


def test_omission_absent_from_labeled_narrative_is_a_gap():
    result = evaluate(
        _base(omitted_statement={"id": "n9", "text": "A statement that was not labeled."})
    )
    assert result["status"] == "gap"
    assert any("missing_omission:" in item for item in result["gaps"])


def test_absent_new_rank_is_explicit_and_withholds_displacement():
    result = evaluate(_base(new_order=["NCT00000002", "NCT00000003"]))
    assert result["status"] == "undefined"
    assert result["metric"]["original_rank"] == 1
    assert result["metric"]["new_rank"] is None
    assert result["metric"]["absent_rank"] == "new"
    assert result["metric"]["displacement"] is None
    assert result["metric"]["denominator"] == 0
    assert result["metric"]["absent_result"]["handled"] == "displacement_withheld"
    assert any(item.startswith("absent_rank:") for item in result["gaps"])


def test_explicit_absent_token_matches_missing_order_position():
    inputs = _base(original_order=["NCT00000002", "NCT00000003"], new_rank="absent")
    del inputs["new_order"]
    result = evaluate(inputs)
    assert result["status"] == "undefined"
    assert result["metric"]["absent_rank"] == "both"
    assert result["metric"]["original_rank"] is None
    assert result["metric"]["new_rank"] is None


def test_changed_candidate_set_fails_and_keeps_the_difference_visible():
    inputs = _base(
        new_candidate_ids=["NCT00000001", "NCT00000009"],
        original_rank=1,
        new_rank=3,
    )
    del inputs["original_order"]
    del inputs["new_order"]
    result = evaluate(inputs)
    assert result["status"] == "failed"
    assert result["metric"]["displacement"] == 2
    assert any(item.startswith("candidate_set_changed:") for item in result["gaps"])


def test_order_outside_fixed_candidates_fails():
    result = evaluate(_base(new_order=["NCT00000009", "NCT00000001"]))
    assert result["status"] == "failed"
    assert any(item.startswith("candidate_set_changed:") for item in result["gaps"])


def test_store_wide_embedding_stops_at_the_handoff_without_calling_adapter():
    calls = []

    def adapter(payload):
        calls.append(payload)
        return {"order": ["NCT00000001"]}

    inputs = _base(embed_whole_store=True, execute_bounded_rank=True, rank_adapter=adapter)
    del inputs["original_order"]
    del inputs["new_order"]
    result = evaluate(inputs)
    assert result["status"] == "gap"
    assert calls == []
    assert any(item.startswith("store_wide_embedding:") for item in result["gaps"])


def test_unresolved_ranks_do_not_call_a_model():
    inputs = _base(execute_bounded_rank=False)
    del inputs["original_order"]
    del inputs["new_order"]
    calls = []
    inputs["rank_adapter"] = lambda payload: calls.append(payload)
    result = evaluate(inputs)
    assert result["status"] == "gap"
    assert calls == []
    assert any(item.startswith("unresolved_ranks:") for item in result["gaps"])


def test_bounded_adapter_omits_one_statement_and_keeps_candidates():
    calls = []

    def adapter(payload):
        calls.append(payload)
        if payload["which"] == "original":
            return {"order": ["NCT00000001", "NCT00000002", "NCT00000003"]}
        return {"order": ["NCT00000003", "NCT00000002", "NCT00000001"]}

    inputs = _base(execute_bounded_rank=True, rank_adapter=adapter)
    del inputs["original_order"]
    del inputs["new_order"]
    before = copy.deepcopy({key: inputs[key] for key in (
        "original_profile",
        "narrative_statements",
        "candidate_ids",
        "scoping_fields",
    )})
    result = evaluate(inputs)
    assert result["status"] == "ok"
    assert result["metric"]["displacement"] == 2
    assert result["provenance"]["ranking_path"] == "rank_adapter"
    assert len(calls) == 2
    assert calls[0]["candidate_ids"] == calls[1]["candidate_ids"] == inputs["candidate_ids"]
    assert calls[0]["model_identity"] == MODEL_IDENTITY
    assert calls[0]["scoping_fields"] == calls[1]["scoping_fields"]
    omitted = inputs["omitted_statement"]["text"]
    assert omitted in calls[0]["query_text"]
    assert omitted not in calls[1]["query_text"]
    assert "lung adenocarcinoma" in calls[1]["query_text"]
    assert calls[1]["statement_ids"] == ["n2"]
    assert inputs["original_profile"] == before["original_profile"]
    assert inputs["narrative_statements"] == before["narrative_statements"]
    assert inputs["candidate_ids"] == before["candidate_ids"]


def test_fixture_vectors_use_current_cosine_order_without_embedding():
    inputs = _base(
        original_query_vector=[1.0, 0.0],
        new_query_vector=[0.0, 1.0],
        candidate_statement_vectors=[
            {"trial_id": "NCT00000002", "vector": [0.2, 0.9]},
            {"trial_id": "NCT00000001", "vector": [0.8, 0.1]},
            {"trial_id": "NCT00000002", "vector": [0.0, 0.2]},
            {"trial_id": "NCT00000003", "vector": [0.1, 0.1]},
        ],
    )
    del inputs["original_order"]
    del inputs["new_order"]
    result = evaluate(inputs)
    assert result["status"] == "ok"
    assert result["provenance"]["ranking_path"] == "fixture_vectors"
    assert result["metric"]["rank_evidence"]["original_order"][0] == "NCT00000001"
    assert result["metric"]["rank_evidence"]["new_order"] == [
        "NCT00000002",
        "NCT00000003",
        "NCT00000001",
    ]
    assert result["metric"]["original_rank"] == 1
    assert result["metric"]["new_rank"] == 3
    assert result["metric"]["displacement"] == 2


def test_supplied_order_and_rank_disagreement_fails():
    result = evaluate(_base(original_rank=3))
    assert result["status"] == "failed"
    assert any(item.startswith("rank_evidence_disagrees:") for item in result["gaps"])


def test_changed_scoping_fields_fail():
    result = evaluate(_base(new_scoping_fields={"cancer_type": "breast", "search_radius_miles": 10}))
    assert result["status"] == "failed"
    assert any(item.startswith("scoping_fields_changed:") for item in result["gaps"])


def test_import_has_no_model_or_store_dependency():
    source = Path("src/eval_checks/c20_statement_omission_rank.py").read_text()
    tree = ast.parse(source)
    imported = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.append(node.module or "")
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            raise AssertionError("import-time call")
    banned = ("navigator", "eligibility_store", "sentence_transformers", "sqlite3", "wandb")
    joined = " ".join(imported)
    for name in banned:
        assert name not in joined
    assert "def evaluate(" in source
