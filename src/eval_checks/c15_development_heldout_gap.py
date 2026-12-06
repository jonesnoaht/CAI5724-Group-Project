"""Concept 15: development-minus-held-out relevant-study recall.

Accept one frozen review-depth policy as input. Do not select a depth here.
Apply that depth to the development partition and the held-out partition with
the same declared aggregation. Keep each profile's relevant-study denominator.
Report grouping and independent-case counts.

A profile recall is the number of unique relevant study ids that appear in the
first ``review_depth`` ranked ids, divided by the number of unique relevant
study ids. A present reference with a zero denominator leaves recall
undefined. An absent reference or an unusable partition is a gap, not a zero
and not an undefined recall.

Importing this module does not scan the filesystem, call a model, or write a
file. ``evaluate`` is pure.
"""

from __future__ import annotations

from fractions import Fraction

CONCEPT_ID = "c15"
METRIC_NAME = "development_minus_heldout_relevant_study_recall"
AGGREGATIONS = ("macro", "micro")

_MISSING = object()


def evaluate(inputs):
    """Return the concept-15 check record for ``inputs``.

    Status is ``ok`` when both partition recalls are defined, ``undefined``
    when a present reference has a zero denominator (or the declared
    aggregation of such profiles is undefined), ``gap`` when a partition is
    unusable or a reference is absent, and ``failed`` when the payload is
    malformed. The numeric metric is development recall minus held-out recall.
    """
    parameters = _parameters(None, None, None)
    provenance = _provenance(None, None, False)
    if not isinstance(inputs, dict):
        grouping = _grouping(None, None)
        return _record(
            status="failed",
            metric=_metric(
                _undefined_recall(),
                _undefined_recall(),
                _undefined_recall(),
                {"development": [], "held_out": []},
                grouping,
                None,
            ),
            parameters=parameters,
            provenance=_with_failures(provenance, [_issue("invalid_inputs", "inputs must be a dict")]),
            gaps=[_issue("invalid_inputs", "inputs must be a dict")],
        )

    failures = []
    gap_items = []

    policy, policy_key = _policy_record(inputs)
    depth = None
    policy_id = None
    if policy is _MISSING or policy is None:
        gap_items.append(_issue("absent_frozen_policy", "frozen-policy record is absent"))
    elif not isinstance(policy, dict):
        failures.append(_issue("invalid_frozen_policy", "frozen-policy record must be a dict", source=policy_key))
    else:
        policy_id = policy.get("policy_id") or policy.get("id")
        depth, depth_issues, depth_failures = _frozen_depth(policy)
        gap_items.extend(depth_issues)
        failures.extend(depth_failures)
        if "frozen" not in policy:
            gap_items.append(_issue("absent_freeze_flag", "frozen-policy record has no freeze flag"))
        elif policy.get("frozen") is False:
            gap_items.append(_issue("policy_not_frozen", "review-depth policy is not frozen"))
        elif type(policy.get("frozen")) is not bool:
            failures.append(_issue("invalid_freeze_flag", "frozen must be a bool"))
        if policy.get("freeze_precedes_heldout") is False or policy.get("selected_before_heldout") is False:
            gap_items.append(_issue("policy_not_frozen", "freeze record does not precede held-out scoring"))

    aggregation, agg_gaps, agg_failures = _declared_aggregation(inputs, policy if isinstance(policy, dict) else None)
    gap_items.extend(agg_gaps)
    failures.extend(agg_failures)

    parameters = _parameters(depth, aggregation, policy_id)
    provenance = _provenance(depth, aggregation, isinstance(policy, dict) and policy.get("frozen") is True)
    if policy_id is not None:
        provenance["frozen_policy_id"] = policy_id

    partitions = {}
    for name in ("development", "held_out"):
        raw, source = _partition_record(inputs, name)
        if raw is _MISSING or raw is None:
            gap_items.append(_issue("absent_partition", f"{name} partition is absent", partition=name))
            continue
        if not isinstance(raw, dict):
            failures.append(_issue("invalid_partition", f"{name} partition must be a dict", partition=name))
            continue
        parsed, part_gaps, part_failures = _parse_partition(name, raw, inputs, aggregation, depth)
        gap_items.extend(part_gaps)
        failures.extend(part_failures)
        partitions[name] = parsed
        provenance["partition_sources"][name] = source

    if "development" in partitions and "held_out" in partitions:
        gap_items.extend(_overlap_gaps(partitions["development"], partitions["held_out"]))

    dev_rows = partitions.get("development", {}).get("rows", [])
    held_rows = partitions.get("held_out", {}).get("rows", [])
    if depth:
        _apply_depth(dev_rows, depth)
        _apply_depth(held_rows, depth)
    grouping = _grouping(partitions.get("development"), partitions.get("held_out"))
    denominators = {
        "development": [_public_row(row) for row in dev_rows],
        "held_out": [_public_row(row) for row in held_rows],
    }

    can_score = bool(aggregation and depth and dev_rows and held_rows and not failures and not gap_items)
    dev_recall = _aggregate(dev_rows, aggregation) if can_score else _undefined_recall()
    held_recall = _aggregate(held_rows, aggregation) if can_score else _undefined_recall()

    if failures:
        status = "failed"
        diff = _undefined_recall()
        gaps = failures + gap_items
    elif gap_items:
        status = "gap"
        diff = _undefined_recall()
        gaps = gap_items
    elif not dev_recall["defined"] or not held_recall["defined"]:
        status = "undefined"
        diff = _undefined_recall()
        gaps = []
    else:
        status = "ok"
        difference = dev_recall["fraction"] - held_recall["fraction"]
        diff = _recall_from_fraction(difference)
        gaps = []

    metric = _metric(diff, dev_recall, held_recall, denominators, grouping, aggregation)
    provenance["independent_case_counts"] = metric["independent_case_counts"]
    provenance["profile_counts"] = metric["profile_counts"]
    if failures:
        provenance = _with_failures(provenance, failures)
    return _record(status=status, metric=metric, parameters=parameters, provenance=provenance, gaps=gaps)


