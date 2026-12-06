"""Concept 24: uncertain-flag queue versus reviewing every criterion.

Compare one selected profile/trial pair's uncertain-flag clarification queue
with reviewing every criterion on that same pair. Needed clarifications come
only from independently authored labels. The review-cost weight must be
supplied on the input. If it is absent, status is ``gap``. This module does
not substitute a numeric review-cost weight.

Convention when a finite weight ``w`` is supplied:

- a reviewed criterion the labels mark as needing clarification is useful
  and scores one unit
- a reviewed criterion the labels do not mark as needing clarification is
  unnecessary and costs ``w``
- a needed clarification the queue does not review is not useful and is not
  unnecessary for the queue; the all-criteria policy still scores it
- weighted utility = useful count - (w * unnecessary count)
- queue-minus-all = queue utility - all-criteria utility

A list of label ids is the authored needed set. Bool records or a bool
mapping must cover every criterion; a missing judgment is a gap, not a
filled-in false. An empty criterion list is undefined. Malformed payloads
fail. Importing this module does not scan the filesystem, call a model, or
write a file.
"""

from __future__ import annotations

CONCEPT_ID = "c24"
METRIC_NAME = "queue_minus_all_clarification_review_utility"
NEEDED_CLARIFICATION_UNIT = 1

_MISSING = object()
_WEIGHT_KEYS = ("review_cost_weight", "review_cost")
_LABEL_KEYS = ("clarification_needed", "clarification_needed_labels")
_QUEUE_KEYS = ("clarification_queue", "uncertain_flags", "uncertain_queue")
_PROFILE_KEYS = ("profile_id", "profile")
_TRIAL_KEYS = ("trial_id", "nct_id", "trial")
_ID_KEYS = ("criterion_id", "id", "identifier", "criterion")
_FLAG_KEYS = ("flag", "status")
_KNOWN_FLAGS = ("met", "not_met", "uncertain")

_UTILITY_CONVENTION = (
    "one unit per needed clarification the policy reviews; "
    "the supplied review-cost weight per unnecessary review; "
    "queue_minus_all = queue utility - all-criteria utility"
)
_LABEL_CONVENTION = (
    "A list of ids is the independently authored needed set; other criteria "
    "on the pair are not needed. Bool records or a bool mapping must cover "
    "every criterion. A missing judgment is a gap and is not filled in."
)


