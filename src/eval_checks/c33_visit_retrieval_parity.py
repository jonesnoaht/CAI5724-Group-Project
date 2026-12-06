"""Concept 33: visit scope-and-retrieve parity with notebook evaluation.

Compare a supplied Streamlit visit scope-and-retrieve receipt with a supplied
notebook evaluation receipt for the same synthetic inputs. The metric counts
discrepant calls. One call is one unit. Field detail covers the input receipt,
scope, result limit, identities, order, and scores. Score comparison uses the
declared absolute tolerance.

A mock ranker result stays separately labeled and is not the visit. Two aliases
of one record, or two copies that lack visit provenance, are a gap. They are
not a zero discrepancy. This module does not scan a store, call a model, or
write a file at import or during evaluation.

Input schema
------------
``inputs`` is a mapping.

- ``tolerance``: optional nonnegative finite number. Absent means ``1e-10``.
  A bool is invalid. Recorded before any comparison.
- One call, or ``calls``: a list of calls. An empty list has denominator zero
  and status ``undefined``. ``calls`` is exclusive of a top-level ``visit``.
- Each call, or the top-level mapping, carries ``visit`` and ``notebook``
  (``evaluation`` is accepted as the notebook key).
- ``mock_trial_ranker``: optional separately labeled result. It is never
  substituted for ``visit`` and never added to the discrepancy count.

A visit receipt needs:

- ``provenance.source`` ``streamlit_visit``
- ``provenance.operations`` including
  ``src.eligibility_store.scope_stored_trials`` and
  ``src.eligibility_store.retrieve_for_profile``
- ``provenance.store_identity``: a supplied identity. This module does not
  resolve it.
- ``input_receipt`` with the synthetic profile and radius actually used
- ``scope.within_nct_ids`` (a set; order is not a discrepancy)
- ``result_limit``: the visit path does not pass ``limit`` into retrieval.
  The effective limit is ``rank_ids_within_scope``'s default, 5. A receipt
  that agrees with the notebook on a different limit is still a discrepancy
  against that visit configuration.
- ``results``: ordered ``nct_id`` and finite ``score`` records

A notebook receipt needs ``provenance.source`` ``notebook_evaluation`` and
the same operation names when it reused the visit path. A notebook source of
``mock_trial_ranker`` is a counted discrepancy, not a visit.

Output fields
-------------
``concept_id`` (``c33``), ``status`` (``ok``, ``gap``, ``undefined``, or
``failed``), ``metric``, ``parameters``, ``provenance``, ``gaps``.

``metric["value"]`` is the number of calls with at least one field
discrepancy. ``numerator`` is that count. ``denominator`` is the number of
compared calls. ``discrepancies`` holds per-call field detail.
``field_discrepancy_count`` sums fields and is not the unit.

Status is ``ok`` only when every compared call matches. A positive count is
``failed``; the count is kept. Missing visit provenance, a mock result in the
visit slot, or an aliased stub is ``gap``. A mathematically empty call list
is ``undefined``. A malformed payload, a duplicate identity, or a nonfinite
score is ``failed`` and is not scored as a pass.

Bounded example
---------------
>>> evaluate({
...     "visit": {
...         "provenance": {
...             "source": "streamlit_visit",
...             "operations": [
...                 "src.eligibility_store.scope_stored_trials",
...                 "src.eligibility_store.retrieve_for_profile",
...             ],
...             "store_identity": "example-store",
...         },
...         "input_receipt": {"profile_id": "SYN-1", "radius_miles": 100},
...         "scope": {"within_nct_ids": ["NCT00000001"]},
...         "result_limit": 5,
...         "results": [{"nct_id": "NCT00000001", "score": 0.5}],
...     },
...     "notebook": {
...         "provenance": {
...             "source": "notebook_evaluation",
...             "operations": [
...                 "src.eligibility_store.scope_stored_trials",
...                 "src.eligibility_store.retrieve_for_profile",
...             ],
...             "store_identity": "example-store",
...         },
...         "input_receipt": {"profile_id": "SYN-1", "radius_miles": 100},
...         "scope": {"within_nct_ids": ["NCT00000001"]},
...         "result_limit": 5,
...         "results": [{"nct_id": "NCT00000001", "score": 0.5}],
...     },
... })["metric"]["value"]
0

Necessary references
--------------------
The Streamlit visit call in ``streamlit_app._render_matching_body``:
``scope_stored_trials(profile, radius_miles, patient_coords)`` then
``retrieve_for_profile(profile, allowed_nct_ids=allowed)``. The notebook
must supply its own evaluation receipt for those same synthetic inputs.
Store identity and scores are supplied by the caller. This module does not
load them.

Costly-operation guard
----------------------
Import does not scan the filesystem, call a model, or write a file.
``evaluate`` does not invoke supplied callables, embed, rank, or read a
database. A missing visit receipt returns the interface request below and
stops.
"""

