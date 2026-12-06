"""Concept 26: empirical coverage of retained review-set states.

Map each displayed flag to the states it still retains:

- ``met`` retains ``{met}``
- ``not_met`` retains ``{not_met}``
- ``uncertain`` retains ``{met, not_met}``

Uncertain flags stay uncertain. They are not collapsed to a binary label and
they are not dropped. Independently authored references are binary
(``met`` or ``not_met``). A criterion is covered when that reference is a
member of the retained set.

The metric reports the coverage numerator, the denominator, and the
per-criterion set size. A missing reference is a gap, not a guessed label.
A supplied empty review set has denominator 0 and is undefined, not zero.

Importing this module does not scan the filesystem, call a model, or write
a file. ``evaluate`` reads only the supplied fixture.
"""

from __future__ import annotations

CONCEPT_ID = "c26"
METRIC_NAME = "empirical_review_set_coverage"

_DISPLAYED_KEYS = ("displayed_flags", "displayed", "flags")
_REFERENCE_KEYS = ("references", "authored_references", "binary_references")
_COMBINED_KEYS = ("criteria", "items", "review_items")
_ID_KEYS = ("criterion_id", "id", "criterion")
_FLAG_KEYS = ("flag", "status", "displayed_flag", "displayed")
_REFERENCE_VALUE_KEYS = ("reference", "label", "binary", "independent")
_BINARY = ("met", "not_met")
_RETAINED = {
    "met": ("met",),
    "not_met": ("not_met",),
    "uncertain": ("met", "not_met"),
}


def evaluate(inputs):
    """Return the concept-26 review-set coverage result for a fixture.

    ``inputs`` is a mapping. Supply either:

    - ``displayed_flags`` (aliases ``displayed``, ``flags``) and
      ``references`` (aliases ``authored_references``, ``binary_references``),
      paired by criterion id; or
    - ``criteria`` (aliases ``items``, ``review_items``), each row carrying
      a displayed flag and its independently authored binary reference.

    Status is ``ok`` when every displayed flag has a binary reference and
    the denominator is positive, ``undefined`` when that supplied denominator
    is zero, ``gap`` when a reference or displayed flag is missing, and
    ``failed`` when the payload is malformed. A coverage below 1 is still
    ``ok``: this check measures the set, it does not apply a threshold.
    """
    if not isinstance(inputs, dict):
        return _finish(
            "failed",
            [],
            [_gap("invalid_inputs", "inputs must be a mapping of displayed flags and binary references")],
        )

    combined = [key for key in _COMBINED_KEYS if key in inputs]
    separate = [key for key in _DISPLAYED_KEYS + _REFERENCE_KEYS if key in inputs]
    if combined and separate:
        return _finish(
            "failed",
            [],
            [_gap(
                "invalid_inputs",
                "supply criteria or separate displayed flags and references, not both",
            )],
        )
    if combined:
        return _evaluate_combined(inputs[combined[0]])
    if separate:
        return _evaluate_separate(inputs)
    return _finish(
        "gap",
        [],
        [
            _gap("missing_displayed_flags", "displayed flags were not supplied"),
            _gap(
                "missing_authored_references",
                "independently authored binary references were not supplied",
            ),
        ],
    )