def evaluate(inputs):
    """Return the concept-24 check for one supplied profile/trial pair.

    ``inputs`` is a mapping. Recognized keys:

    - ``profile_id`` and ``trial_id`` (``nct_id`` is accepted). One pair.
      ``pair``, ``selected``, or a one-item ``pairs`` list may carry them.
    - ``criteria``: every criterion on that pair. A string is an id. A dict
      may carry ``criterion_id`` (or ``id``, ``identifier``, ``criterion``)
      and ``status`` or ``flag``. Only the flag ``uncertain`` enters the
      queue. A dict of id to flag is accepted.
    - ``clarification_queue`` or ``uncertain_flags``: optional explicit queue.
      When criterion flags are also present, the two must name the same set.
    - ``clarification_needed``: authored labels. Absent or ``None`` is a gap.
    - ``review_cost_weight``: required finite int or float, not a bool. Absent
      or ``None`` is a gap. ``review_cost`` is the only alias. A present
      non-numeric value fails; it is not replaced.

    Status is ``ok`` when the comparison is defined, ``undefined`` when the
    pair has no criteria, ``gap`` when the weight or another required
    reference is absent, and ``failed`` when the payload is malformed.
    """
    if not isinstance(inputs, dict):
        return _result(
            "failed",
            _blank_metric(),
            _parameters(None, None, None),
            _provenance(None, None),
            [_issue("invalid_inputs", "inputs must be a mapping")],
        )

    nested, nest_failures, nest_gaps = _nested_pair(inputs)
    failures = list(nest_failures)
    gaps = list(nest_gaps)
    containers = [inputs] if nested is None else [inputs, nested]

    weight, weight_failures, weight_gaps = _weight(containers)
    failures.extend(weight_failures)
    gaps.extend(weight_gaps)

    profile_id, profile_failures, profile_gaps = _identity(containers, _PROFILE_KEYS, "profile")
    trial_id, trial_failures, trial_gaps = _identity(containers, _TRIAL_KEYS, "trial")
    failures.extend(profile_failures)
    failures.extend(trial_failures)
    gaps.extend(profile_gaps)
    gaps.extend(trial_gaps)

    criteria, criteria_failures, criteria_gaps = _criteria(containers)
    failures.extend(criteria_failures)
    gaps.extend(criteria_gaps)

    if criteria is not None:
        failures.extend(_pair_consistency(criteria, profile_id, trial_id))

    queue, queue_failures, queue_gaps = _queue(containers, criteria)
    failures.extend(queue_failures)
    gaps.extend(queue_gaps)

    needed, label_failures, label_gaps = _labels(containers, criteria)
    failures.extend(label_failures)
    gaps.extend(label_gaps)

    parameters = _parameters(weight, profile_id, trial_id)
    provenance = _provenance(profile_id, trial_id)
    provenance["weight"] = "explicit_input" if weight is not None else "absent"
    if criteria is not None:
        parameters["n_criteria"] = len(criteria)
        provenance["all_ids"] = [row["id"] for row in criteria]
    if queue is not None:
        parameters["n_queue"] = len(queue)
        provenance["queue_ids"] = list(queue)
    if needed is not None:
        parameters["n_needed"] = len(needed)
        provenance["needed_ids"] = list(needed)

    parsed = False
    if (
        criteria is not None
        and queue is not None
        and needed is not None
        and not failures
        and not _blocking_gaps(gaps)
    ):
        needed_ids = set(needed)
        provenance["useful_queue_ids"] = [item for item in queue if item in needed_ids]
        provenance["unnecessary_queue_ids"] = [item for item in queue if item not in needed_ids]
        provenance["useful_all_ids"] = [row["id"] for row in criteria if row["id"] in needed_ids]
        provenance["unnecessary_all_ids"] = [
            row["id"] for row in criteria if row["id"] not in needed_ids
        ]
        parsed = True

    if failures:
        return _result("failed", _blank_metric(), parameters, provenance, failures + gaps)
    if gaps:
        metric = _counts_metric(criteria, queue, needed) if parsed else _blank_metric()
        return _result("gap", metric, parameters, provenance, gaps)
    if not criteria:
        parameters["undefined_reason"] = (
            "the selected pair has no criteria; the utility comparison is undefined"
        )
        return _result("undefined", _blank_metric(), parameters, provenance, [])

    metric = _score(criteria, queue, needed, weight)
    return _result("ok", metric, parameters, provenance, [])


def _result(status, metric, parameters, provenance, gaps):
    return {
        "concept_id": CONCEPT_ID,
        "status": status,
        "metric": metric,
        "parameters": parameters,
        "provenance": provenance,
        "gaps": list(gaps),
    }


def _parameters(weight, profile_id, trial_id):
    return {
        "metric_name": METRIC_NAME,
        "concept_number": 24,
        "utility_convention": _UTILITY_CONVENTION,
        "label_convention": _LABEL_CONVENTION,
        "needed_clarification_unit": NEEDED_CLARIFICATION_UNIT,
        "review_cost_weight": weight,
        "review_cost_weight_source": "absent" if weight is None else "explicit",
        "weight_policy": "explicit_only_no_default",
        "queue_definition": "uncertain flags on the selected profile/trial pair",
        "all_definition": "every supplied criterion for that pair",
        "profile_id": profile_id,
        "trial_id": trial_id,
    }


def _provenance(profile_id, trial_id):
    return {
        "module": "eval_checks.c24_clarification_review_utility",
        "concept": "c24_clarification_review_utility",
        "profile_id": profile_id,
        "trial_id": trial_id,
        "queue": "uncertain_flag_clarification_queue",
        "all_review": "every_criterion_for_selected_pair",
        "labels": "independently_authored_clarification_needed",
        "weight": "absent",
        "did_not_invent_review_cost_weight": True,
        "live_store": "not_accessed",
        "model_calls": 0,
        "file_writes": 0,
        "import_time_scans": 0,
        "mutates_inputs": False,
        "candidates_synthesized": False,
    }


def _blank_metric():
    return {
        "name": METRIC_NAME,
        "defined": False,
        "useful": {"queue": None, "all": None},
        "unnecessary": {"queue": None, "all": None},
        "weighted_utility": {"queue": None, "all": None},
        "queue_minus_all": None,
    }


