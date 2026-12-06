"""Fixture tests for concept 15: development-minus-held-out relevant-study recall."""

from copy import deepcopy

import pytest

from eval_checks.c15_development_heldout_gap import CONCEPT_ID, evaluate


def _policy(depth=2, **extra):
    record = {"frozen": True, "review_depth": depth, "policy_id": "frozen-rd-2"}
    record.update(extra)
    return record


def _profile(profile_id, group_id, relevant, ranked):
    return {
        "profile_id": profile_id,
        "group_id": group_id,
        "relevant": relevant,
        "ranked": ranked,
    }


def _inputs(development, held_out, aggregation="macro", depth=2, **extra):
    payload = {
        "frozen_policy": _policy(depth),
        "aggregation": aggregation,
        "development": {"usable": True, "profiles": development},
        "held_out": {"usable": True, "profiles": held_out},
    }
    payload.update(extra)
    return payload


def _paired():
    development = [
        _profile("p1", "g1", ["A", "B"], ["A", "X", "B"]),
        _profile("p2", "g1", ["C"], ["C", "D"]),
        _profile("p3", "g2", ["D", "E"], ["D", "E"]),
    ]
    held_out = [
        _profile("p4", "g3", ["A", "B", "C"], ["A", "Z", "B"]),
        _profile("p5", "g4", ["C"], ["X", "C"]),
    ]
    return development, held_out


def test_contract_keys_and_nonzero_gap_is_ok():
    result = evaluate(_inputs(*_paired(), depth=2))
    assert set(result) == {"concept_id", "status", "metric", "parameters", "provenance", "gaps"}
    assert result["concept_id"] == CONCEPT_ID == "c15"
    assert result["status"] == "ok"
    assert result["gaps"] == []
    assert result["metric"]["name"] == "development_minus_heldout_relevant_study_recall"
    assert result["metric"]["defined"] is True
    assert result["metric"]["numerator"] == 1
    assert result["metric"]["denominator"] == 6
    assert result["parameters"]["difference"] == "development_recall - held_out_recall"
    assert result["parameters"]["aggregation"] == "macro"
    assert result["parameters"]["review_depth"] == 2
    assert result["provenance"]["model_calls"] == 0
    assert result["provenance"]["file_writes"] == 0
    assert result["provenance"]["import_time_scans"] == 0
    assert result["provenance"]["did_not_select_depth"] is True
    assert result["provenance"]["aggregation_applied_to"] == ["development", "held_out"]


def test_macro_retains_denominators_and_independent_cases():
    result = evaluate(_inputs(*_paired(), aggregation="macro", depth=2))
    metric = result["metric"]
    assert metric["development_recall"]["numerator"] == 5
    assert metric["development_recall"]["denominator"] == 6
    assert metric["held_out_recall"]["numerator"] == 2
    assert metric["held_out_recall"]["denominator"] == 3
    by_id = {row["profile_id"]: row for row in metric["per_profile_denominators"]["development"]}
    assert by_id["p1"]["denominator"] == 2
    assert by_id["p1"]["numerator"] == 1
    assert by_id["p1"]["recall_defined"] is True
    assert by_id["p2"]["denominator"] == 1
    assert by_id["p3"]["denominator"] == 2
    assert metric["independent_case_counts"] == {"development": 2, "held_out": 2}
    assert metric["profile_counts"] == {"development": 3, "held_out": 2}
    assert metric["grouping"]["development"]["independent_case_count"] == 2
    assert metric["grouping"]["development"]["profile_count"] == 3
    groups = {item["group_id"]: item["profile_ids"] for item in metric["grouping"]["development"]["groups"]}
    assert groups["g1"] == ["p1", "p2"]
    assert result["provenance"]["independent_case_counts"]["development"] == 2


def test_micro_uses_the_same_aggregation_on_both_sides():
    macro = evaluate(_inputs(*_paired(), aggregation="macro", depth=2))
    micro = evaluate(_inputs(*_paired(), aggregation="micro", depth=2))
    assert micro["status"] == "ok"
    assert micro["metric"]["aggregation"] == "micro"
    assert micro["parameters"]["aggregation"] == "micro"
    assert micro["metric"]["development_recall"]["numerator"] == 4
    assert micro["metric"]["development_recall"]["denominator"] == 5
    assert micro["metric"]["held_out_recall"]["numerator"] == 1
    assert micro["metric"]["held_out_recall"]["denominator"] == 2
    assert micro["metric"]["numerator"] == 3
    assert micro["metric"]["denominator"] == 10
    assert (micro["metric"]["numerator"], micro["metric"]["denominator"]) != (
        macro["metric"]["numerator"],
        macro["metric"]["denominator"],
    )
    assert micro["provenance"]["aggregation_applied_to"] == ["development", "held_out"]