from __future__ import annotations

from math import isfinite

CONCEPT_ID = "c33"
METRIC_NAME = "visit_retrieval_discrepancy_count"
DEFAULT_TOLERANCE = 1e-10
VISIT_EFFECTIVE_RESULT_LIMIT = 5
VISIT_SOURCE = "streamlit_visit"
NOTEBOOK_SOURCE = "notebook_evaluation"
MOCK_SOURCE = "mock_trial_ranker"
VISIT_OPERATIONS = (
    "src.eligibility_store.scope_stored_trials",
    "src.eligibility_store.retrieve_for_profile",
)
INTERFACE_REQUEST = (
    "Supply the Streamlit visit scope-and-retrieve receipt: "
    "src.eligibility_store.scope_stored_trials(profile, radius_miles, patient_coords) "
    "then src.eligibility_store.retrieve_for_profile(profile, allowed_nct_ids=allowed) "
    "as called from streamlit_app._render_matching_body. "
    "Record input receipt, scope within identities, result limit "
    "(visit does not pass limit; rank_ids_within_scope default is 5), "
    "ordered nct_id and score results, store identity, and provenance "
    "source streamlit_visit. Do not substitute a mock ranker result."
)
_RECEIPT_KEYS = (
    "profile_id",
    "radius_miles",
    "diagnosis",
    "location_city",
    "location_state",
    "allowed_nct_ids",
)
_SET_RECEIPT_KEYS = frozenset({"allowed_nct_ids"})
_SCOPE_KEYS = ("within_nct_ids", "within", "in_scope_ids", "allowed_nct_ids")
_ID_KEYS = ("nct_id", "trial_id", "id")
_SCORE_KEYS = ("score", "similarity")


