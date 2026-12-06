"""Concept 16: mean top-result-set agreement across wording repetitions.

This check compares a prespecified set of meaning-preserving paraphrases to
the original wording. It does not embed, scan a store, or write files.
Importing this module does not load a model or touch the network.

Input schema
------------
``inputs`` is a mapping.

- ``original`` (required): mapping with ``variant_id`` (default
  ``"original"``) and ``result_ids``, a ranked sequence of trial identifiers.
  Items may be strings or mappings with ``id``, ``nct_id``, or ``trial_id``.
  Optional ``score`` on a mapping is used only to record a cutoff tie.
- ``paraphrases`` (required for a completed mean): sequence of the same kind
  of mapping, one per prespecified paraphrase. This list is the repetition
  set. ``prespecified_variant_ids``, when present, must be a subset of those
  variant identifiers; any absent id is a gap.
- ``top_set_size``: positive int, default 5. Recorded before scoring. The
  compared set is the first that many unique ids. Shorter lists are not padded.
- Fixed context, optional but compared when present on ``inputs``, ``original``,
  or any paraphrase: ``diagnosis``, ``location``, ``facts``, ``store``,
  ``ranking`` (either top-level or under ``fixed``). Distinct values are an
  invariant failure, not a pass.
- ``provenance``: optional mapping. Recognized identities are
  ``source_profile_id``, ``snapshot_id``, ``model_identity``,
  ``vector_identity``, and ``ranking_inputs``.
- Callables such as ``embed``, ``embedder``, or ``retrieve`` are not invoked.
  Supply id sets from cached retrieval. ``embed_whole_store`` true stops at
  :func:`query_variant_embed_handoff` and does not embed.

Output fields
-------------
``concept_id`` (16), ``status`` (``ok``, ``gap``, ``undefined``, or
``failed``), ``metric``, ``parameters``, ``provenance``, ``gaps``.

``metric`` reports ``individual_agreements``, ``mean``, ``range`` (max minus
min), ``set_size`` (the top-set size used), and ``variant_identifiers``.
Each agreement is Jaccard similarity of the two top sets:
``|intersection| / |union|``. An empty union has an empty denominator and is
``undefined``. ``metric["numerator"]`` and ``metric["denominator"]`` are the
reduced fraction of the mean when the mean is defined.

``gaps`` lists missing prerequisites. Missing prespecified paraphrases or
their id sets stay gaps. ``discrepancies`` lists fixed-context violations
when status is ``failed``. Measured agreements are still returned when they
can be computed; a violation is not rewritten as ``ok``.

Bounded example
---------------
>>> evaluate({
...     "original": {"variant_id": "original", "result_ids": ["A", "B"]},
...     "paraphrases": [
...         {"variant_id": "p1", "result_ids": ["A", "B"]},
...         {"variant_id": "p2", "result_ids": ["A", "C"]},
...     ],
...     "top_set_size": 5,
... })["status"]
'ok'

Necessary references
--------------------
The original wording's top-result ids, every prespecified paraphrase id, and
that paraphrase's top-result ids. Diagnosis, location, facts, store, and
ranking must be the same across the repetition when they are declared.
Vector identity, when retrieval was embedded, is the cached
``nomic-embed-text-v1.5`` query vector. This module does not produce it.

Costly-operation guard
----------------------
No import-time scan, model call, or file write. Whole-store embedding is not
executed; callers stop at :func:`query_variant_embed_handoff`.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from fractions import Fraction
from typing import Any

CONCEPT_ID = 16
DEFAULT_TOP_SET_SIZE = 5
MODEL_IDENTITY = "nomic-embed-text-v1.5"
FIXED_FIELDS = ("diagnosis", "location", "facts", "store", "ranking")
_ID_KEYS = ("id", "nct_id", "trial_id")

__all__ = ["evaluate", "query_variant_embed_handoff"]


def query_variant_embed_handoff(inputs: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Unexecuted handoff for a bounded wording-variant embedding.

    Does not call a model, scan a store, read ``inputs`` callables, or write
    files. A notebook may name this callable; nothing here invokes it.
    """

    del inputs  # accepted so callers can pass the same mapping; never used
    return {
        "executed": False,
        "embedding_invoked": False,
        "callable": "eval_checks.c16_wording_set_agreement.query_variant_embed_handoff",
        "model_identity": MODEL_IDENTITY,
        "scope": "prespecified wording variants only",
        "whole_store": False,
        "needed": [
            "cached nomic-embed-text-v1.5 query vectors for the original wording and each prespecified paraphrase",
            "or supplied top-result id sets for that same prespecified wording set",
        ],
    }


