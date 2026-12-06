"""Concept 13: held-out recall for one development-selected review depth.

Selection uses only the development partition. Candidate depths are fixed at
1 and 5. The smaller depth wins a development tie. An explicit freeze record
must match that choice and must precede held-out scoring. Held-out labels are
not an input to selection.

Input schema
------------
``inputs`` is a mapping. Recognized keys:

- ``development`` and ``held_out`` (``heldout`` is accepted): partition
  mappings with ``partition_id`` and ``profiles``.
- Each profile needs ``profile_id``, ``group_id`` (or agreeing ``case_id``),
  ``ranked`` study ids in current ranker order, ``relevant`` authored
  relevant-study ids, and ``reference_id`` or ``reference_ids``.
- ``relevant`` may instead live in ``inputs["references"][profile_id]`` as a
  list of study ids or as ``{"reference_id", "relevant"}``.
- ``frozen_policy`` (also ``freeze``, ``policy``, or ``freeze_record``):
  ``policy_id`` or ``freeze_id``, one review depth (``review_depth``,
  ``selected_depth``, or ``depth``), ``frozen=True``, and an explicit
  precedes flag (``freeze_precedes_heldout``, ``selected_before_heldout``,
  or ``precedes_held_out_scoring``).
- ``aggregation``: optional ``micro`` (prespecified) or ``macro``.
- ``snapshot_id``, ``model_identity``, and ``vector_identity``: recorded when
  supplied. They are not inferred.
- ``retrieval_adapter``: optional callable used only when a measured profile
  has no ``ranked`` list. It is not used at import time.

Necessary references are an authored relevant-study list and a reference
identity for every profile, plus partition identifiers and freeze provenance.
Missing ones are gaps. A present reference with no relevant studies has a
zero denominator and is undefined. A frozen depth that disagrees with
development-only selection, or a freeze that records held-out label use, is
failed. Held-out scoring does not run in those cases.

Output fields are ``concept_id``, ``status``, ``metric``, ``parameters``,
``provenance``, and ``gaps``. The metric carries numerator, denominator,
selected depth, selection evidence, reference identities, partition
identifiers, and independent-group counts when scoring runs.

Bounded example::

    evaluate({
        "aggregation": "micro",
        "development": {
            "partition_id": "part-dev",
            "profiles": [{
                "profile_id": "dev",
                "group_id": "g-dev",
                "ranked": ["A", "B", "C", "D", "E"],
                "relevant": ["A"],
                "reference_id": "ref-dev",
            }],
        },
        "held_out": {
            "partition_id": "part-hold",
            "profiles": [{
                "profile_id": "hold",
                "group_id": "g-hold",
                "ranked": ["X", "A"],
                "relevant": ["A"],
                "reference_id": "ref-hold",
            }],
        },
        "frozen_policy": {
            "policy_id": "freeze-1",
            "review_depth": 1,
            "frozen": True,
            "freeze_precedes_heldout": True,
        },
    })

Costly-operation guard: this module does not scan the filesystem, open the
eligibility store, call a model, or write a file. ``scan_store``,
``embed_store``, and ``call_model`` are refused. Missing ranked ids are not
synthesized past the supplied list.
"""

from __future__ import annotations

from fractions import Fraction

CONCEPT_ID = "c13"
METRIC_NAME = "held_out_relevant_study_recall"
CANDIDATE_DEPTHS = (1, 5)
TIE_BREAK = "smaller_depth"
AGGREGATIONS = ("micro", "macro")

_MISSING = object()
_PRECEDES_KEYS = (
    "freeze_precedes_heldout",
    "selected_before_heldout",
    "precedes_held_out_scoring",
)
_DEPTH_KEYS = ("review_depth", "selected_depth", "depth")
_POLICY_KEYS = ("frozen_policy", "freeze", "policy", "freeze_record")


