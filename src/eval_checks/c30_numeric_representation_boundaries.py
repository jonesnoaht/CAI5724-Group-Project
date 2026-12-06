"""Concept 30: age and radius boundaries under equivalent numeric forms.

Accept authored age/radius boundary cases and the matching outcomes already
produced for equivalent permitted numeric representations. The metric is the
number of authored cases whose matching outcome changes.

Missing authored boundary cases or a conversion policy is a gap. A policy that
names a representation the live age or radius path does not already accept is
a failure: this check does not broaden live input acceptance and does not
change the live matching path.

Importing this module does not scan the filesystem, call a model, or write a
file. ``evaluate`` does not open the eligibility store and does not call the
live matcher.
"""

from __future__ import annotations

import math
from decimal import Decimal
from typing import Any

CONCEPT_ID = "c30"

# Representations the live path already accepts without truncation.
# Age and radius authored loads accept int, ASCII digit strings, and integral
# floats (loaded_profiles._as_int; visit_ia.authored_search_radius via int()).
# Radius comparison also accepts an integral Decimal through int(). Age cutoff
# text and the age loader do not. Bool, signs, exponents, and non-integral
# numbers are not permitted equivalents.
LIVE_PERMITTED = {
    "age": ("int", "ascii_digit_string", "integral_float"),
    "radius": (
        "int",
        "ascii_digit_string",
        "integral_float",
        "integral_decimal",
    ),
}

_FIELD_ALIASES = {
    "age": "age",
    "age_years": "age",
    "patient_age": "age",
    "radius": "radius",
    "search_radius": "radius",
    "search_radius_miles": "radius",
    "radius_miles": "radius",
}

_REPRESENTATION_ALIASES = {
    "int": "int",
    "integer": "int",
    "ascii_digit_string": "ascii_digit_string",
    "digit_string": "ascii_digit_string",
    "str_digits": "ascii_digit_string",
    "integral_float": "integral_float",
    "float_integral": "integral_float",
    "integral_decimal": "integral_decimal",
    "decimal_integral": "integral_decimal",
}

_CASE_KEYS = ("boundary_cases", "authored_boundary_cases", "cases")
_POLICY_KEYS = ("conversion_policy", "policy")
_OUTCOME_KEYS = ("outcomes", "matching_outcomes", "representation_outcomes")

_REQUIRED_KEYS = (
    "concept_id",
    "status",
    "metric",
    "parameters",
    "provenance",
    "gaps",
)


