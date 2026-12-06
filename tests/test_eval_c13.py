"""Small fixtures for concept 13 frozen-policy held-out recall.

These rows are arithmetic fixtures. They are not authored clinical references
and they are not measured corpus results.
"""

import builtins
import json

import pytest

from eval_checks.c13_frozen_policy_recall import evaluate, select_review_depth


def _profile(profile_id, group_id, ranked, relevant, reference_id):
    return {
        "profile_id": profile_id,
        "group_id": group_id,
        "ranked": list(ranked),
        "relevant": list(relevant),
        "reference_id": reference_id,
    }


def _partition(partition_id, profiles):
    return {"partition_id": partition_id, "profiles": profiles}


def _freeze(depth, **extra):
    record = {
        "policy_id": "freeze-fixture-1",
        "review_depth": depth,
        "frozen": True,
        "freeze_precedes_heldout": True,
        "candidate_depths": [1, 5],
    }
    record.update(extra)
    return record


def _inputs(dev_profiles, held_profiles, depth, **extra):
    payload = {
        "snapshot_id": "fixture-snapshot",
        "model_identity": "nomic-embed-text-v1.5",
        "vector_identity": "fixture-vector",
        "aggregation": "micro",
        "development": _partition("part-dev", dev_profiles),
        "held_out": _partition("part-hold", held_profiles),
        "frozen_policy": _freeze(depth),
    }
    payload.update(extra)
    return payload


def _codes(result):
    return [item["code"] for item in result["gaps"]]


def _tie_development():
    return [
        _profile(
            "dev-profile",
            "group-dev",
            ["A", "B", "C", "D", "E", "F"],
            ["A"],
            "ref-dev",
        )
    ]


def _strict_development():
    return [
        _profile(
            "dev-profile",
            "group-dev",
            ["B", "C", "A", "D", "E", "F"],
            ["A"],
            "ref-dev",
        )
    ]


def _held_out_depth_contrast():
    return [
        _profile(
            "hold-profile",
            "group-hold",
            ["X", "Y", "HELD-ONLY", "B", "C"],
            ["HELD-ONLY"],
            "ref-hold",
        )
    ]


def test_select_review_depth_uses_only_development_and_breaks_ties_smaller():
    tie = select_review_depth(
        [{"ranked": ["A", "B", "C", "D", "E"], "relevant": ["A"]}]
    )
    strict = select_review_depth(
        [{"ranked": ["B", "C", "A", "D", "E"], "relevant": ["A"]}]
    )
    empty = select_review_depth([{"ranked": ["A", "B", "C", "D", "E"], "relevant": []}])

    assert tie["selected_depth"] == 1
    assert tie["tie_break_applied"] is True
    assert tie["held_out_labels_used"] is False
    assert tie["candidate_depths"] == [1, 5]
    assert strict["selected_depth"] == 5
    assert strict["tie_break_applied"] is False
    assert empty["selected_depth"] is None
    assert empty["defined"] is False
    with pytest.raises(TypeError):
        select_review_depth(
            [{"ranked": ["A"], "relevant": ["A"]}],
            held_out=[{"ranked": ["HELD-ONLY"], "relevant": ["HELD-ONLY"]}],
        )