def evaluate(inputs):
    """Return the concept-13 frozen-policy held-out recall record."""
    aggregation, aggregation_source = _aggregation(inputs if isinstance(inputs, dict) else None)
    parameters = _parameters(None, aggregation, aggregation_source, None)
    if not isinstance(inputs, dict):
        return _record(
            status="failed",
            metric=_blocked_metric(None, None),
            parameters=parameters,
            provenance=_provenance(inputs=None, accepted=False, scored=False),
            gaps=[_issue("invalid_inputs", "inputs must be a dict")],
        )
    if inputs.get("scan_store") or inputs.get("embed_store") or inputs.get("call_model"):
        return _record(
            status="gap",
            metric=_blocked_metric(None, None),
            parameters=parameters,
            provenance=_provenance(inputs=inputs, accepted=False, scored=False),
            gaps=[_issue("costly_operation_refused", "store scan, embedding, and model calls are not run")],
        )

    failures = []
    gap_items = []
    if inputs.get("candidate_depths") not in (None, [1, 5], (1, 5)):
        supplied = inputs.get("candidate_depths")
        if list(supplied) != [1, 5] if isinstance(supplied, (list, tuple)) else True:
            failures.append(_issue(
                "candidate_depths_not_fixed",
                "candidate depths are fixed at 1 and 5",
                candidate_depths=supplied,
            ))

    policy, policy_key = _policy_record(inputs)
    freeze = None
    if policy is _MISSING or policy is None:
        gap_items.append(_issue("absent_frozen_policy", "freeze record is absent"))
    elif not isinstance(policy, dict):
        failures.append(_issue("invalid_frozen_policy", "freeze record must be a dict", source=policy_key))
    else:
        freeze, freeze_gaps, freeze_failures = _parse_freeze(policy)
        gap_items.extend(freeze_gaps)
        failures.extend(freeze_failures)

    development, dev_gaps, dev_failures = _parse_partition(inputs, "development")
    held_out, held_gaps, held_failures = _parse_partition(inputs, "held_out")
    gap_items.extend(dev_gaps)
    gap_items.extend(held_gaps)
    failures.extend(dev_failures)
    failures.extend(held_failures)
    if development["parsed"] and held_out["parsed"]:
        gap_items.extend(_overlap_gaps(development, held_out))
        gap_items.extend(_partition_id_gaps(development, held_out, freeze))

    selection = None
    if development["measurable"] and not dev_failures and not _partition_blocks(dev_gaps):
        selection = select_review_depth(development["profiles"], aggregation)
    selection_evidence = _selection_evidence(selection, development.get("partition_id"), aggregation)

    parameters = _parameters(
        None if selection is None else selection["selected_depth"],
        aggregation,
        aggregation_source,
        None if freeze is None else freeze.get("policy_id"),
    )
    report_ids = _report_ids(development, held_out)
    provenance = _provenance(
        inputs=inputs,
        accepted=False,
        scored=False,
        selection_evidence=selection_evidence,
        report_ids=report_ids,
        policy_id=None if freeze is None else freeze.get("policy_id"),
    )

    if failures:
        return _finish(
            "failed",
            _blocked_metric(selection_evidence, report_ids),
            parameters,
            provenance,
            failures + gap_items,
        )
    if gap_items or selection is None:
        return _finish(
            "gap",
            _blocked_metric(selection_evidence, report_ids),
            parameters,
            provenance,
            gap_items or [_issue("unusable_partition", "development partition cannot support selection")],
        )
    if not selection["defined"]:
        provenance["held_out_scored"] = False
        return _finish(
            "undefined",
            _blocked_metric(selection_evidence, report_ids),
            parameters,
            provenance,
            [],
        )
    if freeze is None or freeze.get("depth") != selection["selected_depth"]:
        failures.append(_issue(
            "freeze_depth_mismatch",
            "frozen depth does not match development-only selection",
            frozen_depth=None if freeze is None else freeze.get("depth"),
            selected_depth=selection["selected_depth"],
        ))
        return _finish(
            "failed",
            _blocked_metric(selection_evidence, report_ids),
            parameters,
            provenance,
            failures,
        )

    held_recall, held_rows = _recall(held_out["profiles"], selection["selected_depth"], aggregation)
    dev_recall, dev_rows = _recall(development["profiles"], selection["selected_depth"], aggregation)
    provenance["held_out_scored"] = True
    provenance["frozen_policy_accepted"] = True
    provenance["ranking_inputs"] = {
        "development": [_ranking_input(row) for row in dev_rows],
        "held_out": [_ranking_input(row) for row in held_rows],
    }
    per_profile = {
        "development": [_public_row(row) for row in dev_rows],
        "held_out": [_public_row(row) for row in held_rows],
    }
    if not held_recall["defined"]:
        metric = _scored_metric(held_recall, selection["selected_depth"], selection_evidence, report_ids, per_profile)
        return _finish("undefined", metric, parameters, provenance, [])
    metric = _scored_metric(held_recall, selection["selected_depth"], selection_evidence, report_ids, per_profile)
    return _finish("ok", metric, parameters, provenance, [])