def _counts_metric(criteria, queue, needed):
    metric = _blank_metric()
    if criteria is None or queue is None or needed is None:
        return metric
    metric["useful"] = {
        "queue": sum(1 for item in queue if item in needed),
        "all": sum(1 for row in criteria if row["id"] in needed),
    }
    metric["unnecessary"] = {
        "queue": sum(1 for item in queue if item not in needed),
        "all": sum(1 for row in criteria if row["id"] not in needed),
    }
    return metric


def _score(criteria, queue, needed, weight):
    useful_queue = sum(1 for item in queue if item in needed)
    unnecessary_queue = sum(1 for item in queue if item not in needed)
    useful_all = sum(1 for row in criteria if row["id"] in needed)
    unnecessary_all = sum(1 for row in criteria if row["id"] not in needed)
    queue_utility = _utility(useful_queue, unnecessary_queue, weight)
    all_utility = _utility(useful_all, unnecessary_all, weight)
    return {
        "name": METRIC_NAME,
        "defined": True,
        "useful": {"queue": useful_queue, "all": useful_all},
        "unnecessary": {"queue": unnecessary_queue, "all": unnecessary_all},
        "weighted_utility": {"queue": queue_utility, "all": all_utility},
        "queue_minus_all": queue_utility - all_utility,
    }


def _utility(useful, unnecessary, weight):
    return (NEEDED_CLARIFICATION_UNIT * useful) - (weight * unnecessary)


def _issue(code, detail):
    return {"code": code, "detail": detail}


def _blocking_gaps(gaps):
    return any(item["code"] != "missing_review_cost_weight" for item in gaps)


def _nested_pair(inputs):
    failures = []
    gaps = []
    chosen = None
    if "pairs" in inputs:
        raw = inputs["pairs"]
        if not isinstance(raw, (list, tuple)) or isinstance(raw, (str, bytes)):
            failures.append(_issue("invalid_inputs", "pairs must be a list"))
        elif len(raw) == 0:
            gaps.append(_issue("missing_selected_pair", "pairs is empty; no pair was selected"))
        elif len(raw) != 1:
            failures.append(_issue(
                "ambiguous_pair",
                "expected one selected profile/trial pair; a pair was not chosen",
            ))
        elif not isinstance(raw[0], dict):
            failures.append(_issue("invalid_inputs", "the selected pair must be a mapping"))
        else:
            chosen = raw[0]
    for key in ("pair", "selected"):
        if key not in inputs:
            continue
        raw = inputs[key]
        if raw is None:
            continue
        if not isinstance(raw, dict):
            failures.append(_issue("invalid_inputs", f"{key} must be a mapping"))
            continue
        if chosen is not None and chosen is not raw and _pair_identity(chosen) != _pair_identity(raw):
            failures.append(_issue(
                "ambiguous_pair",
                "more than one profile/trial pair was supplied; a pair was not chosen",
            ))
        elif chosen is None:
            chosen = raw
    return chosen, failures, gaps


def _pair_identity(raw):
    profile = _first_present(raw, _PROFILE_KEYS)
    trial = _first_present(raw, _TRIAL_KEYS)
    return profile, trial


def _first_present(container, keys):
    if not isinstance(container, dict):
        return _MISSING
    for key in keys:
        if key in container and container[key] is not None:
            return container[key]
    return _MISSING


def _weight(containers):
    found = []
    for container in containers:
        if not isinstance(container, dict):
            continue
        hits = [(key, container[key]) for key in _WEIGHT_KEYS if key in container]
        if not hits:
            continue
        values = [value for _key, value in hits if value is not None]
        if len(hits) > 1 and len({repr(value) for _key, value in hits}) > 1:
            return None, [_issue(
                "invalid_review_cost_weight",
                "review_cost_weight and review_cost disagree",
            )], []
        if not values:
            continue
        found.append(values[0])
    if not found:
        return None, [], [_issue(
            "missing_review_cost_weight",
            "review-cost weight was not supplied; no numeric weight was substituted",
        )]
    if len({repr(value) for value in found}) > 1:
        return None, [_issue(
            "invalid_review_cost_weight",
            "more than one review-cost weight was supplied",
        )], []
    value = found[0]
    if not _finite_number(value):
        return None, [_issue(
            "invalid_review_cost_weight",
            "review_cost_weight must be a finite int or float, not a bool or other type",
        )], []
    return value, [], []


