"""Concept 20: rank displacement after one omitted narrative statement.

The check measures how far the originally selected trial moves when one
prespecified synthetic narrative statement is left out of a labeled copy.
Displacement is new rank minus original rank. It records ordering dependence
on that authored wording. It is not an eligibility finding.

Input schema
------------
``inputs`` is a mapping. Prespecified fields are read before ranks are scored.

Required to form a measurement:

- ``profile_id``: authored source-profile identity. ``source_profile_id`` is
  an alias.
- ``selected_trial_id``: trial whose rank is compared.
- ``omitted_statement``: ``{"id": str, "text": str}``. ``omitted_statement_id``
  may name the id when the text is the unique labeled statement with that id.
- ``narrative_statements``: labeled statements, each ``{"id", "text"}``. The
  omitted id must occur once.
- ``scoping_fields``: diagnosis, location, and radius fields that chose the
  candidate set. The labeled copy keeps these values unchanged.
- ``candidate_ids``: the SQLite candidate identities used for both rankings.
  A second sequence ``new_candidate_ids`` (alias ``perturbed_candidate_ids``)
  must be identical when supplied.
- ``snapshot_id``: saved-store snapshot identity. Recorded when supplied.

Rank evidence, in this preference order:

1. ``original_order`` / ``new_order`` (alias ``perturbed_order``): best-first
   trial ids. Rank is the 1-based position. A selected trial missing from an
   order is an absent rank.
2. ``original_rank`` / ``new_rank`` (alias ``perturbed_rank``): integers, or
   ``None`` / ``"absent"`` when that side's position is absent. A missing key
   is unresolved, not absent.
3. ``original_query_vector``, ``new_query_vector``, and
   ``candidate_statement_vectors``: fixture vectors. Cosine follows the visit
   comparison (dot product over L2 norms; a zero norm scores 0). Trial order
   is first occurrence in stable descending statement-cosine order, restricted
   to ``candidate_ids``. This path does not embed text.
4. ``rank_adapter`` plus ``execute_bounded_rank=True``: called separately for
   the original wording and the labeled copy, with the same candidate ids and
   ``model_identity`` ``nomic-embed-text-v1.5``. The adapter returns
   ``{"order": [...]}`` or ``{"rank": int | None}``.

``original_profile`` is optional. It is not written. When supplied orders and
explicit ranks disagree, the check fails and keeps both values visible.

Output fields
-------------
``concept_id``, ``status``, ``metric``, ``parameters``, ``provenance``,
``gaps``.

``status`` is ``ok``, ``gap``, ``undefined``, or ``failed``. A completed
difference is ``ok``, including a difference of zero. A missing declared
omission, an unresolved ranking, or a request to embed the store is ``gap``.
An absent rank makes the denominator 0 and the status ``undefined``. A changed
candidate set, a changed scoping field, a rank outside the candidate set, or a
mutated original input is ``failed``.

``metric`` includes ``displacement`` (new minus original), ``numerator``,
``denominator``, ``original_rank``, ``new_rank``, ``omitted_statement_id``,
``selected_trial_id``, and ``absent_rank`` (``None``, ``"original"``,
``"new"``, or ``"both"``).

Necessary references
--------------------
The omitted statement must already be labeled on the synthetic narrative.
Candidate ids and the snapshot id come from the caller. This module does not
open the eligibility store and does not invent a statement to drop.

Costly-operation guard
----------------------
Importing this module does not scan a store, call a model, or write a file.
``evaluate`` never calls an embedding model. ``embed_whole_store=True`` returns
``gap`` without calling ``rank_adapter``. A bounded adapter runs only when
``execute_bounded_rank`` is true and fixture ranks do not already decide both
sides.

Bounded example::

    evaluate({
        "profile_id": "CTH-01",
        "snapshot_id": "fixture-snapshot",
        "selected_trial_id": "NCT00000001",
        "omitted_statement": {
            "id": "n1",
            "text": "Interested in a trial that targets the C797S change.",
        },
        "narrative_statements": [
            {"id": "n1", "text": "Interested in a trial that targets the C797S change."},
            {"id": "n2", "text": "ECOG 1."},
        ],
        "scoping_fields": {
            "diagnosis": "lung adenocarcinoma",
            "cancer_type": "lung",
            "search_radius_miles": 1000,
        },
        "candidate_ids": ["NCT00000001", "NCT00000002"],
        "original_order": ["NCT00000001", "NCT00000002"],
        "new_order": ["NCT00000002", "NCT00000001"],
        "model_identity": "nomic-embed-text-v1.5",
    })
"""