def select_review_depth(profiles, aggregation="micro"):
    """Choose a review depth from development profiles only.

    ``profiles`` items need ``ranked`` and ``relevant`` lists. There is no
    held-out parameter. Depth 5 wins only when its development recall is
    strictly higher. Equal recalls select depth 1.
    """
    if aggregation not in AGGREGATIONS:
        aggregation = "micro"
    by_depth = {}
    for depth in CANDIDATE_DEPTHS:
        recall, _rows = _recall(profiles, depth, aggregation)
        by_depth[str(depth)] = _public_recall(recall)
    defined = all(item["defined"] for item in by_depth.values())
    if not defined:
        return {
            "selected_depth": None,
            "defined": False,
            "tie_break_applied": False,
            "held_out_labels_used": False,
            "candidate_depths": list(CANDIDATE_DEPTHS),
            "tie_break": TIE_BREAK,
            "aggregation": aggregation,
            "development_recall_by_depth": by_depth,
        }
    fractions = {depth: _fraction_of(by_depth[str(depth)]) for depth in CANDIDATE_DEPTHS}
    selected = max(CANDIDATE_DEPTHS, key=lambda depth: (fractions[depth], -depth))
    return {
        "selected_depth": selected,
        "defined": True,
        "tie_break_applied": fractions[1] == fractions[5],
        "held_out_labels_used": False,
        "candidate_depths": list(CANDIDATE_DEPTHS),
        "tie_break": TIE_BREAK,
        "aggregation": aggregation,
        "development_recall_by_depth": by_depth,
    }


def _aggregation(inputs):
    if not isinstance(inputs, dict) or "aggregation" not in inputs or inputs.get("aggregation") is None:
        return "micro", "prespecified"
    return inputs.get("aggregation"), "declared"


def _parameters(selected_depth, aggregation, aggregation_source, policy_id):
    return {
        "concept_id": CONCEPT_ID,
        "metric_name": METRIC_NAME,
        "candidate_depths": list(CANDIDATE_DEPTHS),
        "tie_break": TIE_BREAK,
        "aggregation": aggregation,
        "aggregation_source": aggregation_source,
        "selected_depth": selected_depth,
        "frozen_policy_id": policy_id,
        "recall_definition": (
            "unique relevant study ids in the first review_depth ranked ids"
            " / unique relevant study ids"
        ),
    }


def _provenance(inputs, accepted, scored, selection_evidence=None, report_ids=None, policy_id=None):
    snapshot_id = None
    model_identity = None
    vector_identity = None
    if isinstance(inputs, dict):
        snapshot_id = inputs.get("snapshot_id")
        model_identity = inputs.get("model_identity")
        vector_identity = inputs.get("vector_identity")
    provenance = {
        "module": "eval_checks.c13_frozen_policy_recall",
        "concept_id": CONCEPT_ID,
        "model_calls": 0,
        "file_writes": 0,
        "import_time_scans": 0,
        "snapshot_id": snapshot_id,
        "model_identity": model_identity,
        "vector_identity": vector_identity,
        "frozen_policy_id": policy_id,
        "frozen_policy_accepted": accepted,
        "held_out_labels_used_for_selection": False,
        "held_out_scored": scored,
        "selection_evidence": selection_evidence,
        "ranking_inputs": {},
    }
    if report_ids:
        provenance.update(report_ids)
    return provenance


