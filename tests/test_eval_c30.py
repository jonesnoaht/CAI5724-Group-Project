"""Fixture checks for concept 30 numeric representation boundaries."""

import sqlite3
from decimal import Decimal

import pytest

from eval_checks.c30_numeric_representation_boundaries import CONCEPT_ID, evaluate


@pytest.fixture
def conversion_policy():
    return {
        "age": ["int", "ascii_digit_string", "integral_float"],
        "radius": ["int", "digit_string", "integral_float", "integral_decimal"],
    }


@pytest.fixture
def authored_boundary_cases():
    return [
        {
            "id": "age-min-50",
            "field": "age",
            "authored": True,
            "boundary": 50,
            "authored_outcome": "met",
        },
        {
            "id": "age-max-18",
            "field": "age_years",
            "authored": True,
            "boundary": "18",
            "authored_outcome": "not_met",
        },
        {
            "id": "radius-25",
            "field": "search_radius_miles",
            "authored": True,
            "boundary": 25,
            "authored_outcome": "within",
        },
    ]


@pytest.fixture
def stable_outcomes():
    return {
        "age-min-50": {
            "int": {"outcome": "met", "value": 50},
            "ascii_digit_string": {"outcome": "met", "value": "050"},
            "integral_float": {"outcome": "met", "value": 50.0},
        },
        "age-max-18": {
            "int": {"outcome": "not_met", "value": 18},
            "ascii_digit_string": {"outcome": "not_met", "value": "18"},
            "integral_float": {"outcome": "NOT_MET", "value": 18.0},
        },
        "radius-25": {
            "int": {"outcome": "within", "value": 25},
            "digit_string": {"outcome": "within", "value": "25"},
            "integral_float": {"outcome": "within", "value": 25.0},
            "integral_decimal": {"outcome": "within", "value": Decimal("25")},
        },
    }


def test_equivalent_representations_do_not_change_outcomes(
    authored_boundary_cases, conversion_policy, stable_outcomes
):
    result = evaluate(
        {
            "boundary_cases": authored_boundary_cases,
            "conversion_policy": conversion_policy,
            "outcomes": stable_outcomes,
        }
    )

    assert result["concept_id"] == CONCEPT_ID == "c30"
    assert result["status"] == "ok"
    assert result["metric"] == 0
    assert result["gaps"] == []
    assert result["parameters"]["changed_case_ids"] == []
    assert result["parameters"]["n_authored_cases"] == 3
    assert result["parameters"]["does_not_broaden_live_acceptance"] is True
    assert result["parameters"]["live_matching_path"] == "unchanged"
    assert result["provenance"]["live_store"] == "not_accessed"
    assert result["provenance"]["live_matching_path"] == "not_modified"
    assert result["provenance"]["file_writes"] is False
    assert result["provenance"]["model_calls"] is False
    assert "int" in result["parameters"]["live_permitted"]["age"]
    assert "integral_decimal" not in result["parameters"]["live_permitted"]["age"]


def test_changed_matching_outcome_is_counted(
    authored_boundary_cases, conversion_policy, stable_outcomes
):
    outcomes = {key: dict(value) for key, value in stable_outcomes.items()}
    outcomes["age-min-50"] = dict(outcomes["age-min-50"])
    outcomes["age-min-50"]["ascii_digit_string"] = {
        "outcome": "not_met",
        "value": "50",
    }
    outcomes["radius-25"] = dict(outcomes["radius-25"])
    outcomes["radius-25"]["integral_float"] = {"outcome": "outside", "value": 25.0}

    result = evaluate(
        {
            "boundary_cases": authored_boundary_cases,
            "conversion_policy": conversion_policy,
            "matching_outcomes": outcomes,
        }
    )

    assert result["status"] == "failed"
    assert result["metric"] == 2
    assert result["gaps"] == []
    assert result["parameters"]["changed_case_ids"] == ["age-min-50", "radius-25"]
    assert "age-max-18" in result["parameters"]["stable_case_ids"]


def test_missing_authored_cases_or_policy_are_gaps(conversion_policy):
    for inputs in (
        None,
        {},
        {"conversion_policy": conversion_policy},
        {"boundary_cases": None, "conversion_policy": conversion_policy},
        {"boundary_cases": [], "policy": conversion_policy},
    ):
        result = evaluate(inputs)
        assert result["status"] == "gap"
        assert result["metric"] is None
        assert "missing authored boundary cases" in result["gaps"]

    only_cases = evaluate(
        {
            "authored_boundary_cases": [
                {
                    "id": "age-min-50",
                    "field": "age",
                    "boundary": 50,
                    "authored_outcome": "met",
                }
            ]
        }
    )
    assert only_cases["status"] == "gap"
    assert only_cases["gaps"] == ["missing conversion policy"]

    empty_policy = evaluate(
        {
            "boundary_cases": [
                {
                    "id": "age-min-50",
                    "field": "age",
                    "boundary": 50,
                    "authored_outcome": "met",
                }
            ],
            "conversion_policy": {"permitted": []},
        }
    )
    assert empty_policy["status"] == "gap"
    assert empty_policy["gaps"] == ["missing conversion policy"]


def test_unauthored_cases_do_not_satisfy_the_authored_requirement(conversion_policy):
    result = evaluate(
        {
            "boundary_cases": [
                {
                    "id": "typed-default",
                    "field": "age",
                    "authored": False,
                    "boundary": 62,
                    "authored_outcome": "met",
                }
            ],
            "conversion_policy": conversion_policy,
            "outcomes": {"typed-default": {"int": "met"}},
        }
    )
    assert result["status"] == "gap"
    assert result["gaps"] == ["missing authored boundary cases"]


