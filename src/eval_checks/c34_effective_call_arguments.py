"""DOCUMENTED saved-store retrieval signatures are recorded in this module.

Concept 34 counts evaluated retrieval calls whose effective result limit or
scope differs from independently recorded intended arguments. Bound defaults
and wrapper overrides are part of the effective call. A missing call capture,
or intended arguments that are not an independent record, is a gap. It is not
an equality built from one record.

Input schema
------------
``inputs`` is a mapping. It is not mutated. Prespecified comparison policy is
recorded before any call is scored.

- ``intended_arguments`` (aliases ``intended``,
  ``intended_retrieval_arguments``): an independent record of the arguments
  the evaluation meant to use. A mapping with ``calls``, or a list of calls.
  ``independent`` false, ``derived_from`` naming the call capture, the same
  object as the capture, or a source that is the capture itself is not
  independent.
- ``call_capture`` (aliases ``evaluated_calls``, ``effective_calls``,
  ``actual_calls``): the evaluated calls actually observed. A mapping with
  ``calls``, or a list of calls. Each call names ``function`` and the
  arguments that were passed under ``explicit``.
- A call may name ``wrapper`` with ``function`` and ``result_limit``. That
  override is the effective result limit.
- ``adapters``: optional mapping of function identity to a callable. Only
  ``inspect.signature`` is read. The callable is not invoked.
- ``profile_id`` and ``snapshot_id`` are copied into provenance when present.

An intended call records ``result_limit`` (``None`` means no limit) and
``scope`` (an id sequence, ``None`` for unrestricted, or a mapping with
``allowed_nct_ids``, ``in_scope_ids``, or ``radius_miles``). Omitted capture
arguments are filled from the function signature, including a default of
``None``. ``eligibility_store.retrieve_for_profile`` has signature default
``limit=24`` and ``allowed_nct_ids=None``. Its body does not use ``limit``;
the effective result limit is the inner ``rank_ids_within_scope`` call at 5.
``rank_ids_within_scope`` binds omitted ``limit`` to 5.
``scope_stored_trials`` has no default for ``radius_miles``; an omitted
radius leaves effective scope unavailable.

Output fields
-------------
``concept_id`` (``c34``), ``status`` (``ok``, ``gap``, ``undefined``, or
``failed``), ``metric``, ``parameters``, ``provenance``, ``gaps``.

``metric["name"]`` is ``differing_effective_argument_count``. The value is
the number of compared calls whose effective result limit or scope differs.
``numerator`` is that count and ``denominator`` is the number of compared
calls. Each compared call lists function identity and the intended and
effective limit and scope. A difference is a measured count, not a pass and
not a failure. An empty independent capture of zero calls has denominator 0
and is ``undefined``. Missing capture, missing independent intended
arguments, or unavailable effective scope is a gap. A non-mapping input is
``failed``.

Bounded example
---------------
>>> evaluate({
...     "intended_arguments": {
...         "independent": True,
...         "source": "visit_settings",
...         "record_id": "intended",
...         "calls": [{
...             "call_id": "rank",
...             "function": "eligibility_store.rank_ids_within_scope",
...             "result_limit": 5,
...             "scope": ["NCT00000001"],
...         }],
...     },
...     "call_capture": {
...         "source": "evaluated_calls",
...         "record_id": "capture",
...         "calls": [{
...             "call_id": "rank",
...             "function": "eligibility_store.rank_ids_within_scope",
...             "explicit": {"limit": 5, "in_scope_ids": ["NCT00000001"]},
...         }],
...     },
... })["status"]
'ok'

Necessary references
--------------------
Independently recorded intended result limit and scope, plus a separate
capture of the evaluated call's function and explicit arguments. The
DOCUMENTED signatures below are the inspected saved-store retrieval
interface. They are not a live store read.

Costly-operation guard
----------------------
Import does not scan a store, call a model, or write a file. ``evaluate``
does not invoke adapters, import the store, or score by copying one record
onto both sides.
"""

from __future__ import annotations

import inspect

CONCEPT_ID = "c34"
METRIC_NAME = "differing_effective_argument_count"