def _record(*, status, metric, parameters, provenance, gaps):
    return {
        "concept_id": CONCEPT_ID,
        "status": status,
        "metric": metric,
        "parameters": parameters,
        "provenance": provenance,
        "gaps": gaps,
    }


def _finish(status, metric, parameters, provenance, gaps):
    if status != "ok":
        provenance["frozen_policy_accepted"] = False
    if status in {"gap", "failed"}:
        provenance["held_out_scored"] = False
    return _record(status=status, metric=metric, parameters=parameters, provenance=provenance, gaps=gaps)


def _blocked_metric(selection_evidence, report_ids):
    metric = {
        "name": METRIC_NAME,
        "value": None,
        "numerator": None,
        "denominator": None,
        "fraction": None,
        "defined": False,
        "selected_depth": None if not selection_evidence else selection_evidence.get("selected_depth"),
        "selection_evidence": selection_evidence,
        "per_profile_denominators": {},
    }
    if report_ids:
        metric.update(report_ids)
    return metric


def _scored_metric(recall, selected_depth, selection_evidence, report_ids, per_profile):
    public = _public_recall(recall)
    metric = {
        "name": METRIC_NAME,
        "value": public["value"],
        "numerator": public["numerator"],
        "denominator": public["denominator"],
        "fraction": public["fraction"],
        "defined": public["defined"],
        "selected_depth": selected_depth,
        "selection_evidence": selection_evidence,
        "per_profile_denominators": per_profile,
    }
    metric.update(report_ids)
    return metric


def _selection_evidence(selection, partition_id, aggregation):
    if selection is None:
        return None
    return {
        "candidate_depths": list(CANDIDATE_DEPTHS),
        "tie_break": TIE_BREAK,
        "held_out_labels_used": False,
        "selected_depth": selection["selected_depth"],
        "defined": selection["defined"],
        "tie_break_applied": selection["tie_break_applied"],
        "aggregation": aggregation,
        "development_partition_id": partition_id,
        "development_recall_by_depth": selection["development_recall_by_depth"],
    }


def _report_ids(development, held_out):
    reference_ids = []
    for side in (development, held_out):
        for reference_id in side.get("reference_ids", []):
            if reference_id not in reference_ids:
                reference_ids.append(reference_id)
    reference_ids = sorted(reference_ids)
    return {
        "partition_ids": {
            "development": development.get("partition_id"),
            "held_out": held_out.get("partition_id"),
        },
        "reference_ids": reference_ids,
        "independent_group_counts": {
            "development": len(development.get("group_ids", [])),
            "held_out": len(held_out.get("group_ids", [])),
        },
        "profile_counts": {
            "development": development.get("profile_count", 0),
            "held_out": held_out.get("profile_count", 0),
        },
        "source_profile_ids": {
            "development": list(development.get("profile_ids", [])),
            "held_out": list(held_out.get("profile_ids", [])),
        },
    }


def _issue(code, detail, **extra):
    item = {"code": code, "detail": detail}
    item.update(extra)
    return item


def _policy_record(inputs):
    for key in _POLICY_KEYS:
        if key in inputs:
            return inputs[key], key
    return _MISSING, None