def evaluate(inputs: Mapping[str, Any]) -> dict[str, Any]:
    """Measure mean Jaccard agreement of paraphrase top sets with the original."""

    if not isinstance(inputs, Mapping):
        return _envelope(
            status="gap",
            metric=_empty_metric(DEFAULT_TOP_SET_SIZE),
            parameters=_parameters(DEFAULT_TOP_SET_SIZE),
            provenance=_provenance({}, embedding_invoked=False),
            gaps=[_gap("invalid_inputs", "inputs must be a mapping", "a mapping of original, paraphrases, and top_set_size")],
        )

    top_set_size, size_gap = _top_set_size(inputs)
    parameters = _parameters(top_set_size if size_gap is None else DEFAULT_TOP_SET_SIZE)
    if size_gap is None:
        parameters["top_set_size"] = top_set_size
    provenance = _provenance(inputs, embedding_invoked=False)
    handoff = query_variant_embed_handoff(None)

    if _truthy(inputs.get("embed_whole_store")) or _truthy(inputs.get("embed_store")):
        provenance["whole_store_embedding"] = "stopped"
        provenance["handoff"] = handoff
        return _envelope(
            status="gap",
            metric=_empty_metric(parameters["top_set_size"]),
            parameters=parameters,
            provenance=provenance,
            gaps=[
                _gap(
                    "whole_store_embedding_not_run",
                    "Whole-store embedding is not run by this check.",
                    "cached query vectors or supplied top-result id sets",
                    handoff=handoff,
                )
            ],
        )

    if size_gap is not None:
        return _envelope(
            status="gap",
            metric=_empty_metric(parameters["top_set_size"]),
            parameters=parameters,
            provenance=provenance,
            gaps=[size_gap],
        )

    original = inputs.get("original")
    if not isinstance(original, Mapping):
        return _envelope(
            status="gap",
            metric=_empty_metric(top_set_size),
            parameters=parameters,
            provenance=provenance,
            gaps=[_gap("missing_original", "Original wording comparator is missing.", "original.result_ids and variant_id")],
        )

    original_id = _variant_id(original, default="original")
    paraphrases, paraphrase_gap = _paraphrase_records(inputs)
    if paraphrase_gap is not None:
        return _envelope(
            status="gap",
            metric=_empty_metric(top_set_size, variant_identifiers=[original_id]),
            parameters=parameters,
            provenance=provenance,
            gaps=[paraphrase_gap],
        )

    gaps: list[dict[str, Any]] = []
    records = [("original", original_id, original)]
    seen_ids = {original_id}
    for record in paraphrases:
        variant_id = record.get("variant_id")
        if not isinstance(variant_id, str) or not variant_id.strip():
            gaps.append(_gap("missing_variant_id", "A prespecified paraphrase has no variant_id.", "variant_id on every paraphrase"))
            continue
        variant_id = variant_id.strip()
        if variant_id in seen_ids:
            gaps.append(
                _gap(
                    "duplicate_variant_id",
                    f"Variant identifier {variant_id!r} is repeated.",
                    "unique variant_id values for the original and each paraphrase",
                )
            )
        seen_ids.add(variant_id)
        records.append(("paraphrase", variant_id, record))

    missing_ids = _missing_prespecified(inputs, [item[1] for item in records if item[0] == "paraphrase"])
    if missing_ids:
        gaps.append(
            _gap(
                "missing_paraphrases",
                "Prespecified paraphrases are missing: " + ", ".join(missing_ids) + ".",
                "result id sets for " + ", ".join(missing_ids),
            )
        )

    parsed: list[dict[str, Any]] = []
    for role, variant_id, record in records:
        if any(gap["code"] == "missing_variant_id" for gap in gaps) and role == "paraphrase" and not isinstance(record.get("variant_id"), str):
            continue
        top, parse_gap = _top_set(record, top_set_size, variant_id)
        if parse_gap is not None:
            gaps.append(parse_gap)
            parsed.append({"role": role, "variant_id": variant_id, "top": None, "meta": {}})
        else:
            parsed.append({"role": role, "variant_id": variant_id, "top": top, "meta": _set_meta(record, top_set_size)})

    discrepancies = _fixed_discrepancies(inputs, original, paraphrases)
    variant_identifiers = [original_id, *[item["variant_id"] for item in parsed if item["role"] == "paraphrase"]]
    variant_identifiers.extend(missing_ids)

    if gaps:
        provenance["fixed"] = _declared_fixed(inputs, original, paraphrases)
        return _envelope(
            status="gap",
            metric=_empty_metric(top_set_size, variant_identifiers=variant_identifiers),
            parameters=parameters,
            provenance=provenance,
            gaps=gaps,
            discrepancies=discrepancies,
        )

    original_parsed = next(item for item in parsed if item["role"] == "original")
    original_top = original_parsed["top"]
    agreements = []
    fractions: list[Fraction] = []
    undefined = False
    for item in parsed:
        if item["role"] != "paraphrase":
            continue
        agreement = _jaccard(original_top["ids"], item["top"]["ids"])
        row = {
            "variant_id": item["variant_id"],
            "comparator_id": original_id,
            "numerator": agreement["numerator"],
            "denominator": agreement["denominator"],
            "agreement": agreement["agreement"],
            "original_ids": list(original_top["ids"]),
            "variant_ids": list(item["top"]["ids"]),
            "available_result_length": item["meta"]["available_result_length"],
            "used_result_length": item["top"]["used_result_length"],
            "tie_at_cutoff": item["meta"]["tie_at_cutoff"],
            "original_tie_at_cutoff": original_parsed["meta"]["tie_at_cutoff"],
        }
        agreements.append(row)
        if agreement["fraction"] is None:
            undefined = True
        else:
            fractions.append(agreement["fraction"])

    metric = _empty_metric(top_set_size, variant_identifiers=variant_identifiers)
    metric["individual_agreements"] = agreements
    metric["comparison_count"] = len(agreements)
    metric["prespecified_set_size"] = len(agreements)
    provenance["fixed"] = _declared_fixed(inputs, original, paraphrases)
    provenance["comparator_id"] = original_id
    provenance["reference_identifiers"] = list(variant_identifiers)

    if undefined or not agreements:
        metric["value"] = None
        metric["mean"] = None
        metric["range"] = None
        metric["numerator"] = 0
        metric["denominator"] = 0
        status = "undefined"
    else:
        mean = sum(fractions, Fraction(0)) / len(fractions)
        low = min(fractions)
        high = max(fractions)
        span = high - low
        metric["value"] = float(mean)
        metric["mean"] = float(mean)
        metric["numerator"] = mean.numerator
        metric["denominator"] = mean.denominator
        metric["range"] = float(span)
        metric["range_min"] = float(low)
        metric["range_max"] = float(high)
        metric["range_numerator"] = span.numerator
        metric["range_denominator"] = span.denominator
        status = "ok"

    if discrepancies:
        status = "failed"

    return _envelope(
        status=status,
        metric=metric,
        parameters=parameters,
        provenance=provenance,
        gaps=[],
        discrepancies=discrepancies,
    )