def _finite_number(value):
    if type(value) is bool or type(value) not in (int, float):
        return False
    if type(value) is float:
        return value == value and value != float("inf") and value != float("-inf")
    return True


def _identity(containers, keys, role):
    found = []
    for container in containers:
        value = _first_present(container, keys)
        if value is _MISSING:
            continue
        found.append(value)
    if not found:
        return None, [], [_issue(
            "missing_selected_pair",
            f"selected {role} id is absent; a pair was not looked up",
        )]
    if any(not isinstance(value, str) or not value.strip() for value in found):
        return None, [_issue("invalid_inputs", f"selected {role} id must be a nonempty string")], []
    cleaned = [value.strip() for value in found]
    if len(set(cleaned)) > 1:
        return None, [_issue(
            "ambiguous_pair",
            f"more than one {role} id was supplied; a pair was not chosen",
        )], []
    return cleaned[0], [], []


def _criteria(containers):
    raw = _MISSING
    for container in containers:
        if isinstance(container, dict) and "criteria" in container:
            raw = container["criteria"]
            break
    if raw is _MISSING or raw is None:
        return None, [], [_issue(
            "missing_criteria",
            "criteria for the selected pair are absent; none were synthesized",
        )]
    if isinstance(raw, dict):
        items = []
        for key, value in raw.items():
            if isinstance(value, dict):
                row = dict(value)
                row.setdefault("criterion_id", key)
            else:
                row = {"criterion_id": key, "flag": value}
            items.append(row)
        raw = items
    if isinstance(raw, (str, bytes)) or not isinstance(raw, (list, tuple)):
        return None, [_issue("invalid_inputs", "criteria must be a list or id mapping")], []

    rows = []
    seen = {}
    failures = []
    for index, item in enumerate(raw):
        parsed, item_failures = _one_criterion(item, index)
        failures.extend(item_failures)
        if parsed is None:
            continue
        previous = seen.get(parsed["id"])
        if previous is None:
            seen[parsed["id"]] = parsed
            rows.append(parsed)
            continue
        if previous["flag"] != parsed["flag"] or previous["flag_known"] != parsed["flag_known"]:
            failures.append(_issue(
                "invalid_inputs",
                f"criterion {parsed['id']} is repeated with disagreeing flags",
            ))
    if failures:
        return None, failures, []
    return rows, [], []


def _one_criterion(item, index):
    if isinstance(item, str):
        text = item.strip()
        if not text:
            return None, [_issue("invalid_inputs", f"criteria[{index}] is blank")]
        return {"id": text, "flag": None, "flag_known": False, "profile_id": None, "trial_id": None}, []
    if not isinstance(item, dict):
        return None, [_issue("invalid_inputs", f"criteria[{index}] must be an id or a mapping")]

    ids = []
    for key in _ID_KEYS:
        if key in item and item[key] is not None:
            ids.append(item[key])
    if not ids:
        return None, [_issue("invalid_inputs", f"criteria[{index}] has no criterion id")]
    if any(not isinstance(value, str) or not value.strip() for value in ids):
        return None, [_issue("invalid_inputs", f"criteria[{index}] id must be a nonempty string")]
    cleaned = {value.strip() for value in ids}
    if len(cleaned) != 1:
        return None, [_issue("invalid_inputs", f"criteria[{index}] has disagreeing ids")]
    criterion_id = next(iter(cleaned))

    flag, flag_known, flag_failures = _flag(item, index)
    if flag_failures:
        return None, flag_failures
    profile_id = item.get("profile_id")
    trial_id = item.get("trial_id", item.get("nct_id"))
    return {
        "id": criterion_id,
        "flag": flag,
        "flag_known": flag_known,
        "profile_id": profile_id.strip() if isinstance(profile_id, str) else profile_id,
        "trial_id": trial_id.strip() if isinstance(trial_id, str) else trial_id,
    }, []


