"""Concept 31: supplied similarity versus direct cosine arithmetic.

``evaluate`` compares a caller-supplied similarity function with the direct
cosine reference, the dot product divided by the product of vector norms, on
supplied nonzero query/statement vector pairs. The metric is the maximum
absolute difference. Unusable vectors are excluded and listed. Missing pairs
are a gap.

The live eligibility store is never opened. Supplied vectors are never
mutated. Importing this module does not scan the filesystem, call a model,
or write a file.
"""

from __future__ import annotations

import math
from typing import Any

CONCEPT_ID = "c31"
DEFAULT_TOLERANCE = 1e-9
REFERENCE = (
    "Direct cosine reference: the dot product divided by the product of "
    "vector norms."
)
EXCLUSION_POLICY = (
    "Exclude a query or statement vector if it is missing, not a sequence, "
    "empty, non-numeric, non-finite, or has Euclidean norm 0. Exclude a pair "
    "whose usable vectors differ in length. Exclusions are listed and are "
    "not passed to the similarity function. Supplied values are not rewritten "
    "and the live store is not read or written."
)

_REQUIRED_KEYS = (
    "concept_id",
    "status",
    "metric",
    "parameters",
    "provenance",
    "gaps",
)
_SIMILARITY_KEYS = ("similarity", "similarity_fn", "adapter")
_QUERY_KEYS = ("query", "query_vector", "q")
_STATEMENT_KEYS = ("statement", "statement_vector", "s")
_VECTOR_KEYS = ("vector", "values", "embedding")


def evaluate(inputs: Any) -> dict[str, Any]:
    """Return the concept-31 cosine arithmetic comparison for supplied pairs."""
    if not isinstance(inputs, dict):
        if inputs is None:
            return _result("gap", None, gaps=["missing pairs", "missing similarity function"])
        return _result(
            "failed",
            None,
            extra_parameters={"reason": "inputs must be a dict of supplied pairs"},
        )

    tolerance, tolerance_reason = _tolerance(inputs)
    pair_state, raw_pairs = _pair_state(inputs)
    similarity_state, similarity = _similarity_state(inputs)
    gaps: list[str] = []
    if pair_state == "missing":
        gaps.append("missing pairs")
    if similarity_state == "missing":
        gaps.append("missing similarity function")
    if gaps:
        return _result("gap", None, gaps=gaps, tolerance=tolerance)

    if pair_state == "invalid" or similarity_state == "invalid" or tolerance_reason:
        reasons = []
        if pair_state == "invalid":
            reasons.append("pairs must be a list or id mapping")
        if similarity_state == "invalid":
            reasons.append("similarity function must be callable")
        if tolerance_reason:
            reasons.append(tolerance_reason)
        return _result(
            "failed",
            None,
            extra_parameters={"reason": "; ".join(reasons)},
            tolerance=tolerance,
        )

    excluded: list[dict[str, Any]] = []
    usable: list[dict[str, Any]] = []
    supplied = list(_iter_pairs(raw_pairs))
    for index, pair_id, raw in supplied:
        parsed = _parse_pair(raw)
        if parsed is None:
            excluded.append(
                {"id": pair_id, "index": index, "side": "pair", "reason": "not_a_pair"}
            )
            continue
        query, query_reason, statement, statement_reason = parsed
        if query is None or statement is None:
            if query_reason:
                excluded.append(
                    {
                        "id": pair_id,
                        "index": index,
                        "side": "query",
                        "reason": query_reason,
                    }
                )
            if statement_reason:
                excluded.append(
                    {
                        "id": pair_id,
                        "index": index,
                        "side": "statement",
                        "reason": statement_reason,
                    }
                )
            continue
        if len(query) != len(statement):
            excluded.append(
                {
                    "id": pair_id,
                    "index": index,
                    "side": "pair",
                    "reason": "length_mismatch",
                }
            )
            continue
        usable.append(
            {
                "id": pair_id,
                "index": index,
                "query": query,
                "statement": statement,
            }
        )

    base = {
        "excluded": excluded,
        "n_supplied": len(supplied),
        "n_compared": 0,
        "n_excluded": len(excluded),
    }
    if not usable:
        return _result(
            "undefined",
            None,
            extra_parameters={
                **base,
                "reason": "no usable nonzero query/statement pairs",
                "absolute_differences": [],
            },
            tolerance=tolerance,
        )

    differences: list[dict[str, Any]] = []
    for item in usable:
        reference = direct_cosine(item["query"], item["statement"])
        try:
            supplied_score = similarity(list(item["query"]), list(item["statement"]))
        except Exception as exc:
            return _result(
                "failed",
                None,
                extra_parameters={
                    **base,
                    "n_compared": len(differences),
                    "absolute_differences": differences,
                    "reason": (
                        f"similarity_failed: {type(exc).__name__} on pair {item['id']}"
                    ),
                },
                tolerance=tolerance,
            )
        score, score_reason = _as_score(supplied_score)
        if score is None:
            return _result(
                "failed",
                None,
                extra_parameters={
                    **base,
                    "n_compared": len(differences),
                    "absolute_differences": differences,
                    "reason": (
                        f"{score_reason or 'similarity_not_numeric'} on pair {item['id']}"
                    ),
                },
                tolerance=tolerance,
            )
        absolute_difference = abs(score - reference)
        differences.append(
            {
                "id": item["id"],
                "index": item["index"],
                "reference": reference,
                "supplied": score,
                "absolute_difference": absolute_difference,
            }
        )

    max_difference = max(item["absolute_difference"] for item in differences)
    status = "ok" if max_difference <= tolerance else "failed"
    return _result(
        status,
        max_difference,
        extra_parameters={
            **base,
            "n_compared": len(differences),
            "absolute_differences": differences,
            "max_absolute_difference": max_difference,
            "reason": None
            if status == "ok"
            else "similarity differs from the direct cosine reference",
        },
        tolerance=tolerance,
    )