def _parameters(top_set_size: int) -> dict[str, Any]:
    return {
        "top_set_size": top_set_size,
        "agreement": "jaccard",
        "comparator": "original_wording",
        "repetition_kind": "wording",
        "repetition_label": "wording repetitions",
        "recorded_before_scoring": True,
    }


def _provenance(inputs: Mapping[str, Any], *, embedding_invoked: bool) -> dict[str, Any]:
    supplied = inputs.get("provenance")
    supplied = supplied if isinstance(supplied, Mapping) else {}
    model_identity = supplied.get("model_identity") or inputs.get("model_identity") or MODEL_IDENTITY
    vector_identity = supplied.get("vector_identity") or inputs.get("vector_identity") or "supplied-id-sets"
    return {
        "source_profile_id": supplied.get("source_profile_id") or inputs.get("source_profile_id"),
        "snapshot_id": supplied.get("snapshot_id") or inputs.get("snapshot_id"),
        "model_identity": model_identity,
        "vector_identity": vector_identity,
        "ranking_inputs": supplied.get("ranking_inputs") if "ranking_inputs" in supplied else inputs.get("ranking_inputs"),
        "repetition_kind": "wording",
        "repetition_label": "wording repetitions",
        "comparator": "original_wording",
        "embedding_invoked": embedding_invoked,
        "retrieve_invoked": False,
    }