def _record(*, status, metric, parameters, provenance, gaps):
    return {
        "concept_id": CONCEPT_ID,
        "status": status,
        "metric": metric,
        "parameters": parameters,
        "provenance": provenance,
        "gaps": gaps,
    }


def _parameters(depth, aggregation, policy_id):
    return {
        "concept_id": CONCEPT_ID,
        "metric_name": METRIC_NAME,
        "difference": "development_recall - held_out_recall",
        "review_depth": depth,
        "aggregation": aggregation,
        "supported_aggregations": list(AGGREGATIONS),
        "group_key": "group_id",
        "frozen_policy_id": policy_id,
        "recall_definition": (
            "unique relevant study ids in the first review_depth ranked ids"
            " / unique relevant study ids"
        ),
    }


def _provenance(depth, aggregation, policy_frozen):
    return {
        "module": "eval_checks.c15_development_heldout_gap",
        "concept_id": CONCEPT_ID,
        "model_calls": 0,
        "file_writes": 0,
        "import_time_scans": 0,
        "did_not_select_depth": True,
        "depth_source": "frozen_policy" if depth is not None else None,
        "review_depth_applied": depth,
        "aggregation": aggregation,
        "aggregation_applied_to": ["development", "held_out"] if aggregation else [],
        "frozen_policy_accepted": bool(policy_frozen and depth is not None and aggregation),
        "partition_sources": {},
    }


def _with_failures(provenance, failures):
    updated = dict(provenance)
    updated["failures"] = failures
    updated["frozen_policy_accepted"] = False
    return updated


def _metric(diff, dev_recall, held_recall, denominators, grouping, aggregation):
    dev_public = _public_recall(dev_recall)
    held_public = _public_recall(held_recall)
    diff_public = _public_recall(diff)
    return {
        "name": METRIC_NAME,
        "value": diff_public["value"],
        "defined": diff_public["defined"],
        "numerator": diff_public["numerator"],
        "denominator": diff_public["denominator"],
        "development_recall": dev_public,
        "held_out_recall": held_public,
        "per_profile_denominators": denominators,
        "grouping": grouping,
        "independent_case_counts": {
            "development": grouping["development"]["independent_case_count"],
            "held_out": grouping["held_out"]["independent_case_count"],
        },
        "profile_counts": {
            "development": grouping["development"]["profile_count"],
            "held_out": grouping["held_out"]["profile_count"],
        },
        "aggregation": aggregation,
    }