def test_held_out_recall_follows_development_selection_not_held_out_labels():
    first = _inputs(_tie_development(), _held_out_depth_contrast(), 1)
    second = _inputs(_tie_development(), _held_out_depth_contrast(), 1)
    second["held_out"]["profiles"][0]["relevant"] = ["X"]

    selected = evaluate(first)
    relabeled = evaluate(second)

    assert selected["concept_id"] == "c13"
    assert selected["status"] == "ok"
    assert set(selected) == {
        "concept_id",
        "status",
        "metric",
        "parameters",
        "provenance",
        "gaps",
    }
    assert selected["gaps"] == []
    assert selected["metric"]["name"] == "held_out_relevant_study_recall"
    assert selected["metric"]["selected_depth"] == 1
    assert selected["metric"]["numerator"] == 0
    assert selected["metric"]["denominator"] == 1
    assert selected["metric"]["fraction"] == "0/1"
    assert selected["metric"]["value"] == 0.0
    assert selected["metric"]["defined"] is True
    assert selected["parameters"]["candidate_depths"] == [1, 5]
    assert selected["parameters"]["tie_break"] == "smaller_depth"
    assert selected["parameters"]["aggregation"] == "micro"
    assert selected["metric"]["partition_ids"] == {
        "development": "part-dev",
        "held_out": "part-hold",
    }
    assert selected["metric"]["reference_ids"] == ["ref-dev", "ref-hold"]
    assert selected["metric"]["independent_group_counts"] == {
        "development": 1,
        "held_out": 1,
    }
    assert selected["provenance"]["partition_ids"] == selected["metric"]["partition_ids"]
    assert selected["provenance"]["reference_ids"] == ["ref-dev", "ref-hold"]
    assert selected["provenance"]["independent_group_counts"] == {
        "development": 1,
        "held_out": 1,
    }
    assert selected["provenance"]["frozen_policy_accepted"] is True
    assert selected["provenance"]["held_out_labels_used_for_selection"] is False
    assert selected["provenance"]["model_calls"] == 0
    assert selected["provenance"]["file_writes"] == 0
    assert selected["provenance"]["snapshot_id"] == "fixture-snapshot"
    evidence = json.dumps(selected["metric"]["selection_evidence"])
    assert "HELD-ONLY" not in evidence
    assert selected["metric"]["selection_evidence"]["selected_depth"] == 1
    assert selected["metric"]["selection_evidence"]["tie_break_applied"] is True
    assert relabeled["metric"]["selection_evidence"] == selected["metric"]["selection_evidence"]
    assert relabeled["metric"]["selected_depth"] == 1
    assert relabeled["metric"]["numerator"] == 1


def test_accepts_existing_frozen_policy_when_it_matches_development_selection():
    held = [
        _profile(
            "hold-profile",
            "group-hold",
            ["A", "B"],
            ["A", "Z"],
            "ref-hold",
        )
    ]
    result = evaluate(_inputs(_strict_development(), held, 5))

    assert result["status"] == "ok"
    assert result["metric"]["selected_depth"] == 5
    assert result["metric"]["numerator"] == 1
    assert result["metric"]["denominator"] == 2
    assert result["metric"]["fraction"] == "1/2"
    assert result["metric"]["selection_evidence"]["tie_break_applied"] is False
    assert result["metric"]["per_profile_denominators"]["held_out"][0]["inspected_count"] == 2
    assert result["provenance"]["frozen_policy_accepted"] is True
    assert "Z" not in json.dumps(result["metric"]["selection_evidence"])


def test_freeze_alias_is_accepted():
    payload = _inputs(_strict_development(), _held_out_depth_contrast(), 5)
    payload["freeze"] = payload.pop("frozen_policy")

    result = evaluate(payload)

    assert result["status"] == "ok"
    assert result["metric"]["selected_depth"] == 5
    assert result["provenance"]["frozen_policy_id"] == "freeze-fixture-1"


def test_smaller_depth_is_required_when_development_recalls_tie():
    result = evaluate(
        _inputs(_tie_development(), _held_out_depth_contrast(), 5)
    )

    assert result["status"] == "failed"
    assert "freeze_depth_mismatch" in _codes(result)
    assert result["metric"]["numerator"] is None
    assert result["metric"]["denominator"] is None
    assert result["metric"]["value"] is None
    assert result["provenance"]["frozen_policy_accepted"] is False
    assert result["metric"]["selection_evidence"]["selected_depth"] == 1
    assert "HELD-ONLY" not in json.dumps(result["metric"]["selection_evidence"])


def test_missing_freeze_blocks_held_out_scoring():
    payload = _inputs(_tie_development(), _held_out_depth_contrast(), 1)
    del payload["frozen_policy"]
    payload["held_out"]["profiles"][0]["relevant"] = _LabelTrap()

    result = evaluate(payload)

    assert result["status"] == "gap"
    assert "absent_frozen_policy" in _codes(result)
    assert result["metric"]["numerator"] is None
    assert result["metric"]["value"] is None
    assert result["parameters"]["candidate_depths"] == [1, 5]
    assert result["provenance"]["frozen_policy_accepted"] is False