def _parse_freeze(policy):
    gaps = []
    failures = []
    policy_id = policy.get("policy_id", policy.get("freeze_id", policy.get("id")))
    if not isinstance(policy_id, str) or not policy_id.strip():
        gaps.append(_issue("absent_freeze_provenance", "freeze record has no policy id"))
        policy_id = None
    else:
        policy_id = policy_id.strip()

    if "frozen" not in policy:
        gaps.append(_issue("absent_freeze_flag", "freeze record has no frozen flag"))
    elif type(policy.get("frozen")) is not bool:
        failures.append(_issue("invalid_freeze_flag", "frozen must be a bool"))
    elif policy.get("frozen") is False:
        gaps.append(_issue("policy_not_frozen", "review-depth policy is not frozen"))

    precedes_present = [key for key in _PRECEDES_KEYS if key in policy]
    if not precedes_present:
        gaps.append(_issue("absent_freeze_provenance", "freeze record does not say it precedes held-out scoring"))
    elif any(policy.get(key) is False for key in precedes_present):
        gaps.append(_issue("freeze_does_not_precede", "freeze record does not precede held-out scoring"))
    elif any(type(policy.get(key)) is not bool for key in precedes_present):
        failures.append(_issue("invalid_freeze_flag", "precedes flag must be a bool"))

    if policy.get("consumed_held_out_labels") is True:
        failures.append(_issue("held_out_labels_consumed", "freeze record says selection consumed held-out labels"))
    label_partitions = policy.get("selection_label_partitions")
    if isinstance(label_partitions, (list, tuple)) and any(
        item == policy.get("held_out_partition_id") for item in label_partitions
    ):
        failures.append(_issue("held_out_labels_consumed", "selection label partitions include the held-out partition"))

    depth, depth_gaps, depth_failures = _frozen_depth(policy)
    gaps.extend(depth_gaps)
    failures.extend(depth_failures)
    if "candidate_depths" in policy and list(policy.get("candidate_depths") or []) != [1, 5]:
        gaps.append(_issue(
            "unusable_review_depth",
            "frozen candidate depths are not the fixed pair 1 and 5",
            candidate_depths=policy.get("candidate_depths"),
        ))
    timestamp_gap = _timestamp_gap(policy)
    if timestamp_gap:
        gaps.append(timestamp_gap)
    return {
        "policy_id": policy_id,
        "depth": depth,
        "development_partition_id": policy.get("development_partition_id"),
        "held_out_partition_id": policy.get("held_out_partition_id"),
    }, gaps, failures


def _frozen_depth(policy):
    found = [(key, policy.get(key)) for key in _DEPTH_KEYS if key in policy and policy.get(key) is not None]
    if not found:
        return None, [_issue("policy_not_singular", "frozen policy has no single review depth")], []
    values = [value for _, value in found]
    if any(value != values[0] for value in values[1:]):
        return None, [_issue("policy_not_singular", "frozen policy names more than one review depth")], []
    depth = values[0]
    if type(depth) is not int:
        return None, [], [_issue("invalid_review_depth", "review depth must be an int", value=depth)]
    if depth not in CANDIDATE_DEPTHS:
        return None, [_issue("unusable_review_depth", "review depth must be 1 or 5", review_depth=depth)], []
    return depth, [], []


def _timestamp_gap(policy):
    recorded = policy.get("recorded_at")
    scored = policy.get("held_out_scored_at")
    if recorded is None or scored is None:
        return None
    try:
        from datetime import datetime

        left = datetime.fromisoformat(str(recorded).replace("Z", "+00:00"))
        right = datetime.fromisoformat(str(scored).replace("Z", "+00:00"))
    except ValueError:
        return _issue("absent_freeze_provenance", "freeze timestamps are not ISO-8601")
    if left >= right:
        return _issue("freeze_does_not_precede", "freeze timestamp is not before held-out scoring")
    return None