def _undefined_recall():
    return {"defined": False, "fraction": None, "numerator": None, "denominator": None}


def _recall_from_fraction(value):
    return {
        "defined": True,
        "fraction": value,
        "numerator": value.numerator,
        "denominator": value.denominator,
    }


def _public_recall(recall):
    if not recall or not recall.get("defined"):
        return {"value": None, "defined": False, "numerator": None, "denominator": None}
    fraction = recall["fraction"]
    return {
        "value": float(fraction),
        "defined": True,
        "numerator": fraction.numerator,
        "denominator": fraction.denominator,
    }


def _issue(code, detail, **extra):
    item = {"code": code, "detail": detail}
    item.update(extra)
    return item


def _policy_record(inputs):
    for key in ("frozen_policy", "policy", "freeze_record"):
        if key in inputs:
            return inputs[key], key
    return _MISSING, None


def _frozen_depth(policy):
    found = []
    for key in ("review_depth", "selected_depth", "depth"):
        if key in policy and policy[key] is not None:
            found.append((key, policy[key]))
    if not found:
        return None, [_issue("policy_not_singular", "frozen policy has no single review depth")], []
    values = [value for _, value in found]
    if any(value != values[0] for value in values[1:]):
        return None, [_issue("policy_not_singular", "frozen policy names more than one review depth")], []
    depth = values[0]
    if type(depth) is not int:
        return None, [], [_issue("invalid_review_depth", "review depth must be an int", value=depth)]
    if depth < 1:
        return None, [_issue("unusable_review_depth", "review depth must be a positive int", review_depth=depth)], []
    return depth, [], []


def _declared_aggregation(inputs, policy):
    gaps = []
    failures = []
    if "aggregation" not in inputs or inputs.get("aggregation") is None:
        gaps.append(_issue("aggregation_not_declared", "aggregation must be declared once for both partitions"))
        return None, gaps, failures
    aggregation = inputs.get("aggregation")
    if not isinstance(aggregation, str) or aggregation not in AGGREGATIONS:
        failures.append(_issue("invalid_aggregation", "aggregation must be macro or micro", aggregation=aggregation))
        return None, gaps, failures
    if isinstance(policy, dict) and policy.get("aggregation") not in (None, aggregation):
        gaps.append(_issue(
            "aggregation_mismatch",
            "frozen policy aggregation differs from the declared aggregation",
            declared=aggregation,
            policy_aggregation=policy.get("aggregation"),
        ))
    return aggregation, gaps, failures


def _partition_record(inputs, name):
    if name in inputs:
        return inputs[name], name
    if name == "held_out" and "heldout" in inputs:
        return inputs["heldout"], "heldout"
    return _MISSING, name