def test_freeze_that_does_not_precede_scoring_is_a_gap():
    payload = _inputs(
        _tie_development(),
        _held_out_depth_contrast(),
        1,
    )
    payload["frozen_policy"]["freeze_precedes_heldout"] = False
    payload["held_out"]["profiles"][0]["relevant"] = _LabelTrap()

    result = evaluate(payload)

    assert result["status"] == "gap"
    assert "freeze_does_not_precede" in _codes(result)
    assert result["metric"]["numerator"] is None


def test_missing_partition_reference_or_identity_blocks_scoring():
    missing_partition = _inputs(_tie_development(), _held_out_depth_contrast(), 1)
    del missing_partition["held_out"]
    assert evaluate(missing_partition)["status"] == "gap"
    assert "absent_partition" in _codes(evaluate(missing_partition))

    missing_id = _inputs(_tie_development(), _held_out_depth_contrast(), 1)
    del missing_id["development"]["partition_id"]
    assert "absent_partition_id" in _codes(evaluate(missing_id))

    missing_reference = _inputs(_tie_development(), _held_out_depth_contrast(), 1)
    del missing_reference["held_out"]["profiles"][0]["relevant"]
    del missing_reference["held_out"]["profiles"][0]["reference_id"]
    blocked = evaluate(missing_reference)
    assert blocked["status"] == "gap"
    assert "absent_reference" in _codes(blocked)
    assert blocked["metric"]["numerator"] is None

    missing_identity = _inputs(_tie_development(), _held_out_depth_contrast(), 1)
    del missing_identity["held_out"]["profiles"][0]["reference_id"]
    assert "absent_reference_identity" in _codes(evaluate(missing_identity))


def test_shared_group_is_an_invalid_partition():
    held = _held_out_depth_contrast()
    held[0]["group_id"] = "group-dev"
    result = evaluate(_inputs(_tie_development(), held, 1))

    assert result["status"] == "gap"
    assert "partition_overlap" in _codes(result)
    assert result["metric"]["numerator"] is None


def test_zero_held_out_denominator_is_undefined():
    held = [
        _profile("hold-profile", "group-hold", ["A", "B", "C", "D", "E"], [], "ref-empty")
    ]
    result = evaluate(_inputs(_tie_development(), held, 1))

    assert result["status"] == "undefined"
    assert result["gaps"] == []
    assert result["metric"]["numerator"] == 0
    assert result["metric"]["denominator"] == 0
    assert result["metric"]["value"] is None
    assert result["metric"]["defined"] is False
    assert result["metric"]["selected_depth"] == 1
    assert result["metric"]["reference_ids"] == ["ref-dev", "ref-empty"]
    assert result["metric"]["partition_ids"]["held_out"] == "part-hold"


def test_zero_development_denominator_does_not_score_held_out():
    dev = [
        _profile("dev-profile", "group-dev", ["A", "B", "C", "D", "E"], [], "ref-dev")
    ]
    payload = _inputs(dev, _held_out_depth_contrast(), 1)
    payload["held_out"]["profiles"][0]["relevant"] = _LabelTrap()

    result = evaluate(payload)

    assert result["status"] == "undefined"
    assert result["metric"]["numerator"] is None
    assert result["metric"]["selected_depth"] is None
    assert result["provenance"]["held_out_scored"] is False


def test_consumed_held_out_labels_fail_closed():
    payload = _inputs(_tie_development(), _held_out_depth_contrast(), 1)
    payload["frozen_policy"]["consumed_held_out_labels"] = True
    payload["held_out"]["profiles"][0]["relevant"] = _LabelTrap()

    result = evaluate(payload)

    assert result["status"] == "failed"
    assert "held_out_labels_consumed" in _codes(result)
    assert result["metric"]["numerator"] is None
    assert result["provenance"]["frozen_policy_accepted"] is False