def _flag(item, index):
    flags = [(key, item[key]) for key in _FLAG_KEYS if key in item and item[key] is not None]
    uncertain = item["uncertain"] if "uncertain" in item else _MISSING
    normalized = []
    for key, value in flags:
        parsed = _normalize_flag(value)
        if parsed is None:
            return None, False, [_issue(
                "invalid_inputs",
                f"criteria[{index}] {key} is not met, not_met, or uncertain",
            )]
        normalized.append(parsed)
    if len(set(normalized)) > 1:
        return None, False, [_issue(
            "invalid_inputs",
            f"criteria[{index}] flag and status disagree",
        )]
    flag = normalized[0] if normalized else None
    if uncertain is not _MISSING:
        if type(uncertain) is not bool:
            return None, False, [_issue(
                "invalid_inputs",
                f"criteria[{index}] uncertain must be a bool",
            )]
        implied = "uncertain" if uncertain else "not_uncertain"
        if flag == "uncertain" and not uncertain:
            return None, False, [_issue(
                "invalid_inputs",
                f"criteria[{index}] uncertain bool disagrees with status",
            )]
        if flag in {"met", "not_met"} and uncertain:
            return None, False, [_issue(
                "invalid_inputs",
                f"criteria[{index}] uncertain bool disagrees with status",
            )]
        if flag is None:
            flag = implied
    known = flag is not None
    if flag == "not_uncertain":
        flag = None
        known = True
    return flag, known, []


def _normalize_flag(value):
    if not isinstance(value, str):
        return None
    text = "_".join(value.strip().lower().replace("-", " ").split())
    if text == "uncertain":
        return "uncertain"
    if text == "met":
        return "met"
    if text in {"not_met", "notmet"}:
        return "not_met"
    return None


def _pair_consistency(criteria, profile_id, trial_id):
    failures = []
    profiles = {row["profile_id"] for row in criteria if row["profile_id"]}
    trials = {row["trial_id"] for row in criteria if row["trial_id"]}
    if len(profiles) > 1 or len(trials) > 1:
        failures.append(_issue(
            "ambiguous_pair",
            "criteria name more than one profile/trial pair; a pair was not chosen",
        ))
    if profile_id and profiles and profile_id not in profiles:
        failures.append(_issue(
            "ambiguous_pair",
            "criterion profile id disagrees with the selected profile",
        ))
    if trial_id and trials and trial_id not in trials:
        failures.append(_issue(
            "ambiguous_pair",
            "criterion trial id disagrees with the selected trial",
        ))
    return failures


def _queue(containers, criteria):
    explicit = _MISSING
    for container in containers:
        if not isinstance(container, dict):
            continue
        for key in _QUEUE_KEYS:
            if key in container:
                explicit = container[key]
                break
        if explicit is not _MISSING:
            break

    if criteria is not None and not criteria and (explicit is _MISSING or explicit is None):
        return [], [], []

    derived = None
    if criteria is not None and any(row["flag_known"] for row in criteria):
        if any(not row["flag_known"] for row in criteria):
            return None, [], [_issue(
                "missing_clarification_queue",
                "some criteria have no uncertain flag; missing flags were not treated as not uncertain",
            )]
        derived = [row["id"] for row in criteria if row["flag"] == "uncertain"]

    if explicit is _MISSING or explicit is None:
        if derived is None:
            return None, [], [_issue(
                "missing_clarification_queue",
                "uncertain-flag clarification queue is absent; flags were not invented",
            )]
        return derived, [], []

    parsed, failures = _id_list(explicit, "clarification queue")
    if failures or parsed is None:
        return None, failures, []
    if criteria is None:
        return parsed, [], []
    outside = [item for item in parsed if item not in {row["id"] for row in criteria}]
    if outside:
        return None, [], [_issue(
            "queue_outside_pair",
            "queue names criteria absent from the selected pair; those criteria were not synthesized: "
            + ", ".join(outside),
        )]
    ordered = [row["id"] for row in criteria if row["id"] in set(parsed)]
    if derived is not None and set(derived) != set(ordered):
        return None, [_issue(
            "queue_flag_disagreement",
            "explicit clarification queue does not match the uncertain flags",
        )], []
    return ordered, [], []


