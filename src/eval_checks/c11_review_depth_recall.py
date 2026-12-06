"""Concept 11: authored relevant-study recall at two review depths.

Measure recall at two prespecified depths (defaults 1 and 5) on one current
ranking. Report the deeper recall minus the shallower recall. Each numerator,
the independently authored relevant-study denominator, the actual inspected
counts, the profile identity, and the fixed saved-store identity are retained.

A missing relevance reference is a gap, not a numeric recall. A zero
denominator is undefined. Candidates past the end of the ranking are not
invented. Depths are accepted as given; this module does not search for a
depth that improves the difference.

Importing this module does not scan the filesystem, call a model, or write a
file.
"""

from __future__ import annotations

CONCEPT_ID = "c11"
DEFAULT_DEPTHS = (1, 5)
METRIC_NAME = "deeper_minus_shallower_relevant_study_recall"

_GAP_RELEVANCE = "missing_authored_relevance_references"
_GAP_PROFILE = "missing_profile_identity"
_GAP_STORE = "missing_saved_store_identity"
_GAP_RANKING = "missing_ranking"
_GAP_INVALID = "invalid_inputs"


def evaluate(inputs):
    """Return the concept-11 check result for a supplied fixture.

    ``inputs`` is a mapping with:

    - ``ranking``: the current ranking, oldest-to-newest review order. Both
      depths read this list. A shorter list is not padded.
    - ``relevant``: independently authored relevant study ids. Absent or
      ``None`` is a gap. An empty list has a zero denominator and is
      undefined.
    - ``depths``: optional pair of non-negative ints. Absent means 1 and 5.
      The smaller depth is shallower.
    - ``profile_id`` and ``saved_store_id``: identities to retain. They are
      not looked up.

    Status is ``ok`` when both recalls are defined, ``undefined`` when the
    authored denominator is zero, ``gap`` when a required reference or
    identity is missing, and ``failed`` when the payload is malformed.
    """
    parameters = {
        "depths": [DEFAULT_DEPTHS[0], DEFAULT_DEPTHS[1]],
        "default_depths": [DEFAULT_DEPTHS[0], DEFAULT_DEPTHS[1]],
        "difference": "deeper_recall - shallower_recall",
    }
    provenance = _provenance(None, None, None)
    if not isinstance(inputs, dict):
        return _result(
            "failed",
            _empty_metric(DEFAULT_DEPTHS[0], DEFAULT_DEPTHS[1]),
            parameters,
            provenance,
            [_gap(_GAP_INVALID, "inputs must be a mapping")],
        )

    gaps = []
    failures = []

    profile_id, profile_gap, profile_failed = _identity(inputs, "profile_id", _GAP_PROFILE)
    saved_store_id, store_gap, store_failed = _identity(inputs, "saved_store_id", _GAP_STORE)
    if profile_gap:
        gaps.append(profile_gap)
    if store_gap:
        gaps.append(store_gap)
    if profile_failed:
        failures.append(profile_failed)
    if store_failed:
        failures.append(store_failed)

    depths, depth_failed = _depths(inputs)
    if depth_failed or not isinstance(depths, tuple):
        if depth_failed:
            failures.append(depth_failed)
        shallower_depth, deeper_depth = DEFAULT_DEPTHS
    else:
        shallower_depth, deeper_depth = depths
        parameters["depths"] = [shallower_depth, deeper_depth]

    ranking, ranking_gap, ranking_failed = _ranking(inputs)
    if ranking_gap:
        gaps.append(ranking_gap)
    if ranking_failed:
        failures.append(ranking_failed)

    relevant, relevant_gap, relevant_failed = _relevant(inputs)
    if relevant_gap:
        gaps.append(relevant_gap)
    if relevant_failed:
        failures.append(relevant_failed)

    provenance = _provenance(profile_id, saved_store_id, ranking)
    if ranking is not None and depths is not None:
        provenance["inspected_ids"] = {
            "shallower": _prefix(ranking, shallower_depth),
            "deeper": _prefix(ranking, deeper_depth),
        }
        provenance["same_ranking"] = True

    if failures:
        return _result(
            "failed",
            _empty_metric(shallower_depth, deeper_depth, ranking),
            parameters,
            provenance,
            failures + gaps,
        )
    if gaps:
        return _result(
            "gap",
            _empty_metric(shallower_depth, deeper_depth, ranking, relevant),
            parameters,
            provenance,
            gaps,
        )
    if depths is None or ranking is None or relevant is None:
        return _result(
            "failed",
            _empty_metric(shallower_depth, deeper_depth, ranking),
            parameters,
            provenance,
            [_gap(_GAP_INVALID, "evaluation state was incomplete")],
        )

    shallower = _recall_at(ranking, relevant, shallower_depth)
    deeper = _recall_at(ranking, relevant, deeper_depth)
    provenance["inspected_ids"] = {
        "shallower": list(shallower["inspected_ids"]),
        "deeper": list(deeper["inspected_ids"]),
    }
    if shallower["denominator"] == 0:
        return _result(
            "undefined",
            _metric(shallower, deeper, defined=False),
            parameters,
            provenance,
            [],
        )
    return _result(
        "ok",
        _metric(shallower, deeper, defined=True),
        parameters,
        provenance,
        [],
    )


def _result(status, metric, parameters, provenance, gaps):
    return {
        "concept_id": CONCEPT_ID,
        "status": status,
        "metric": metric,
        "parameters": parameters,
        "provenance": provenance,
        "gaps": gaps,
    }