def _empty_metric(set_size: int, variant_identifiers: list[str] | None = None) -> dict[str, Any]:
    return {
        "name": "mean_top_result_set_agreement",
        "agreement": "jaccard",
        "value": None,
        "numerator": None,
        "denominator": None,
        "mean": None,
        "range": None,
        "set_size": set_size,
        "prespecified_set_size": 0,
        "comparison_count": 0,
        "individual_agreements": [],
        "variant_identifiers": list(variant_identifiers or []),
    }


def _envelope(
    *,
    status: str,
    metric: dict[str, Any],
    parameters: dict[str, Any],
    provenance: dict[str, Any],
    gaps: list[dict[str, Any]],
    discrepancies: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "concept_id": CONCEPT_ID,
        "status": status,
        "metric": metric,
        "parameters": parameters,
        "provenance": provenance,
        "gaps": gaps,
        "discrepancies": list(discrepancies or []),
    }


def _gap(code: str, detail: str, needed: str, handoff: dict[str, Any] | None = None) -> dict[str, Any]:
    row: dict[str, Any] = {"code": code, "detail": detail, "needed": needed}
    if handoff is not None:
        row["handoff"] = handoff
    return row


def _truthy(value: Any) -> bool:
    return value is True or value == 1


def _top_set_size(inputs: Mapping[str, Any]) -> tuple[int, dict[str, Any] | None]:
    if "top_set_size" not in inputs or inputs.get("top_set_size") is None:
        return DEFAULT_TOP_SET_SIZE, None
    value = inputs.get("top_set_size")
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        return DEFAULT_TOP_SET_SIZE, _gap(
            "invalid_top_set_size",
            "top_set_size must be a positive integer.",
            "top_set_size >= 1",
        )
    return value, None


def _variant_id(record: Mapping[str, Any], default: str | None = None) -> str:
    value = record.get("variant_id")
    if isinstance(value, str) and value.strip():
        return value.strip()
    if default is not None:
        return default
    return ""


def _paraphrase_records(inputs: Mapping[str, Any]) -> tuple[list[Mapping[str, Any]], dict[str, Any] | None]:
    if "paraphrases" not in inputs or inputs.get("paraphrases") is None:
        return [], _gap(
            "missing_paraphrases",
            "Prespecified paraphrases are missing.",
            "the full prespecified paraphrase set and each result id set",
        )
    paraphrases = inputs.get("paraphrases")
    if not isinstance(paraphrases, Sequence) or isinstance(paraphrases, (str, bytes)):
        return [], _gap(
            "invalid_inputs",
            "paraphrases must be a sequence of mappings.",
            "a sequence of paraphrase records",
        )
    records: list[Mapping[str, Any]] = []
    for item in paraphrases:
        if not isinstance(item, Mapping):
            return [], _gap(
                "invalid_inputs",
                "Each paraphrase must be a mapping.",
                "paraphrase mappings with variant_id and result_ids",
            )
        records.append(item)
    return records, None


def _missing_prespecified(inputs: Mapping[str, Any], present: list[str]) -> list[str]:
    required = inputs.get("prespecified_variant_ids")
    if required is None:
        return []
    if isinstance(required, (str, bytes)) or not isinstance(required, Sequence):
        return []
    present_set = set(present)
    missing = []
    for item in required:
        if isinstance(item, str) and item.strip() and item.strip() not in present_set:
            missing.append(item.strip())
    return missing


