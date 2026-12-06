"""Concept 32: result-identity across an A-B-A-B profile sequence.

Accept two authored profiles and four runs whose explicit producing inputs
are profile A, profile B, profile A, profile B. Each run supplies the result
records it claims to have produced. Count associations whose provenance, or
bound profile identity, disagrees with that run's producing input.

An NCT id that appears under both profiles is not stale by itself. A missing
association provenance is a gap. It is not relabeled onto the current run, and
it is not turned into a zero. This module does not scan a store, call a model,
or write a file at import or during evaluation.
"""

from __future__ import annotations

CONCEPT_ID = "c32"
METRIC_NAME = "inconsistent_association_count"
EXPECTED_SEQUENCE = ["A", "B", "A", "B"]

_PROVENANCE_CONTAINERS = ("association_provenance", "provenance")
_PROVENANCE_KEYS = (
    "producing_input",
    "produced_by",
    "profile_id",
    "source_profile_id",
    "input_profile_id",
)
_TOP_LEVEL_PROVENANCE = ("produced_by", "source_profile_id", "association_profile_id")


def evaluate(inputs):
    """Return the concept-32 identity record for a supplied fixture.

    ``inputs`` is a mapping with ``profile_a``, ``profile_b``, and ``runs``.
    Each profile needs ``profile_id``. ``authored`` false is a gap; a supplied
    record with the flag omitted is authored. Each run needs an explicit
    ``producing_input`` and a ``results`` list. Position in the sequence is
    not used to fill a missing producer.

    A result association is provenance-bearing when ``association_provenance``
    or ``provenance`` names a producing input. Empty provenance is missing.
    ``bound_profile_id``, when present, must resolve to the same profile as
    the run. Shared NCT ids are reported and are not added to the count.
    """
    parameters = {
        "expected_sequence": list(EXPECTED_SEQUENCE),
        "nct_identity_is_not_staleness": True,
        "missing_provenance_is_not_relabeled": True,
    }
    provenance = _provenance()
    if not isinstance(inputs, dict):
        return _finish(
            "failed",
            _metric(defined=False),
            parameters,
            provenance,
            [_issue("invalid_inputs", "inputs must be a mapping")],
        )

    profiles, profile_status, profile_gaps = _profiles(inputs)
    if profile_status is not None:
        provenance["profiles"] = profiles
        return _finish(profile_status, _metric(defined=False), parameters, provenance, profile_gaps)

    parameters["profile_a_id"] = profiles["A"]["profile_id"]
    parameters["profile_b_id"] = profiles["B"]["profile_id"]
    provenance["profiles"] = profiles

    runs, run_status, run_gaps = _runs(inputs.get("runs"), "runs" in inputs)
    if run_status is not None:
        return _finish(run_status, _metric(defined=False), parameters, provenance, run_gaps)

    resolved, resolve_status, resolve_gaps = _resolve_runs(runs, profiles)
    if resolve_status is not None or resolved is None:
        if resolved is not None:
            provenance["claimed_result_counts"] = [
                len(row["results"]) for row in resolved if "results" in row
            ]
        status = resolve_status if resolve_status is not None else "failed"
        gaps = resolve_gaps if resolve_status is not None else [
            _issue("invalid_inputs", "run resolution was incomplete")
        ]
        return _finish(status, _metric(defined=False), parameters, provenance, gaps)

    ready = resolved
    provenance["sequence"] = [row["profile_id"] for row in ready]
    provenance["claimed_result_counts"] = [len(row["results"]) for row in ready]

    missing = _missing_provenance(ready)
    if missing:
        return _finish("gap", _metric(defined=False), parameters, provenance, missing)

    judged = _judge(ready, profiles)
    provenance["identical_nct_ids_not_counted_as_stale"] = list(judged["shared_nct_ids"])
    if judged["denominator"] == 0:
        return _finish(
            "undefined",
            _metric(defined=False, denominator=0, shared_nct_ids=[]),
            parameters,
            provenance,
            [],
        )
    return _finish(
        "ok",
        _metric(
            defined=True,
            value=judged["value"],
            numerator=judged["value"],
            denominator=judged["denominator"],
            inconsistent=judged["inconsistent"],
            shared_nct_ids=judged["shared_nct_ids"],
        ),
        parameters,
        provenance,
        [],
    )


