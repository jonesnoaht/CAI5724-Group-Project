"""Fixture tests for concept 24 clarification-queue review utility.

These rows are arithmetic fixtures. They are not authored clinical labels
and they are not measured visit results. The review-cost weight is supplied
in the fixture or omitted on purpose. No test invents one for the module.
"""

import ast
import builtins
import sqlite3
from pathlib import Path

from eval_checks.c24_clarification_review_utility import CONCEPT_ID, evaluate


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "eval_checks"
    / "c24_clarification_review_utility.py"
)

CRITERIA = [
    {"criterion_id": "age", "status": "uncertain"},
    {"criterion_id": "ecog", "status": "met"},
    {"criterion_id": "biomarker", "status": "uncertain"},
    {"criterion_id": "stage", "status": "not_met"},
]


def payload(**extra):
    body = {
        "profile_id": "CTH-01",
        "trial_id": "NCT00000001",
        "criteria": [dict(item) for item in CRITERIA],
        "clarification_needed": ["age", "stage"],
        "review_cost_weight": 2,
    }
    body.update(extra)
    return body


def _codes(result):
    return [item["code"] for item in result["gaps"]]


def _assert_contract(result):
    assert set(result) == {
        "concept_id",
        "status",
        "metric",
        "parameters",
        "provenance",
        "gaps",
    }
    assert result["concept_id"] == CONCEPT_ID == "c24"
    assert result["status"] in {"ok", "gap", "undefined", "failed"}
    assert result["parameters"]["weight_policy"] == "explicit_only_no_default"
    assert result["parameters"]["needed_clarification_unit"] == 1
    assert "default_review_cost_weight" not in result["parameters"]
    assert result["provenance"]["did_not_invent_review_cost_weight"] is True
    assert result["provenance"]["file_writes"] == 0
    assert result["provenance"]["import_time_scans"] == 0
    assert result["provenance"]["model_calls"] == 0
    assert result["provenance"]["live_store"] == "not_accessed"
    assert result["provenance"]["candidates_synthesized"] is False


def _assert_no_invented_utility(result):
    metric = result["metric"]
    assert metric["defined"] is False
    assert metric["queue_minus_all"] is None
    assert metric["weighted_utility"] == {"queue": None, "all": None}
    assert result["parameters"]["review_cost_weight"] is None
    assert result["parameters"]["review_cost_weight_source"] == "absent"


