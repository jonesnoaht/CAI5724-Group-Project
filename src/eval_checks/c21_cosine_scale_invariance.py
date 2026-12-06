"""Concept 21: cosine rank is invariant under positive rescaling.

``evaluate`` ranks caller-supplied vectors by cosine similarity to a
caller-supplied query, then repeats that rank on copies scaled by 0.5 and
2.0. The metric is the number of position changes versus the unscaled order.

The live eligibility store is never opened. Supplied vectors are never
mutated. Importing this module does not scan the filesystem, call a model,
or write a file.
"""

from __future__ import annotations

import math
from typing import Any

CONCEPT_ID = "c21"
FACTORS = (0.5, 2.0)
TIE_EPSILON = 1e-9
MINIMUM_RANKED = 2

TIE_POLICY = (
    "Descending cosine. Adjacent scores whose gap is at most 1e-9 form one "
    "tie group. Within a tie group, the earlier input index wins. A tie that "
    "keeps that order is not a ranking change."
)
EXCLUSION_POLICY = (
    "Before ranking, exclude a vector if any component is non-numeric or "
    "non-finite, if the vector is empty, or if its Euclidean norm is 0. "
    "A candidate whose length differs from the query is excluded as "
    "length_mismatch. Exclusions are listed in parameters['excluded'] and "
    "are not ranked. Copies are scaled; supplied values are not rewritten "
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


def evaluate(inputs: Any) -> dict[str, Any]:
    """Return the concept-21 scale-invariance check for supplied vectors."""
    if inputs is None:
        return _result("gap", None, gaps=["missing vectors"])
    if not isinstance(inputs, dict):
        return _result(
            "failed",
            None,
            gaps=[],
            extra_parameters={"reason": "inputs must be a dict of supplied vectors"},
        )
    if "vectors" not in inputs or inputs.get("vectors") is None:
        return _result("gap", None, gaps=["missing vectors"])

    raw_vectors = inputs.get("vectors")
    if raw_vectors == [] or raw_vectors == ():
        return _result("gap", None, gaps=["missing vectors"])
    if isinstance(raw_vectors, (str, bytes, bytearray)) or not isinstance(
        raw_vectors, (list, tuple, dict)
    ):
        return _result(
            "failed",
            None,
            extra_parameters={"reason": "vectors must be a list or id mapping"},
        )

    if "query" not in inputs and "query_vector" not in inputs:
        return _result("gap", None, gaps=["missing query vector"])

    query_raw = inputs["query"] if "query" in inputs else inputs["query_vector"]
    if query_raw is None:
        return _result("gap", None, gaps=["missing query vector"])

    try:
        supplied = list(_iter_supplied(raw_vectors))
    except (TypeError, ValueError) as exc:
        return _result("failed", None, extra_parameters={"reason": str(exc)})

    query, query_reason = _components(query_raw)
    excluded: list[dict[str, Any]] = []
    if query is None:
        return _result(
            "undefined",
            None,
            extra_parameters={
                "reason": f"query excluded: {query_reason}",
                "excluded": [{"id": "query", "reason": query_reason}],
                "n_supplied": len(supplied),
                "n_ranked": 0,
            },
        )

    usable: list[dict[str, Any]] = []
    for index, item_id, raw in supplied:
        parsed, reason = _components(raw)
        if parsed is None:
            excluded.append({"id": item_id, "index": index, "reason": reason})
            continue
        if len(parsed) != len(query):
            excluded.append(
                {"id": item_id, "index": index, "reason": "length_mismatch"}
            )
            continue
        usable.append(
            {
                "index": index,
                "id": item_id,
                "vector": parsed,
                "score": _cosine(query, parsed),
            }
        )

    base_parameters = {
        "excluded": excluded,
        "n_supplied": len(supplied),
        "n_ranked": len(usable),
    }
    if len(usable) < MINIMUM_RANKED:
        return _result(
            "undefined",
            None,
            extra_parameters={
                **base_parameters,
                "reason": (
                    f"fewer than {MINIMUM_RANKED} rankable nonzero finite vectors"
                ),
                "ranked_ids": [item["id"] for item in usable],
            },
        )

    original = _rank(usable)
    changes_by_factor: dict[str, int] = {}
    total_changes = 0
    for factor in FACTORS:
        scaled_candidates = [
            {**item, "vector": _scaled_copy(item["vector"], factor)}
            for item in usable
        ]
        against_original_query = _rank(
            [
                {**item, "score": _cosine(query, item["vector"])}
                for item in scaled_candidates
            ]
        )
        scaled_query = _scaled_copy(query, factor)
        against_scaled_query = _rank(
            [
                {**item, "score": _cosine(scaled_query, item["vector"])}
                for item in scaled_candidates
            ]
        )
        factor_changes = _position_changes(original, against_original_query)
        factor_changes += _position_changes(original, against_scaled_query)
        changes_by_factor[str(factor)] = factor_changes
        total_changes += factor_changes

    status = "failed" if total_changes else "ok"
    return _result(
        status,
        total_changes,
        extra_parameters={
            **base_parameters,
            "ranked_ids": [item["id"] for item in original],
            "changes_by_factor": changes_by_factor,
            "reason": None if status == "ok" else "cosine rank changed after positive scaling",
        },
    )


def _result(
    status: str,
    metric: int | None,
    gaps: list[str] | None = None,
    extra_parameters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    parameters: dict[str, Any] = {
        "factors": list(FACTORS),
        "tie_policy": TIE_POLICY,
        "zero_nonfinite_exclusions": EXCLUSION_POLICY,
        "tie_epsilon": TIE_EPSILON,
        "minimum_ranked": MINIMUM_RANKED,
        "concept_number": 21,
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
                "Rank supplied nonzero vectors by cosine to the supplied query. "
                "Repeat on copies multiplied by 0.5 and by 2.0, against both the "
                "original query and a query copy scaled by the same factor. "
                "Count position changes versus the unscaled order."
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


def _iter_supplied(raw_vectors: Any):
    if isinstance(raw_vectors, dict):
        for index, (key, value) in enumerate(raw_vectors.items()):
            yield index, key, value
        return
    for index, item in enumerate(raw_vectors):
        if isinstance(item, dict):
            item_id = item.get("id", index)
            if "vector" in item:
                raw = item["vector"]
            elif "values" in item:
                raw = item["values"]
            elif "embedding" in item:
                raw = item["embedding"]
            else:
                raw = None
            yield index, item_id, raw
            continue
        if (
            isinstance(item, (list, tuple))
            and len(item) == 2
            and not isinstance(item[1], (str, bytes, bytearray))
            and isinstance(item[1], (list, tuple))
        ):
            yield index, item[0], item[1]
            continue
        yield index, index, item


def _components(raw: Any) -> tuple[list[float] | None, str | None]:
    if isinstance(raw, dict):
        if "vector" in raw:
            raw = raw["vector"]
        elif "values" in raw:
            raw = raw["values"]
        elif "embedding" in raw:
            raw = raw["embedding"]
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


def _cosine(left: list[float], right: list[float]) -> float:
    dot = 0.0
    left_norm = 0.0
    right_norm = 0.0
    for a, b in zip(left, right):
        dot += a * b
        left_norm += a * a
        right_norm += b * b
    if left_norm == 0.0 or right_norm == 0.0:
        raise ValueError("cosine is undefined for a zero vector")
    return dot / (math.sqrt(left_norm) * math.sqrt(right_norm))


def _scaled_copy(vector: list[float], factor: float) -> list[float]:
    return [component * factor for component in vector]


def _rank(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(items, key=lambda item: (-item["score"], item["index"]))
    grouped: list[list[dict[str, Any]]] = []
    for item in ordered:
        if grouped and abs(grouped[-1][0]["score"] - item["score"]) <= TIE_EPSILON:
            grouped[-1].append(item)
        else:
            grouped.append([item])
    ranked: list[dict[str, Any]] = []
    for group in grouped:
        group.sort(key=lambda item: item["index"])
        ranked.extend(group)
    return ranked


def _position_changes(
    original: list[dict[str, Any]],
    scaled: list[dict[str, Any]],
) -> int:
    original_at = {item["index"]: position for position, item in enumerate(original)}
    scaled_at = {item["index"]: position for position, item in enumerate(scaled)}
    return sum(
        1
        for index, position in original_at.items()
        if scaled_at[index] != position
    )
