"""Concept 17: two in-memory snapshot replays, no live eligibility store."""

import math

from src.eval_checks.c17_snapshot_replay import evaluate


def _trial(trial_id, score):
    return {"trial_id": trial_id, "score": score}


def _pass(trials, snapshot="snap-a", vector="vec-a"):
    return {
        "snapshot": snapshot,
        "query_vector": vector,
        "trials": trials,
    }


def _inputs(first, second, tolerance=None):
    payload = {"passes": [first, second]}
    if tolerance is not None:
        payload["tolerance"] = tolerance
    return payload


def _assert_contract(result):
    assert set(result) >= {
        "concept_id",
        "status",
        "metric",
        "parameters",
        "provenance",
        "gaps",
    }
    assert result["concept_id"] == "c17"
    assert result["status"] in {"ok", "gap", "undefined", "failed"}
    assert isinstance(result["metric"], dict)
    assert isinstance(result["parameters"], dict)
    assert isinstance(result["provenance"], dict)
    assert isinstance(result["gaps"], list)


def test_matching_finite_scores_are_ok_and_report_max_abs_diff():
    first_score = 0.25
    second_score = 0.25 + 1e-12
    result = evaluate(
        _inputs(
            _pass([_trial("NCT1", first_score), _trial("NCT2", 0.5)]),
            _pass([_trial("NCT2", 0.5), _trial("NCT1", second_score)]),
        )
    )
    _assert_contract(result)
    assert result["status"] == "ok"
    assert result["gaps"] == []
    assert result["parameters"]["tolerance"] == 1e-10
    assert result["metric"]["name"] == "max_absolute_score_difference"
    assert result["metric"]["compared"] is True
    assert result["metric"]["value"] == abs(second_score - first_score)
    assert result["metric"]["value"] <= result["parameters"]["tolerance"]


def test_default_tolerance_is_1e_10():
    within = evaluate(
        _inputs(
            _pass([_trial("NCT1", 0.0)]),
            _pass([_trial("NCT1", 1e-12)]),
        )
    )
    beyond = evaluate(
        _inputs(
            _pass([_trial("NCT1", 0.0)]),
            _pass([_trial("NCT1", 2e-10)]),
        )
    )
    assert within["status"] == "ok"
    assert within["parameters"]["tolerance"] == 1e-10
    assert beyond["status"] == "failed"
    assert beyond["metric"]["value"] == 2e-10
    assert beyond["metric"]["compared"] is True
    assert beyond["gaps"] == []


def test_difference_equal_to_declared_tolerance_is_ok():
    result = evaluate(
        _inputs(
            _pass([_trial("NCT1", 1.0)]),
            _pass([_trial("NCT1", 1.0 + 1e-6)]),
            tolerance=1e-6,
        )
    )
    assert result["status"] == "ok"
    assert result["parameters"]["tolerance"] == 1e-6
    assert result["metric"]["value"] == abs((1.0 + 1e-6) - 1.0)


def test_changed_trial_set_fails_without_intersection_score_comparison():
    result = evaluate(
        _inputs(
            _pass([_trial("NCT1", 0.0), _trial("NCT2", 1.0)]),
            _pass([_trial("NCT1", 0.5)]),
        )
    )
    _assert_contract(result)
    assert result["status"] == "failed"
    assert result["gaps"] == []
    assert result["metric"]["compared"] is False
    assert result["metric"]["value"] is None
    assert result["metric"]["reason"] == "returned_trial_set_changed"
    assert result["metric"]["only_in_first"] == ["NCT2"]
    assert result["metric"]["only_in_second"] == []
    assert "max_absolute_score_difference" not in str(result["metric"].get("intersection"))


def test_extra_trial_fails_even_when_shared_scores_match():
    result = evaluate(
        _inputs(
            _pass([_trial("NCT1", 0.2)]),
            _pass([_trial("NCT1", 0.2), _trial("NCT9", 0.2)]),
        )
    )
    assert result["status"] == "failed"
    assert result["metric"]["compared"] is False
    assert result["metric"]["value"] is None
    assert result["metric"]["only_in_second"] == ["NCT9"]


