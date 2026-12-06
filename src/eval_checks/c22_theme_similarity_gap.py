"""Concept 22: within-theme minus between-theme mean cosine similarity.

On a supplied sample of saved criteria, compare independently authored
descriptive theme labels with existing vectors. The metric is the mean cosine
similarity of unordered within-theme pairs minus the mean cosine similarity of
unordered between-theme pairs.

Themes are never inferred from embedding neighborhoods, statement text, or
vector proximity. Missing authored themes or missing vectors are gaps. A mean
with no pairs is undefined. This module does not rank, select a trial, embed,
scan a store, or write a file.

Input schema
------------
``inputs`` is a mapping.

- ``criteria`` or, exclusively, ``statements``: the prespecified sample.
  Each record needs an id (``id``, ``criterion_id``, or ``statement_id``),
  one authored theme (``theme``, ``theme_label``, or ``authored_theme``),
  and one existing vector (``vector``, ``embedding``, or ``values``; a
  nested mapping with those keys is accepted). Optional ``nct_id`` is
  recorded only.
- Alternate sample: ``sample_ids`` (or ``criterion_ids`` / ``statement_ids``
  / ``sample`` as an id list) plus ``themes`` and ``vectors`` mappings.
  If no id list is given, ``themes`` and ``vectors`` with the same keys
  form the sample in ``themes`` insertion order. Ids missing from either
  mapping are gaps. The two forms must not both be present.
- ``sample_id`` or ``sample_reference``: sample reference, echoed, not scored.
- ``vector_identity`` / ``model_identity`` / ``embedding_model``: when
  supplied, must be ``nomic-embed-text-v1.5``. Absence is recorded, not
  inferred. A different identity is an invariant failure.
- ``snapshot_id`` and ``source_profile_id``: recorded when supplied.
- ``infer_themes``, ``cluster_themes``, or a per-record theme source of
  embedding / cluster / inferred: gap. Those callables are not invoked.
- ``authored`` or ``independently_authored`` false: that label is not an
  authored theme (gap).

Prespecified policy, recorded on every result before scoring:

- similarity is cosine, not Euclidean distance and not absolute cosine
- unordered non-self pairs in input order, ``i < j`` only
- theme equality is exact; labels are not case-folded
- each mean needs at least one pair; otherwise the difference is undefined
- the reference dimension is the first usable vector in input order

Output fields
-------------
``concept_id`` (``c22``), ``status`` (``ok``, ``gap``, ``undefined``, or
``failed``), ``metric``, ``parameters``, ``provenance``, ``gaps``.

``metric["value"]`` is within-theme mean cosine minus between-theme mean
cosine when both means exist, else ``None``. Each mean carries its similarity
sum as numerator and its pair count as denominator. The difference of means
has no single numerator. ``parameters`` reports pair counts, both means,
sample and theme references, per-theme groups with fewer than two usable
records, and insufficient pairs.

Status is ``gap`` when the sample, an authored theme, or a vector is missing,
or when a theme was not independently authored. Status is ``undefined`` when
a present sample cannot form both means. Status is ``failed`` when the
payload is malformed, ids are duplicated, or the declared vector identity is
not the existing nomic identity. A negative gap is reported as measured; it
is not rewritten to a pass.

Bounded example
---------------
>>> evaluate({
...     "sample_id": "example-sample",
...     "criteria": [
...         {"id": "a1", "theme": "age", "vector": [1.0, 0.0]},
...         {"id": "a2", "theme": "age", "vector": [1.0, 0.0]},
...         {"id": "b1", "theme": "marker", "vector": [0.0, 1.0]},
...         {"id": "b2", "theme": "marker", "vector": [0.0, 1.0]},
...     ],
... })["metric"]["value"]
1.0

Necessary references
--------------------
Independently authored descriptive theme labels for the prespecified saved
criteria, and the existing ``nomic-embed-text-v1.5`` vectors for those same
criteria. Snapshot and source-profile identities are recorded when the caller
supplies them. This module does not load them.

Costly-operation guard
----------------------
Import does not scan the filesystem, call a model, or write a file.
``evaluate`` does not embed, cluster, open SQLite, mutate inputs, or change
ranking or single-trial selection. Whole-store embedding is not invoked.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

CONCEPT_ID = "c22"
CONCEPT_NUMBER = 22
METRIC_NAME = "within_theme_minus_between_theme_mean_cosine"
EXPECTED_VECTOR_IDENTITY = "nomic-embed-text-v1.5"
MINIMUM_PAIRS = 1
SIMILARITY = "cosine"

PAIR_ENUMERATION = (
    "Unordered non-self pairs in input order: emit pair (i, j) only when "
    "i < j. A record is never paired with itself. Enumeration does not "
    "depend on vector values or on inferred neighborhoods."
)
THEME_POLICY = (
    "Theme labels are independently authored strings compared by exact "
    "equality. Labels are not case-folded, not derived from statement text, "
    "and not inferred from embedding neighborhoods."
)

_REQUIRED_KEYS = (
    "concept_id",
    "status",
    "metric",
    "parameters",
    "provenance",
    "gaps",
)
_STATUSES = frozenset({"ok", "gap", "undefined", "failed"})
_SAMPLE_KEYS = ("criteria", "statements")
_ID_LIST_KEYS = ("sample_ids", "criterion_ids", "statement_ids", "sample")
_ID_KEYS = ("id", "criterion_id", "statement_id")
_THEME_KEYS = ("theme", "theme_label", "authored_theme")
_VECTOR_KEYS = ("vector", "embedding", "values")
_AUTHORED_FLAGS = ("authored", "independently_authored", "theme_authored")
_IDENTITY_KEYS = ("vector_identity", "model_identity", "embedding_model")
_INFER_KEYS = (
    "infer_themes",
    "infer_theme",
    "cluster_themes",
    "themes_from_embeddings",
)
_INFERRED_SOURCES = frozenset(
    {
        "embedding",
        "embeddings",
        "embedding_neighborhood",
        "embedding-neighborhood",
        "inferred",
        "inference",
        "cluster",
        "clusters",
        "kmeans",
        "silhouette",
        "vector",
        "vectors",
        "nearest_neighbor",
        "neighborhood",
    }
)
_MISSING = object()
_AMBIGUOUS = object()

__all__ = ["evaluate"]


def evaluate(inputs: Any) -> dict[str, Any]:
    """Return the concept-22 theme similarity gap for a supplied sample.

    Parameters are the prespecified cosine, pair, and theme policies. The
    numeric gap is filled only after those policies are recorded. Supplied
    containers and vectors are not mutated. No model, store, or file is used.
    """
    parameters = _policy()
    provenance = _base_provenance(inputs if isinstance(inputs, Mapping) else None)
    if inputs is None or inputs == {}:
        return _finish("gap", parameters, provenance, ["missing criterion sample"])
    if not isinstance(inputs, Mapping):
        parameters["reason"] = "inputs must be a mapping"
        return _finish("failed", parameters, provenance, [])

    _record_context(inputs, parameters, provenance)
    inference = _inference_request(inputs)
    if inference:
        return _finish("gap", parameters, provenance, [inference])

    records, failed, gaps = _load_sample(inputs)
    if failed:
        parameters["reason"] = failed
        return _finish("failed", parameters, provenance, [])
    if records is None:
        return _finish("gap", parameters, provenance, gaps or ["missing criterion sample"])

    identity_failure = _identity_failure(inputs)
    if identity_failure:
        parameters["reason"] = identity_failure
        parameters["sample_reference"] = provenance["sample_reference"]
        return _finish("failed", parameters, provenance, [])

    parameters["sample_reference"] = provenance["sample_reference"]
    if gaps:
        parameters["theme_references"] = []
        parameters["n_supplied"] = None
        return _finish("gap", parameters, provenance, gaps)
    parameters["n_supplied"] = len(records)

    usable, excluded = _usable_records(records)
    parameters["excluded"] = excluded
    parameters["n_usable"] = len(usable)
    parameters["theme_references"] = _theme_references(records, usable)
    parameters["insufficient_groups"] = [
        item["theme"]
        for item in parameters["theme_references"]
        if item["insufficient_within_pairs"]
    ]

    pairs, cosine_failure = _enumerate_pairs(usable)
    if cosine_failure:
        parameters["reason"] = cosine_failure
        return _finish("failed", parameters, provenance, [])

    within = [pair for pair in pairs if pair["relation"] == "within_theme"]
    between = [pair for pair in pairs if pair["relation"] == "between_theme"]
    _fill_pair_report(parameters, pairs, within, between)

    within_ok = len(within) >= MINIMUM_PAIRS
    between_ok = len(between) >= MINIMUM_PAIRS
    if not within_ok or not between_ok:
        parameters["reason"] = "insufficient pairs"
        return _finish("undefined", parameters, provenance, [])

    parameters["reason"] = None
    return _finish("ok", parameters, provenance, [])


def _policy() -> dict[str, Any]:
    return {
        "concept_number": CONCEPT_NUMBER,
        "metric_name": METRIC_NAME,
        "similarity": SIMILARITY,
        "pair_enumeration": PAIR_ENUMERATION,
        "theme_policy": THEME_POLICY,
        "minimum_pairs": MINIMUM_PAIRS,
        "expected_vector_identity": EXPECTED_VECTOR_IDENTITY,
        "sample_reference": None,
        "theme_references": [],
        "pair_counts": {
            "unordered_nonself": None,
            "within_theme": None,
            "between_theme": None,
        },
        "means": {"within_theme": None, "between_theme": None},
        "insufficient_pairs": {
            "within_theme": None,
            "between_theme": None,
            "minimum_pairs": MINIMUM_PAIRS,
            "within_pair_count": None,
            "between_pair_count": None,
        },
        "insufficient_groups": [],
        "pairs": [],
        "excluded": [],
        "n_supplied": None,
        "n_usable": None,
        "reason": None,
    }


def _base_provenance(inputs: Mapping[str, Any] | None) -> dict[str, Any]:
    provenance = {
        "source": "supplied_inputs",
        "live_store": "not_accessed",
        "method": (
            "Mean cosine of unordered within-theme pairs minus mean cosine "
            "of unordered between-theme pairs, using supplied authored theme "
            "labels and supplied existing vectors. Themes are not inferred."
        ),
        "mutates_inputs": False,
        "model_calls": False,
        "file_writes": False,
        "themes_inferred": False,
        "ranking": "not_modified",
        "single_trial_selection": "not_modified",
        "vector_identity": None,
        "expected_vector_identity": EXPECTED_VECTOR_IDENTITY,
        "snapshot_id": None,
        "source_profile_id": None,
        "sample_reference": None,
        "ranking_inputs": "not_used",
        "absent": [],
    }
    if isinstance(inputs, Mapping):
        nested = inputs.get("provenance")
        if isinstance(nested, Mapping):
            for key in ("vector_identity", "snapshot_id", "source_profile_id"):
                if provenance[key] is None and nested.get(key) not in (None, ""):
                    provenance[key] = nested.get(key)
        for key in ("snapshot_id", "source_profile_id"):
            if key in inputs and inputs.get(key) not in (None, ""):
                provenance[key] = inputs.get(key)
        identity = _declared_identity(inputs)
        if identity is not None:
            provenance["vector_identity"] = identity
        reference = _sample_reference(inputs)
        provenance["sample_reference"] = None if reference is _AMBIGUOUS else reference
    absent = []
    for key in ("vector_identity", "snapshot_id", "source_profile_id", "sample_reference"):
        if provenance[key] in (None, ""):
            absent.append(key)
    provenance["absent"] = absent
    return provenance


def _record_context(
    inputs: Mapping[str, Any],
    parameters: dict[str, Any],
    provenance: dict[str, Any],
) -> None:
    parameters["sample_reference"] = provenance["sample_reference"]
    parameters["vector_identity"] = provenance["vector_identity"]


def _sample_reference(inputs: Mapping[str, Any]) -> Any:
    sample_id = inputs.get("sample_id", _MISSING)
    sample_reference = inputs.get("sample_reference", _MISSING)
    if sample_id is not _MISSING and sample_id not in (None, ""):
        if (
            sample_reference is not _MISSING
            and sample_reference not in (None, "")
            and sample_reference != sample_id
        ):
            return _AMBIGUOUS
        return sample_id
    if sample_reference is not _MISSING and sample_reference not in (None, ""):
        return sample_reference
    return None


def _inference_request(inputs: Mapping[str, Any]) -> str | None:
    for key in _INFER_KEYS:
        if key not in inputs:
            continue
        value = inputs[key]
        if value is True or callable(value):
            return "themes inferred from embeddings are not authored themes"
    return None


def _load_sample(
    inputs: Mapping[str, Any],
) -> tuple[list[dict[str, Any]] | None, str | None, list[str]]:
    reference = _sample_reference(inputs)
    if reference is _AMBIGUOUS:
        return None, "sample_id and sample_reference disagree", []

    present_samples = [key for key in _SAMPLE_KEYS if key in inputs]
    id_list_key, id_list = _id_list(inputs)
    has_maps = "themes" in inputs or "vectors" in inputs
    if present_samples and (id_list_key or has_maps):
        return None, "ambiguous sample: pass criteria or theme/vector mappings, not both", []
    if len(present_samples) > 1:
        return None, "ambiguous sample: criteria and statements are both present", []

    if present_samples:
        return _records_from_sequence(inputs[present_samples[0]])
    if id_list_key or has_maps:
        return _records_from_maps(inputs, id_list_key, id_list)
    return None, None, ["missing criterion sample"]


def _id_list(inputs: Mapping[str, Any]) -> tuple[str | None, Any]:
    for key in _ID_LIST_KEYS:
        if key not in inputs:
            continue
        value = inputs[key]
        if key == "sample" and isinstance(value, (str, bytes, bytearray)):
            continue
        return key, value
    return None, None


def _records_from_sequence(
    raw: Any,
) -> tuple[list[dict[str, Any]] | None, str | None, list[str]]:
    if raw is None or raw == [] or raw == ():
        return None, None, ["missing criterion sample"]
    if isinstance(raw, (str, bytes, bytearray)) or not isinstance(raw, Sequence):
        return None, "criteria must be a list of records", []
    records: list[dict[str, Any]] = []
    gaps: list[str] = []
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            return None, "each criterion must be a mapping", []
        record, failed, gap = _one_record(item, index)
        if failed:
            return None, failed, []
        if gap:
            gaps.append(gap)
            continue
        if record is not None:
            records.append(record)
    duplicate = _duplicate_id(records)
    if duplicate:
        return None, duplicate, []
    if gaps:
        return records, None, gaps
    return records, None, []


def _records_from_maps(
    inputs: Mapping[str, Any],
    id_list_key: str | None,
    id_list: Any,
) -> tuple[list[dict[str, Any]] | None, str | None, list[str]]:
    themes = inputs.get("themes", _MISSING)
    vectors = inputs.get("vectors", _MISSING)
    if themes is _MISSING or themes is None:
        return None, None, ["missing authored theme"]
    if vectors is _MISSING or vectors is None:
        return None, None, ["missing vector"]
    if not isinstance(themes, Mapping) or not isinstance(vectors, Mapping):
        return None, "themes and vectors must be mappings", []
    if id_list is None and id_list_key is None:
        theme_ids = list(themes.keys())
        vector_ids = list(vectors.keys())
        if theme_ids != vector_ids and set(theme_ids) != set(vector_ids):
            missing_themes = [item for item in vector_ids if item not in themes]
            missing_vectors = [item for item in theme_ids if item not in vectors]
            gaps = [f"missing authored theme: {item}" for item in missing_themes]
            gaps.extend(f"missing vector: {item}" for item in missing_vectors)
            return None, None, gaps or ["missing criterion sample"]
        if set(theme_ids) != set(vector_ids):
            return None, None, ["missing criterion sample"]
        ordered_ids = theme_ids
    else:
        if isinstance(id_list, (str, bytes, bytearray)) or not isinstance(id_list, Sequence):
            return None, "sample ids must be a list", []
        if len(id_list) == 0:
            return None, None, ["missing criterion sample"]
        ordered_ids = list(id_list)
        extra_themes = [item for item in themes.keys() if item not in ordered_ids]
        extra_vectors = [item for item in vectors.keys() if item not in ordered_ids]
        if extra_themes or extra_vectors:
            return None, "theme or vector ids are outside the prespecified sample", []

    records = []
    gaps = []
    for index, item_id in enumerate(ordered_ids):
        if item_id is None or isinstance(item_id, bool) or (
            isinstance(item_id, str) and not item_id.strip()
        ):
            return None, "criterion id must be a non-empty string or int", []
        if not isinstance(item_id, (str, int)):
            return None, "criterion id must be a non-empty string or int", []
        if item_id not in themes:
            gaps.append(f"missing authored theme: {item_id}")
            theme = _MISSING
        else:
            theme = themes[item_id]
        if item_id not in vectors or vectors[item_id] is None:
            gaps.append(f"missing vector: {item_id}")
            vector = None
        else:
            vector = vectors[item_id]
        if theme is _MISSING or vector is None:
            continue
        record, failed, gap = _one_record(
            {"id": item_id, "theme": theme, "vector": vector},
            index,
        )
        if failed:
            return None, failed, []
        if gap:
            gaps.append(gap)
            continue
        if record is not None:
            records.append(record)
    duplicate = _duplicate_id(records)
    if duplicate:
        return None, duplicate, []
    if gaps:
        return records, None, gaps
    if not records:
        return None, None, ["missing criterion sample"]
    return records, None, []


def _one_record(
    item: Mapping[str, Any],
    index: int,
) -> tuple[dict[str, Any] | None, str | None, str | None]:
    item_id, id_error = _record_id(item)
    if id_error:
        return None, id_error, None
    if _record_not_authored(item):
        return None, None, f"missing authored theme: {item_id}"
    source = item.get("theme_source", item.get("label_source"))
    if source is not None:
        if not isinstance(source, str) or source.strip().lower().replace(" ", "_") in _INFERRED_SOURCES:
            return None, None, f"theme is not independently authored: {item_id}"
    theme, theme_error, theme_gap = _theme_value(item, item_id)
    if theme_error:
        return None, theme_error, None
    if theme_gap:
        return None, None, theme_gap
    vector, vector_error, vector_gap = _vector_value(item, item_id)
    if vector_error:
        return None, vector_error, None
    if vector_gap:
        return None, None, vector_gap
    return (
        {
            "id": item_id,
            "index": index,
            "theme": theme,
            "vector": vector,
            "nct_id": item.get("nct_id"),
        },
        None,
        None,
    )


def _record_id(item: Mapping[str, Any]) -> tuple[Any, str | None]:
    found = [key for key in _ID_KEYS if key in item and item[key] is not None]
    if not found:
        return None, "criterion id is required"
    if len(found) > 1 and len({item[key] for key in found}) > 1:
        return None, "criterion id fields disagree"
    value = item[found[0]]
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None, "criterion id must be a non-empty string or int"
    if isinstance(value, str) and not value.strip():
        return None, "criterion id must be a non-empty string or int"
    return value, None


def _record_not_authored(item: Mapping[str, Any]) -> bool:
    flags = [item[key] for key in _AUTHORED_FLAGS if key in item]
    if not flags:
        return False
    if any(flag is False for flag in flags) and any(flag is True for flag in flags):
        return False
    return any(flag is False for flag in flags)


def _theme_value(
    item: Mapping[str, Any],
    item_id: Any,
) -> tuple[str | None, str | None, str | None]:
    found = [key for key in _THEME_KEYS if key in item]
    if not found:
        return None, None, f"missing authored theme: {item_id}"
    values = [item[key] for key in found]
    if any(value is None for value in values):
        return None, None, f"missing authored theme: {item_id}"
    if len(set(_stable(value) for value in values)) > 1:
        return None, "theme fields disagree", None
    theme = values[0]
    if isinstance(theme, str):
        if theme.strip() == "":
            return None, None, f"missing authored theme: {item_id}"
        return theme, None, None
    return None, "theme must be an authored string", None


def _vector_value(
    item: Mapping[str, Any],
    item_id: Any,
) -> tuple[list[float] | None, str | None, str | None]:
    raw, error = _raw_vector(item)
    if error == "ambiguous":
        return None, "vector fields disagree", None
    if error == "missing" or raw is None:
        return None, None, f"missing vector: {item_id}"
    return raw, None, None


def _raw_vector(raw: Any, depth: int = 0) -> tuple[Any, str | None]:
    if depth > 3:
        return None, "invalid"
    if isinstance(raw, Mapping):
        found = [key for key in _VECTOR_KEYS if key in raw]
        if not found:
            return raw, None
        values = [raw[key] for key in found]
        if len(found) > 1 and any(values[0] != value for value in values[1:]):
            return None, "ambiguous"
        return _raw_vector(values[0], depth + 1)
    return raw, None


def _stable(value: Any) -> Any:
    if isinstance(value, str):
        return value
    return ("nonstring", type(value).__name__, repr(value))


def _duplicate_id(records: list[dict[str, Any]]) -> str | None:
    seen = set()
    for record in records:
        if record["id"] in seen:
            return f"duplicate criterion id: {record['id']}"
        seen.add(record["id"])
    return None


def _declared_identity(inputs: Mapping[str, Any]) -> Any:
    found = []
    for key in _IDENTITY_KEYS:
        if key in inputs and inputs[key] not in (None, ""):
            found.append(inputs[key])
    nested = inputs.get("provenance")
    if isinstance(nested, Mapping) and nested.get("vector_identity") not in (None, ""):
        found.append(nested.get("vector_identity"))
    if not found:
        return None
    if len(set(found)) > 1:
        return _AMBIGUOUS
    return found[0]


def _identity_failure(inputs: Mapping[str, Any]) -> str | None:
    identity = _declared_identity(inputs)
    if identity is _AMBIGUOUS:
        return "vector identity fields disagree"
    if identity is None:
        return None
    if identity != EXPECTED_VECTOR_IDENTITY:
        return "vector identity must be nomic-embed-text-v1.5"
    return None


def _usable_records(
    records: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    parsed: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for record in records:
        components, reason = _components(record["vector"])
        if components is None:
            excluded.append(
                {"id": record["id"], "index": record["index"], "reason": reason}
            )
            continue
        parsed.append({**record, "vector": components})
    if not parsed:
        return [], excluded
    width = len(parsed[0]["vector"])
    usable = []
    for record in parsed:
        if len(record["vector"]) != width:
            excluded.append(
                {
                    "id": record["id"],
                    "index": record["index"],
                    "reason": "length_mismatch",
                }
            )
            continue
        usable.append(record)
    excluded.sort(key=lambda item: item["index"])
    return usable, excluded


def _components(raw: Any) -> tuple[list[float] | None, str | None]:
    if isinstance(raw, (str, bytes, bytearray)) or raw is None:
        return None, "not_a_vector"
    if not isinstance(raw, Sequence) or isinstance(raw, Mapping):
        return None, "not_a_vector"
    if len(raw) == 0:
        return None, "empty"
    values: list[float] = []
    for component in raw:
        if isinstance(component, bool) or isinstance(component, str):
            return None, "non_numeric"
        if not isinstance(component, (int, float)):
            try:
                component = float(component)
            except (TypeError, ValueError):
                return None, "non_numeric"
        number = float(component)
        if not math.isfinite(number):
            return None, "nonfinite"
        values.append(number)
    if sum(value * value for value in values) == 0.0:
        return None, "zero"
    return values, None


def _theme_references(
    records: list[dict[str, Any]],
    usable: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    usable_ids = {record["id"] for record in usable}
    order: list[str] = []
    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        theme = record["theme"]
        if theme not in grouped:
            order.append(theme)
            grouped[theme] = []
        grouped[theme].append(record)
    references = []
    for theme in order:
        members = grouped[theme]
        usable_members = [item["id"] for item in members if item["id"] in usable_ids]
        excluded_ids = [item["id"] for item in members if item["id"] not in usable_ids]
        within_pair_count = len(usable_members) * (len(usable_members) - 1) // 2
        references.append(
            {
                "theme": theme,
                "criterion_ids": [item["id"] for item in members],
                "usable_ids": usable_members,
                "excluded_ids": excluded_ids,
                "within_pair_count": within_pair_count,
                "insufficient_within_pairs": len(usable_members) < 2,
                "authored": True,
            }
        )
    return references


def _enumerate_pairs(
    usable: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], str | None]:
    pairs: list[dict[str, Any]] = []
    for left_at, left in enumerate(usable):
        for right in usable[left_at + 1 :]:
            if left["index"] >= right["index"]:
                return [], "pair enumeration did not follow input order"
            cosine = _cosine(left["vector"], right["vector"])
            if cosine is None:
                return [], "cosine undefined for a usable pair"
            relation = (
                "within_theme" if left["theme"] == right["theme"] else "between_theme"
            )
            pairs.append(
                {
                    "left_id": left["id"],
                    "right_id": right["id"],
                    "left_index": left["index"],
                    "right_index": right["index"],
                    "relation": relation,
                    "theme": left["theme"] if relation == "within_theme" else None,
                    "themes": [left["theme"], right["theme"]],
                    "cosine": cosine,
                }
            )
    return pairs, None


def _cosine(left: list[float], right: list[float]) -> float | None:
    if len(left) != len(right) or not left:
        return None
    dot = 0.0
    left_norm = 0.0
    right_norm = 0.0
    for left_value, right_value in zip(left, right):
        dot += left_value * right_value
        left_norm += left_value * left_value
        right_norm += right_value * right_value
    if left_norm == 0.0 or right_norm == 0.0:
        return None
    value = dot / (math.sqrt(left_norm) * math.sqrt(right_norm))
    if not math.isfinite(value):
        return None
    return value


def _fill_pair_report(
    parameters: dict[str, Any],
    pairs: list[dict[str, Any]],
    within: list[dict[str, Any]],
    between: list[dict[str, Any]],
) -> None:
    within_mean, within_sum = _mean(within)
    between_mean, between_sum = _mean(between)
    parameters["pairs"] = pairs
    parameters["pair_counts"] = {
        "unordered_nonself": len(pairs),
        "within_theme": len(within),
        "between_theme": len(between),
    }
    parameters["means"] = {
        "within_theme": within_mean,
        "between_theme": between_mean,
    }
    parameters["insufficient_pairs"] = {
        "within_theme": len(within) < MINIMUM_PAIRS,
        "between_theme": len(between) < MINIMUM_PAIRS,
        "minimum_pairs": MINIMUM_PAIRS,
        "within_pair_count": len(within),
        "between_pair_count": len(between),
    }
    parameters["within_numerator"] = within_sum
    parameters["within_denominator"] = len(within)
    parameters["between_numerator"] = between_sum
    parameters["between_denominator"] = len(between)
    parameters["_metric_parts"] = {
        "within_mean": within_mean,
        "between_mean": between_mean,
        "within_numerator": within_sum,
        "within_denominator": len(within),
        "between_numerator": between_sum,
        "between_denominator": len(between),
    }


def _mean(pairs: list[dict[str, Any]]) -> tuple[float | None, float | None]:
    if len(pairs) < MINIMUM_PAIRS:
        return None, None
    total = sum(pair["cosine"] for pair in pairs)
    return total / len(pairs), total


def _metric_from(parameters: dict[str, Any], status: str) -> dict[str, Any]:
    parts = parameters.get("_metric_parts")
    if not isinstance(parts, dict):
        parts = {}
    within_mean = parts.get("within_mean")
    between_mean = parts.get("between_mean")
    value = None
    if status == "ok" and within_mean is not None and between_mean is not None:
        value = within_mean - between_mean
    return {
        "name": METRIC_NAME,
        "value": value,
        "numerator": None,
        "denominator": None,
        "units": "cosine similarity",
        "within_mean": within_mean,
        "between_mean": between_mean,
        "within_numerator": parts.get("within_numerator"),
        "within_denominator": parts.get("within_denominator"),
        "between_numerator": parts.get("between_numerator"),
        "between_denominator": parts.get("between_denominator"),
    }


def _finish(
    status: str,
    parameters: dict[str, Any],
    provenance: dict[str, Any],
    gaps: list[str],
) -> dict[str, Any]:
    metric = _metric_from(parameters, status)
    parameters.pop("_metric_parts", None)
    return _result(status, metric, parameters, provenance, gaps)


def _result(
    status: str,
    metric: dict[str, Any],
    parameters: dict[str, Any],
    provenance: dict[str, Any],
    gaps: list[str],
) -> dict[str, Any]:
    if status not in _STATUSES:
        raise RuntimeError(f"invalid status: {status}")
    result = {
        "concept_id": CONCEPT_ID,
        "status": status,
        "metric": metric,
        "parameters": parameters,
        "provenance": provenance,
        "gaps": list(gaps),
    }
    missing = [key for key in _REQUIRED_KEYS if key not in result]
    if missing:
        raise RuntimeError(f"result missing keys: {missing}")
    return result