def test_frozen_depth_is_applied_and_not_reselected():
    development = [_profile("p1", "g1", ["A"], ["X", "A"])]
    held_out = [_profile("p2", "g2", ["A"], ["X", "A"])]
    used = evaluate(_inputs(development, held_out, depth=1))
    assert used["status"] == "ok"
    assert used["metric"]["development_recall"]["value"] == 0.0
    assert used["metric"]["held_out_recall"]["value"] == 0.0
    assert used["metric"]["value"] == 0.0
    assert used["metric"]["per_profile_denominators"]["development"][0]["numerator"] == 0
    deeper = evaluate(_inputs(development, held_out, depth=2))
    assert deeper["metric"]["development_recall"]["value"] == 1.0
    assert used["parameters"]["review_depth"] == 1


def test_unusable_partition_is_gap():
    development, held_out = _paired()
    marked = _inputs(development, held_out)
    marked["development"]["usable"] = False
    result = evaluate(marked)
    assert result["status"] == "gap"
    assert result["metric"]["value"] is None
    assert result["metric"]["defined"] is False
    assert any(item["code"] == "unusable_partition" for item in result["gaps"])

    empty = _inputs([], held_out)
    empty_result = evaluate(empty)
    assert empty_result["status"] == "gap"
    assert any(item["code"] == "unusable_partition" for item in empty_result["gaps"])


def test_group_or_profile_overlap_is_unusable():
    development, held_out = _paired()
    leaked = _inputs(development, [_profile("p9", "g1", ["A"], ["A"])])
    result = evaluate(leaked)
    assert result["status"] == "gap"
    assert result["metric"]["value"] is None
    assert any(item["code"] == "partition_overlap" and "g1" in item["group_ids"] for item in result["gaps"])

    shared_profile = _inputs(
        [_profile("p1", "g1", ["A"], ["A"])],
        [_profile("p1", "g2", ["A"], ["A"])],
    )
    shared = evaluate(shared_profile)
    assert shared["status"] == "gap"
    assert any(item["code"] == "partition_overlap" and "p1" in item["profile_ids"] for item in shared["gaps"])


def test_absent_reference_is_gap_not_undefined():
    development = [_profile("p1", "g1", ["A"], ["A"])]
    held_out = [_profile("p2", "g2", ["A"], ["A"])]
    del held_out[0]["relevant"]
    result = evaluate(_inputs(development, held_out))
    assert result["status"] == "gap"
    assert result["status"] != "undefined"
    assert result["metric"]["value"] is None
    assert any(item["code"] == "absent_reference" and item["profile_id"] == "p2" for item in result["gaps"])

    missing_map = _inputs(development, [_profile("p2", "g2", ["A"], ["A"])], references=None)
    del missing_map["held_out"]["profiles"][0]["relevant"]
    mapped = evaluate(missing_map)
    assert mapped["status"] == "gap"
    assert any(item["code"] == "absent_reference" for item in mapped["gaps"])


def test_empty_reference_stays_undefined():
    development = [_profile("p1", "g1", [], [])]
    held_out = [_profile("p2", "g2", ["A"], ["A"])]
    result = evaluate(_inputs(development, held_out, aggregation="macro"))
    assert result["status"] == "undefined"
    assert result["gaps"] == []
    assert result["metric"]["value"] is None
    assert result["metric"]["defined"] is False
    assert result["metric"]["development_recall"]["defined"] is False
    row = result["metric"]["per_profile_denominators"]["development"][0]
    assert row["denominator"] == 0
    assert row["recall"] is None
    assert row["recall_defined"] is False
    assert row["reference_present"] is True
    assert result["metric"]["held_out_recall"]["defined"] is True


def test_micro_keeps_zero_denominator_profile_undefined():
    development = [
        _profile("p1", "g1", [], []),
        _profile("p2", "g1", ["A"], ["A"]),
    ]
    held_out = [_profile("p3", "g2", ["A"], ["A"])]
    result = evaluate(_inputs(development, held_out, aggregation="micro"))
    assert result["status"] == "ok"
    assert result["metric"]["development_recall"]["numerator"] == 1
    assert result["metric"]["development_recall"]["denominator"] == 1
    row = result["metric"]["per_profile_denominators"]["development"][0]
    assert row["profile_id"] == "p1"
    assert row["denominator"] == 0
    assert row["recall"] is None
    assert row["recall_defined"] is False
    assert result["metric"]["independent_case_counts"]["development"] == 1
    assert result["metric"]["profile_counts"]["development"] == 2