def evaluate(inputs: Any) -> dict[str, Any]:
    """Return the concept-30 numeric-representation boundary check.

    Status is ``ok`` when every comparable authored case keeps the same
    matching outcome, ``failed`` when that count is positive or the payload
    is malformed or would broaden live acceptance, ``undefined`` when cases
    and a legal policy are present but outcomes do not decide every case, and
    ``gap`` when authored boundary cases or the conversion policy are missing.
    """
    if inputs is None or inputs == {}:
        return _result(
            "gap",
            None,
            gaps=[
                "missing authored boundary cases",
                "missing conversion policy",
            ],
        )
    if not isinstance(inputs, dict):
        return _result(
            "failed",
            None,
            extra_parameters={"reason": "inputs must be a dict"},
        )

    cases_key = _first_present(inputs, _CASE_KEYS)
    policy_key = _first_present(inputs, _POLICY_KEYS)
    gaps: list[str] = []
    if cases_key is None or inputs.get(cases_key) is None:
        gaps.append("missing authored boundary cases")
    if policy_key is None or inputs.get(policy_key) is None:
        gaps.append("missing conversion policy")
    if gaps:
        return _result("gap", None, gaps=gaps)

    raw_cases = inputs.get(cases_key)
    raw_policy = inputs.get(policy_key)
    if raw_cases == [] or raw_cases == ():
        gaps.append("missing authored boundary cases")
    if isinstance(raw_cases, (str, bytes, bytearray)) or not isinstance(
        raw_cases, (list, tuple)
    ):
        return _result(
            "failed",
            None,
            extra_parameters={"reason": "boundary cases must be a list"},
        )
    if not isinstance(raw_policy, (dict, list, tuple)):
        return _result(
            "failed",
            None,
            extra_parameters={"reason": "conversion policy must be a mapping or list"},
        )
    if gaps:
        return _result("gap", None, gaps=gaps)

    policy, policy_reason = _parse_policy(raw_policy)
    if policy_reason == "missing" or policy is None and not policy_reason:
        return _result("gap", None, gaps=["missing conversion policy"])
    if policy_reason or policy is None:
        return _result(
            "failed",
            None,
            extra_parameters={
                "reason": policy_reason or "conversion policy was not accepted",
                "broadens_live_acceptance": True,
                "live_permitted": _live_permitted_payload(),
            },
        )

    parsed_cases, case_reason = _parse_cases(raw_cases)
    if case_reason or parsed_cases is None:
        return _result(
            "failed",
            None,
            extra_parameters={"reason": case_reason or "boundary cases were not accepted"},
        )
    if not parsed_cases:
        return _result("gap", None, gaps=["missing authored boundary cases"])

    uncovered = [
        case["id"]
        for case in parsed_cases
        if not policy.get(case["field"])
    ]
    if uncovered:
        return _result(
            "gap",
            None,
            gaps=["missing conversion policy"],
            extra_parameters={
                "reason": "conversion policy does not cover every authored field",
                "uncovered_case_ids": uncovered,
                "accepted_policy": policy,
            },
        )

    outcomes, outcome_reason = _parse_outcomes(inputs, parsed_cases)
    if outcome_reason or outcomes is None:
        return _result(
            "failed",
            None,
            extra_parameters={
                "reason": outcome_reason or "matching outcomes were not accepted",
                "accepted_policy": policy,
            },
        )

    compared: list[dict[str, Any]] = []
    incomplete: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for case in parsed_cases:
        permitted = policy[case["field"]]
        case_outcomes = outcomes.get(case["id"], {})
        authored_outcome = case.get("authored_outcome")
        if authored_outcome is None:
            authored_outcome = case_outcomes.get("authored")
        used: dict[str, str] = {}
        case_excluded: list[dict[str, Any]] = []
        for kind, payload in case_outcomes.items():
            if kind == "authored":
                continue
            if kind not in permitted:
                case_excluded.append(
                    {
                        "case_id": case["id"],
                        "representation": kind,
                        "reason": "not_permitted_by_policy",
                    }
                )
                continue
            if not _equivalent(case["boundary"], payload.get("value"), kind):
                case_excluded.append(
                    {
                        "case_id": case["id"],
                        "representation": kind,
                        "reason": "not_equivalent",
                    }
                )
                continue
            used[kind] = payload["outcome"]
        excluded.extend(case_excluded)
        missing = [kind for kind in permitted if kind not in used]
        if authored_outcome is None or missing:
            incomplete.append(
                {
                    "case_id": case["id"],
                    "missing_authored_outcome": authored_outcome is None,
                    "missing_representations": missing,
                }
            )
            continue
        changed = {
            kind: outcome
            for kind, outcome in used.items()
            if outcome != authored_outcome
        }
        compared.append(
            {
                "case_id": case["id"],
                "field": case["field"],
                "boundary": case["boundary"],
                "authored_outcome": authored_outcome,
                "representation_outcomes": used,
                "changed": bool(changed),
                "changed_representations": changed,
            }
        )

    base = {
        "accepted_policy": policy,
        "n_authored_cases": len(parsed_cases),
        "n_compared": len(compared),
        "excluded_representations": excluded,
        "live_permitted": _live_permitted_payload(),
    }
    if incomplete:
        return _result(
            "undefined",
            None,
            extra_parameters={
                **base,
                "reason": "matching outcomes do not decide every authored case",
                "incomplete_cases": incomplete,
                "compared": compared,
            },
        )

    changed_ids = [row["case_id"] for row in compared if row["changed"]]
    metric = len(changed_ids)
    status = "failed" if metric else "ok"
    return _result(
        status,
        metric,
        extra_parameters={
            **base,
            "changed_case_ids": changed_ids,
            "stable_case_ids": [row["case_id"] for row in compared if not row["changed"]],
            "comparisons": compared,
            "reason": None
            if status == "ok"
            else "matching outcome changed under an equivalent permitted representation",
        },
    )