_INTENDED_KEYS = (
    "intended_arguments",
    "intended",
    "intended_retrieval_arguments",
)
_CAPTURE_KEYS = (
    "call_capture",
    "evaluated_calls",
    "effective_calls",
    "actual_calls",
)
_CAPTURE_SOURCES = {
    "call_capture",
    "evaluated_calls",
    "effective_calls",
    "actual_calls",
    "same_record",
    "effective",
    "capture",
}
_LIMIT_NAMES = ("limit", "result_limit", "page_size", "pageSize")
_SCOPE_NAMES = ("allowed_nct_ids", "in_scope_ids", "nct_ids", "radius_miles", "scope")

# Inspected from eligibility_store.py. retrieve_for_profile's limit parameter
# is unused; rank_ids_within_scope is called with limit=5.
DOCUMENTED_SIGNATURES = {
    "eligibility_store.scope_stored_trials": {
        "function": "scope_stored_trials",
        "parameters": [
            {"name": "profile", "has_default": False},
            {"name": "radius_miles", "has_default": False},
            {"name": "patient_coords", "has_default": False},
        ],
        "result_limit_parameter": None,
        "scope_parameter": "radius_miles",
        "signature_default_result_limit": None,
        "documented_wrapper_result_limit": None,
        "effective_result_limit": None,
        "scope_note": "Diagnosis match and an open U.S. site inside radius_miles. No default.",
    },
    "eligibility_store.retrieve_for_profile": {
        "function": "retrieve_for_profile",
        "parameters": [
            {"name": "profile", "has_default": False},
            {"name": "limit", "has_default": True, "default": 24},
            {"name": "allowed_nct_ids", "has_default": True, "default": None},
        ],
        "result_limit_parameter": "limit",
        "scope_parameter": "allowed_nct_ids",
        "signature_default_result_limit": 24,
        "documented_wrapper_result_limit": 5,
        "effective_result_limit": 5,
        "scope_note": "Default None loads every stored statement, not the visit scope.",
    },
    "eligibility_store.rank_ids_within_scope": {
        "function": "rank_ids_within_scope",
        "parameters": [
            {"name": "similarity_order", "has_default": False},
            {"name": "in_scope_ids", "has_default": False},
            {"name": "limit", "has_default": True, "default": 5},
        ],
        "result_limit_parameter": "limit",
        "scope_parameter": "in_scope_ids",
        "signature_default_result_limit": 5,
        "documented_wrapper_result_limit": None,
        "effective_result_limit": 5,
        "scope_note": "in_scope_ids has no default.",
    },
}

DOCUMENTED_RETRIEVE_SIGNATURE_LIMIT_DEFAULT = 24
DOCUMENTED_RETRIEVE_EFFECTIVE_RESULT_LIMIT = 5