def evaluate(inputs):
    """Return the concept-33 parity record for supplied visit and notebook receipts.

    See the module docstring for the input schema. Supplied callables are not
    invoked. Inputs are not mutated.
    """
    provenance = _provenance()
    parameters = _parameters(DEFAULT_TOLERANCE)
    _label_mock(inputs, provenance)
    if not isinstance(inputs, dict):
        return _finish(
            "failed",
            _metric(defined=False),
            parameters,
            provenance,
            [_issue("invalid_inputs", "inputs must be a mapping")],
        )

    tolerance, tolerance_issue = _tolerance(inputs)
    parameters = _parameters(tolerance if tolerance_issue is None else DEFAULT_TOLERANCE)
    if tolerance_issue is not None:
        return _finish("failed", _metric(defined=False), parameters, provenance, [tolerance_issue])
    parameters = _parameters(tolerance)

    if "calls" in inputs and ("visit" in inputs or "notebook" in inputs or "evaluation" in inputs):
        return _finish(
            "failed",
            _metric(defined=False),
            parameters,
            provenance,
            [_issue("invalid_inputs", "calls is exclusive of a top-level visit receipt")],
        )

    if "calls" in inputs:
        calls = inputs["calls"]
        if not isinstance(calls, list):
            return _finish(
                "failed",
                _metric(defined=False),
                parameters,
                provenance,
                [_issue("invalid_inputs", "calls must be a list")],
            )
        if len(calls) == 0:
            return _finish(
                "undefined",
                _metric(defined=False, denominator=0),
                parameters,
                provenance,
                [],
            )
        parsed = calls
    elif "visit" in inputs or "notebook" in inputs or "evaluation" in inputs:
        parsed = [inputs]
    else:
        return _finish(
            "gap",
            _metric(defined=False),
            parameters,
            provenance,
            [_issue("missing_visit_provenance", INTERFACE_REQUEST)],
        )

    gaps = []
    discrepancies = []
    compared = 0
    for index, call in enumerate(parsed):
        if not isinstance(call, dict):
            return _finish(
                "failed",
                _metric(defined=False),
                parameters,
                provenance,
                [_issue("invalid_inputs", "each call must be a mapping", call_index=index)],
            )
        outcome = _compare_call(call, index, tolerance)
        if outcome["kind"] == "failed":
            return _finish("failed", _metric(defined=False), parameters, provenance, outcome["gaps"])
        if outcome["kind"] == "gap":
            gaps.extend(outcome["gaps"])
            continue
        compared += 1
        if outcome["discrepancy"] is not None:
            discrepancies.append(outcome["discrepancy"])

    if gaps:
        return _finish("gap", _metric(defined=False), parameters, provenance, gaps)

    numerator = len(discrepancies)
    field_count = sum(len(row["fields"]) for row in discrepancies)
    return _finish(
        "ok" if numerator == 0 else "failed",
        _metric(
            defined=True,
            value=numerator,
            numerator=numerator,
            denominator=compared,
            discrepancies=discrepancies,
            field_discrepancy_count=field_count,
        ),
        parameters,
        provenance,
        [],
    )


def _parameters(tolerance):
    return {
        "tolerance": tolerance,
        "unit": "call",
        "visit_effective_result_limit": VISIT_EFFECTIVE_RESULT_LIMIT,
        "compared_fields": [
            "input_receipt",
            "scope",
            "result_limit",
            "visit_effective_result_limit",
            "identities",
            "order",
            "scores",
            "operations",
            "store_identity",
        ],
        "score_comparison": "absolute difference against the declared tolerance",
        "mock_not_treated_as_visit": True,
        "visit_operations": list(VISIT_OPERATIONS),
    }


def _provenance():
    return {
        "concept": "c33_visit_retrieval_parity",
        "import_time_scans": 0,
        "file_writes": 0,
        "model_calls": 0,
        "store_opened": False,
        "callables_invoked": 0,
        "mock_trial_ranker_treated_as_visit": False,
        "stub_alias_accepted_as_pass": False,
        "results_source": "supplied_receipts",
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
    discrepancies=None,
    field_discrepancy_count=None,
):
    return {
        "name": METRIC_NAME,
        "defined": defined,
        "value": value,
        "numerator": numerator,
        "denominator": denominator,
        "unit": "call",
        "discrepancies": [] if discrepancies is None else discrepancies,
        "field_discrepancy_count": 0 if field_discrepancy_count is None else field_discrepancy_count,
    }


def _issue(code, detail, **extra):
    item = {"code": code, "detail": detail}
    item.update(extra)
    return item


def _label_mock(inputs, provenance):
    found = _find_mock(inputs)
    labeled = {
        "present": found is not None,
        "labeled_separately": True,
        "treated_as_visit": False,
        "compared_as_visit": False,
        "source": None,
        "result_count": None,
    }
    if found is not None:
        labeled["source"] = _source(found) or MOCK_SOURCE
        labeled["result_count"] = _result_count(found)
    provenance["mock_trial_ranker"] = labeled


def _find_mock(inputs):
    if not isinstance(inputs, dict):
        return None
    explicit = inputs.get("mock_trial_ranker")
    if isinstance(explicit, dict):
        return explicit
    for key in ("visit", "notebook", "evaluation"):
        side = inputs.get(key)
        if _source(side) == MOCK_SOURCE:
            return side
    calls = inputs.get("calls")
    if not isinstance(calls, list):
        return None
    for call in calls:
        if not isinstance(call, dict):
            continue
        nested = call.get("mock_trial_ranker")
        if isinstance(nested, dict):
            return nested
        for key in ("visit", "notebook", "evaluation"):
            if _source(call.get(key)) == MOCK_SOURCE:
                return call[key]
    return None