def test_module_has_no_import_time_work_or_default_weight():
    source = MODULE_PATH.read_text()
    tree = ast.parse(source)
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
    assigned = {
        target.id
        for node in tree.body
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    assert "REVIEW_COST_WEIGHT" not in assigned
    assert "DEFAULT_REVIEW_COST_WEIGHT" not in assigned
    assert "review_cost_weight =" not in source


def test_queue_beats_reviewing_every_criterion_when_unnecessary_reviews_are_costly():
    result = evaluate(payload())

    _assert_contract(result)
    assert result["status"] == "ok"
    assert result["gaps"] == []
    assert result["metric"]["defined"] is True
    assert result["metric"]["useful"] == {"queue": 1, "all": 2}
    assert result["metric"]["unnecessary"] == {"queue": 1, "all": 2}
    assert result["metric"]["weighted_utility"] == {"queue": -1, "all": -2}
    assert result["metric"]["queue_minus_all"] == 1
    assert type(result["metric"]["queue_minus_all"]) is int
    assert result["parameters"]["review_cost_weight"] == 2
    assert result["parameters"]["review_cost_weight_source"] == "explicit"
    assert result["provenance"]["queue_ids"] == ["age", "biomarker"]
    assert result["provenance"]["all_ids"] == ["age", "ecog", "biomarker", "stage"]
    assert result["provenance"]["needed_ids"] == ["age", "stage"]
    assert result["provenance"]["profile_id"] == "CTH-01"
    assert result["provenance"]["trial_id"] == "NCT00000001"


def test_cheap_explicit_weight_favors_reviewing_every_criterion():
    result = evaluate(payload(review_cost_weight=0.5))

    assert result["status"] == "ok"
    assert result["metric"]["useful"] == {"queue": 1, "all": 2}
    assert result["metric"]["unnecessary"] == {"queue": 1, "all": 2}
    assert result["metric"]["weighted_utility"] == {"queue": 0.5, "all": 1.0}
    assert result["metric"]["queue_minus_all"] == -0.5
    assert result["status"] != "failed"


def test_zero_weight_is_used_and_negative_weight_is_not_replaced():
    zero = evaluate(payload(review_cost_weight=0))
    assert zero["status"] == "ok"
    assert zero["parameters"]["review_cost_weight"] == 0
    assert zero["metric"]["weighted_utility"] == {"queue": 1, "all": 2}
    assert zero["metric"]["queue_minus_all"] == -1

    negative = evaluate(payload(review_cost_weight=-1))
    assert negative["status"] == "ok"
    assert negative["parameters"]["review_cost_weight"] == -1
    assert negative["metric"]["weighted_utility"] == {"queue": 2, "all": 4}
    assert negative["metric"]["queue_minus_all"] == -2


def test_absent_weight_is_a_gap_and_does_not_score_with_the_unit():
    for inputs in (
        payload(review_cost_weight=None),
        {key: value for key, value in payload().items() if key != "review_cost_weight"},
        None and payload(),
    ):
        if inputs is None:
            continue
        result = evaluate(inputs)
        _assert_contract(result)
        assert result["status"] == "gap"
        assert "missing_review_cost_weight" in _codes(result)
        _assert_no_invented_utility(result)
        assert result["metric"]["useful"] == {"queue": 1, "all": 2}
        assert result["metric"]["unnecessary"] == {"queue": 1, "all": 2}
        assert result["metric"]["queue_minus_all"] != 0
        assert result["metric"]["weighted_utility"]["queue"] != 0


def test_none_inputs_and_missing_references_do_not_invent_a_weight():
    missing = evaluate(None)
    assert missing["status"] == "failed"
    _assert_no_invented_utility(missing)

    unlabeled = evaluate({key: value for key, value in payload().items() if key != "clarification_needed"})
    assert unlabeled["status"] == "gap"
    assert "missing_authored_labels" in _codes(unlabeled)
    assert unlabeled["metric"]["queue_minus_all"] is None

    no_pair = evaluate({
        "criteria": CRITERIA,
        "clarification_needed": ["age"],
        "review_cost_weight": 2,
    })
    assert no_pair["status"] == "gap"
    assert "missing_selected_pair" in _codes(no_pair)

    no_criteria = evaluate({
        "profile_id": "CTH-01",
        "trial_id": "NCT00000001",
        "clarification_needed": ["age"],
        "review_cost_weight": 2,
    })
    assert no_criteria["status"] == "gap"
    assert "missing_criteria" in _codes(no_criteria)
    assert no_criteria["metric"]["queue_minus_all"] is None


def test_bare_ids_without_flags_do_not_invent_a_queue():
    result = evaluate(payload(criteria=["age", "ecog", "biomarker", "stage"]))
    assert result["status"] == "gap"
    assert "missing_clarification_queue" in _codes(result)
    assert result["metric"]["queue_minus_all"] is None

    explicit = evaluate(payload(
        criteria=["age", "ecog", "biomarker", "stage"],
        uncertain_flags=["age", "biomarker"],
    ))
    assert explicit["status"] == "ok"
    assert explicit["provenance"]["queue_ids"] == ["age", "biomarker"]
    assert explicit["metric"]["queue_minus_all"] == 1


def test_empty_criterion_list_is_undefined_when_the_weight_is_supplied():
    result = evaluate(payload(criteria=[], clarification_needed=[]))
    _assert_contract(result)
    assert result["status"] == "undefined"
    assert result["gaps"] == []
    assert result["metric"]["defined"] is False
    assert result["metric"]["queue_minus_all"] is None
    assert result["parameters"]["review_cost_weight"] == 2
    assert "no criteria" in result["parameters"]["undefined_reason"]


def test_empty_needed_set_is_defined_and_charges_every_review():
    result = evaluate(payload(clarification_needed=[]))
    assert result["status"] == "ok"
    assert result["metric"]["useful"] == {"queue": 0, "all": 0}
    assert result["metric"]["unnecessary"] == {"queue": 2, "all": 4}
    assert result["metric"]["weighted_utility"] == {"queue": -4, "all": -8}
    assert result["metric"]["queue_minus_all"] == 4


def test_no_uncertain_flags_is_an_empty_queue_not_a_missing_queue():
    criteria = [
        {"criterion_id": "age", "status": "met"},
        {"criterion_id": "stage", "status": "not_met"},
    ]
    result = evaluate(payload(criteria=criteria, clarification_needed=["stage"]))
    assert result["status"] == "ok"
    assert result["provenance"]["queue_ids"] == []
    assert result["metric"]["useful"] == {"queue": 0, "all": 1}
    assert result["metric"]["unnecessary"] == {"queue": 0, "all": 1}
    assert result["metric"]["weighted_utility"] == {"queue": 0, "all": -1}
    assert result["metric"]["queue_minus_all"] == 1


def test_outside_queue_or_label_is_a_gap_and_is_not_added():
    queued = evaluate(payload(uncertain_flags=["age", "biomarker", "invented"]))
    assert queued["status"] == "gap"
    assert "queue_outside_pair" in _codes(queued)
    assert queued["provenance"]["candidates_synthesized"] is False
    assert "invented" not in queued["provenance"].get("all_ids", [])

    labeled = evaluate(payload(clarification_needed=["age", "stage", "invented"]))
    assert labeled["status"] == "gap"
    assert "label_outside_pair" in _codes(labeled)
    assert labeled["metric"]["queue_minus_all"] is None


def test_bool_records_must_cover_every_criterion():
    partial = evaluate(payload(clarification_needed=[
        {"criterion_id": "age", "clarification_needed": True},
    ]))
    assert partial["status"] == "gap"
    assert "missing_authored_labels" in _codes(partial)
    assert partial["metric"]["queue_minus_all"] is None

    covered = evaluate(payload(clarification_needed=[
        {"criterion_id": "age", "clarification_needed": True, "authored": True},
        {"criterion_id": "ecog", "clarification_needed": False, "authored": True},
        {"criterion_id": "biomarker", "clarification_needed": False},
        {"criterion_id": "stage", "clarification_needed": True},
        {"criterion_id": "ignored", "clarification_needed": True, "authored": False},
    ]))
    assert covered["status"] == "ok"
    assert covered["provenance"]["needed_ids"] == ["age", "stage"]
    assert covered["metric"]["queue_minus_all"] == 1


def test_malformed_weight_and_payloads_fail_without_substitution():
    bad_weight = evaluate(payload(review_cost_weight="2"))
    assert bad_weight["status"] == "failed"
    assert "invalid_review_cost_weight" in _codes(bad_weight)
    _assert_no_invented_utility(bad_weight)

    boolean = evaluate(payload(review_cost_weight=True))
    assert boolean["status"] == "failed"
    assert boolean["metric"]["queue_minus_all"] is None

    nan = evaluate(payload(review_cost_weight=float("nan")))
    assert nan["status"] == "failed"

    infinite = evaluate(payload(review_cost_weight=float("inf")))
    assert infinite["status"] == "failed"

    not_a_mapping = evaluate(["CTH-01", "NCT00000001"])
    assert not_a_mapping["status"] == "failed"
    assert not_a_mapping["metric"]["weighted_utility"]["queue"] is None


def test_more_than_one_pair_is_not_selected():
    result = evaluate({
        "pairs": [
            {"profile_id": "CTH-01", "trial_id": "NCT00000001"},
            {"profile_id": "CTH-02", "trial_id": "NCT00000002"},
        ],
        "criteria": CRITERIA,
        "clarification_needed": ["age"],
        "review_cost_weight": 2,
    })
    assert result["status"] == "failed"
    assert "ambiguous_pair" in _codes(result)
    assert result["metric"]["queue_minus_all"] is None
    assert result["parameters"]["profile_id"] is None


def test_answer_key_shape_and_explicit_queue_must_match_flags():
    criteria = [
        {"criterion": "Age 18 or older", "status": "uncertain"},
        {"criterion": "ECOG 0-1", "status": "met"},
        {"criterion": "FGFR2 fusion", "status": "uncertain"},
    ]
    result = evaluate({
        "profile_id": "CTH-15",
        "nct_id": "NCT05727176",
        "criteria": criteria,
        "clarification_needed": ["Age 18 or older"],
        "review_cost": 3,
    })
    assert result["status"] == "ok"
    assert result["parameters"]["trial_id"] == "NCT05727176"
    assert result["parameters"]["review_cost_weight"] == 3
    assert result["metric"]["useful"] == {"queue": 1, "all": 1}
    assert result["metric"]["unnecessary"] == {"queue": 1, "all": 2}
    assert result["metric"]["weighted_utility"] == {"queue": -2, "all": -5}
    assert result["metric"]["queue_minus_all"] == 3

    disagree = evaluate(payload(clarification_queue=["age"]))
    assert disagree["status"] == "failed"
    assert "queue_flag_disagreement" in _codes(disagree)


def test_inputs_are_not_mutated_and_store_is_not_opened(monkeypatch):
    inputs = payload()
    snapshot = {
        "profile_id": inputs["profile_id"],
        "trial_id": inputs["trial_id"],
        "criteria": [dict(item) for item in inputs["criteria"]],
        "clarification_needed": list(inputs["clarification_needed"]),
        "review_cost_weight": inputs["review_cost_weight"],
    }

    def refuse(*_args, **_kwargs):
        raise AssertionError("file or store was opened")

    monkeypatch.setattr(sqlite3, "connect", refuse)
    monkeypatch.setattr(builtins, "open", refuse)
    result = evaluate(inputs)

    assert result["status"] == "ok"
    assert inputs == snapshot
    result["provenance"]["queue_ids"].append("extra")
    assert inputs == snapshot
    assert result["provenance"]["mutates_inputs"] is False


def test_contract_keys_on_every_status():
    samples = [
        evaluate(payload()),
        evaluate({key: value for key, value in payload().items() if key != "review_cost_weight"}),
        evaluate(payload(criteria=[], clarification_needed=[])),
        evaluate(["not", "a", "mapping"]),
    ]
    assert [item["status"] for item in samples] == ["ok", "gap", "undefined", "failed"]
    for item in samples:
        _assert_contract(item)