def _provenance(profile_id, saved_store_id, ranking):
    return {
        "concept": "c11_review_depth_recall",
        "profile_id": profile_id,
        "saved_store_id": saved_store_id,
        "ranking": "current",
        "same_ranking": ranking is not None,
        "relevance": "authored_relevant_studies",
        "candidates_synthesized": False,
        "did_not_select_depth": True,
        "model_calls": 0,
        "file_writes": 0,
        "import_time_scans": 0,
        "ranking_length": None if ranking is None else len(ranking),
    }


def _gap(code, detail):
    return {"code": code, "detail": detail}


def _empty_side(depth, ranking, relevant):
    inspected = None if ranking is None or depth is None else len(_prefix(ranking, depth))
    denominator = None if relevant is None else len(relevant)
    numerator = None
    if relevant is not None and ranking is not None and depth is not None and denominator == 0:
        numerator = 0
    return {
        "depth": depth,
        "numerator": numerator,
        "denominator": denominator,
        "inspected": inspected,
        "recall": None,
    }


def _empty_metric(shallower_depth, deeper_depth, ranking=None, relevant=None):
    shallower = _empty_side(shallower_depth, ranking, relevant)
    deeper = _empty_side(deeper_depth, ranking, relevant)
    return {
        "name": METRIC_NAME,
        "defined": False,
        "denominator": None if relevant is None else len(relevant),
        "numerators": {"shallower": shallower["numerator"], "deeper": deeper["numerator"]},
        "shallower": shallower,
        "deeper": deeper,
        "deeper_minus_shallower": None,
    }


def _metric(shallower, deeper, defined):
    difference = None
    if defined:
        difference = deeper["recall"] - shallower["recall"]
    return {
        "name": METRIC_NAME,
        "defined": defined,
        "denominator": shallower["denominator"],
        "numerators": {
            "shallower": shallower["numerator"],
            "deeper": deeper["numerator"],
        },
        "shallower": {
            "depth": shallower["depth"],
            "numerator": shallower["numerator"],
            "denominator": shallower["denominator"],
            "inspected": shallower["inspected"],
            "recall": shallower["recall"] if defined else None,
        },
        "deeper": {
            "depth": deeper["depth"],
            "numerator": deeper["numerator"],
            "denominator": deeper["denominator"],
            "inspected": deeper["inspected"],
            "recall": deeper["recall"] if defined else None,
        },
        "deeper_minus_shallower": difference,
    }


def _recall_at(ranking, relevant, depth):
    inspected_ids = _prefix(ranking, depth)
    found = {study_id for study_id in inspected_ids if study_id in relevant}
    denominator = len(relevant)
    numerator = len(found) if denominator else 0
    recall = None if denominator == 0 else numerator / denominator
    return {
        "depth": depth,
        "numerator": numerator,
        "denominator": denominator,
        "inspected": len(inspected_ids),
        "inspected_ids": inspected_ids,
        "recall": recall,
    }


def _prefix(ranking, depth):
    if depth <= 0:
        return []
    return list(ranking[:depth])


def _identity(inputs, key, gap_code):
    if key not in inputs or inputs.get(key) is None:
        return None, _gap(gap_code, f"{key} was not supplied"), None
    value = inputs.get(key)
    if not isinstance(value, str):
        return None, None, _gap(_GAP_INVALID, f"{key} must be a string")
    text = value.strip()
    if not text:
        return None, _gap(gap_code, f"{key} was blank"), None
    return text, None, None


def _depths(inputs):
    if "depths" not in inputs or inputs.get("depths") is None and "depths" not in inputs:
        return DEFAULT_DEPTHS, None
    if "depths" not in inputs:
        return DEFAULT_DEPTHS, None
    raw = inputs.get("depths")
    if raw is None:
        return None, _gap(_GAP_INVALID, "depths must be two non-negative ints")
    if isinstance(raw, str) or not isinstance(raw, (list, tuple)) or len(raw) != 2:
        return None, _gap(_GAP_INVALID, "depths must be two non-negative ints")
    if any(type(depth) is not int or depth < 0 for depth in raw):
        return None, _gap(_GAP_INVALID, "depths must be two non-negative ints")
    shallower, deeper = sorted(raw)
    return (shallower, deeper), None


def _study_id(value):
    if not isinstance(value, str):
        return None
    token = value.strip().upper()
    if not token:
        return None
    return token


def _ranking(inputs):
    if "ranking" not in inputs or inputs.get("ranking") is None:
        return None, _gap(_GAP_RANKING, "current ranking was not supplied"), None
    raw = inputs.get("ranking")
    if isinstance(raw, str) or not isinstance(raw, (list, tuple)):
        return None, None, _gap(_GAP_INVALID, "ranking must be a list")
    ordered = []
    for index, item in enumerate(raw):
        study_id = _study_id(item)
        if study_id is None:
            return None, None, _gap(
                _GAP_INVALID,
                f"ranking entry {index} has no study id; a candidate was not synthesized",
            )
        ordered.append(study_id)
    return ordered, None, None


def _relevant(inputs):
    if "relevant" not in inputs or inputs.get("relevant") is None:
        return None, _gap(
            _GAP_RELEVANCE,
            "authored relevance references were not supplied",
        ), None
    raw = inputs.get("relevant")
    if isinstance(raw, str) or not isinstance(raw, (list, tuple)):
        return None, None, _gap(_GAP_INVALID, "relevant must be a list of study ids")
    authored = []
    seen = set()
    for index, item in enumerate(raw):
        study_id = _study_id(item)
        if study_id is None:
            return None, _gap(
                _GAP_RELEVANCE,
                f"relevance reference {index} has no study id; a candidate was not synthesized",
            ), None
        if study_id not in seen:
            seen.add(study_id)
            authored.append(study_id)
    return set(authored), None, None