def _parse_partition(name, raw, inputs, aggregation, depth):
    gaps = []
    failures = []
    if raw.get("usable") is False or raw.get("unusable") is True or raw.get("status") in {"unusable", "invalid", "leaked"}:
        gaps.append(_issue("unusable_partition", f"{name} partition is marked unusable", partition=name))
    if "usable" in raw and type(raw.get("usable")) is not bool:
        failures.append(_issue("invalid_partition", "usable must be a bool", partition=name))
    if aggregation and raw.get("aggregation") not in (None, aggregation):
        gaps.append(_issue(
            "aggregation_mismatch",
            f"{name} aggregation differs from the declared aggregation",
            partition=name,
            declared=aggregation,
            partition_aggregation=raw.get("aggregation"),
        ))
    part_depth = raw.get("review_depth", raw.get("depth"))
    if part_depth is not None and depth is not None and part_depth != depth:
        gaps.append(_issue(
            "partition_depth_override",
            f"{name} review depth differs from the frozen policy",
            partition=name,
            partition_depth=part_depth,
            review_depth=depth,
        ))

    profiles = raw.get("profiles", _MISSING)
    rows = []
    if profiles is _MISSING or profiles is None:
        gaps.append(_issue("unusable_partition", f"{name} partition has no profiles", partition=name))
        return {"rows": rows, "group_ids": set(), "profile_ids": set()}, gaps, failures
    if not isinstance(profiles, list):
        failures.append(_issue("invalid_partition", f"{name} profiles must be a list", partition=name))
        return {"rows": rows, "group_ids": set(), "profile_ids": set()}, gaps, failures
    if not profiles:
        gaps.append(_issue("unusable_partition", f"{name} partition is empty", partition=name))
        return {"rows": rows, "group_ids": set(), "profile_ids": set()}, gaps, failures

    seen_profiles = set()
    group_ids = set()
    for index, profile in enumerate(profiles):
        if not isinstance(profile, dict):
            failures.append(_issue("invalid_profile", "profile must be a dict", partition=name, index=index))
            continue
        profile_id = profile.get("profile_id", profile.get("id"))
        if not isinstance(profile_id, str) or not profile_id.strip():
            gaps.append(_issue("unusable_partition", "profile id is absent", partition=name, index=index))
            continue
        profile_id = profile_id.strip()
        if profile_id in seen_profiles:
            gaps.append(_issue("unusable_partition", "duplicate profile id", partition=name, profile_id=profile_id))
        seen_profiles.add(profile_id)

        group_id, group_gap, group_failure = _group_id(profile, name, profile_id)
        if group_failure:
            failures.append(group_failure)
        if group_gap:
            gaps.append(group_gap)
        elif group_id is not None:
            group_ids.add(group_id)

        reference, ref_gap, ref_failure = _reference(profile, inputs, name, profile_id)
        if ref_failure:
            failures.append(ref_failure)
        if ref_gap:
            gaps.append(ref_gap)

        ranked, rank_gap, rank_failure = _ranked(profile, name, profile_id)
        if rank_failure:
            failures.append(rank_failure)
        if rank_gap:
            gaps.append(rank_gap)

        rows.append({
            "profile_id": profile_id,
            "group_id": group_id,
            "partition": name,
            "reference_present": reference is not None,
            "relevant": reference,
            "ranked": ranked,
        })

    return {"rows": rows, "group_ids": group_ids, "profile_ids": seen_profiles}, gaps, failures


def _group_id(profile, partition, profile_id):
    has_group = "group_id" in profile and profile.get("group_id") is not None
    has_case = "case_id" in profile and profile.get("case_id") is not None
    if not has_group and not has_case:
        return None, _issue("absent_grouping", "group id is absent", partition=partition, profile_id=profile_id), None
    group_id = profile.get("group_id") if has_group else profile.get("case_id")
    other = profile.get("case_id") if has_group else None
    if has_group and has_case and str(profile.get("group_id")).strip() != str(profile.get("case_id")).strip():
        return None, None, _issue(
            "invalid_grouping",
            "group_id and case_id disagree",
            partition=partition,
            profile_id=profile_id,
        )
    if not isinstance(group_id, str) or not group_id.strip():
        return None, _issue("absent_grouping", "group id is blank", partition=partition, profile_id=profile_id), None
    if other is not None and not isinstance(other, str):
        return None, None, _issue("invalid_grouping", "case_id must be a string", partition=partition, profile_id=profile_id)
    return group_id.strip(), None, None


def _reference(profile, inputs, partition, profile_id):
    references = inputs.get("references", _MISSING)
    if "relevant" in profile:
        relevant = profile.get("relevant")
    elif references is _MISSING:
        relevant = _MISSING
    elif not isinstance(references, dict):
        if references is None:
            return None, _issue("absent_reference", "references are absent", partition=partition, profile_id=profile_id), None
        return None, None, _issue("invalid_reference", "references must be a dict", partition=partition, profile_id=profile_id)
    else:
        relevant = references.get(profile_id, _MISSING)

    if relevant is _MISSING or relevant is None:
        return None, _issue("absent_reference", "relevant-study reference is absent", partition=partition, profile_id=profile_id), None
    if not isinstance(relevant, list):
        return None, None, _issue("invalid_reference", "relevant studies must be a list", partition=partition, profile_id=profile_id)
    parsed, failure = _id_list(relevant, "relevant study id", partition, profile_id)
    if failure:
        return None, None, failure
    return parsed, None, None


