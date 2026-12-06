"""Concept 17: reopen/replay of one snapshot and cached query vector.

Compares two in-memory result passes. Does not scan the filesystem, call a
model, write files, or open a trial store.
"""

from __future__ import annotations

import math
from typing import Any

CONCEPT_ID = "c17"
DEFAULT_TOLERANCE = 1e-10
METRIC_NAME = "max_absolute_score_difference"

_SNAPSHOT_KEYS = ("snapshot", "snapshot_id", "snapshot_provenance", "snapshot_digest")
_VECTOR_KEYS = (
    "query_vector",
    "query_vector_id",
    "vector_provenance",
    "cached_query_vector",
    "vector_id",
    "vector",
)
_TRIAL_ID_KEYS = ("trial_id", "nct_id", "nctId", "id", "identity")
_SCORE_KEYS = ("score", "similarity", "cosine")
_PASS_PAIRS = (
    ("pass_a", "pass_b"),
    ("first", "second"),
    ("baseline", "replay"),
    ("result_a", "result_b"),
)
_IDENT_FIELDS = (
    "id",
    "snapshot_id",
    "query_vector_id",
    "vector_id",
    "digest",
    "hash",
    "path",
    "uri",
    "cache_key",
    "key",
    "name",
)


def evaluate(inputs: dict[str, Any] | None) -> dict[str, Any]:
    """Compare two claimed replays of the same snapshot and cached vector."""
    tolerance, tolerance_gap = _tolerance(inputs if isinstance(inputs, dict) else None)
    parameters = {"tolerance": tolerance}
    passes = _two_passes(inputs)
    if passes is None:
        return _envelope(
            "gap",
            _metric(tolerance, compared=False),
            parameters,
            _provenance(None, None, None, None),
            ["expected two result passes"],
        )

    first, second = passes
    snap_a = _claim(first, _SNAPSHOT_KEYS, inputs, _SNAPSHOT_KEYS)
    snap_b = _claim(second, _SNAPSHOT_KEYS, inputs, _SNAPSHOT_KEYS)
    vec_a = _claim(first, _VECTOR_KEYS, inputs, _VECTOR_KEYS)
    vec_b = _claim(second, _VECTOR_KEYS, inputs, _VECTOR_KEYS)
    provenance = _provenance(snap_a, snap_b, vec_a, vec_b)

    gaps: list[str] = []
    if tolerance_gap:
        gaps.append(tolerance_gap)
    if not _present(snap_a) or not _present(snap_b):
        gaps.append("missing snapshot provenance")
    if not _present(vec_a) or not _present(vec_b):
        gaps.append("missing query vector provenance")
    if gaps:
        return _envelope("gap", _metric(tolerance, compared=False), parameters, provenance, gaps)

    if _canon(snap_a) != _canon(snap_b):
        return _envelope(
            "failed",
            _metric(tolerance, compared=False, reason="snapshot_provenance_mismatch"),
            parameters,
            provenance,
            [],
        )
    if _canon(vec_a) != _canon(vec_b):
        return _envelope(
            "failed",
            _metric(tolerance, compared=False, reason="query_vector_provenance_mismatch"),
            parameters,
            provenance,
            [],
        )

    parsed_a = _parse_trials(first)
    parsed_b = _parse_trials(second)
    if parsed_a is None or parsed_b is None:
        return _envelope(
            "gap",
            _metric(tolerance, compared=False),
            parameters,
            provenance,
            ["missing trial results"],
        )

    dup_a = _duplicate_ids(parsed_a)
    dup_b = _duplicate_ids(parsed_b)
    if dup_a or dup_b:
        return _envelope(
            "failed",
            _metric(
                tolerance,
                compared=False,
                reason="duplicate_trial_identity",
                duplicate_ids=sorted(set(dup_a + dup_b)),
            ),
            parameters,
            provenance,
            [],
        )

    ids_a = [trial_id for trial_id, _score in parsed_a]
    ids_b = [trial_id for trial_id, _score in parsed_b]
    if set(ids_a) != set(ids_b):
        only_first = sorted(set(ids_a) - set(ids_b))
        only_second = sorted(set(ids_b) - set(ids_a))
        return _envelope(
            "failed",
            _metric(
                tolerance,
                compared=False,
                reason="returned_trial_set_changed",
                only_in_first=only_first,
                only_in_second=only_second,
            ),
            parameters,
            provenance,
            [],
        )

    scores_a = dict(parsed_a)
    scores_b = dict(parsed_b)
    diffs: list[float] = []
    non_finite: list[str] = []
    for trial_id in ids_a:
        left = scores_a[trial_id]
        right = scores_b[trial_id]
        if _is_finite_score(left) and _is_finite_score(right):
            diffs.append(abs(left - right))
        else:
            non_finite.append(trial_id)
    if non_finite:
        return _envelope(
            "failed",
            _metric(
                tolerance,
                compared=False,
                reason="non_finite_score",
                non_finite_trial_ids=non_finite,
            ),
            parameters,
            provenance,
            [],
        )
    if not diffs:
        return _envelope(
            "undefined",
            _metric(tolerance, compared=False, reason="no_finite_scores", n_aligned=0),
            parameters,
            provenance,
            [],
        )

    max_diff = max(diffs)
    within = max_diff <= tolerance
    return _envelope(
        "ok" if within else "failed",
        _metric(
            tolerance,
            compared=True,
            value=max_diff,
            n_aligned=len(diffs),
            reason=None if within else "score_difference_exceeds_tolerance",
        ),
        parameters,
        provenance,
        [],
    )