def evaluate(inputs):
    """Count calls whose effective limit or scope differs from intended arguments."""

    parameters = _parameters()
    provenance = _provenance()
    if not isinstance(inputs, dict):
        return _finish(
            "failed",
            _metric(defined=False),
            parameters,
            provenance,
            [_issue("invalid_inputs", "inputs must be a mapping")],
        )

    provenance["profile_id"] = _text_id(inputs.get("profile_id") or inputs.get("source_profile_id"))
    provenance["snapshot_id"] = _text_id(inputs.get("snapshot_id"))
    adapters = inputs.get("adapters")
    if adapters is not None and not isinstance(adapters, dict):
        return _finish(
            "failed",
            _metric(defined=False),
            parameters,
            provenance,
            [_issue("invalid_inputs", "adapters must be a mapping")],
        )

    intended, intended_key = _present(inputs, _INTENDED_KEYS)
    capture, capture_key = _present(inputs, _CAPTURE_KEYS)
    if intended is None or capture is None:
        gaps = []
        one_record = intended is None and capture is None and "calls" in inputs
        if one_record:
            provenance["equality_from_one_record"] = True
            gaps.append(_issue(
                "equality_from_one_record",
                "intended arguments and the call capture are one record",
                needed="a separate intended_arguments record and a separate call_capture",
            ))
        if intended is None:
            gaps.append(_issue(
                "missing_independent_intended_arguments",
                "independently recorded intended retrieval arguments are absent",
                needed="intended_arguments recorded separately from the call capture",
            ))
        if capture is None:
            gaps.append(_issue(
                "missing_call_capture",
                "actual evaluated-call capture is absent",
                needed="call_capture of the evaluated retrieval calls",
            ))
        return _finish("gap", _metric(defined=False), parameters, provenance, gaps)

    if not _independent(intended, capture):
        provenance["equality_from_one_record"] = True
        provenance["intended_source"] = _source(intended)
        provenance["capture_source"] = _source(capture)
        return _finish(
            "gap",
            _metric(defined=False),
            parameters,
            provenance,
            [_issue(
                "equality_from_one_record",
                "intended arguments are not independent of the call capture",
                needed="intended arguments recorded independently of the evaluated calls",
            )],
        )

    provenance["intended_source"] = _source(intended)
    provenance["capture_source"] = _source(capture)
    provenance["intended_key"] = intended_key
    provenance["capture_key"] = capture_key

    intended_calls, intended_error = _calls(intended, "intended arguments")
    if intended_error is not None:
        return _finish("failed", _metric(defined=False), parameters, provenance, [intended_error])
    captured_calls, capture_error = _calls(capture, "call capture")
    if capture_error is not None:
        return _finish("failed", _metric(defined=False), parameters, provenance, [capture_error])

    if not intended_calls and not captured_calls:
        return _finish(
            "undefined",
            _metric(defined=False, denominator=0),
            parameters,
            provenance,
            [],
        )
    if not captured_calls:
        return _finish(
            "gap",
            _metric(defined=False),
            parameters,
            provenance,
            [_issue(
                "missing_call_capture",
                "intended calls have no evaluated-call capture",
                needed="call_capture containing the evaluated calls",
            )],
        )
    if not intended_calls:
        return _finish(
            "gap",
            _metric(defined=False),
            parameters,
            provenance,
            [_issue(
                "missing_independent_intended_arguments",
                "captured calls have no independent intended arguments",
                needed="intended arguments for each evaluated call",
            )],
        )

    pairs, pair_gaps = _pair(intended_calls, captured_calls)
    if pair_gaps:
        return _finish("gap", _metric(defined=False), parameters, provenance, pair_gaps)

    rows = []
    gaps = []
    used_adapter = False
    for index, (intended_call, captured_call) in enumerate(pairs):
        if not isinstance(intended_call, dict) or not isinstance(captured_call, dict):
            return _finish(
                "failed",
                _metric(defined=False),
                parameters,
                provenance,
                [_issue("invalid_inputs", "each call must be a mapping", call_index=index)],
            )
        row, row_gaps, adapter_used = _compare_call(
            intended_call,
            captured_call,
            index,
            adapters or {},
        )
        used_adapter = used_adapter or adapter_used
        if row_gaps:
            gaps.extend(row_gaps)
        if row is not None:
            rows.append(row)
    if used_adapter:
        provenance["signatures_source"] = "supplied_adapter"
    if gaps:
        return _finish("gap", _metric(defined=False, calls=rows), parameters, provenance, gaps)

    differing = [row for row in rows if row["differs"]]
    return _finish(
        "ok",
        _metric(
            defined=True,
            value=len(differing),
            numerator=len(differing),
            denominator=len(rows),
            calls=rows,
        ),
        parameters,
        provenance,
        [],
    )


def _parameters():
    return {
        "compared_fields": ["result_limit", "scope"],
        "difference_unit": "evaluated_call",
        "bound_defaults_applied": True,
        "wrapper_overrides_applied": True,
        "missing_capture_is_gap": True,
        "missing_independent_intended_is_gap": True,
        "same_record_is_not_equality": True,
        "unavailable_effective_scope_is_gap": True,
        "documented_retrieve_signature_limit_default": DOCUMENTED_RETRIEVE_SIGNATURE_LIMIT_DEFAULT,
        "documented_retrieve_effective_result_limit": DOCUMENTED_RETRIEVE_EFFECTIVE_RESULT_LIMIT,
        "documented_signatures": DOCUMENTED_SIGNATURES,
        "visit_retrieval": {
            "scope_function": "eligibility_store.scope_stored_trials",
            "retrieve_function": "eligibility_store.retrieve_for_profile",
            "retrieve_explicit": ["profile", "allowed_nct_ids"],
            "retrieve_omitted": ["limit"],
            "signature_limit_default": DOCUMENTED_RETRIEVE_SIGNATURE_LIMIT_DEFAULT,
            "effective_result_limit": DOCUMENTED_RETRIEVE_EFFECTIVE_RESULT_LIMIT,
            "effective_limit_source": "inner rank_ids_within_scope limit=5; the limit parameter is unused",
            "scope": "allowed_nct_ids from scope_stored_trials within the diagnosis and radius set",
        },
    }