def direct_cosine(query: list[float], statement: list[float]) -> float:
    """Return the dot product divided by the product of vector norms."""
    dot = 0.0
    query_square = 0.0
    statement_square = 0.0
    for left, right in zip(query, statement):
        dot += left * right
        query_square += left * left
        statement_square += right * right
    query_norm = math.sqrt(query_square)
    statement_norm = math.sqrt(statement_square)
    if query_norm == 0.0 or statement_norm == 0.0:
        raise ValueError("cosine is undefined for a zero vector")
    return dot / (query_norm * statement_norm)


def _result(
    status: str,
    metric: float | None,
    gaps: list[str] | None = None,
    extra_parameters: dict[str, Any] | None = None,
    tolerance: float | None = None,
) -> dict[str, Any]:
    parameters: dict[str, Any] = {
        "tolerance": DEFAULT_TOLERANCE if tolerance is None else tolerance,
        "reference": REFERENCE,
        "exclusion_policy": EXCLUSION_POLICY,
        "concept_number": 31,
        "max_absolute_difference": metric,
    }
    if extra_parameters:
        parameters.update(extra_parameters)
    result = {
        "concept_id": CONCEPT_ID,
        "status": status,
        "metric": metric,
        "parameters": parameters,
        "provenance": {
            "source": "supplied_inputs",
            "live_store": "not_accessed",
            "method": (
                "On supplied nonzero query/statement vector pairs, compare a "
                "supplied similarity function with the direct cosine reference, "
                "the dot product divided by the product of vector norms. "
                "Report the maximum absolute difference and excluded unusable "
                "vectors."
            ),
            "mutates_inputs": False,
            "model_calls": False,
            "file_writes": False,
        },
        "gaps": list(gaps or []),
    }
    missing = [key for key in _REQUIRED_KEYS if key not in result]
    if missing:
        raise RuntimeError(f"result missing keys: {missing}")
    return result


def _pair_state(inputs: dict[str, Any]) -> tuple[str, Any]:
    if "pairs" not in inputs or inputs.get("pairs") is None:
        return "missing", None
    raw = inputs.get("pairs")
    if raw == [] or raw == () or raw == {}:
        return "missing", None
    if isinstance(raw, (str, bytes, bytearray)) or not isinstance(raw, (list, tuple, dict)):
        return "invalid", None
    return "ok", raw


def _similarity_state(inputs: dict[str, Any]) -> tuple[str, Any]:
    saw_invalid = False
    for key in _SIMILARITY_KEYS:
        if key not in inputs or inputs.get(key) is None:
            continue
        candidate = inputs[key]
        if callable(candidate):
            return "ok", candidate
        saw_invalid = True
    if saw_invalid:
        return "invalid", None
    return "missing", None


def _tolerance(inputs: dict[str, Any]) -> tuple[float | None, str | None]:
    if "tolerance" not in inputs or inputs.get("tolerance") is None:
        return DEFAULT_TOLERANCE, None
    raw = inputs.get("tolerance")
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None, "tolerance must be a finite nonnegative number"
    number = float(raw)
    if not math.isfinite(number) or number < 0.0:
        return None, "tolerance must be a finite nonnegative number"
    return number, None


def _iter_pairs(raw_pairs: Any):
    if isinstance(raw_pairs, dict):
        for index, (key, value) in enumerate(raw_pairs.items()):
            yield index, key, value
        return
    for index, item in enumerate(raw_pairs):
        if isinstance(item, dict):
            pair_id = item.get("id", item.get("pair_id", index))
            yield index, pair_id, item
            continue
        if (
            isinstance(item, (list, tuple))
            and len(item) == 2
            and not isinstance(item[0], (str, bytes, bytearray))
            and not isinstance(item[1], (str, bytes, bytearray))
        ):
            yield index, index, {"query": item[0], "statement": item[1]}
            continue
        yield index, index, item


def _parse_pair(raw: Any):
    if not isinstance(raw, dict):
        return None
    query, query_present = _side(raw, _QUERY_KEYS)
    statement, statement_present = _side(raw, _STATEMENT_KEYS)
    if not query_present or not statement_present:
        return None
    query_values, query_reason = _components(query)
    statement_values, statement_reason = _components(statement)
    return query_values, query_reason, statement_values, statement_reason


def _side(raw: dict[str, Any], keys: tuple[str, ...]) -> tuple[Any, bool]:
    for key in keys:
        if key in raw:
            return raw[key], True
    return None, False


def _components(raw: Any) -> tuple[list[float] | None, str | None]:
    if isinstance(raw, dict):
        for key in _VECTOR_KEYS:
            if key in raw:
                raw = raw[key]
                break
        else:
            return None, "not_a_vector"
    if raw is None or isinstance(raw, (str, bytes, bytearray)):
        return None, "not_a_vector"
    if not isinstance(raw, (list, tuple)):
        return None, "not_a_vector"
    if len(raw) == 0:
        return None, "empty"
    values: list[float] = []
    for component in raw:
        if isinstance(component, bool) or not isinstance(component, (int, float)):
            return None, "non_numeric"
        number = float(component)
        if not math.isfinite(number):
            return None, "nonfinite"
        values.append(number)
    if sum(value * value for value in values) == 0.0:
        return None, "zero"
    return values, None


def _as_score(value: Any) -> tuple[float | None, str | None]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None, "similarity_not_numeric"
    number = float(value)
    if not math.isfinite(number):
        return None, "similarity_not_finite"
    return number, None