def _evaluate_combined(raw):
    if raw is None:
        return _finish(
            "gap",
            [],
            [
                _gap("missing_displayed_flags", "displayed flags were not supplied"),
                _gap(
                    "missing_authored_references",
                    "independently authored binary references were not supplied",
                ),
            ],
        )
    if isinstance(raw, (str, bytes)) or not isinstance(raw, (list, tuple)):
        return _finish("failed", [], [_gap("invalid_inputs", "criteria must be a list")])
    if len(raw) == 0:
        return _finish("undefined", [], [])

    failures = []
    gaps = []
    rows = []
    seen = set()
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            failures.append(_gap("invalid_inputs", f"criterion {index} must be a mapping"))
            continue
        criterion_id, id_gap = _extract_id(item, index)
        if id_gap:
            failures.append(id_gap)
            continue
        if criterion_id in seen:
            failures.append(_gap(
                "duplicate_criterion_id",
                f"displayed flag id {criterion_id} is duplicated",
                criterion_id,
            ))
        seen.add(criterion_id)
        raw_flag, flag_present, flag_gap = _extract_field(item, _FLAG_KEYS, index, "flag")
        raw_reference, reference_present, reference_gap = _extract_field(
            item, _REFERENCE_VALUE_KEYS, index, "reference"
        )
        if flag_gap:
            failures.append(flag_gap)
        if reference_gap:
            failures.append(reference_gap)
        if not flag_present:
            failures.append(_gap(
                "invalid_flag",
                f"criterion {criterion_id} has no displayed flag",
                criterion_id,
            ))
        row, flag_valid, reference_valid, reference_missing = _row(
            criterion_id,
            raw_flag,
            raw_reference,
            flag_present and reference_present,
        )
        if flag_present and not flag_valid:
            failures.append(_gap(
                "invalid_flag",
                f"displayed flag for {criterion_id} is not met, not_met, or uncertain",
                criterion_id,
            ))
        if not reference_present or reference_missing:
            gaps.append(_gap(
                "missing_authored_reference",
                f"displayed flag {criterion_id} has no independently authored binary reference",
                criterion_id,
            ))
        elif not reference_valid:
            failures.append(_gap(
                "invalid_reference",
                f"reference for {criterion_id} is not a binary met or not_met label",
                criterion_id,
            ))
        rows.append(row)
    return _decide(rows, failures, gaps)


def _evaluate_separate(inputs):
    displayed_key = next((key for key in _DISPLAYED_KEYS if key in inputs), None)
    reference_key = next((key for key in _REFERENCE_KEYS if key in inputs), None)
    failures = []
    gaps = []

    displayed_missing = displayed_key is None or inputs.get(displayed_key) is None
    references_missing = reference_key is None or inputs.get(reference_key) is None
    if displayed_missing:
        gaps.append(_gap("missing_displayed_flags", "displayed flags were not supplied"))
    if references_missing:
        gaps.append(_gap(
            "missing_authored_references",
            "independently authored binary references were not supplied",
        ))

    displayed_rows = []
    displayed_ids = []
    if not displayed_missing:
        displayed_rows, displayed_ids, parse_failures = _parse_displayed(inputs[displayed_key])
        failures.extend(parse_failures)

    ref_map = {}
    ref_order = []
    if not references_missing:
        ref_map, ref_order, parse_failures = _parse_references(inputs[reference_key])
        failures.extend(parse_failures)

    if displayed_missing or references_missing:
        rows = []
        for criterion_id, raw_flag in displayed_rows:
            row, _flag_valid, _reference_valid, _missing = _row(
                criterion_id, raw_flag, None, False
            )
            rows.append(row)
        return _decide(rows, failures, gaps)

    if not displayed_ids and not ref_order and not failures:
        return _finish("undefined", [], [])

    rows = []
    seen_displayed = set(displayed_ids)
    for criterion_id, raw_flag in displayed_rows:
        ref = ref_map.get(criterion_id)
        reference_present = ref is not None and ref["present"]
        raw_reference = None if ref is None else ref["raw"]
        row, flag_valid, reference_valid, reference_missing = _row(
            criterion_id,
            raw_flag,
            raw_reference,
            reference_present,
        )
        if not flag_valid:
            failures.append(_gap(
                "invalid_flag",
                f"displayed flag for {criterion_id} is not met, not_met, or uncertain",
                criterion_id,
            ))
        if not reference_present or reference_missing:
            gaps.append(_gap(
                "missing_authored_reference",
                f"displayed flag {criterion_id} has no independently authored binary reference",
                criterion_id,
            ))
        elif not reference_valid:
            failures.append(_gap(
                "invalid_reference",
                f"reference for {criterion_id} is not a binary met or not_met label",
                criterion_id,
            ))
        rows.append(row)

    for criterion_id in ref_order:
        if criterion_id not in seen_displayed:
            gaps.append(_gap(
                "missing_displayed_flag",
                f"authored reference {criterion_id} has no displayed flag",
                criterion_id,
            ))
    return _decide(rows, failures, gaps)