def _ranked(profile, partition, profile_id):
    if "ranked" not in profile or profile.get("ranked") is None:
        return None, _issue("absent_ranking", "ranked review list is absent", partition=partition, profile_id=profile_id), None
    ranked = profile.get("ranked")
    if not isinstance(ranked, list):
        return None, None, _issue("invalid_ranking", "ranked review list must be a list", partition=partition, profile_id=profile_id)
    parsed, failure = _id_list(ranked, "ranked study id", partition, profile_id)
    if failure:
        return None, None, failure
    return parsed, None, None


def _id_list(values, label, partition, profile_id):
    parsed = []
    for value in values:
        if not isinstance(value, str) or not value.strip():
            return None, _issue("invalid_study_id", f"{label} must be a non-empty string", partition=partition, profile_id=profile_id)
        parsed.append(value.strip())
    return parsed, None


def _overlap_gaps(development, held_out):
    gaps = []
    shared_profiles = sorted(development["profile_ids"] & held_out["profile_ids"])
    shared_groups = sorted(development["group_ids"] & held_out["group_ids"])
    if shared_profiles:
        gaps.append(_issue("partition_overlap", "profile ids appear in both partitions", profile_ids=shared_profiles))
    if shared_groups:
        gaps.append(_issue("partition_overlap", "group ids appear in both partitions", group_ids=shared_groups))
    return gaps


def _aggregate(rows, aggregation):
    if not aggregation or not rows:
        return _undefined_recall()
    if any(not row.get("reference_present") or row.get("denominator") is None for row in rows):
        return _undefined_recall()
    if aggregation == "micro":
        denominator = sum(row["denominator"] for row in rows)
        if denominator == 0:
            return _undefined_recall()
        numerator = sum(row["numerator"] or 0 for row in rows)
        return _recall_from_fraction(Fraction(numerator, denominator))
    if any(not row.get("recall_defined") for row in rows):
        return _undefined_recall()
    mean = sum((Fraction(row["numerator"], row["denominator"]) for row in rows), Fraction(0))
    mean /= len(rows)
    return _recall_from_fraction(mean)


def _apply_depth(rows, depth):
    if not depth:
        return
    for row in rows:
        if not row["reference_present"] or row["ranked"] is None:
            row["denominator"] = None
            row["numerator"] = None
            row["recall_defined"] = False
            row["recall"] = None
            continue
        relevant = list(dict.fromkeys(row["relevant"]))
        reviewed = list(dict.fromkeys(row["ranked"][:depth]))
        numerator = sum(1 for study_id in relevant if study_id in set(reviewed))
        denominator = len(relevant)
        defined = denominator > 0
        row["denominator"] = denominator
        row["numerator"] = numerator if defined else None
        row["recall_defined"] = defined
        row["recall"] = float(Fraction(numerator, denominator)) if defined else None
        row["reviewed"] = reviewed


def _public_row(row):
    return {
        "profile_id": row.get("profile_id"),
        "group_id": row.get("group_id"),
        "partition": row.get("partition"),
        "reference_present": row.get("reference_present", False),
        "denominator": row.get("denominator"),
        "numerator": row.get("numerator"),
        "recall": row.get("recall"),
        "recall_defined": bool(row.get("recall_defined")),
    }


def _grouping(development, held_out):
    return {
        "group_key": "group_id",
        "development": _side_grouping(development),
        "held_out": _side_grouping(held_out),
    }


def _side_grouping(parsed):
    if not parsed:
        return {"profile_count": 0, "independent_case_count": 0, "groups": []}
    groups = {}
    for row in parsed["rows"]:
        group_id = row.get("group_id")
        if group_id is None:
            continue
        groups.setdefault(group_id, []).append(row["profile_id"])
    return {
        "profile_count": len(parsed["rows"]),
        "independent_case_count": len(groups),
        "groups": [
            {"group_id": group_id, "profile_ids": profile_ids, "profile_count": len(profile_ids)}
            for group_id, profile_ids in sorted(groups.items())
        ],
    }