def _labels(containers, criteria):
    raw = _MISSING
    for container in containers:
        if not isinstance(container, dict):
            continue
        for key in _LABEL_KEYS:
            if key in container:
                raw = container[key]
                break
        if raw is not _MISSING:
            break
    if raw is _MISSING or raw is None:
        return None, [], [_issue(
            "missing_authored_labels",
            "independently authored clarification-needed labels are absent",
        )]
    if isinstance(raw, dict):
        return _label_mapping(raw, criteria)
    if isinstance(raw, (str, bytes)) or not isinstance(raw, (list, tuple)):
        return None, [_issue("invalid_inputs", "clarification_needed must be a list or mapping")], []
    if not raw:
        return [], [], _outside_labels([], criteria)
    if all(isinstance(item, str) for item in raw):
        needed, failures = _id_list(raw, "clarification_needed")
        if failures:
            return None, failures, []
        return needed, [], _outside_labels(needed, criteria)
    if all(isinstance(item, dict) for item in raw):
        return _label_records(raw, criteria)
    return None, [_issue(
        "invalid_inputs",
        "clarification_needed mixes ids and records",
    )], []


def _label_mapping(raw, criteria):
    failures = []
    needed = []
    for key, value in raw.items():
        if not isinstance(key, str) or not key.strip():
            failures.append(_issue("invalid_inputs", "clarification_needed keys must be nonempty strings"))
            continue
        if type(value) is not bool:
            failures.append(_issue(
                "invalid_inputs",
                f"clarification_needed[{key}] must be a bool",
            ))
            continue
        if value:
            needed.append(key.strip())
    if failures:
        return None, failures, []
    gaps = _outside_labels(needed, criteria)
    if criteria is not None:
        covered = {key.strip() for key in raw if isinstance(key, str)}
        missing = [row["id"] for row in criteria if row["id"] not in covered]
        if missing:
            gaps.append(_issue(
                "missing_authored_labels",
                "criteria lack an authored clarification-needed judgment: " + ", ".join(missing),
            ))
    return needed, [], gaps


def _label_records(raw, criteria):
    failures = []
    judgments = {}
    for index, item in enumerate(raw):
        ids = [item[key] for key in _ID_KEYS if key in item and item[key] is not None]
        if len(ids) != 1 or not isinstance(ids[0], str) or not ids[0].strip():
            failures.append(_issue(
                "invalid_inputs",
                f"clarification_needed[{index}] needs one nonempty criterion id",
            ))
            continue
        if "clarification_needed" not in item or type(item["clarification_needed"]) is not bool:
            failures.append(_issue(
                "invalid_inputs",
                f"clarification_needed[{index}] needs a bool clarification_needed field",
            ))
            continue
        authored = item.get("authored", True)
        if type(authored) is not bool:
            failures.append(_issue(
                "invalid_inputs",
                f"clarification_needed[{index}] authored must be a bool",
            ))
            continue
        if not authored:
            continue
        criterion_id = ids[0].strip()
        judgment = item["clarification_needed"]
        if criterion_id in judgments and judgments[criterion_id] != judgment:
            failures.append(_issue(
                "invalid_inputs",
                f"authored labels disagree on {criterion_id}",
            ))
            continue
        judgments[criterion_id] = judgment
    if failures:
        return None, failures, []
    needed = [key for key, value in judgments.items() if value]
    gaps = _outside_labels(needed, criteria)
    if criteria is not None:
        missing = [row["id"] for row in criteria if row["id"] not in judgments]
        if missing:
            gaps.append(_issue(
                "missing_authored_labels",
                "criteria lack an authored clarification-needed judgment: " + ", ".join(missing),
            ))
    return needed, [], gaps


def _outside_labels(needed, criteria):
    if criteria is None:
        return []
    known = {row["id"] for row in criteria}
    outside = [item for item in needed if item not in known]
    if not outside:
        return []
    return [_issue(
        "label_outside_pair",
        "authored labels name criteria absent from the selected pair; "
        "those criteria were not synthesized: " + ", ".join(outside),
    )]


def _id_list(raw, label):
    if isinstance(raw, (str, bytes)) or not isinstance(raw, (list, tuple)):
        return None, [_issue("invalid_inputs", f"{label} must be a list of ids")]
    ids = []
    seen = set()
    for index, item in enumerate(raw):
        if isinstance(item, dict):
            found = [item[key] for key in _ID_KEYS if key in item and item[key] is not None]
            if len(found) != 1:
                return None, [_issue("invalid_inputs", f"{label}[{index}] needs one criterion id")]
            item = found[0]
        if not isinstance(item, str) or not item.strip():
            return None, [_issue("invalid_inputs", f"{label}[{index}] must be a nonempty string id")]
        text = item.strip()
        if text not in seen:
            seen.add(text)
            ids.append(text)
    return ids, []