def _parse_displayed(raw):
    entries, errors = _entries(raw, "displayed flags")
    if errors:
        return [], [], errors
    rows = []
    ids = []
    failures = []
    seen = set()
    for index, key, item in entries:
        criterion_id, raw_flag, entry_failures = _displayed_entry(index, key, item)
        failures.extend(entry_failures)
        if criterion_id is None:
            continue
        if criterion_id in seen:
            failures.append(_gap(
                "duplicate_criterion_id",
                f"displayed flag id {criterion_id} is duplicated",
                criterion_id,
            ))
        seen.add(criterion_id)
        rows.append((criterion_id, raw_flag))
        ids.append(criterion_id)
    return rows, ids, failures


def _parse_references(raw):
    entries, errors = _entries(raw, "references")
    if errors:
        return {}, [], errors
    ref_map = {}
    order = []
    failures = []
    for index, key, item in entries:
        criterion_id, raw_reference, present, entry_failures = _reference_entry(index, key, item)
        failures.extend(entry_failures)
        if criterion_id is None:
            continue
        if criterion_id in ref_map:
            failures.append(_gap(
                "duplicate_criterion_id",
                f"reference id {criterion_id} is duplicated",
                criterion_id,
            ))
        ref_map[criterion_id] = {"raw": raw_reference, "present": present}
        order.append(criterion_id)
    return ref_map, order, failures


def _entries(raw, kind):
    if isinstance(raw, dict):
        return [(index, key, value) for index, (key, value) in enumerate(raw.items())], []
    if isinstance(raw, (list, tuple)) and not isinstance(raw, (str, bytes)):
        return [(index, index, item) for index, item in enumerate(raw)], []
    return [], [_gap("invalid_inputs", f"{kind} must be a list or id mapping")]


def _displayed_entry(index, key, item):
    failures = []
    if isinstance(item, dict):
        criterion_id, id_gap = _extract_id(item, key if isinstance(key, str) else index)
        if id_gap:
            failures.append(id_gap)
            return None, None, failures
        raw_flag, present, flag_gap = _extract_field(item, _FLAG_KEYS, index, "flag")
        if flag_gap:
            failures.append(flag_gap)
        if not present:
            failures.append(_gap(
                "invalid_flag",
                f"criterion {criterion_id} has no displayed flag",
                criterion_id,
            ))
            return criterion_id, None, failures
        return criterion_id, raw_flag, failures
    if isinstance(key, str):
        criterion_id = key.strip()
        if not criterion_id:
            failures.append(_gap("invalid_inputs", f"displayed flag {index} has a blank id"))
            return None, None, failures
        return criterion_id, item, failures
    failures.append(_gap("invalid_inputs", f"displayed flag {index} must be a mapping"))
    return None, None, failures


def _reference_entry(index, key, item):
    failures = []
    if isinstance(item, dict):
        criterion_id, id_gap = _extract_id(item, key if isinstance(key, str) else index)
        if id_gap:
            failures.append(id_gap)
            return None, None, False, failures
        raw_reference, present, reference_gap = _extract_field(
            item, _REFERENCE_VALUE_KEYS, index, "reference"
        )
        if reference_gap:
            failures.append(reference_gap)
        return criterion_id, raw_reference, present and raw_reference is not None, failures
    if isinstance(key, str):
        criterion_id = key.strip()
        if not criterion_id:
            failures.append(_gap("invalid_inputs", f"reference {index} has a blank id"))
            return None, None, False, failures
        return criterion_id, item, item is not None, failures
    failures.append(_gap("invalid_inputs", f"reference {index} must be a mapping"))
    return None, None, False, failures


def _extract_id(item, fallback):
    found = []
    for key in _ID_KEYS:
        if key in item and item[key] is not None:
            found.append(item[key])
    if not found and isinstance(fallback, str):
        found.append(fallback)
    if not found:
        return None, _gap("invalid_inputs", "a criterion id is required; none was synthesized")
    if any(type(value) is not str for value in found):
        return None, _gap("invalid_inputs", "criterion id must be a string")
    stripped = [value.strip() for value in found]
    if any(not value for value in stripped):
        return None, _gap("invalid_inputs", "criterion id is blank")
    if len(set(stripped)) != 1:
        return None, _gap("invalid_inputs", "criterion id fields disagree")
    return stripped[0], None


def _extract_field(item, keys, index, role):
    found = [(key, item[key]) for key in keys if key in item]
    if not found:
        return None, False, None
    values = [value for _key, value in found]
    canons = [_canon_token(value) for value in values]
    if len(set(canons)) > 1 or (len(values) > 1 and len({repr(value) for value in values}) > 1 and None in canons):
        return values[0], True, _gap(
            "invalid_inputs",
            f"criterion {index} has conflicting {role} fields",
        )
    return values[0], True, None