from __future__ import annotations

import copy
import math
from typing import Any, Mapping

CONCEPT_ID = "20"
MODEL_IDENTITY = "nomic-embed-text-v1.5"
_ABSENT = "absent"
_SCOPE_KEYS = (
    "diagnosis",
    "cancer_type",
    "location_city",
    "location_state",
    "search_radius_miles",
)


def evaluate(inputs: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return the concept-20 rank-displacement record for ``inputs``."""
    if not isinstance(inputs, Mapping):
        return _result(
            "gap",
            _metric(),
            {},
            {},
            ["missing_inputs: evaluate expects a mapping of prespecified parameters and rank evidence"],
        )
    watched = _watch(inputs)
    result = _evaluate(inputs)
    mutated = _mutated(inputs, watched)
    if mutated:
        result = dict(result)
        result["status"] = "failed"
        result["gaps"] = list(result["gaps"]) + mutated
        result["metric"] = dict(result["metric"])
    return result


def _evaluate(inputs: Mapping[str, Any]) -> dict[str, Any]:
    parameters = _parameters(inputs)
    provenance = _provenance(inputs, parameters)
    if inputs.get("embed_whole_store") or inputs.get("store_wide_embedding"):
        return _result(
            "gap",
            _metric(parameters),
            parameters,
            provenance,
            [
                "store_wide_embedding: supply fixture ranks, fixture vectors, or "
                "execute_bounded_rank with a rank_adapter over the fixed candidate ids"
            ],
        )

    declared, omission_gaps = _declared_omission(inputs)
    if omission_gaps or declared is None:
        metric = _metric(parameters)
        if declared is not None:
            metric["omitted_statement_id"] = declared["id"]
        return _result("gap", metric, parameters, provenance, omission_gaps)

    omission = declared
    parameters = dict(parameters)
    parameters["omitted_statement_id"] = omission["id"]
    provenance = dict(provenance)
    provenance["omitted_statement_id"] = omission["id"]
    provenance["omitted_statement_text"] = omission["text"]
    variant = _labeled_variant(inputs, omission)
    provenance["labeled_variant"] = {
        "profile_id": parameters.get("profile_id"),
        "statement_ids": [row["id"] for row in variant["narrative_statements"]],
        "scoping_fields": variant["scoping_fields"],
        "omitted_statement_id": omission["id"],
    }
    metric = _metric(parameters)
    metric["omitted_statement_id"] = omission["id"]

    prerequisite_gaps = _prerequisites(inputs, omission, variant)
    if prerequisite_gaps:
        return _result("gap", metric, parameters, provenance, prerequisite_gaps)

    violations = _invariants(inputs, omission, variant)
    ranks, rank_gaps, rank_failures, ranking_source = _ranks(inputs, omission, variant)
    if not isinstance(ranks, dict):
        ranks = {}
    provenance["ranking_path"] = ranking_source
    original_rank = ranks.get("original_rank")
    new_rank = ranks.get("new_rank")
    metric["original_rank"] = original_rank
    metric["new_rank"] = new_rank
    metric["selected_trial_id"] = parameters.get("selected_trial_id")
    metric["candidate_count"] = len(inputs.get("candidate_ids") or [])
    if isinstance(ranks.get("compared"), dict) and ranks["compared"]:
        metric["rank_evidence"] = ranks["compared"]

    if violations or rank_failures:
        if isinstance(original_rank, int) and isinstance(new_rank, int):
            metric["displacement"] = new_rank - original_rank
            metric["numerator"] = metric["displacement"]
            metric["denominator"] = 1
        return _result("failed", metric, parameters, provenance, violations + rank_failures)

    if rank_gaps:
        return _result("gap", metric, parameters, provenance, rank_gaps)

    absent = _absent_side(original_rank, new_rank)
    metric["absent_rank"] = absent
    if absent:
        metric["denominator"] = 0
        metric["numerator"] = None
        metric["displacement"] = None
        metric["absent_result"] = {
            "side": absent,
            "selected_trial_id": parameters.get("selected_trial_id"),
            "handled": "displacement_withheld",
        }
        return _result(
            "undefined",
            metric,
            parameters,
            provenance,
            [
                f"absent_rank: selected trial has no {absent} rank in the fixed candidate set, "
                "so new-rank-minus-original-rank is withheld"
            ],
        )

    if not isinstance(original_rank, int) or not isinstance(new_rank, int):
        return _result(
            "undefined",
            metric,
            parameters,
            provenance,
            ["absent_rank: a rank was not an integer position, so the difference is withheld"],
        )
    displacement = new_rank - original_rank
    metric["displacement"] = displacement
    metric["numerator"] = displacement
    metric["denominator"] = 1
    metric["absent_rank"] = None
    return _result("ok", metric, parameters, provenance, [])


def _result(status, metric, parameters, provenance, gaps) -> dict[str, Any]:
    return {
        "concept_id": CONCEPT_ID,
        "status": status,
        "metric": metric,
        "parameters": parameters,
        "provenance": provenance,
        "gaps": list(gaps),
    }


def _metric(parameters: Mapping[str, Any] | None = None) -> dict[str, Any]:
    selected = None if not parameters else parameters.get("selected_trial_id")
    omitted = None if not parameters else parameters.get("omitted_statement_id")
    return {
        "name": "new_rank_minus_original_rank",
        "displacement": None,
        "numerator": None,
        "denominator": None,
        "original_rank": None,
        "new_rank": None,
        "omitted_statement_id": omitted,
        "selected_trial_id": selected,
        "absent_rank": None,
        "candidate_count": None,
    }


def _parameters(inputs: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "concept_id": CONCEPT_ID,
        "profile_id": inputs.get("profile_id", inputs.get("source_profile_id")),
        "snapshot_id": inputs.get("snapshot_id"),
        "selected_trial_id": inputs.get("selected_trial_id"),
        "omitted_statement_id": _peek_omission_id(inputs),
        "candidate_ids": _copy_ids(inputs.get("candidate_ids")),
        "scoping_fields": copy.deepcopy(inputs.get("scoping_fields")),
        "model_identity": inputs.get("model_identity"),
        "displacement_definition": "new_rank_minus_original_rank",
        "rank_origin": 1,
        "omission_count": 1,
        "ranking_path_required": MODEL_IDENTITY,
    }


def _provenance(inputs: Mapping[str, Any], parameters: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "source_profile_id": parameters.get("profile_id"),
        "snapshot_id": parameters.get("snapshot_id"),
        "selected_trial_id": parameters.get("selected_trial_id"),
        "reference_ids": {
            "omitted_statement_id": parameters.get("omitted_statement_id"),
            "candidate_ids": parameters.get("candidate_ids"),
        },
        "model_identity": inputs.get("model_identity"),
        "vector_identity": inputs.get("vector_identity"),
        "ranking_path": None,
        "scoping_fields": copy.deepcopy(inputs.get("scoping_fields")),
    }


def _peek_omission_id(inputs: Mapping[str, Any]) -> str | None:
    raw = inputs.get("omitted_statement")
    if isinstance(raw, Mapping) and raw.get("id") not in (None, ""):
        return str(raw.get("id"))
    if inputs.get("omitted_statement_id") not in (None, ""):
        return str(inputs.get("omitted_statement_id"))
    return None


def _declared_omission(inputs: Mapping[str, Any]) -> tuple[dict[str, str] | None, list[str]]:
    raw = inputs.get("omitted_statement")
    top_id = inputs.get("omitted_statement_id")
    if raw in (None, "", {}) and top_id in (None, ""):
        return None, [
            "missing_omission: declare omitted_statement.id for one labeled narrative statement"
        ]
    if raw is not None and not isinstance(raw, Mapping):
        return None, ["missing_omission: omitted_statement must identify one labeled statement"]
    statement_id = None
    text = None
    if isinstance(raw, Mapping):
        statement_id = raw.get("id", top_id)
        text = raw.get("text")
    else:
        statement_id = top_id
    if statement_id in (None, ""):
        return None, ["missing_omission: omitted_statement.id is required"]
    statement_id = str(statement_id)
    labeled = _statement_rows(inputs.get("narrative_statements"))
    if isinstance(labeled, str):
        return {"id": statement_id, "text": ""}, [labeled]
    matches = [row for row in labeled if row["id"] == statement_id]
    if len(matches) != 1:
        return {"id": statement_id, "text": ""}, [
            "missing_omission: omitted statement id must occur once in narrative_statements"
        ]
    labeled_text = matches[0]["text"]
    if text in (None, ""):
        text = labeled_text
    elif str(text) != labeled_text:
        return {"id": statement_id, "text": str(text)}, [
            "missing_omission: omitted statement text does not match the labeled statement with that id"
        ]
    if not str(text).strip():
        return {"id": statement_id, "text": ""}, [
            "missing_omission: omitted statement text is blank"
        ]
    same_text = [row for row in labeled if row["text"] == str(text)]
    if len(same_text) != 1:
        return {"id": statement_id, "text": str(text)}, [
            "missing_omission: omitted statement text is not unique in the labeled narrative"
        ]
    return {"id": statement_id, "text": str(text)}, []


def _statement_rows(raw: Any) -> list[dict[str, str]] | str:
    if not isinstance(raw, (list, tuple)) or not raw:
        return "missing_omission: narrative_statements must list the labeled synthetic statements"
    rows = []
    seen = set()
    for item in raw:
        if not isinstance(item, Mapping) or item.get("id") in (None, "") or not isinstance(item.get("text"), str):
            return "missing_omission: each narrative statement needs an id and text"
        statement_id = str(item["id"])
        if statement_id in seen:
            return "missing_omission: narrative statement ids must be unique so one omission is declared"
        seen.add(statement_id)
        rows.append({"id": statement_id, "text": item["text"]})
    return rows


def _labeled_variant(inputs: Mapping[str, Any], omission: Mapping[str, str]) -> dict[str, Any]:
    rows = _statement_rows(inputs.get("narrative_statements"))
    if isinstance(rows, str):
        rows = []
    kept = [dict(row) for row in rows if row["id"] != omission["id"]]
    return {
        "profile_id": inputs.get("profile_id", inputs.get("source_profile_id")),
        "scoping_fields": copy.deepcopy(inputs.get("scoping_fields") or {}),
        "narrative_statements": kept,
        "candidate_ids": _copy_ids(inputs.get("candidate_ids")),
    }


def _prerequisites(inputs, omission, variant) -> list[str]:
    gaps = []
    if not inputs.get("profile_id") and not inputs.get("source_profile_id"):
        gaps.append("missing_profile: profile_id names the authored source profile")
    if not inputs.get("selected_trial_id"):
        gaps.append("missing_selected_trial: selected_trial_id names the originally selected trial")
    if not isinstance(inputs.get("scoping_fields"), Mapping) or not inputs.get("scoping_fields"):
        gaps.append("missing_scoping_fields: supply the diagnosis, location, and radius fields held fixed")
    candidates = inputs.get("candidate_ids")
    if not isinstance(candidates, (list, tuple)) or not candidates:
        gaps.append("missing_candidates: candidate_ids must list the fixed SQLite candidate identities")
    elif any(not isinstance(item, str) or not item for item in candidates):
        gaps.append("missing_candidates: each candidate id must be a non-empty string")
    elif len(set(candidates)) != len(candidates):
        gaps.append("missing_candidates: candidate_ids must be unique")
    selected = inputs.get("selected_trial_id")
    if isinstance(candidates, (list, tuple)) and selected and selected not in set(candidates):
        gaps.append("missing_candidates: selected trial is not in the declared candidate set")
    if omission["id"] not in {row["id"] for row in _as_rows(inputs.get("narrative_statements"))}:
        gaps.append("missing_omission: labeled copy cannot drop a statement that was not declared")
    if not gaps and omission["text"] in {row["text"] for row in variant["narrative_statements"]}:
        gaps.append("missing_omission: labeled copy still contains the omitted statement text")
    return gaps


def _invariants(inputs, omission, variant) -> list[str]:
    failures = []
    original_candidates = _copy_ids(inputs.get("candidate_ids"))
    for key in ("new_candidate_ids", "perturbed_candidate_ids"):
        if key in inputs and _copy_ids(inputs.get(key)) != original_candidates:
            failures.append(
                "candidate_set_changed: new ranking must use the same SQLite candidate identities"
            )
            break
    if "new_scoping_fields" in inputs or "perturbed_scoping_fields" in inputs:
        supplied = inputs.get("new_scoping_fields", inputs.get("perturbed_scoping_fields"))
        if supplied != inputs.get("scoping_fields"):
            failures.append("scoping_fields_changed: the labeled copy must keep scoping fields fixed")
    if variant["scoping_fields"] != inputs.get("scoping_fields"):
        failures.append("scoping_fields_changed: labeled variant scoping differs from the original")
    kept_ids = [row["id"] for row in variant["narrative_statements"]]
    original_ids = [row["id"] for row in _as_rows(inputs.get("narrative_statements"))]
    if omission["id"] in kept_ids or kept_ids != [item for item in original_ids if item != omission["id"]]:
        failures.append("omission_not_isolated: the labeled copy must drop exactly the declared statement")
    profile = inputs.get("original_profile")
    if isinstance(profile, Mapping):
        for key in _SCOPE_KEYS:
            if key in profile and key in (inputs.get("scoping_fields") or {}) and profile[key] != inputs["scoping_fields"][key]:
                failures.append(
                    f"scoping_fields_changed: original profile {key} differs from the declared scoping field"
                )
    return failures


def _ranks(inputs, omission, variant):
    selected = inputs.get("selected_trial_id")
    candidates = _copy_ids(inputs.get("candidate_ids")) or []
    allowed = set(candidates)
    failures = []
    compared = {}
    orders = {}
    for side, order_keys, rank_keys in (
        ("original", ("original_order",), ("original_rank",)),
        ("new", ("new_order", "perturbed_order"), ("new_rank", "perturbed_rank")),
    ):
        order_key = next((key for key in order_keys if key in inputs), None)
        rank_key = next((key for key in rank_keys if key in inputs), None)
        order_rank = None
        explicit_rank = None
        if order_key is not None:
            order = inputs.get(order_key)
            problem = _order_problem(order, allowed)
            if problem:
                failures.append(problem)
            else:
                orders[side] = list(order)
                order_rank = _position(order, selected)
                compared[f"{side}_order"] = list(order)
        if rank_key is not None:
            parsed, problem = _parse_rank(inputs.get(rank_key))
            if problem:
                failures.append(problem)
            else:
                explicit_rank = parsed
                compared[f"{side}_rank"] = parsed
        if order_key is not None and rank_key is not None and not failures:
            if order_rank != explicit_rank:
                failures.append(
                    f"rank_evidence_disagrees: {side} order position {order_rank} "
                    f"disagrees with declared rank {explicit_rank}"
                )
        if order_key is not None:
            orders[f"{side}_resolved"] = order_rank
        elif rank_key is not None:
            orders[f"{side}_resolved"] = explicit_rank

    if failures:
        return _rank_payload(orders, compared), [], failures, "supplied_ranks"

    if "original_resolved" in orders and "new_resolved" in orders:
        return _rank_payload(orders, compared), [], [], "supplied_ranks"

    vector_ranks, vector_gaps, vector_failures = _vector_ranks(inputs, selected, allowed)
    if vector_failures:
        return vector_ranks, [], vector_failures, "fixture_vectors"
    if vector_ranks is not None:
        merged = dict(vector_ranks.get("compared") or {})
        merged.update(compared)
        vector_ranks["compared"] = merged
        return vector_ranks, vector_gaps, [], "fixture_vectors"

    if _adapter_ready(inputs):
        return _adapter_ranks(inputs, omission, variant, selected, candidates, compared)

    gaps = [
        "unresolved_ranks: supply original and new ranks, fixture vectors, or "
        "execute_bounded_rank with a rank_adapter for the fixed candidate ids. "
        "This check does not embed the store"
    ]
    if "original_resolved" in orders or "new_resolved" in orders:
        gaps.append("unresolved_ranks: one side still needs a rank or an absent-rank marker")
    return _rank_payload(orders, compared), gaps, [], "unresolved"


def _adapter_ready(inputs) -> bool:
    return bool(inputs.get("execute_bounded_rank")) and callable(inputs.get("rank_adapter"))


def _adapter_ranks(inputs, omission, variant, selected, candidates, compared):
    model = inputs.get("model_identity")
    if model != MODEL_IDENTITY:
        return (
            _rank_payload({}, compared),
            [
                "ranking_path: bounded variant ranking must use nomic-embed-text-v1.5"
            ],
            [],
            "rank_adapter",
        )
    adapter = inputs["rank_adapter"]
    resolved = {}
    failures = []
    for which, statements in (
        ("original", _as_rows(inputs.get("narrative_statements"))),
        ("new", variant["narrative_statements"]),
    ):
        payload = {
            "which": which,
            "query_text": _query_text(inputs.get("scoping_fields") or {}, statements),
            "candidate_ids": list(candidates),
            "scoping_fields": copy.deepcopy(inputs.get("scoping_fields") or {}),
            "statement_ids": [row["id"] for row in statements],
            "model_identity": MODEL_IDENTITY,
            "selected_trial_id": selected,
            "omitted_statement_id": omission["id"],
        }
        try:
            returned = adapter(payload)
        except Exception as exc:
            failures.append(f"rank_adapter_failed: {type(exc).__name__} on the {which} wording")
            continue
        if not isinstance(returned, Mapping):
            failures.append(f"rank_adapter_failed: {which} adapter result must be a mapping")
            continue
        if returned.get("embed_whole_store") or returned.get("store_wide_embedding"):
            return (
                _rank_payload({}, compared),
                [
                    "store_wide_embedding: rank_adapter asked to embed the store; "
                    "the bounded candidate ids are the ranking population"
                ],
                [],
                "rank_adapter",
            )
        if "order" in returned:
            problem = _order_problem(returned.get("order"), set(candidates))
            if problem:
                failures.append(problem)
                continue
            resolved[f"{which}_resolved"] = _position(returned["order"], selected)
            compared[f"{which}_order"] = list(returned["order"])
        elif "rank" in returned:
            parsed, problem = _parse_rank(returned.get("rank"))
            if problem:
                failures.append(problem)
                continue
            resolved[f"{which}_resolved"] = parsed
            compared[f"{which}_rank"] = parsed
        else:
            failures.append(f"rank_adapter_failed: {which} result needs order or rank")
    if failures:
        return _rank_payload(resolved, compared), [], failures, "rank_adapter"
    if "original_resolved" not in resolved or "new_resolved" not in resolved:
        return (
            _rank_payload(resolved, compared),
            ["unresolved_ranks: rank_adapter did not return both the original and new positions"],
            [],
            "rank_adapter",
        )
    return _rank_payload(resolved, compared), [], [], "rank_adapter"


def _vector_ranks(inputs, selected, allowed):
    if "candidate_statement_vectors" not in inputs and "original_query_vector" not in inputs and "new_query_vector" not in inputs:
        return None, [], []
    model = inputs.get("model_identity")
    if model != MODEL_IDENTITY:
        return (
            _rank_payload({}, {}),
            ["ranking_path: fixture vectors for this check are the nomic-embed-text-v1.5 comparison"],
            [],
        )
    if "original_query_vector" not in inputs or "new_query_vector" not in inputs:
        return (
            _rank_payload({}, {}),
            [
                "unresolved_ranks: both original_query_vector and new_query_vector are required; "
                "this check does not embed the omitted wording"
            ],
            [],
        )
    rows = inputs.get("candidate_statement_vectors")
    if not isinstance(rows, (list, tuple)) or not rows:
        return _rank_payload({}, {}), ["unresolved_ranks: candidate_statement_vectors are required for the fixture vector path"], []
    failures = []
    resolved = {}
    compared = {}
    for side, key in (("original", "original_query_vector"), ("new", "new_query_vector")):
        order, problem = _order_from_vectors(inputs.get(key), rows, allowed)
        if problem:
            if problem.startswith("nonfinite") or problem.startswith("vector_outside"):
                failures.append(problem)
            else:
                return _rank_payload({}, compared), [problem], []
            continue
        resolved[f"{side}_resolved"] = _position(order, selected)
        compared[f"{side}_order"] = order
    if failures:
        return _rank_payload(resolved, compared), [], failures
    payload = _rank_payload(resolved, compared)
    return payload, [], []


def _order_from_vectors(query, rows, allowed):
    if not isinstance(query, (list, tuple)) or not query:
        return None, "unresolved_ranks: query vector must be a non-empty numeric sequence"
    scored = []
    for row in rows:
        if not isinstance(row, Mapping) or "trial_id" not in row or "vector" not in row:
            return None, "unresolved_ranks: each candidate statement vector needs trial_id and vector"
        trial_id = row["trial_id"]
        if trial_id not in allowed:
            return None, "vector_outside_candidates: a fixture vector names a trial outside candidate_ids"
        score = _cosine(query, row["vector"])
        if isinstance(score, str):
            return None, score
        scored.append((score, trial_id))
    scored.sort(key=lambda item: item[0], reverse=True)
    ordered = []
    for _score, trial_id in scored:
        if trial_id not in ordered:
            ordered.append(trial_id)
    return ordered, None


def _cosine(left, right) -> float | str:
    if not isinstance(left, (list, tuple)) or not isinstance(right, (list, tuple)):
        return "unresolved_ranks: vectors must be numeric sequences"
    if len(left) != len(right) or not left:
        return "unresolved_ranks: query and statement vectors must share a positive length"
    try:
        pairs = [(float(a), float(b)) for a, b in zip(left, right)]
    except (TypeError, ValueError):
        return "unresolved_ranks: vector components must be numeric"
    if any(not math.isfinite(a) or not math.isfinite(b) for a, b in pairs):
        return "nonfinite_score: cosine comparison received a nonfinite component"
    dot = sum(a * b for a, b in pairs)
    left_norm = math.sqrt(sum(a * a for a, _b in pairs))
    right_norm = math.sqrt(sum(b * b for _a, b in pairs))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot / (left_norm * right_norm)


def _rank_payload(orders, compared) -> dict[str, Any]:
    return {
        "original_rank": orders.get("original_resolved"),
        "new_rank": orders.get("new_resolved"),
        "compared": compared,
    }


def _order_problem(order, allowed: set) -> str | None:
    if not isinstance(order, (list, tuple)):
        return "rank_evidence_disagrees: an order must be a sequence of candidate ids"
    if any(not isinstance(item, str) or not item for item in order):
        return "rank_evidence_disagrees: order entries must be trial ids"
    if len(order) != len(set(order)):
        return "rank_evidence_disagrees: a rank order must list each trial once"
    outside = [item for item in order if item not in allowed]
    if outside:
        return "candidate_set_changed: rank order includes a trial outside the fixed candidate ids"
    return None


def _parse_rank(value) -> tuple[int | None, str | None]:
    if value is None or (isinstance(value, str) and value.strip().lower() == _ABSENT):
        return None, None
    if isinstance(value, bool) or not isinstance(value, int):
        return None, "rank_evidence_disagrees: a declared rank must be a positive integer or absent"
    if value < 1:
        return None, "rank_evidence_disagrees: ranks are 1-based positions in the candidate order"
    return value, None


def _position(order, selected) -> int | None:
    if selected not in order:
        return None
    return list(order).index(selected) + 1


def _absent_side(original, new) -> str | None:
    if original is None and new is None:
        return "both"
    if original is None:
        return "original"
    if new is None:
        return "new"
    return None


def _query_text(scoping: Mapping[str, Any], statements: list[dict[str, str]]) -> str:
    parts = []
    for key in sorted(scoping):
        value = scoping[key]
        if value in (None, "", [], {}):
            continue
        if isinstance(value, str):
            parts.append(value)
        else:
            parts.append(f"{key} {value}")
    parts.extend(row["text"] for row in statements if row["text"])
    return " ".join(parts)


def _as_rows(raw) -> list[dict[str, str]]:
    parsed = _statement_rows(raw)
    if isinstance(parsed, str):
        return []
    return parsed


def _copy_ids(raw) -> list[str] | None:
    if not isinstance(raw, (list, tuple)):
        return None
    return [item for item in raw]


def _watch(inputs: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "original_profile": copy.deepcopy(inputs.get("original_profile")),
        "narrative_statements": copy.deepcopy(inputs.get("narrative_statements")),
        "candidate_ids": copy.deepcopy(inputs.get("candidate_ids")),
        "scoping_fields": copy.deepcopy(inputs.get("scoping_fields")),
        "omitted_statement": copy.deepcopy(inputs.get("omitted_statement")),
    }


def _mutated(inputs: Mapping[str, Any], watched: Mapping[str, Any]) -> list[str]:
    changed = []
    for key, label in (
        ("original_profile", "original profile"),
        ("narrative_statements", "narrative statements"),
        ("candidate_ids", "candidate ids"),
        ("scoping_fields", "scoping fields"),
        ("omitted_statement", "omitted statement"),
    ):
        if inputs.get(key) != watched[key]:
            changed.append(f"input_mutated: {label} changed during evaluate")
    return changed