def _parse_partition(inputs, name):
    gaps = []
    failures = []
    empty = {
        "parsed": False,
        "measurable": False,
        "partition_id": None,
        "profiles": [],
        "group_ids": [],
        "profile_ids": [],
        "reference_ids": [],
        "profile_count": 0,
    }
    raw, source = _partition_record(inputs, name)
    if raw is _MISSING or raw is None:
        gaps.append(_issue("absent_partition", f"{name} partition is absent", partition=name))
        return empty, gaps, failures
    if not isinstance(raw, dict):
        failures.append(_issue("invalid_partition", f"{name} partition must be a dict", partition=name))
        return empty, gaps, failures
    if raw.get("usable") is False or raw.get("unusable") is True:
        gaps.append(_issue("unusable_partition", f"{name} partition is marked unusable", partition=name))

    partition_id = raw.get("partition_id", raw.get("id"))
    if not isinstance(partition_id, str) or not partition_id.strip():
        gaps.append(_issue("absent_partition_id", f"{name} partition id is absent", partition=name))
        partition_id = None
    else:
        partition_id = partition_id.strip()

    profiles = raw.get("profiles", raw.get("groups", _MISSING))
    if profiles is _MISSING or profiles is None:
        gaps.append(_issue("unusable_partition", f"{name} partition has no profiles", partition=name))
        empty["parsed"] = True
        empty["partition_id"] = partition_id
        return empty, gaps, failures
    if not isinstance(profiles, list):
        failures.append(_issue("invalid_partition", f"{name} profiles must be a list", partition=name))
        empty["parsed"] = True
        empty["partition_id"] = partition_id
        return empty, gaps, failures
    if not profiles:
        gaps.append(_issue("unusable_partition", f"{name} partition is empty", partition=name))
        empty["parsed"] = True
        empty["partition_id"] = partition_id
        return empty, gaps, failures

    parsed_profiles = []
    group_ids = []
    profile_ids = []
    reference_ids = []
    measurable = True
    for index, profile in enumerate(profiles):
        if not isinstance(profile, dict):
            failures.append(_issue("invalid_profile", "profile must be a dict", partition=name, index=index))
            measurable = False
            continue
        profile_id = profile.get("profile_id", profile.get("id"))
        if not isinstance(profile_id, str) or not profile_id.strip():
            gaps.append(_issue("unusable_partition", "profile id is absent", partition=name, index=index))
            measurable = False
            continue
        profile_id = profile_id.strip()
        if profile_id in profile_ids:
            gaps.append(_issue("unusable_partition", "duplicate profile id", partition=name, profile_id=profile_id))
        profile_ids.append(profile_id)

        group_id, group_gap, group_failure = _group_id(profile, name, profile_id)
        if group_failure:
            failures.append(group_failure)
            measurable = False
        if group_gap:
            gaps.append(group_gap)
            measurable = False
        elif group_id not in group_ids:
            group_ids.append(group_id)

        reference_id, relevant, ref_gaps, ref_failures = _reference(profile, inputs, name, profile_id)
        gaps.extend(ref_gaps)
        failures.extend(ref_failures)
        if ref_gaps or ref_failures or relevant is None:
            measurable = False
        if reference_id and reference_id not in reference_ids:
            reference_ids.append(reference_id)

        ranked, rank_gap, rank_failure = _ranked(profile, inputs, name, profile_id)
        if rank_failure:
            failures.append(rank_failure)
            measurable = False
        if rank_gap:
            gaps.append(rank_gap)
            measurable = False

        parsed_profiles.append({
            "profile_id": profile_id,
            "group_id": group_id,
            "relevant": relevant,
            "ranked": ranked,
            "reference_id": reference_id,
        })

    return {
        "parsed": True,
        "measurable": measurable and not failures and not gaps,
        "partition_id": partition_id,
        "profiles": parsed_profiles,
        "group_ids": group_ids,
        "profile_ids": profile_ids,
        "reference_ids": reference_ids,
        "profile_count": len(parsed_profiles),
        "source": source,
    }, gaps, failures


def _partition_record(inputs, name):
    if name in inputs:
        return inputs[name], name
    if name == "held_out" and "heldout" in inputs:
        return inputs["heldout"], "heldout"
    return _MISSING, name


def _group_id(profile, partition, profile_id):
    has_group = "group_id" in profile and profile.get("group_id") is not None
    has_case = "case_id" in profile and profile.get("case_id") is not None
    if not has_group and not has_case:
        return None, _issue("absent_grouping", "group id is absent", partition=partition, profile_id=profile_id), None
    group_id = profile.get("group_id") if has_group else profile.get("case_id")
    if has_group and has_case and str(profile.get("group_id")).strip() != str(profile.get("case_id")).strip():
        return None, None, _issue(
            "invalid_grouping",
            "group_id and case_id disagree",
            partition=partition,
            profile_id=profile_id,
        )
    if not isinstance(group_id, str) or not group_id.strip():
        return None, _issue("absent_grouping", "group id is blank", partition=partition, profile_id=profile_id), None
    return group_id.strip(), None, None