def _canon_token(value):
    if type(value) is bool or not isinstance(value, str):
        return None
    text = "_".join(value.strip().lower().replace("-", " ").split())
    if text in _RETAINED:
        return text
    return None


def _row(criterion_id, raw_flag, raw_reference, reference_present):
    flag = _canon_token(raw_flag)
    if flag is None:
        displayed = raw_flag
        retained = None
        set_size = None
    else:
        displayed = flag
        retained = list(_RETAINED[flag])
        set_size = len(retained)
    reference_missing = not reference_present or raw_reference is None
    if reference_missing:
        return {
            "criterion_id": criterion_id,
            "displayed_flag": displayed,
            "retained_states": retained,
            "set_size": set_size,
            "reference": None,
            "covered": None,
        }, flag is not None, False, True
    reference_token = _canon_token(raw_reference)
    if reference_token in _BINARY:
        covered = None if flag is None else reference_token in _RETAINED[flag]
        return {
            "criterion_id": criterion_id,
            "displayed_flag": displayed,
            "retained_states": retained,
            "set_size": set_size,
            "reference": reference_token,
            "covered": covered,
        }, flag is not None, True, False
    return {
        "criterion_id": criterion_id,
        "displayed_flag": displayed,
        "retained_states": retained,
        "set_size": set_size,
        "reference": raw_reference,
        "covered": None,
    }, flag is not None, False, False


def _decide(rows, failures, gaps):
    if failures:
        return _finish("failed", rows, failures + gaps)
    if gaps:
        return _finish("gap", rows, gaps)
    if not rows:
        return _finish("undefined", [], [])
    numerator = sum(1 for row in rows if row["covered"])
    return _finish("ok", rows, [], numerator, len(rows))


def _finish(status, per_criterion, gaps, numerator=None, denominator=None):
    if status == "ok":
        covered = 0 if numerator is None else numerator
        paired = 0 if denominator is None else denominator
        fraction = f"{covered}/{paired}"
        defined = True
        coverage = None if paired == 0 else covered / paired
    elif status == "undefined":
        numerator = 0
        denominator = 0
        fraction = "undefined"
        defined = False
        coverage = None
    else:
        numerator = None
        denominator = None
        fraction = None
        defined = False
        coverage = None
    return {
        "concept_id": CONCEPT_ID,
        "status": status,
        "metric": {
            "name": METRIC_NAME,
            "numerator": numerator,
            "denominator": denominator,
            "coverage": coverage,
            "fraction": fraction,
            "defined": defined,
            "set_sizes": [row["set_size"] for row in per_criterion],
            "per_criterion": per_criterion,
        },
        "parameters": _parameters(),
        "provenance": _provenance(),
        "gaps": list(gaps),
    }


def _parameters():
    return {
        "concept_number": 26,
        "flag_to_retained_states": {
            "met": ["met"],
            "not_met": ["not_met"],
            "uncertain": ["met", "not_met"],
        },
        "uncertain_preserved": True,
        "reference_domain": ["met", "not_met"],
        "zero_denominator": "undefined",
        "missing_reference": "gap",
        "no_coverage_threshold": True,
        "recorded_before_scoring": True,
        "coverage_definition": (
            "numerator counts paired criteria whose authored binary reference "
            "is in the retained set; denominator is that paired count"
        ),
    }


def _provenance():
    return {
        "concept": "c26_review_set_coverage",
        "source": "supplied_fixtures",
        "references": "independently_authored_binary",
        "live_store": "not_accessed",
        "model_calls": 0,
        "file_writes": 0,
        "import_time_scans": 0,
        "mutates_inputs": False,
        "uncertain_flags_preserved": True,
        "references_invented": False,
        "method": (
            "Map displayed flags to retained states: met to {met}, not_met to "
            "{not_met}, uncertain to {met, not_met}. Keep uncertain flags. "
            "Empirical coverage is the fraction of paired criteria whose "
            "independently authored binary reference is in that set."
        ),
    }


def _gap(code, detail, criterion_id=None):
    gap = {"code": code, "detail": detail}
    if criterion_id is not None:
        gap["criterion_id"] = criterion_id
    return gap