def _result_count(side):
    if not isinstance(side, dict) or "results" not in side:
        return None
    results = side["results"]
    if isinstance(results, list):
        return len(results)
    return None


def _source(side):
    if not isinstance(side, dict):
        return None
    provenance = side.get("provenance")
    if isinstance(provenance, dict) and isinstance(provenance.get("source"), str):
        return provenance["source"]
    source = side.get("source")
    if isinstance(source, str):
        return source
    return None


def _tolerance(inputs):
    if "tolerance" not in inputs:
        return DEFAULT_TOLERANCE, None
    value = inputs["tolerance"]
    if type(value) is bool or not isinstance(value, (int, float)) or not isfinite(value) or value < 0:
        return None, _issue("invalid_inputs", "tolerance must be a nonnegative finite number")
    return value, None


def _compare_call(call, index, tolerance):
    visit = call.get("visit")
    notebook = call.get("notebook", call.get("evaluation"))
    if "visit" in call and "notebook" in call and call["visit"] is call["notebook"]:
        return {"kind": "gap", "gaps": [_issue("stub_alias", "visit and notebook are one object; not a parity result", call_index=index)]}
    if visit is not None and notebook is not None and visit is notebook:
        return {"kind": "gap", "gaps": [_issue("stub_alias", "visit and notebook are one object; not a parity result", call_index=index)]}
    mock_object = call.get("mock_trial_ranker")
    if isinstance(visit, dict) and (visit is mock_object or _source(visit) == MOCK_SOURCE):
        return {
            "kind": "gap",
            "gaps": [
                _issue(
                    "mock_trial_ranker_is_not_the_visit",
                    "a mock ranker result is labeled separately and is not the visit",
                    call_index=index,
                ),
                _issue("missing_visit_provenance", INTERFACE_REQUEST, call_index=index),
            ],
        }
    if not isinstance(visit, dict) or not _visit_provenance_ok(visit):
        return {
            "kind": "gap",
            "gaps": [_issue("missing_visit_provenance", INTERFACE_REQUEST, call_index=index)],
        }
    if not isinstance(notebook, dict):
        return {
            "kind": "gap",
            "gaps": [_issue("missing_notebook_evaluation", INTERFACE_REQUEST, call_index=index)],
        }
    notebook_source = _source(notebook)
    if notebook_source == VISIT_SOURCE:
        return {
            "kind": "gap",
            "gaps": [
                _issue(
                    "notebook_not_an_evaluation",
                    "the notebook slot repeats the visit label; that is not an independent evaluation",
                    call_index=index,
                )
            ],
        }
    if notebook_source != NOTEBOOK_SOURCE and notebook_source != MOCK_SOURCE:
        return {
            "kind": "gap",
            "gaps": [
                _issue(
                    "missing_notebook_evaluation",
                    "notebook provenance source must be notebook_evaluation",
                    call_index=index,
                )
            ],
        }

    prepared, prepare_gaps, prepare_failed = _prepare_sides(visit, notebook, index)
    if prepare_failed:
        return {"kind": "failed", "gaps": prepare_failed}
    if prepare_gaps:
        return {"kind": "gap", "gaps": prepare_gaps}

    fields = []
    detail = {}
    _diff_receipt(prepared, fields, detail)
    _diff_scope(prepared, fields, detail)
    _diff_limit(prepared, fields, detail)
    _diff_identities(prepared, fields, detail, tolerance)
    _diff_operations(visit, notebook, fields, detail)
    _diff_store(visit, notebook, fields, detail)
    if not fields:
        return {"kind": "compared", "discrepancy": None, "gaps": []}
    return {
        "kind": "compared",
        "discrepancy": {
            "call_id": call.get("call_id", index),
            "call_index": index,
            "fields": fields,
            "detail": detail,
        },
        "gaps": [],
    }