def _provenance():
    return {
        "concept": "c32_profile_result_identity",
        "import_time_scans": 0,
        "file_writes": 0,
        "model_calls": 0,
        "relabeled_missing_provenance": False,
        "nct_overlap_counted_as_stale": False,
        "profiles_synthesized": False,
        "sequence_inferred_from_position": False,
        "sequence_reordered": False,
        "results_source": "claimed_by_run",
    }


def _finish(status, metric, parameters, provenance, gaps):
    return {
        "concept_id": CONCEPT_ID,
        "status": status,
        "metric": metric,
        "parameters": parameters,
        "provenance": provenance,
        "gaps": gaps,
    }


def _metric(
    defined,
    value=None,
    numerator=None,
    denominator=None,
    inconsistent=None,
    shared_nct_ids=None,
):
    return {
        "name": METRIC_NAME,
        "defined": defined,
        "value": value,
        "numerator": numerator,
        "denominator": denominator,
        "inconsistent": [] if inconsistent is None else inconsistent,
        "shared_nct_ids": [] if shared_nct_ids is None else shared_nct_ids,
    }


def _issue(code, detail, **extra):
    item = {"code": code, "detail": detail}
    item.update(extra)
    return item


def _profiles(inputs):
    gaps = []
    profiles = {}
    for slot, key in (("A", "profile_a"), ("B", "profile_b")):
        if key not in inputs or inputs[key] is None:
            gaps.append(_issue("missing_authored_profile", f"{key} is absent", slot=slot))
            continue
        record = inputs[key]
        if not isinstance(record, dict):
            return None, "failed", [_issue("invalid_inputs", f"{key} must be a mapping")]
        profile_id = record.get("profile_id")
        if not isinstance(profile_id, str) or not profile_id.strip():
            gaps.append(_issue("missing_authored_profile", f"{key} has no profile_id", slot=slot))
            continue
        authored = record.get("authored", True)
        if authored is False:
            gaps.append(_issue("profile_not_authored", f"{key} is not authored", slot=slot))
            continue
        if type(authored) is not bool:
            return None, "failed", [_issue("invalid_inputs", f"{key} authored must be a bool")]
        profiles[slot] = {"profile_id": profile_id.strip(), "authored": True}
    if gaps:
        return profiles, "gap", gaps
    if profiles["A"]["profile_id"] == profiles["B"]["profile_id"]:
        return profiles, "failed", [
            _issue("indistinguishable_profiles", "the two authored profiles share one profile_id")
        ]
    return profiles, None, []


def _runs(runs, present):
    if not present or runs is None:
        return None, "failed", [_issue("invalid_inputs", "runs are absent")]
    if not isinstance(runs, list):
        return None, "failed", [_issue("invalid_inputs", "runs must be a list")]
    if len(runs) != 4:
        return None, "failed", [
            _issue("invalid_inputs", "an A-B-A-B sequence needs four claimed runs")
        ]
    if any(not isinstance(run, dict) for run in runs):
        return None, "failed", [_issue("invalid_inputs", "each run must be a mapping")]
    return runs, None, []


def _resolve_runs(runs, profiles):
    gaps = []
    resolved = []
    for index, run in enumerate(runs):
        if "producing_input" not in run or _blank(run.get("producing_input")):
            gaps.append(_issue(
                "missing_producing_input",
                "run has no explicit producing input; sequence position was not used",
                run_index=index,
            ))
        if "results" not in run:
            gaps.append(_issue(
                "missing_result_records",
                "run does not claim result records; an empty claim was not invented",
                run_index=index,
            ))
        resolved.append(run)
    if any(item["code"] == "missing_producing_input" for item in gaps):
        return resolved, "gap", [item for item in gaps if item["code"] == "missing_producing_input"]
    if gaps:
        return resolved, "gap", gaps

    sequence_gaps = []
    typed = []
    for index, run in enumerate(runs):
        results = run["results"]
        if not isinstance(results, list):
            return None, "failed", [_issue("invalid_inputs", "results must be a list", run_index=index)]
        if any(not isinstance(record, dict) for record in results):
            return None, "failed", [_issue("invalid_inputs", "each result record must be a mapping", run_index=index)]
        slot = _slot(run["producing_input"], profiles)
        expected = EXPECTED_SEQUENCE[index]
        if slot != expected:
            sequence_gaps.append(_issue(
                "sequence_not_abab",
                f"run {index} producing input is not profile {expected}",
                run_index=index,
            ))
            typed.append({
                "run_index": index,
                "slot": slot,
                "profile_id": None if slot is None else profiles[slot]["profile_id"],
                "results": results,
            })
            continue
        typed.append({
            "run_index": index,
            "slot": slot,
            "profile_id": profiles[slot]["profile_id"],
            "results": results,
        })
    if sequence_gaps:
        return typed, "failed", sequence_gaps
    return typed, None, []