def test_short_ranking_does_not_synthesize_candidates():
    held = [
        _profile("hold-profile", "group-hold", ["A", "A", "B"], ["A", "B"], "ref-hold")
    ]
    result = evaluate(_inputs(_strict_development(), held, 5))

    row = result["metric"]["per_profile_denominators"]["held_out"][0]
    assert result["status"] == "ok"
    assert row["inspected_count"] == 2
    assert row["reviewed"] == ["A", "B"]
    assert row["numerator"] == 2
    assert row["denominator"] == 2
    assert len(row["reviewed"]) < 5


def test_independent_group_count_collapses_variants():
    dev = [
        _profile("dev-a", "group-dev", ["A", "B", "C", "D", "E"], ["A"], "ref-dev-a"),
        _profile("dev-b", "group-dev", ["A", "B", "C", "D", "E"], ["A"], "ref-dev-b"),
    ]
    held = [
        _profile("hold-a", "group-hold", ["A"], ["A"], "ref-hold-a"),
        _profile("hold-b", "group-hold-2", ["A"], ["A"], "ref-hold-b"),
    ]
    result = evaluate(_inputs(dev, held, 1))

    assert result["status"] == "ok"
    assert result["metric"]["independent_group_counts"] == {
        "development": 1,
        "held_out": 2,
    }
    assert result["metric"]["profile_counts"] == {"development": 2, "held_out": 2}
    assert result["metric"]["numerator"] == 2
    assert result["metric"]["denominator"] == 2


def test_declared_macro_aggregation_is_recorded_before_scoring():
    dev = [
        _profile("dev-a", "g1", ["A", "B", "C", "D", "E"], ["A"], "ref-1"),
        _profile("dev-b", "g2", ["A", "B", "C", "D", "E"], ["A"], "ref-2"),
    ]
    held = [
        _profile("hold-a", "h1", ["A", "B"], ["A"], "ref-h1"),
        _profile("hold-b", "h2", ["B", "C"], ["A", "Z"], "ref-h2"),
    ]
    result = evaluate(_inputs(dev, held, 1, aggregation="macro"))

    assert result["status"] == "ok"
    assert result["parameters"]["aggregation"] == "macro"
    assert result["parameters"]["aggregation_source"] == "declared"
    assert result["metric"]["selected_depth"] == 1
    # Macro mean of 1/1 and 0/2. Micro would have been 1/3.
    assert result["metric"]["numerator"] == 1
    assert result["metric"]["denominator"] == 2


def test_malformed_inputs_fail_and_costly_work_is_refused():
    failed = evaluate(["not", "a", "mapping"])
    assert failed["status"] == "failed"
    assert failed["concept_id"] == "c13"
    assert failed["metric"]["numerator"] is None
    assert failed["parameters"]["candidate_depths"] == [1, 5]

    payload = _inputs(_tie_development(), _held_out_depth_contrast(), 1)
    payload["scan_store"] = True
    payload["held_out"]["profiles"][0]["relevant"] = _LabelTrap()
    refused = evaluate(payload)
    assert refused["status"] == "gap"
    assert "costly_operation_refused" in _codes(refused)
    assert refused["metric"]["numerator"] is None


def test_inputs_are_not_mutated_and_no_files_are_opened(monkeypatch):
    payload = _inputs(_strict_development(), _held_out_depth_contrast(), 5)
    snapshot = json.loads(json.dumps(payload))

    def refuse_open(*_args, **_kwargs):
        raise AssertionError("file opened")

    monkeypatch.setattr(builtins, "open", refuse_open)
    result = evaluate(payload)

    assert result["status"] == "ok"
    assert payload == snapshot
    assert result["provenance"]["file_writes"] == 0
    assert result["provenance"]["import_time_scans"] == 0


class _LabelTrap(list):
    """Held-out relevance labels. Any read is selection or blocked scoring."""

    def __iter__(self):
        raise AssertionError("held-out labels consumed")

    def __len__(self):
        raise AssertionError("held-out labels consumed")

    def __contains__(self, item):
        raise AssertionError("held-out labels consumed")

    def __getitem__(self, item):
        raise AssertionError("held-out labels consumed")