def _visit_provenance_ok(visit):
    provenance = visit.get("provenance")
    if not isinstance(provenance, dict):
        return False
    if provenance.get("source") != VISIT_SOURCE:
        return False
    operations = provenance.get("operations")
    if not isinstance(operations, (list, tuple)):
        return False
    if any(name not in operations for name in VISIT_OPERATIONS):
        return False
    store_identity = provenance.get("store_identity")
    return isinstance(store_identity, str) and bool(store_identity.strip())


def _prepare_sides(visit, notebook, index):
    gaps = []
    failed = []
    visit_receipt = _receipt(visit)
    notebook_receipt = _receipt(notebook)
    if visit_receipt is None:
        gaps.append(_issue("missing_visit_provenance", INTERFACE_REQUEST, call_index=index, field="input_receipt"))
    elif visit_receipt == "invalid":
        failed.append(_issue("invalid_inputs", "visit input_receipt must be a mapping", call_index=index))
    if notebook_receipt is None and _source(notebook) != MOCK_SOURCE:
        gaps.append(_issue("missing_notebook_evaluation", "notebook input_receipt is absent", call_index=index))
    elif notebook_receipt == "invalid":
        failed.append(_issue("invalid_inputs", "notebook input_receipt must be a mapping", call_index=index))

    visit_scope = _scope_ids(visit)
    notebook_scope = _scope_ids(notebook)
    if visit_scope is None:
        gaps.append(_issue("missing_visit_provenance", INTERFACE_REQUEST, call_index=index, field="scope"))
    elif visit_scope == "invalid":
        failed.append(_issue("invalid_inputs", "visit scope identities are invalid", call_index=index))
    if notebook_scope == "invalid":
        failed.append(_issue("invalid_inputs", "notebook scope identities are invalid", call_index=index))
    if notebook_scope is None and _source(notebook) != MOCK_SOURCE:
        gaps.append(_issue("missing_notebook_evaluation", "notebook scope is absent", call_index=index))

    visit_limit = _limit(visit)
    notebook_limit = _limit(notebook)
    if visit_limit is None:
        gaps.append(_issue("missing_visit_provenance", INTERFACE_REQUEST, call_index=index, field="result_limit"))
    elif visit_limit == "invalid":
        failed.append(_issue("invalid_inputs", "visit result_limit must be a nonnegative int", call_index=index))
    if notebook_limit == "invalid":
        failed.append(_issue("invalid_inputs", "notebook result_limit must be a nonnegative int", call_index=index))
    if notebook_limit is None and _source(notebook) != MOCK_SOURCE:
        gaps.append(_issue("missing_notebook_evaluation", "notebook result_limit is absent", call_index=index))

    visit_results = _results(visit)
    notebook_results = _results(notebook)
    for label, parsed in (("visit", visit_results), ("notebook", notebook_results)):
        if parsed == "invalid":
            failed.append(_issue("invalid_inputs", f"{label} results are invalid", call_index=index))
        elif parsed == "duplicate":
            failed.append(_issue("duplicate_trial_identity", f"{label} repeats a trial identity", call_index=index))
        elif parsed == "nonfinite":
            failed.append(_issue("nonfinite_score", f"{label} score is not finite", call_index=index))
        elif parsed == "missing_score":
            gaps.append(_issue("missing_scores", f"{label} result has no score", call_index=index))
    if visit_results is None:
        gaps.append(_issue("missing_visit_provenance", INTERFACE_REQUEST, call_index=index, field="results"))
    if notebook_results is None and _source(notebook) != MOCK_SOURCE:
        gaps.append(_issue("missing_notebook_evaluation", "notebook results are absent", call_index=index))

    if failed:
        return None, [], failed
    if gaps:
        return None, gaps, []
    if visit_scope is None or visit_results is None or visit_limit is None or visit_receipt is None:
        return None, [_issue("missing_visit_provenance", INTERFACE_REQUEST, call_index=index)], []
    if notebook_results is None:
        notebook_results = []
    if notebook_scope is None:
        notebook_scope = []
    return {
        "visit_receipt": visit_receipt,
        "notebook_receipt": notebook_receipt,
        "visit_scope": visit_scope,
        "notebook_scope": notebook_scope,
        "visit_limit": visit_limit,
        "notebook_limit": notebook_limit,
        "visit_results": visit_results,
        "notebook_results": notebook_results,
    }, [], []