def _top_set(record: Mapping[str, Any], top_set_size: int, variant_id: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    if "result_ids" not in record or record.get("result_ids") is None:
        return None, _gap(
            "missing_result_ids",
            f"Result ids are missing for variant {variant_id!r}.",
            f"result_ids for {variant_id}",
        )
    raw = record.get("result_ids")
    if isinstance(raw, (str, bytes)) or not isinstance(raw, Sequence):
        return None, _gap(
            "invalid_result_ids",
            f"result_ids for variant {variant_id!r} must be a sequence of identifiers.",
            f"a sequence of identifiers for {variant_id}",
        )
    ids: list[str] = []
    scores: list[float | None] = []
    for item in raw:
        identifier, score, error = _identifier(item)
        if error is not None or not identifier:
            detail = error or "Empty identifier"
            return None, _gap("invalid_result_ids", f"{detail} on variant {variant_id!r}.", f"identifiers for {variant_id}")
        if identifier not in ids:
            ids.append(identifier)
            scores.append(score)
        if len(ids) == top_set_size:
            break
    return {"ids": ids, "scores": scores, "used_result_length": len(ids)}, None


def _identifier(item: Any) -> tuple[str | None, float | None, str | None]:
    score = None
    if isinstance(item, str):
        text = item.strip()
        if not text:
            return None, None, "Empty identifier"
        return text, None, None
    if isinstance(item, bool) or not isinstance(item, int) and isinstance(item, float):
        return None, None, "Identifier must be a string or int"
    if isinstance(item, int):
        return str(item), None, None
    if isinstance(item, Mapping):
        found = None
        for key in _ID_KEYS:
            if key in item and item.get(key) is not None:
                found = item.get(key)
                break
        if isinstance(found, str):
            text = found.strip()
            if not text:
                return None, None, "Empty identifier"
            identifier = text
        elif isinstance(found, int) and not isinstance(found, bool):
            identifier = str(found)
        else:
            return None, None, "Result item is missing id, nct_id, or trial_id"
        raw_score = item.get("score")
        if isinstance(raw_score, bool) or raw_score is None:
            score = None
        elif isinstance(raw_score, (int, float)):
            score = float(raw_score)
        else:
            return None, None, "score must be numeric when present"
        return identifier, score, None
    return None, None, "Identifier must be a string, int, or mapping"


def _set_meta(record: Mapping[str, Any], top_set_size: int) -> dict[str, Any]:
    raw = record.get("result_ids")
    available = len(raw) if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)) else 0
    tie = _tie_at_cutoff(raw, top_set_size)
    return {"available_result_length": available, "tie_at_cutoff": tie}


def _tie_at_cutoff(raw: Any, top_set_size: int) -> bool | None:
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return None
    unique: list[tuple[str, float | None]] = []
    seen: set[str] = set()
    for item in raw:
        identifier, score, error = _identifier(item)
        if error is not None or identifier is None or identifier in seen:
            continue
        seen.add(identifier)
        unique.append((identifier, score))
    if len(unique) <= top_set_size:
        return False
    boundary = unique[top_set_size - 1][1]
    nxt = unique[top_set_size][1]
    if boundary is None or nxt is None:
        return None
    return boundary == nxt


def _jaccard(left: list[str], right: list[str]) -> dict[str, Any]:
    union = set(left) | set(right)
    if not union:
        return {"numerator": 0, "denominator": 0, "agreement": None, "fraction": None}
    intersection = set(left) & set(right)
    fraction = Fraction(len(intersection), len(union))
    return {
        "numerator": len(intersection),
        "denominator": len(union),
        "agreement": float(fraction),
        "fraction": fraction,
    }


def _fixed_view(record: Mapping[str, Any]) -> dict[str, Any]:
    view: dict[str, Any] = {}
    nested = record.get("fixed")
    if isinstance(nested, Mapping):
        for key in FIXED_FIELDS:
            if key in nested:
                view[key] = nested[key]
    for key in FIXED_FIELDS:
        if key in record:
            view[key] = record[key]
    return view


def _canon(value: Any) -> str:
    return json.dumps(value, sort_keys=True, default=str)


def _fixed_discrepancies(
    inputs: Mapping[str, Any],
    original: Mapping[str, Any],
    paraphrases: list[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    observed: dict[str, list[tuple[str, Any]]] = {key: [] for key in FIXED_FIELDS}
    sources: list[tuple[str, Mapping[str, Any]]] = [("declared", inputs), ("original", original)]
    for record in paraphrases:
        sources.append((_variant_id(record, default="paraphrase"), record))
    for source_id, record in sources:
        for key, value in _fixed_view(record).items():
            observed[key].append((source_id, value))
    discrepancies = []
    for key, pairs in observed.items():
        canons = {_canon(value) for _, value in pairs}
        if len(canons) <= 1:
            continue
        discrepancies.append(
            {
                "field": key,
                "observed": [{"variant_id": source_id, "value": value} for source_id, value in pairs],
            }
        )
    return discrepancies


def _declared_fixed(
    inputs: Mapping[str, Any],
    original: Mapping[str, Any],
    paraphrases: list[Mapping[str, Any]],
) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for record in (inputs, original, *paraphrases):
        for key, value in _fixed_view(record).items():
            merged.setdefault(key, value)
    merged["declared"] = bool(merged)
    return merged