def _reference(profile, inputs, partition, profile_id):
    gaps = []
    failures = []
    reference_id = _reference_identity(profile)
    relevant = _MISSING
    if "relevant" in profile:
        relevant = profile.get("relevant")
    elif "relevant_ids" in profile:
        relevant = profile.get("relevant_ids")
    else:
        references = inputs.get("references", _MISSING)
        if references is _MISSING or references is None:
            relevant = _MISSING
        elif not isinstance(references, dict):
            failures.append(_issue("invalid_reference", "references must be a dict", partition=partition, profile_id=profile_id))
            return reference_id, None, gaps, failures
        else:
            relevant = references.get(profile_id, _MISSING)
            if isinstance(relevant, dict):
                if reference_id is None:
                    reference_id = _reference_identity(relevant)
                relevant = relevant.get("relevant", relevant.get("relevant_ids", _MISSING))

    if relevant is _MISSING or relevant is None:
        gaps.append(_issue("absent_reference", "relevant-study reference is absent", partition=partition, profile_id=profile_id))
        if reference_id is None:
            gaps.append(_issue("absent_reference_identity", "reference identity is absent", partition=partition, profile_id=profile_id))
        return reference_id, None, gaps, failures
    if isinstance(relevant, dict):
        if reference_id is None:
            reference_id = _reference_identity(relevant)
        relevant = relevant.get("study_ids", relevant.get("relevant", _MISSING))
    if not isinstance(relevant, list):
        failures.append(_issue("invalid_reference", "relevant studies must be a list", partition=partition, profile_id=profile_id))
        return reference_id, None, gaps, failures
    if reference_id is None:
        gaps.append(_issue("absent_reference_identity", "reference identity is absent", partition=partition, profile_id=profile_id))
        return None, None, gaps, failures
    return reference_id, relevant, gaps, failures


def _reference_identity(record):
    if not isinstance(record, dict):
        return None
    single = record.get("reference_id")
    if isinstance(single, str) and single.strip():
        return single.strip()
    many = record.get("reference_ids")
    if isinstance(many, list) and many:
        first = many[0]
        if isinstance(first, str) and first.strip():
            return first.strip()
    return None


def _ranked(profile, inputs, partition, profile_id):
    if "ranked" in profile and profile.get("ranked") is not None:
        ranked = profile.get("ranked")
    elif "ranked_ids" in profile and profile.get("ranked_ids") is not None:
        ranked = profile.get("ranked_ids")
    else:
        adapter = inputs.get("retrieval_adapter")
        if not callable(adapter):
            return None, _issue("absent_ranking", "ranked review list is absent", partition=partition, profile_id=profile_id), None
        identity = {
            "profile_id": profile_id,
            "group_id": profile.get("group_id"),
            "partition": partition,
        }
        try:
            ranked = adapter(identity)
        except Exception as exc:
            return None, None, _issue("invalid_ranking", "retrieval adapter failed", partition=partition, profile_id=profile_id, error=str(exc))
    if not isinstance(ranked, list):
        return None, None, _issue("invalid_ranking", "ranked review list must be a list", partition=partition, profile_id=profile_id)
    return ranked, None, None


def _overlap_gaps(development, held_out):
    gaps = []
    shared_profiles = sorted(set(development["profile_ids"]) & set(held_out["profile_ids"]))
    shared_groups = sorted(set(development["group_ids"]) & set(held_out["group_ids"]))
    if shared_profiles:
        gaps.append(_issue("partition_overlap", "profile ids appear in both partitions", profile_ids=shared_profiles))
    if shared_groups:
        gaps.append(_issue("partition_overlap", "group ids appear in both partitions", group_ids=shared_groups))
    return gaps


def _partition_id_gaps(development, held_out, freeze):
    gaps = []
    dev_id = development.get("partition_id")
    held_id = held_out.get("partition_id")
    if dev_id and held_id and dev_id == held_id:
        gaps.append(_issue("partition_id_collision", "development and held-out partition ids are the same"))
    if not freeze:
        return gaps
    if freeze.get("development_partition_id") not in (None, dev_id):
        gaps.append(_issue("freeze_partition_mismatch", "freeze development partition id does not match"))
    if freeze.get("held_out_partition_id") not in (None, held_id):
        gaps.append(_issue("freeze_partition_mismatch", "freeze held-out partition id does not match"))
    return gaps