def _receipt(side):
    if "input_receipt" not in side:
        return None
    receipt = side["input_receipt"]
    if not isinstance(receipt, dict):
        return "invalid"
    return receipt


def _scope_ids(side):
    if "scope" not in side:
        return None
    scope = side["scope"]
    if isinstance(scope, list):
        return _id_list(scope)
    if not isinstance(scope, dict):
        return "invalid"
    for key in _SCOPE_KEYS:
        if key in scope:
            return _id_list(scope[key])
    return None


def _id_list(raw):
    if not isinstance(raw, (list, tuple)):
        return "invalid"
    found = []
    for item in raw:
        identity = _identity(item)
        if identity is None:
            return "invalid"
        found.append(identity)
    return found


def _identity(item):
    if isinstance(item, str):
        text = item.strip()
        return text or None
    if isinstance(item, dict):
        for key in _ID_KEYS:
            if key in item and isinstance(item[key], str) and item[key].strip():
                return item[key].strip()
        return None
    if isinstance(item, (list, tuple)) and item:
        return _identity(item[0])
    return None


def _limit(side):
    if "result_limit" not in side:
        return None
    value = side["result_limit"]
    if type(value) is not int or value < 0:
        return "invalid"
    return value


def _results(side):
    if "results" not in side:
        return None
    raw = side["results"]
    if not isinstance(raw, list):
        return "invalid"
    parsed = []
    seen = set()
    for item in raw:
        if isinstance(item, str):
            identity = item.strip()
            score = None
        elif isinstance(item, dict):
            identity = None
            for key in _ID_KEYS:
                if isinstance(item.get(key), str) and item[key].strip():
                    identity = item[key].strip()
                    break
            score = _score(item)
            if score == "missing":
                return "missing_score"
            if score == "invalid":
                return "invalid"
            if score == "nonfinite":
                return "nonfinite"
        else:
            return "invalid"
        if not identity:
            return "invalid"
        if identity in seen:
            return "duplicate"
        seen.add(identity)
        parsed.append({"nct_id": identity, "score": score})
    return parsed


def _score(item):
    present = [key for key in _SCORE_KEYS if key in item]
    if not present:
        return "missing"
    value = item[present[0]]
    if type(value) is bool or not isinstance(value, (int, float)):
        return "invalid"
    if not isfinite(value):
        return "nonfinite"
    return value


def _diff_receipt(prepared, fields, detail):
    visit = prepared["visit_receipt"]
    notebook = prepared["notebook_receipt"]
    if notebook is None:
        fields.append("input_receipt")
        detail["input_receipt"] = {"changed_keys": ["missing_notebook_receipt"]}
        return
    changed = []
    visit_values = {}
    notebook_values = {}
    keys = list(_RECEIPT_KEYS)
    for key in visit:
        if key not in keys:
            keys.append(key)
    for key in notebook:
        if key not in keys:
            keys.append(key)
    for key in keys:
        in_visit = key in visit
        in_notebook = key in notebook
        if not in_visit and not in_notebook:
            continue
        if in_visit != in_notebook or not _receipt_equal(key, visit.get(key), notebook.get(key)):
            changed.append(key)
            if in_visit:
                visit_values[key] = _public_value(key, visit.get(key))
            if in_notebook:
                notebook_values[key] = _public_value(key, notebook.get(key))
    if changed:
        fields.append("input_receipt")
        detail["input_receipt"] = {
            "changed_keys": changed,
            "visit": visit_values,
            "notebook": notebook_values,
        }


def _receipt_equal(key, left, right):
    if key in _SET_RECEIPT_KEYS:
        left_ids = _id_list(left if isinstance(left, (list, tuple)) else [])
        right_ids = _id_list(right if isinstance(right, (list, tuple)) else [])
        if left_ids == "invalid" or right_ids == "invalid":
            return left == right
        return set(left_ids) == set(right_ids)
    return left == right