def _result(
    status: str,
    metric: int | None,
    gaps: list[str] | None = None,
    extra_parameters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    parameters: dict[str, Any] = {
        "concept_number": 30,
        "live_permitted": _live_permitted_payload(),
        "boundary_rule": (
            "Inclusive age min/max and inclusive radius. Equivalent "
            "representations denote the same boundary without truncation. "
            "This check compares supplied outcomes and does not recompute them."
        ),
        "does_not_broaden_live_acceptance": True,
        "live_matching_path": "unchanged",
    }
    if extra_parameters:
        parameters.update(extra_parameters)
    result = {
        "concept_id": CONCEPT_ID,
        "status": status,
        "metric": metric,
        "parameters": parameters,
        "provenance": {
            "source": "supplied_fixtures",
            "live_store": "not_accessed",
            "live_matching_path": "not_modified",
            "method": (
                "Compare supplied matching outcomes of authored age and radius "
                "boundary cases with outcomes of equivalent representations "
                "named by the conversion policy. Count cases whose outcome "
                "changes. Do not call the live matcher."
            ),
            "mutates_inputs": False,
            "model_calls": False,
            "file_writes": False,
            "import_scans": False,
        },
        "gaps": list(gaps or []),
    }
    missing = [key for key in _REQUIRED_KEYS if key not in result]
    if missing:
        raise RuntimeError(f"result missing keys: {missing}")
    return result


def _live_permitted_payload() -> dict[str, list[str]]:
    return {field: list(kinds) for field, kinds in LIVE_PERMITTED.items()}


def _first_present(inputs: dict[str, Any], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        if key in inputs:
            return key
    return None


def _canonical_representation(name: Any) -> str | None:
    if not isinstance(name, str):
        return None
    return _REPRESENTATION_ALIASES.get(name.strip().casefold())


def _parse_policy(raw: Any) -> tuple[dict[str, tuple[str, ...]] | None, str | None]:
    by_field: dict[str, list[str]] = {"age": [], "radius": []}
    named = False
    broadened: list[str] = []

    def add(field: str, names: Any) -> None:
        nonlocal named
        if isinstance(names, (str, bytes, bytearray)) or not isinstance(
            names, (list, tuple)
        ):
            broadened.append(f"{field}: representations must be a list")
            return
        if len(names) == 0:
            return
        named = True
        allowed = set(LIVE_PERMITTED[field])
        for name in names:
            canonical = _canonical_representation(name)
            if canonical is None or canonical not in allowed:
                broadened.append(f"{field}:{name}")
                continue
            if canonical not in by_field[field]:
                by_field[field].append(canonical)

    if isinstance(raw, (list, tuple)):
        add("age", raw)
        add("radius", raw)
    else:
        permitted = raw.get("permitted", raw.get("permitted_representations"))
        if isinstance(permitted, dict):
            for key, names in permitted.items():
                field = _FIELD_ALIASES.get(str(key).strip().casefold())
                if field is None:
                    broadened.append(f"unknown_field:{key}")
                    continue
                add(field, names)
        elif permitted is not None:
            add("age", permitted)
            add("radius", permitted)
        for key, names in raw.items():
            if key in {"permitted", "permitted_representations", "fields"}:
                continue
            field = _FIELD_ALIASES.get(str(key).strip().casefold())
            if field is None:
                continue
            add(field, names)

    if broadened:
        shown = ", ".join(str(item) for item in broadened)
        return None, (
            "conversion policy broadens live input acceptance: " + shown
        )
    if not named or not any(by_field.values()):
        return None, "missing"
    return {field: tuple(kinds) for field, kinds in by_field.items() if kinds}, None


def _parse_cases(
    raw_cases: Any,
) -> tuple[list[dict[str, Any]] | None, str | None]:
    parsed: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(raw_cases):
        if not isinstance(item, dict):
            return None, "boundary case must be a mapping"
        if item.get("authored") is False or item.get("source") == "unauthored":
            continue
        field = _FIELD_ALIASES.get(str(item.get("field", "")).strip().casefold())
        if field is None:
            continue
        boundary = item.get("boundary", item.get("boundary_value"))
        if not _is_live_boundary(field, boundary):
            return None, (
                "authored boundary is not a live-accepted numeric representation"
            )
        case_id = item.get("id", item.get("case_id"))
        if not isinstance(case_id, str) or not case_id.strip():
            return None, "authored boundary case requires an id"
        case_id = case_id.strip()
        if case_id in seen:
            return None, "duplicate authored boundary case id"
        seen.add(case_id)
        authored_outcome = _outcome_label(
            item.get("authored_outcome", item.get("outcome"))
        )
        if "authored_outcome" in item and authored_outcome is None and item.get(
            "authored_outcome"
        ) is not None:
            return None, "authored outcome must be a string"
        parsed.append(
            {
                "id": case_id,
                "field": field,
                "boundary": _canonical_boundary(boundary),
                "authored_outcome": authored_outcome,
                "index": index,
            }
        )
    return parsed, None


def _parse_outcomes(
    inputs: dict[str, Any],
    cases: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, dict[str, Any]]] | None, str | None]:
    by_case: dict[str, dict[str, dict[str, Any]]] = {case["id"]: {} for case in cases}
    known = set(by_case)

    def put(case_id: Any, kind_name: Any, outcome: Any, value: Any) -> str | None:
        if not isinstance(case_id, str) or case_id not in known:
            return "matching outcome names an unknown case"
        if kind_name == "authored":
            kind = "authored"
        else:
            kind = _canonical_representation(kind_name)
            if kind is None:
                kind = str(kind_name)
        label = _outcome_label(outcome)
        if label is None:
            return "matching outcome must be a string"
        current = by_case[case_id].get(kind)
        payload = {"outcome": label, "value": value}
        if current is not None and (
            current["outcome"] != label or not _same_value(current.get("value"), value)
        ):
            return "contradictory matching outcomes for one representation"
        by_case[case_id][kind] = payload
        return None

    raw_cases = None
    for key in _CASE_KEYS:
        if key in inputs and isinstance(inputs[key], (list, tuple)):
            raw_cases = inputs[key]
            break
    if raw_cases is not None:
        for item in raw_cases:
            if not isinstance(item, dict):
                continue
            case_id = item.get("id", item.get("case_id"))
            nested = item.get(
                "representation_outcomes",
                item.get("outcomes", item.get("matching_outcomes")),
            )
            if isinstance(nested, dict):
                for kind_name, outcome in nested.items():
                    value = None
                    if isinstance(outcome, dict):
                        value = outcome.get("value")
                        outcome = outcome.get("outcome")
                    reason = put(case_id, kind_name, outcome, value)
                    if reason:
                        return None, reason
            elif isinstance(nested, (list, tuple)):
                for row in nested:
                    if not isinstance(row, dict):
                        return None, "representation outcome must be a mapping"
                    reason = put(
                        case_id,
                        row.get("representation", row.get("kind")),
                        row.get("outcome"),
                        row.get("value"),
                    )
                    if reason:
                        return None, reason

    outcome_key = _first_present(inputs, _OUTCOME_KEYS)
    raw_outcomes = inputs.get(outcome_key) if outcome_key else None
    if raw_outcomes is None:
        return by_case, None
    if isinstance(raw_outcomes, dict):
        for case_id, payload in raw_outcomes.items():
            if isinstance(payload, dict) and "outcome" in payload and (
                "representation" in payload or "kind" in payload
            ):
                reason = put(
                    payload.get("case_id", case_id),
                    payload.get("representation", payload.get("kind")),
                    payload.get("outcome"),
                    payload.get("value"),
                )
                if reason:
                    return None, reason
                continue
            if not isinstance(payload, dict):
                return None, "matching outcomes must map case ids to representations"
            for kind_name, outcome in payload.items():
                value = None
                if isinstance(outcome, dict):
                    value = outcome.get("value", outcome.get("representation_value"))
                    outcome = outcome.get("outcome")
                reason = put(case_id, kind_name, outcome, value)
                if reason:
                    return None, reason
        return by_case, None
    if isinstance(raw_outcomes, (str, bytes, bytearray)) or not isinstance(
        raw_outcomes, (list, tuple)
    ):
        return None, "matching outcomes must be a list or mapping"
    for row in raw_outcomes:
        if not isinstance(row, dict):
            return None, "matching outcome must be a mapping"
        reason = put(
            row.get("case_id", row.get("id")),
            row.get("representation", row.get("kind")),
            row.get("outcome"),
            row.get("value"),
        )
        if reason:
            return None, reason
    return by_case, None