def _missing_provenance(resolved):
    gaps = []
    for run in resolved:
        for record in run["results"]:
            if _producer_token(record) is None:
                gaps.append(_issue(
                    "missing_association_provenance",
                    "association has no producing-input provenance and was not relabeled",
                    run_index=run["run_index"],
                    nct_id=record.get("nct_id") if isinstance(record.get("nct_id"), str) else None,
                ))
    return gaps


def _judge(resolved, profiles):
    inconsistent = []
    consistent_ncts = {"A": set(), "B": set()}
    denominator = 0
    for run in resolved:
        for record in run["results"]:
            denominator += 1
            token = _producer_token(record)
            claimed_slot = _slot(token, profiles)
            bound_disagrees = _bound_disagrees(record, run["slot"], profiles)
            provenance_disagrees = claimed_slot != run["slot"]
            if not provenance_disagrees and not bound_disagrees:
                nct_id = record.get("nct_id")
                if isinstance(nct_id, str) and nct_id.strip():
                    consistent_ncts[run["slot"]].add(nct_id.strip())
                continue
            if provenance_disagrees:
                reason = "provenance_disagrees_with_producing_input"
                claimed_producer = _claimed_id(claimed_slot, token, profiles)
            else:
                reason = "bound_profile_disagrees_with_producing_input"
                claimed_producer = _claimed_id(_slot(record.get("bound_profile_id"), profiles), record.get("bound_profile_id"), profiles)
            inconsistent.append({
                "run_index": run["run_index"],
                "nct_id": record.get("nct_id") if isinstance(record.get("nct_id"), str) else None,
                "producing_input": run["profile_id"],
                "claimed_producer": claimed_producer,
                "reason": reason,
            })
    shared = sorted(consistent_ncts["A"] & consistent_ncts["B"])
    return {
        "value": len(inconsistent),
        "denominator": denominator,
        "inconsistent": inconsistent,
        "shared_nct_ids": shared,
    }


def _producer_token(record):
    for key in _PROVENANCE_CONTAINERS:
        container = record.get(key)
        if isinstance(container, str) and container.strip():
            return container.strip()
        if isinstance(container, dict):
            for field in _PROVENANCE_KEYS:
                value = container.get(field)
                if isinstance(value, str) and value.strip():
                    return value.strip()
    for field in _TOP_LEVEL_PROVENANCE:
        value = record.get(field)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _bound_disagrees(record, run_slot, profiles):
    if "bound_profile_id" not in record:
        return False
    bound = record.get("bound_profile_id")
    if _blank(bound):
        return False
    return _slot(bound, profiles) != run_slot


def _claimed_id(slot, raw, profiles):
    if slot in profiles:
        return profiles[slot]["profile_id"]
    if isinstance(raw, str):
        return raw.strip()
    return None


def _slot(token, profiles):
    if not isinstance(token, str) or not token.strip():
        return None
    text = token.strip()
    folded = text.casefold()
    if folded in {"a", "profile_a"}:
        return "A"
    if folded in {"b", "profile_b"}:
        return "B"
    if text == profiles["A"]["profile_id"]:
        return "A"
    if text == profiles["B"]["profile_id"]:
        return "B"
    return None


def _blank(value):
    return not isinstance(value, str) or not value.strip()