def _public_value(key, value):
    if key in _SET_RECEIPT_KEYS and isinstance(value, (list, tuple)):
        return list(value)
    return value


def _diff_scope(prepared, fields, detail):
    visit = list(prepared["visit_scope"])
    notebook = list(prepared["notebook_scope"])
    if set(visit) == set(notebook):
        return
    fields.append("scope")
    detail["scope"] = {
        "only_visit": sorted(set(visit) - set(notebook)),
        "only_notebook": sorted(set(notebook) - set(visit)),
    }


def _diff_limit(prepared, fields, detail):
    visit_limit = prepared["visit_limit"]
    notebook_limit = prepared["notebook_limit"]
    if notebook_limit is not None and visit_limit != notebook_limit:
        fields.append("result_limit")
        detail["result_limit"] = {"visit": visit_limit, "notebook": notebook_limit}
    if visit_limit != VISIT_EFFECTIVE_RESULT_LIMIT:
        fields.append("visit_effective_result_limit")
        detail["visit_effective_result_limit"] = {
            "visit": visit_limit,
            "expected": VISIT_EFFECTIVE_RESULT_LIMIT,
        }


def _diff_identities(prepared, fields, detail, tolerance):
    visit_ids = [row["nct_id"] for row in prepared["visit_results"]]
    notebook_ids = [row["nct_id"] for row in prepared["notebook_results"]]
    if set(visit_ids) != set(notebook_ids):
        fields.append("identities")
        detail["identities"] = {
            "visit": list(visit_ids),
            "notebook": list(notebook_ids),
            "only_visit": sorted(set(visit_ids) - set(notebook_ids)),
            "only_notebook": sorted(set(notebook_ids) - set(visit_ids)),
        }
    if visit_ids != notebook_ids:
        fields.append("order")
        detail["order"] = {"visit": list(visit_ids), "notebook": list(notebook_ids)}
    shared = [nct_id for nct_id in visit_ids if nct_id in set(notebook_ids)]
    visit_scores = {row["nct_id"]: row["score"] for row in prepared["visit_results"]}
    notebook_scores = {row["nct_id"]: row["score"] for row in prepared["notebook_results"]}
    score_rows = []
    for nct_id in shared:
        left = visit_scores[nct_id]
        right = notebook_scores[nct_id]
        if left is None or right is None:
            score_rows.append({
                "nct_id": nct_id,
                "visit": left,
                "notebook": right,
                "absolute_difference": None,
            })
            continue
        difference = abs(right - left)
        if difference > tolerance:
            score_rows.append({
                "nct_id": nct_id,
                "visit": left,
                "notebook": right,
                "absolute_difference": difference,
            })
    if score_rows:
        fields.append("scores")
        detail["scores"] = score_rows


def _diff_operations(visit, notebook, fields, detail):
    visit_ops = _operations(visit)
    notebook_ops = _operations(notebook)
    notebook_source = _source(notebook)
    same = visit_ops is not None and notebook_ops is not None and set(visit_ops) == set(notebook_ops)
    if notebook_source == MOCK_SOURCE or not same:
        fields.append("operations")
        detail["operations"] = {
            "visit": list(visit_ops or []),
            "notebook": list(notebook_ops or []),
            "notebook_source": notebook_source,
        }


def _operations(side):
    provenance = side.get("provenance")
    if not isinstance(provenance, dict):
        return None
    operations = provenance.get("operations")
    if not isinstance(operations, (list, tuple)):
        return None
    return [item for item in operations if isinstance(item, str)]


def _diff_store(visit, notebook, fields, detail):
    visit_store = _store_identity(visit)
    notebook_store = _store_identity(notebook)
    if visit_store is None or notebook_store is None:
        return
    if visit_store != notebook_store:
        fields.append("store_identity")
        detail["store_identity"] = {"visit": visit_store, "notebook": notebook_store}


def _store_identity(side):
    provenance = side.get("provenance")
    if not isinstance(provenance, dict):
        return None
    store_identity = provenance.get("store_identity")
    if isinstance(store_identity, str) and store_identity.strip():
        return store_identity.strip()
    return None