def _outcome_label(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    label = value.strip().casefold()
    if not label:
        return None
    return label


def _canonical_boundary(value: Any) -> int:
    if type(value) is int:
        return value
    if isinstance(value, str):
        return int(value.strip())
    if isinstance(value, float):
        return int(value)
    if isinstance(value, Decimal):
        return int(value)
    raise RuntimeError("unchecked boundary")


def _is_live_boundary(field: str, value: Any) -> bool:
    if type(value) is int:
        return value >= 0
    if isinstance(value, str):
        text = value.strip()
        return bool(text) and all("0" <= char <= "9" for char in text)
    if isinstance(value, float):
        return math.isfinite(value) and value.is_integer() and value >= 0
    if field == "radius" and isinstance(value, Decimal):
        return value.is_finite() and value == int(value) and value >= 0
    return False


def _equivalent(boundary: int, value: Any, kind: str) -> bool:
    if value is None:
        return True
    if kind == "int":
        return type(value) is int and value == boundary
    if kind == "ascii_digit_string":
        if not isinstance(value, str):
            return False
        text = value.strip()
        if not text or any(char < "0" or char > "9" for char in text):
            return False
        return int(text) == boundary
    if kind == "integral_float":
        return (
            type(value) is float
            and math.isfinite(value)
            and value.is_integer()
            and value == boundary
        )
    if kind == "integral_decimal":
        return (
            isinstance(value, Decimal)
            and not isinstance(value, bool)
            and value.is_finite()
            and value == boundary
            and value == int(value)
        )
    return False


def _same_value(left: Any, right: Any) -> bool:
    if left is None or right is None:
        return True
    if type(left) is not type(right):
        return False
    if isinstance(left, float):
        return math.isfinite(left) and math.isfinite(right) and left == right
    return left == right