def test_missing_snapshot_provenance_is_a_gap():
    first = _pass([_trial("NCT1", 0.2)])
    second = _pass([_trial("NCT1", 0.2)])
    del first["snapshot"]
    result = evaluate(_inputs(first, second))
    _assert_contract(result)
    assert result["status"] == "gap"
    assert result["metric"]["compared"] is False
    assert result["metric"]["value"] is None
    assert any("snapshot" in gap for gap in result["gaps"])


def test_missing_vector_provenance_is_a_gap():
    first = _pass([_trial("NCT1", 0.2)], vector=None)
    second = _pass([_trial("NCT1", 0.2)], vector="   ")
    result = evaluate(_inputs(first, second))
    assert result["status"] == "gap"
    assert any("vector" in gap for gap in result["gaps"])
    assert result["metric"]["value"] is None


def test_blank_snapshot_and_vector_are_both_reported():
    result = evaluate(
        _inputs(
            _pass([_trial("NCT1", 0.2)], snapshot="", vector=""),
            _pass([_trial("NCT1", 0.2)], snapshot="", vector=""),
        )
    )
    assert result["status"] == "gap"
    text = " ".join(result["gaps"])
    assert "snapshot" in text
    assert "vector" in text


def test_mismatched_snapshot_or_vector_claim_fails():
    snapshot = evaluate(
        _inputs(
            _pass([_trial("NCT1", 0.2)], snapshot="snap-a"),
            _pass([_trial("NCT1", 0.2)], snapshot="snap-b"),
        )
    )
    vector = evaluate(
        _inputs(
            _pass([_trial("NCT1", 0.2)], vector="vec-a"),
            _pass([_trial("NCT1", 0.2)], vector="vec-b"),
        )
    )
    assert snapshot["status"] == "failed"
    assert snapshot["gaps"] == []
    assert snapshot["metric"]["reason"] == "snapshot_provenance_mismatch"
    assert vector["status"] == "failed"
    assert vector["metric"]["reason"] == "query_vector_provenance_mismatch"


def test_empty_matching_sets_are_undefined():
    result = evaluate(_inputs(_pass([]), _pass([])))
    _assert_contract(result)
    assert result["status"] == "undefined"
    assert result["gaps"] == []
    assert result["metric"]["value"] is None
    assert result["metric"]["reason"] == "no_finite_scores"


def test_non_finite_score_is_not_treated_as_a_numeric_match():
    result = evaluate(
        _inputs(
            _pass([_trial("NCT1", 0.2)]),
            _pass([_trial("NCT1", math.nan)]),
        )
    )
    assert result["status"] == "failed"
    assert result["metric"]["compared"] is False
    assert result["metric"]["value"] is None
    assert result["metric"]["reason"] == "non_finite_score"


def test_duplicate_trial_identity_is_not_aligned():
    result = evaluate(
        _inputs(
            _pass([_trial("NCT1", 0.2), _trial("NCT1", 0.3)]),
            _pass([_trial("NCT1", 0.2), _trial("NCT1", 0.3)]),
        )
    )
    assert result["status"] == "failed"
    assert result["metric"]["compared"] is False
    assert result["metric"]["value"] is None
    assert result["metric"]["reason"] == "duplicate_trial_identity"


def test_alias_fields_and_shared_provenance():
    result = evaluate(
        {
            "snapshot_id": "snap-shared",
            "query_vector_id": {"cache_key": "qv-1"},
            "tolerance": 1e-8,
            "baseline": {
                "trials": [{"nct_id": "NCT7", "similarity": 0.4}],
            },
            "replay": {
                "trials": [{"nct_id": "NCT7", "similarity": 0.4 + 1e-9}],
            },
        }
    )
    assert result["status"] == "ok"
    assert result["parameters"]["tolerance"] == 1e-8
    assert result["provenance"]["snapshot_same"] is True
    assert result["provenance"]["query_vector_same"] is True


def test_missing_passes_are_a_gap_and_inputs_are_not_mutated():
    payload = {"passes": []}
    result = evaluate(payload)
    assert result["status"] == "gap"
    assert payload == {"passes": []}
    assert any("pass" in gap for gap in result["gaps"])
    assert evaluate(None)["status"] == "gap"


def test_module_does_not_reference_the_live_store():
    import src.eval_checks.c17_snapshot_replay as mod

    source = mod.__file__
    assert source
    text = open(source, encoding="utf-8").read()
    assert "sqlite3" not in text
    assert "eligibility.sqlite" not in text
    assert "eligibility_store" not in text