def test_policy_that_broadens_live_acceptance_is_not_applied(
    authored_boundary_cases, stable_outcomes
):
    result = evaluate(
        {
            "boundary_cases": authored_boundary_cases,
            "conversion_policy": {
                "age": ["int", "scientific"],
                "radius": ["int"],
            },
            "outcomes": stable_outcomes,
        }
    )
    assert result["status"] == "failed"
    assert result["metric"] is None
    assert result["parameters"]["broadens_live_acceptance"] is True
    assert "scientific" in result["parameters"]["reason"]
    assert "changed_case_ids" not in result["parameters"]

    age_decimal = evaluate(
        {
            "boundary_cases": [
                {
                    "id": "age-min-50",
                    "field": "age",
                    "boundary": 50,
                    "authored_outcome": "met",
                }
            ],
            "conversion_policy": ["int", "integral_decimal"],
            "outcomes": [
                {
                    "case_id": "age-min-50",
                    "representation": "int",
                    "outcome": "not_met",
                    "value": 50,
                }
            ],
        }
    )
    assert age_decimal["status"] == "failed"
    assert age_decimal["metric"] is None
    assert age_decimal["parameters"]["broadens_live_acceptance"] is True


def test_non_equivalent_values_are_not_counted_as_changes(conversion_policy):
    result = evaluate(
        {
            "cases": [
                {
                    "id": "radius-25",
                    "field": "radius",
                    "boundary": 25,
                    "authored_outcome": "within",
                }
            ],
            "policy": conversion_policy,
            "outcomes": [
                {
                    "case_id": "radius-25",
                    "representation": "int",
                    "value": 25,
                    "outcome": "within",
                },
                {
                    "case_id": "radius-25",
                    "representation": "integral_float",
                    "value": 25.9,
                    "outcome": "outside",
                },
                {
                    "case_id": "radius-25",
                    "representation": "ascii_digit_string",
                    "value": "25",
                    "outcome": "within",
                },
                {
                    "case_id": "radius-25",
                    "representation": "integral_decimal",
                    "value": Decimal("25.0"),
                    "outcome": "within",
                },
                {
                    "case_id": "radius-25",
                    "representation": "bool",
                    "value": True,
                    "outcome": "outside",
                },
            ],
        }
    )
    assert result["status"] == "undefined"
    assert result["metric"] is None
    reasons = {
        item["representation"]: item["reason"]
        for item in result["parameters"]["excluded_representations"]
    }
    assert reasons["integral_float"] == "not_equivalent"
    assert reasons["bool"] == "not_permitted_by_policy"


def test_missing_outcomes_are_undefined(authored_boundary_cases, conversion_policy):
    result = evaluate(
        {
            "boundary_cases": authored_boundary_cases,
            "conversion_policy": conversion_policy,
        }
    )
    assert result["status"] == "undefined"
    assert result["metric"] is None
    assert result["gaps"] == []
    assert result["parameters"]["incomplete_cases"]


def test_malformed_inputs_fail(conversion_policy):
    assert evaluate(["not", "a", "mapping"])["status"] == "failed"
    assert evaluate({"boundary_cases": "age", "conversion_policy": conversion_policy})[
        "status"
    ] == "failed"
    assert evaluate(
        {
            "boundary_cases": [
                {"id": "age-min-50", "field": "age", "boundary": "50.0"}
            ],
            "conversion_policy": conversion_policy,
        }
    )["status"] == "failed"
    assert evaluate(
        {
            "boundary_cases": [
                {
                    "id": "age-min-50",
                    "field": "age",
                    "boundary": True,
                    "authored_outcome": "met",
                }
            ],
            "conversion_policy": conversion_policy,
        }
    )["status"] == "failed"


def test_inputs_are_not_mutated_and_store_is_not_opened(
    authored_boundary_cases, conversion_policy, stable_outcomes, monkeypatch
):
    snapshot_cases = [
        {
            "id": item["id"],
            "field": item["field"],
            "boundary": item["boundary"],
            "authored_outcome": item["authored_outcome"],
            "authored": item["authored"],
        }
        for item in authored_boundary_cases
    ]

    def refuse_connect(*_args, **_kwargs):
        raise AssertionError("live store was opened")

    monkeypatch.setattr(sqlite3, "connect", refuse_connect)
    result = evaluate(
        {
            "boundary_cases": authored_boundary_cases,
            "conversion_policy": conversion_policy,
            "outcomes": stable_outcomes,
            "index_path": "/tmp/does-not-exist-eligibility.sqlite",
        }
    )
    assert result["status"] == "ok"
    assert authored_boundary_cases == snapshot_cases
    assert result["provenance"]["mutates_inputs"] is False


def test_contract_keys_on_every_status(authored_boundary_cases, conversion_policy, stable_outcomes):
    samples = [
        evaluate(
            {
                "boundary_cases": authored_boundary_cases,
                "conversion_policy": conversion_policy,
                "outcomes": stable_outcomes,
            }
        ),
        evaluate(None),
        evaluate(
            {
                "boundary_cases": authored_boundary_cases,
                "conversion_policy": conversion_policy,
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
        assert item["concept_id"] == "c30"
        assert item["status"] in {"ok", "gap", "undefined", "failed"}
        assert item["provenance"]["file_writes"] is False
        assert item["provenance"]["import_scans"] is False