def _partition_blocks(gaps):
    return any(item.get("code") != "absent_ranking" for item in gaps)


def _recall(profiles, depth, aggregation):
    rows = []
    for profile in profiles:
        relevant, relevant_failure = _id_list(profile.get("relevant"))
        ranked, ranked_failure = _id_list(profile.get("ranked"))
        if relevant_failure or ranked_failure or relevant is None or ranked is None:
            rows.append({
                "profile_id": profile.get("profile_id"),
                "group_id": profile.get("group_id"),
                "reference_id": profile.get("reference_id"),
                "numerator": None,
                "denominator": None,
                "reviewed": [],
                "inspected_count": 0,
                "defined": False,
            })
            continue
        reviewed = _unique_in_order(ranked[:depth])
        relevant_ids = _unique_in_order(relevant)
        numerator = sum(1 for study_id in relevant_ids if study_id in set(reviewed))
        denominator = len(relevant_ids)
        rows.append({
            "profile_id": profile.get("profile_id"),
            "group_id": profile.get("group_id"),
            "reference_id": profile.get("reference_id"),
            "numerator": numerator,
            "denominator": denominator,
            "reviewed": reviewed,
            "inspected_count": len(reviewed),
            "defined": denominator > 0,
        })
    if not rows or aggregation not in AGGREGATIONS:
        return _undefined_recall(), rows
    if any(row["denominator"] is None for row in rows):
        return _undefined_recall(), rows
    if aggregation == "micro":
        denominator = sum(row["denominator"] for row in rows)
        numerator = sum(row["numerator"] or 0 for row in rows)
        if denominator == 0:
            return {"defined": False, "numerator": 0, "denominator": 0, "value": None, "fraction": None}, rows
        return {
            "defined": True,
            "numerator": numerator,
            "denominator": denominator,
            "value": numerator / denominator,
            "fraction": f"{numerator}/{denominator}",
        }, rows
    if any(row["denominator"] == 0 for row in rows):
        return _undefined_recall(), rows
    mean = sum((Fraction(row["numerator"], row["denominator"]) for row in rows), Fraction(0))
    mean /= len(rows)
    return {
        "defined": True,
        "numerator": mean.numerator,
        "denominator": mean.denominator,
        "value": float(mean),
        "fraction": f"{mean.numerator}/{mean.denominator}",
    }, rows


def _id_list(values):
    if values is None:
        return None, "absent"
    if not isinstance(values, list):
        return None, "invalid"
    parsed = []
    for value in values:
        if isinstance(value, dict):
            value = value.get("study_id", value.get("id"))
        if not isinstance(value, str) or not value.strip():
            return None, "invalid"
        parsed.append(value.strip())
    return parsed, None


def _unique_in_order(values):
    seen = set()
    unique = []
    for value in values:
        if value not in seen:
            seen.add(value)
            unique.append(value)
    return unique


def _undefined_recall():
    return {"defined": False, "numerator": None, "denominator": None, "value": None, "fraction": None}


def _public_recall(recall):
    return {
        "numerator": recall["numerator"],
        "denominator": recall["denominator"],
        "value": recall["value"],
        "defined": recall["defined"],
        "fraction": recall["fraction"],
    }


def _fraction_of(recall):
    return Fraction(recall["numerator"], recall["denominator"])


def _public_row(row):
    return {
        "profile_id": row.get("profile_id"),
        "group_id": row.get("group_id"),
        "reference_id": row.get("reference_id"),
        "numerator": row.get("numerator"),
        "denominator": row.get("denominator"),
        "reviewed": list(row.get("reviewed") or []),
        "inspected_count": row.get("inspected_count"),
        "defined": row.get("defined"),
    }


def _ranking_input(row):
    return {
        "profile_id": row.get("profile_id"),
        "group_id": row.get("group_id"),
        "reviewed": list(row.get("reviewed") or []),
        "inspected_count": row.get("inspected_count"),
    }