def test_missing_or_unfrozen_policy_is_gap():
    development, held_out = [_profile("p1", "g1", ["A"], ["A"])], [_profile("p2", "g2", ["A"], ["A"])]
    missing = _inputs(development, held_out)
    del missing["frozen_policy"]
    assert evaluate(missing)["status"] == "gap"
    assert any(item["code"] == "absent_frozen_policy" for item in evaluate(missing)["gaps"])

    unfrozen = _inputs(development, held_out)
    unfrozen["frozen_policy"]["frozen"] = False
    refused = evaluate(unfrozen)
    assert refused["status"] == "gap"
    assert refused["metric"]["value"] is None
    assert any(item["code"] == "policy_not_frozen" for item in refused["gaps"])

    plural = _inputs(development, held_out)
    plural["frozen_policy"] = {"frozen": True, "candidate_depths": [1, 5], "policy_id": "open"}
    assert evaluate(plural)["status"] == "gap"
    assert any(item["code"] == "policy_not_singular" for item in evaluate(plural)["gaps"])


def test_aggregation_must_be_declared_once():
    development, held_out = [_profile("p1", "g1", ["A"], ["A"])], [_profile("p2", "g2", ["A"], ["A"])]
    missing = _inputs(development, held_out)
    del missing["aggregation"]
    undeclared = evaluate(missing)
    assert undeclared["status"] == "gap"
    assert any(item["code"] == "aggregation_not_declared" for item in undeclared["gaps"])

    mismatched = _inputs(development, held_out, aggregation="macro")
    mismatched["frozen_policy"]["aggregation"] = "micro"
    disagree = evaluate(mismatched)
    assert disagree["status"] == "gap"
    assert any(item["code"] == "aggregation_mismatch" for item in disagree["gaps"])

    side = _inputs(development, held_out, aggregation="macro")
    side["held_out"]["aggregation"] = "micro"
    side_result = evaluate(side)
    assert side_result["status"] == "gap"
    assert any(item["code"] == "aggregation_mismatch" for item in side_result["gaps"])


def test_malformed_inputs_fail():
    failed = evaluate(None)
    assert failed["status"] == "failed"
    assert failed["concept_id"] == "c15"
    assert failed["metric"]["value"] is None
    assert failed["gaps"]

    bad_depth = _inputs([_profile("p1", "g1", ["A"], ["A"])], [_profile("p2", "g2", ["A"], ["A"])])
    bad_depth["frozen_policy"]["review_depth"] = True
    assert evaluate(bad_depth)["status"] == "failed"

    bad_agg = _inputs([_profile("p1", "g1", ["A"], ["A"])], [_profile("p2", "g2", ["A"], ["A"])], aggregation="pooled")
    assert evaluate(bad_agg)["status"] == "failed"


def test_absent_grouping_is_gap_and_inputs_are_not_mutated():
    development = [_profile("p1", "g1", ["A"], ["A"])]
    held_out = [_profile("p2", "g2", ["A"], ["A"])]
    del development[0]["group_id"]
    payload = _inputs(development, held_out)
    snapshot = deepcopy(payload)
    result = evaluate(payload)
    assert payload == snapshot
    assert result["status"] == "gap"
    assert any(item["code"] == "absent_grouping" for item in result["gaps"])


def test_repeated_calls_match_and_selected_depth_alias_is_accepted():
    payload = _inputs(*_paired(), depth=2)
    assert evaluate(payload) == evaluate(deepcopy(payload))
    alias = _inputs(*_paired())
    alias["frozen_policy"] = {
        "frozen": True,
        "selected_depth": 2,
        "policy_id": "from-c13",
        "selected_before_heldout": True,
    }
    result = evaluate(alias)
    assert result["status"] == "ok"
    assert result["parameters"]["review_depth"] == 2
    assert result["parameters"]["frozen_policy_id"] == "from-c13"
    assert result["metric"]["numerator"] == 1
    assert result["metric"]["denominator"] == 6


def test_heldout_alias_and_case_id_grouping():
    payload = {
        "freeze_record": {"frozen": True, "depth": 1, "policy_id": "alias"},
        "aggregation": "micro",
        "development": {
            "profiles": [{"profile_id": "p1", "case_id": "case-a", "relevant": ["A", "B"], "ranked": ["B", "A"]}],
        },
        "heldout": {
            "profiles": [{"id": "p2", "case_id": "case-b", "relevant": ["A"], "ranked": ["Z"]}],
        },
    }
    result = evaluate(payload)
    assert result["status"] == "ok"
    assert result["metric"]["development_recall"]["numerator"] == 1
    assert result["metric"]["development_recall"]["denominator"] == 2
    assert result["metric"]["held_out_recall"]["value"] == 0.0
    assert result["metric"]["independent_case_counts"] == {"development": 1, "held_out": 1}
    assert result["provenance"]["partition_sources"]["held_out"] == "heldout"


@pytest.mark.parametrize("status", ["ok", "gap", "undefined", "failed"])
def test_status_vocabulary_is_closed(status):
    assert status in {"ok", "gap", "undefined", "failed"}