def _provenance():
    return {
        "concept": "c34_effective_call_arguments",
        "import_time_scans": 0,
        "file_writes": 0,
        "model_calls": 0,
        "adapters_invoked": False,
        "signatures_source": "documented_saved_store",
        "equality_from_one_record": False,
        "profile_id": None,
        "snapshot_id": None,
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


def _metric(defined, value=None, numerator=None, denominator=None, calls=None):
    return {
        "name": METRIC_NAME,
        "defined": defined,
        "value": value,
        "numerator": numerator,
        "denominator": denominator,
        "calls": [] if calls is None else calls,
    }


def _issue(code, detail, **extra):
    item = {"code": code, "detail": detail}
    item.update(extra)
    return item


def _text_id(value):
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _present(inputs, keys):
    found = None
    found_key = None
    for key in keys:
        if key not in inputs or inputs[key] is None:
            continue
        if found is not None and found is not inputs[key]:
            return _CONTRADICTION, key
        found = inputs[key]
        found_key = key
    return found, found_key


class _Sentinel:
    def __init__(self, name):
        self.name = name

    def __repr__(self):
        return self.name


_CONTRADICTION = _Sentinel("contradiction")
_MISSING = _Sentinel("missing")
_INVALID = _Sentinel("invalid")
_UNAVAILABLE = _Sentinel("unavailable")


def _source(record):
    if isinstance(record, dict):
        source = record.get("source")
        if isinstance(source, str):
            return source
    return None


def _independent(intended, capture):
    if intended is capture:
        return False
    if not isinstance(intended, dict):
        return isinstance(intended, list) and intended is not capture
    if intended.get("independent") is False:
        return False
    derived = intended.get("derived_from")
    if isinstance(derived, str) and derived.strip().lower() in _CAPTURE_SOURCES:
        return False
    source = intended.get("source")
    if isinstance(source, str) and source.strip().lower() in _CAPTURE_SOURCES:
        return False
    if isinstance(capture, dict):
        if intended.get("calls") is capture.get("calls") and intended.get("calls") is not None:
            return False
        intended_id = intended.get("record_id")
        capture_id = capture.get("record_id")
        if intended_id is not None and intended_id == capture_id:
            return False
    return True


def _calls(record, label):
    if isinstance(record, list):
        calls = record
    elif isinstance(record, dict):
        if "calls" not in record:
            return None, _issue("invalid_inputs", f"{label} have no calls list")
        calls = record["calls"]
    else:
        return None, _issue("invalid_inputs", f"{label} must be a mapping or a list")
    if calls is _CONTRADICTION:
        return None, _issue("invalid_inputs", f"{label} are contradictory")
    if not isinstance(calls, list):
        return None, _issue("invalid_inputs", f"{label} calls must be a list")
    return calls, None


def _pair(intended_calls, captured_calls):
    intended_ids = [_call_id(call) for call in intended_calls]
    capture_ids = [_call_id(call) for call in captured_calls]
    if all(item is not None for item in intended_ids) and all(item is not None for item in capture_ids):
        capture_by_id = {}
        for call in captured_calls:
            capture_by_id.setdefault(_call_id(call), call)
        pairs = []
        gaps = []
        seen = set()
        for call in intended_calls:
            call_id = _call_id(call)
            if call_id not in capture_by_id:
                gaps.append(_issue(
                    "missing_call_capture",
                    "intended call has no captured call",
                    call_id=call_id,
                    needed="a captured call with this call_id",
                ))
                continue
            pairs.append((call, capture_by_id[call_id]))
            seen.add(call_id)
        for call_id in capture_ids:
            if call_id not in seen and call_id not in {item["call_id"] for item in gaps}:
                gaps.append(_issue(
                    "missing_independent_intended_arguments",
                    "captured call has no independent intended arguments",
                    call_id=call_id,
                    needed="intended arguments recorded for this call_id",
                ))
        return pairs, gaps
    if len(intended_calls) != len(captured_calls):
        return [], [_issue(
            "missing_call_capture",
            "intended and captured calls cannot be paired",
            needed="call_id on each intended call and each captured call",
        )]
    return list(zip(intended_calls, captured_calls)), []


def _call_id(call):
    if not isinstance(call, dict):
        return None
    for key in ("call_id", "id"):
        value = call.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _compare_call(intended_call, captured_call, index, adapters):
    function = captured_call.get("function") or intended_call.get("function")
    if not isinstance(function, str) or not function.strip():
        return None, [_issue(
            "missing_function_identity",
            "captured call has no function identity",
            call_index=index,
            needed="function identity of the evaluated call",
        )], False
    function = function.strip()
    call_id = _call_id(captured_call) or _call_id(intended_call) or str(index)
    explicit, explicit_error = _explicit(captured_call)
    if explicit_error is not None:
        explicit_error["call_id"] = call_id
        return None, [explicit_error], False
    wrapper, wrapper_error = _wrapper(captured_call)
    if wrapper_error is not None:
        wrapper_error["call_id"] = call_id
        return None, [wrapper_error], False

    signature, adapter_used, signature_error = _signature(function, adapters)
    if signature_error is not None:
        signature_error["call_id"] = call_id
        signature_error["function"] = function
        return None, [signature_error], adapter_used

    intended_limit, limit_error = _intended_limit(intended_call)
    if limit_error is not None:
        limit_error["call_id"] = call_id
        return None, [limit_error], adapter_used
    intended_scope, scope_error = _intended_scope(intended_call)
    if scope_error is not None:
        scope_error["call_id"] = call_id
        return None, [scope_error], adapter_used
    if intended_limit is _MISSING and intended_scope is _MISSING:
        return None, [_issue(
            "missing_independent_intended_arguments",
            "intended call records neither result limit nor scope",
            call_id=call_id,
            function=function,
            needed="intended result_limit or scope for this call",
        )], adapter_used

    effective_limit, limit_source, explicit_limit, limit_gap = _effective_limit(
        function, explicit, wrapper, signature
    )
    effective_scope, scope_source, scope_gap = _effective_scope(
        function, explicit, wrapper, signature
    )
    gaps = []
    if intended_limit is not _MISSING and limit_gap is not None:
        limit_gap["call_id"] = call_id
        limit_gap["function"] = function
        gaps.append(limit_gap)
    if intended_scope is not _MISSING and scope_gap is not None:
        scope_gap["call_id"] = call_id
        scope_gap["function"] = function
        gaps.append(scope_gap)
    if gaps:
        return None, gaps, adapter_used

    limit_differs = False
    scope_differs = False
    if intended_limit is not _MISSING:
        limit_differs = intended_limit != effective_limit
    if intended_scope is not _MISSING:
        scope_differs = _canonical_scope(intended_scope) != _canonical_scope(effective_scope)
    row = {
        "call_id": call_id,
        "function": function,
        "intended_function": intended_call.get("function") if isinstance(intended_call.get("function"), str) else function,
        "intended_result_limit": None if intended_limit is _MISSING else intended_limit,
        "effective_result_limit": effective_limit,
        "explicit_result_limit": explicit_limit,
        "result_limit_source": limit_source,
        "result_limit_differs": limit_differs,
        "signature_default_result_limit": _signature_limit_default(signature),
        "intended_scope": _json_scope(intended_scope) if intended_scope is not _MISSING else None,
        "effective_scope": _json_scope(effective_scope),
        "scope_source": scope_source,
        "scope_differs": scope_differs,
        "differs": limit_differs or scope_differs,
    }
    if wrapper is not None and isinstance(wrapper.get("function"), str):
        row["wrapper_function"] = wrapper["function"]
    return row, [], adapter_used


def _explicit(call):
    if "explicit" in call:
        explicit = call["explicit"]
    elif "explicit_arguments" in call:
        explicit = call["explicit_arguments"]
    elif "arguments" in call:
        explicit = call["arguments"]
    else:
        explicit = {}
    if explicit is None:
        return {}, None
    if not isinstance(explicit, dict):
        return None, _issue("invalid_inputs", "explicit call arguments must be a mapping")
    return explicit, None


def _wrapper(call):
    if "wrapper" not in call and "wrapper_override" not in call:
        return None, None
    wrapper = call["wrapper"] if "wrapper" in call else call["wrapper_override"]
    if wrapper is None:
        return None, None
    if not isinstance(wrapper, dict):
        return None, _issue("invalid_inputs", "wrapper override must be a mapping")
    return wrapper, None


def _signature(function, adapters):
    adapter = None
    if isinstance(adapters, dict):
        adapter = adapters.get(function)
        if adapter is None:
            short = function.rsplit(".", 1)[-1]
            adapter = adapters.get(short)
    if adapter is not None:
        if not callable(adapter):
            return None, False, _issue("invalid_inputs", "adapter must be callable")
        try:
            signature = _signature_from_callable(adapter)
        except (TypeError, ValueError):
            return None, True, _issue(
                "unavailable_effective_scope",
                "adapter signature could not be read",
                needed="a callable whose signature can be inspected",
            )
        signature["from_adapter"] = True
        return signature, True, None
    documented = _documented(function)
    if documented is None:
        return {"parameters": [], "from_adapter": False}, False, None
    return documented, False, None


def _signature_from_callable(fn):
    inspected = inspect.signature(fn)
    parameters = []
    for name, param in inspected.parameters.items():
        if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
            continue
        item = {
            "name": name,
            "has_default": param.default is not inspect.Parameter.empty,
        }
        if item["has_default"]:
            item["default"] = param.default
        parameters.append(item)
    return {"parameters": parameters}


def _documented(function):
    if function in DOCUMENTED_SIGNATURES:
        return DOCUMENTED_SIGNATURES[function]
    short = function.rsplit(".", 1)[-1]
    for key, spec in DOCUMENTED_SIGNATURES.items():
        if key.rsplit(".", 1)[-1] == short:
            return spec
    return None


def _intended_limit(call):
    has_result = "result_limit" in call
    has_limit = "limit" in call
    if has_result and has_limit and call["result_limit"] != call["limit"]:
        return None, _issue("invalid_inputs", "intended result_limit and limit disagree")
    if not has_result and not has_limit:
        return _MISSING, None
    value = call["result_limit"] if has_result else call["limit"]
    parsed = _parse_limit(value)
    if parsed is _INVALID:
        return None, _issue("invalid_inputs", "intended result limit must be an int or null")
    return parsed, None


def _intended_scope(call):
    present = [key for key in ("scope", "allowed_nct_ids", "in_scope_ids", "radius_miles") if key in call]
    if not present:
        return _MISSING, None
    if "scope" in present:
        return call["scope"], None
    if present == ["radius_miles"]:
        return {"radius_miles": call["radius_miles"]}, None
    if "allowed_nct_ids" in present:
        return call["allowed_nct_ids"], None
    return call["in_scope_ids"], None


def _parse_limit(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        return _INVALID
    return value


def _effective_limit(function, explicit, wrapper, signature):
    explicit_limit = _MISSING
    for name in _LIMIT_NAMES:
        if name in explicit:
            parsed = _parse_limit(explicit[name])
            if parsed is _INVALID:
                return None, None, None, _issue("invalid_inputs", "explicit result limit must be an int or null")
            explicit_limit = parsed
            break
    explicit_value = None if explicit_limit is _MISSING else explicit_limit
    if isinstance(wrapper, dict) and "result_limit" in wrapper:
        parsed = _parse_limit(wrapper["result_limit"])
        if parsed is _INVALID:
            return None, None, explicit_value, _issue("invalid_inputs", "wrapper result limit must be an int or null")
        return parsed, "wrapper", explicit_value, None
    if _is_retrieve(function) and not _wrapper_uses_outer_limit(wrapper):
        return (
            DOCUMENTED_RETRIEVE_EFFECTIVE_RESULT_LIMIT,
            "documented_wrapper",
            explicit_value,
            None,
        )
    if explicit_limit is not _MISSING:
        return explicit_limit, "explicit", explicit_value, None
    default = _parameter_default(signature, _LIMIT_NAMES)
    if default is not _UNAVAILABLE:
        parsed = _parse_limit(default)
        if parsed is _INVALID:
            return None, None, explicit_value, _issue(
                "unavailable_effective_result_limit",
                "bound default result limit is not an int",
                needed="a result-limit default that is an int or null",
            )
        return parsed, "bound_default", explicit_value, None
    if _is_scope_function(function):
        return None, "documented_no_limit", explicit_value, None
    return None, None, explicit_value, _issue(
        "unavailable_effective_result_limit",
        "effective result limit could not be bound",
        needed="an explicit result limit, a signature default, or a wrapper override",
    )


def _effective_scope(function, explicit, wrapper, signature):
    if isinstance(wrapper, dict):
        wrapper_scope = _scope_from_mapping(wrapper)
        if wrapper_scope is not _MISSING:
            return wrapper_scope, "wrapper", None
    scope_name = signature.get("scope_parameter")
    names = (scope_name,) + _SCOPE_NAMES if isinstance(scope_name, str) else _SCOPE_NAMES
    for name in names:
        if name and name in explicit:
            return explicit[name], "explicit", None
    default = _parameter_default(signature, names)
    if default is not _UNAVAILABLE:
        return default, "bound_default", None
    return None, None, _issue(
        "unavailable_effective_scope",
        "effective scope could not be bound",
        needed="explicit scope arguments or a signature default for the scope parameter",
    )


def _wrapper_uses_outer_limit(wrapper):
    return isinstance(wrapper, dict) and wrapper.get("uses_outer_result_limit") is True


def _is_retrieve(function):
    return function == "retrieve_for_profile" or function.endswith(".retrieve_for_profile")


def _is_scope_function(function):
    return function == "scope_stored_trials" or function.endswith(".scope_stored_trials")


def _parameter_default(signature, names):
    parameters = signature.get("parameters") or []
    by_name = {item["name"]: item for item in parameters if isinstance(item, dict) and "name" in item}
    for name in names:
        if not name or name not in by_name:
            continue
        item = by_name[name]
        if item.get("has_default"):
            return item.get("default")
        return _UNAVAILABLE
    return _UNAVAILABLE


def _signature_limit_default(signature):
    default = _parameter_default(signature, _LIMIT_NAMES)
    if default is _UNAVAILABLE:
        return None
    parsed = _parse_limit(default)
    if parsed is _INVALID:
        return None
    return parsed


def _scope_from_mapping(mapping):
    for name in _SCOPE_NAMES:
        if name in mapping:
            return mapping[name]
    return _MISSING


def _canonical_scope(value):
    if value is None:
        return ("unrestricted",)
    if isinstance(value, (list, tuple, set, frozenset)):
        return ("ids", tuple(sorted(str(item) for item in value)))
    if isinstance(value, dict):
        if value.get("kind") == "unrestricted":
            return ("unrestricted",)
        ids_key = next((key for key in ("allowed_nct_ids", "in_scope_ids", "nct_ids", "ids") if key in value), None)
        radius = value["radius_miles"] if "radius_miles" in value else value.get("radius")
        if ids_key is None and radius is not None:
            return ("radius", radius)
        if ids_key is not None and value[ids_key] is None and radius is None:
            return ("unrestricted",)
        if ids_key is not None and radius is None:
            return ("ids", tuple(sorted(str(item) for item in value[ids_key])))
        parts = []
        if ids_key is not None:
            ids = value[ids_key]
            parts.append(("ids", None if ids is None else tuple(sorted(str(item) for item in ids))))
        if radius is not None:
            parts.append(("radius", radius))
        return tuple(parts) if parts else ("empty",)
    return ("raw", str(value))


def _json_scope(value):
    kind = _canonical_scope(value)
    if kind == ("unrestricted",):
        return {"kind": "unrestricted"}
    if kind[0] == "ids":
        return {"kind": "ids", "ids": list(kind[1])}
    if kind[0] == "radius":
        return {"kind": "radius", "radius_miles": kind[1]}
    if kind[0] == "raw":
        return {"kind": "raw", "value": kind[1]}
    payload = {"kind": "mapping"}
    for key, item in kind:
        if key == "ids":
            payload["ids"] = None if item is None else list(item)
        elif key == "radius":
            payload["radius_miles"] = item
    return payload