def _envelope(status, metric, parameters, provenance, gaps):
    return {
        "concept_id": CONCEPT_ID,
        "status": status,
        "metric": metric,
        "parameters": parameters,
        "provenance": provenance,
        "gaps": gaps,
    }


def _metric(tolerance, *, compared, value=None, reason=None, **extra):
    metric = {
        "name": METRIC_NAME,
        "value": value,
        "tolerance": tolerance,
        "compared": compared,
    }
    if reason is not None:
        metric["reason"] = reason
    metric.update(extra)
    return metric


def _provenance(snap_a, snap_b, vec_a, vec_b):
    snap_present = _present(snap_a) and _present(snap_b)
    vec_present = _present(vec_a) and _present(vec_b)
    return {
        "first": {"snapshot": snap_a, "query_vector": vec_a},
        "second": {"snapshot": snap_b, "query_vector": vec_b},
        "snapshot_same": _canon(snap_a) == _canon(snap_b) if snap_present else None,
        "query_vector_same": _canon(vec_a) == _canon(vec_b) if vec_present else None,
    }


def _tolerance(inputs):
    if not isinstance(inputs, dict) or "tolerance" not in inputs:
        nested = inputs.get("parameters") if isinstance(inputs, dict) else None
        if isinstance(nested, dict) and "tolerance" in nested:
            raw = nested["tolerance"]
        else:
            return DEFAULT_TOLERANCE, None
    else:
        raw = inputs["tolerance"]
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(raw) or raw < 0:
        return raw, "invalid tolerance"
    return float(raw), None


def _two_passes(inputs):
    if not isinstance(inputs, dict):
        return None
    if "passes" in inputs:
        passes = inputs["passes"]
        if isinstance(passes, (list, tuple)) and len(passes) == 2:
            return passes[0], passes[1]
        return None
    for left, right in _PASS_PAIRS:
        if left in inputs or right in inputs:
            if left in inputs and right in inputs:
                return inputs[left], inputs[right]
            return None
    return None


def _claim(record, keys, fallback, fallback_keys):
    if isinstance(record, dict):
        for key in keys:
            if key in record:
                return record[key]
    if isinstance(fallback, dict):
        for key in fallback_keys:
            if key in fallback:
                return fallback[key]
    return None


def _present(value):
    return _canon(value) is not None


def _canon(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        text = value.strip()
        return text or None
    if isinstance(value, (int, float)):
        if not math.isfinite(value):
            return None
        return value
    if isinstance(value, dict):
        items = []
        for key in _IDENT_FIELDS:
            if key in value:
                canon = _canon(value[key])
                if canon is not None:
                    items.append((key, canon))
        if not items:
            for key in sorted(value):
                canon = _canon(value[key])
                if canon is not None and not isinstance(value[key], (dict, list, tuple)):
                    items.append((key, canon))
        return tuple(items) or None
    if isinstance(value, (list, tuple)):
        items = tuple(_canon(item) for item in value)
        if not items or any(item is None for item in items):
            return None
        return items
    return None


def _parse_trials(pass_obj):
    if not isinstance(pass_obj, dict):
        return None
    records = None
    for key in ("trials", "results", "ranked"):
        if key in pass_obj:
            records = pass_obj[key]
            break
    if records is None and isinstance(pass_obj.get("scores"), dict):
        records = pass_obj["scores"]
    if records is None:
        records = []
    if isinstance(records, dict):
        parsed = []
        for trial_id, score in records.items():
            parsed.append((str(trial_id).strip(), _as_score(score if not isinstance(score, dict) else _score_field(score))))
        return parsed
    if not isinstance(records, (list, tuple)):
        return None
    parsed = []
    for record in records:
        if isinstance(record, dict):
            trial_id = _trial_id(record)
            parsed.append((trial_id, _score_field(record)))
        elif isinstance(record, (list, tuple)) and len(record) == 2:
            parsed.append((str(record[0]).strip(), _as_score(record[1])))
        else:
            parsed.append((str(record).strip(), None))
    return parsed


def _trial_id(record):
    for key in _TRIAL_ID_KEYS:
        if key in record and record[key] not in (None, ""):
            return str(record[key]).strip()
    return ""


def _score_field(record):
    for key in _SCORE_KEYS:
        if key in record:
            return _as_score(record[key])
    return None


def _as_score(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _is_finite_score(value):
    return isinstance(value, float) and math.isfinite(value)


def _duplicate_ids(parsed):
    seen = set()
    duplicates = []
    for trial_id, _score in parsed:
        if trial_id in seen:
            duplicates.append(trial_id)
        seen.add(trial_id)
    return duplicates
