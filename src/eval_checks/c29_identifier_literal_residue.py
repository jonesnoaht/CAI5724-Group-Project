"""Concept 29: declared fictional identifier literals remaining in an extract.

The check scans one supplied discussion extract for a declared list of
fictional identifier literals. It reports the exact tested list, the
comparison rules, the number of distinct tested literals remaining, and the
occurrence count of each tested literal.

This is the narrow literal scan taught as a masking check: it detects only
the declared exact strings. A count of zero is not proof of general
de-identification.

Input schema
------------
``inputs`` is a mapping. Prespecified fields are read before the extract is
scanned. The mapping is not mutated.

Required to form a measurement:

- ``declared_literals``: ordered sequence of exact fictional identifier
  strings. Aliases: ``identifier_literals``,
  ``fictional_identifier_literals``, ``literals``. A missing value is a gap.
  An empty sequence, or a sequence whose every item is blank, has denominator
  0 and is undefined. A string, an unordered set, or a non-string item cannot
  be compared as an exact literal and fails the check.
- ``discussion_extract``: the local proposed selected-trial discussion text.
  Aliases: ``proposed_extract``, ``extract``. A mapping is accepted only
  through its ``text`` field, or ``preview`` when ``text`` is absent. Other
  mapping fields are not scanned. An empty string is a supplied extract.
- ``profile_id``: synthetic source-profile identity. Alias:
  ``source_profile_id``. A blank value is missing.
- ``selected_trial_id``: saved selected-trial identity. Alias: ``trial_id``.
  A blank value is missing.

Recorded when supplied, and not required to scan:

- ``extract_id``: caller identity of the extract. A mapping extract may carry
  the same field. The text digest is always recorded when text is supplied.
- ``snapshot_id``: saved-store snapshot identity supplied as context.
- ``ranker_identity``: current ranker identity supplied as context. This
  module does not call it.

Output fields
-------------
``concept_id`` (``c29``), ``status`` (``ok``, ``gap``, ``undefined``, or
``failed``), ``metric``, ``parameters``, ``provenance``, and ``gaps``.

``metric`` carries ``numerator`` (distinct tested literals remaining),
``denominator`` (distinct tested literals), ``remaining``,
``occurrence_counts``, and ``tested_literals``.

``status`` is ``gap`` when the declared list, extract, profile, or selected
trial is missing. A missing declared list is never reported as a clean scan.
``status`` is ``undefined`` when the denominator is 0. ``status`` is
``failed`` when one or more tested literals remain, or when the supplied
values cannot be compared under the declared rules. ``status`` is ``ok`` only
when a non-empty tested list was scanned and none of those literals remain.
That ``ok`` still carries the limitation in ``comparison_rules``.

Bounded example::

    evaluate({
        "profile_id": "CTH-fixture-29",
        "selected_trial_id": "NCT00000029",
        "extract_id": "fixture-extract-29",
        "declared_literals": ["NCT00000029", "fixture-token"],
        "discussion_extract": "Discussion for NCT00000029.",
    })

Necessary references
---------------------
The declared literal list must already name the fictional identifiers to
test. This module does not read synthetic profile files, does not open the
live store, and does not invent literals from the extract. Profile, trial,
snapshot, and ranker identities are caller context for the local extract.

Costly-operation guard
----------------------
Importing this module does not scan a store, call a model, or write a file.
``evaluate`` reads only the supplied mapping. It does not import the page
module and does not write the extract.
"""

from __future__ import annotations

import hashlib
from typing import Any, Mapping

CONCEPT_ID = "c29"

COMPARISON_RULES = (
    "Exact case-sensitive substring: a declared literal remains when its exact character sequence occurs in the extract.",
    "Occurrence count is the number of non-overlapping left-to-right matches of that exact sequence.",
    "The tested list keeps the first occurrence of each exact declared literal, in supplied order. Blank literals are excluded and do not enter the denominator.",
    "A shorter declared literal is tested on its own. It also remains when its exact sequence occurs inside a longer token.",
    "Zero remaining is not proof of general de-identification",
    "Unknown identifiers, paraphrases, case changes, and literals absent from the declared list are outside detection coverage.",
)

_DECLARED_KEYS = (
    "declared_literals",
    "identifier_literals",
    "fictional_identifier_literals",
    "literals",
)
_EXTRACT_KEYS = ("discussion_extract", "proposed_extract", "extract")
_PROFILE_KEYS = ("profile_id", "source_profile_id")
_TRIAL_KEYS = ("selected_trial_id", "trial_id")
_RESIDUE_GAP = "declared fictional identifier literals remain"
_LIST_TYPE_GAP = "declared literal list must be an ordered sequence of strings"


def evaluate(inputs: Any) -> dict[str, Any]:
    """Return the concept-29 declared-literal residue check."""
    if inputs is None:
        return _result(
            "gap",
            gaps=[
                "missing declared literal list",
                "missing discussion extract",
                "missing profile_id",
                "missing selected_trial_id",
            ],
        )
    if not isinstance(inputs, Mapping):
        return _result("failed", gaps=["inputs must be a mapping"])

    declared_raw, declared_present = _lookup(inputs, _DECLARED_KEYS)
    extract_raw, extract_present = _lookup(inputs, _EXTRACT_KEYS)
    profile = _identity(inputs, _PROFILE_KEYS)
    trial = _identity(inputs, _TRIAL_KEYS)
    extract_id = _identity(inputs, ("extract_id", "discussion_extract_id"))
    snapshot_id = _identity(inputs, ("snapshot_id",))
    ranker_identity = _identity(inputs, ("ranker_identity",))

    gaps: list[str] = []
    if not declared_present:
        gaps.append("missing declared literal list")
    if not extract_present:
        gaps.append("missing discussion extract")
    if profile is None:
        gaps.append("missing profile_id")
    if trial is None:
        gaps.append("missing selected_trial_id")
    if gaps:
        return _result(
            "gap",
            gaps=gaps,
            provenance=_provenance(
                profile=profile,
                trial=trial,
                extract_id=extract_id,
                snapshot_id=snapshot_id,
                ranker_identity=ranker_identity,
            ),
        )

    parsed, parse_gap = _parse_literals(declared_raw)
    if parsed is None:
        return _result(
            "failed",
            gaps=[parse_gap or _LIST_TYPE_GAP],
            provenance=_provenance(
                profile=profile,
                trial=trial,
                extract_id=extract_id,
                snapshot_id=snapshot_id,
                ranker_identity=ranker_identity,
            ),
        )

    text, nested_extract_id, text_problem = _extract_text(extract_raw)
    if text is None:
        extract_status = "gap" if text_problem == "missing" else "failed"
        extract_gap = (
            "missing discussion extract"
            if text_problem == "missing"
            else "discussion extract must be text"
        )
        return _result(
            extract_status,
            gaps=[extract_gap],
            provenance=_provenance(
                profile=profile,
                trial=trial,
                extract_id=extract_id or nested_extract_id,
                snapshot_id=snapshot_id,
                ranker_identity=ranker_identity,
            ),
        )

    tested = parsed["tested"]
    if not tested:
        reason = (
            "empty declared literal list"
            if not parsed["excluded"]
            else "no usable declared literals"
        )
        return _result(
            "undefined",
            numerator=None,
            denominator=0,
            tested_literals=[],
            occurrence_counts={},
            excluded_literals=parsed["excluded"],
            collapsed_duplicates=parsed["collapsed"],
            reason=reason,
            provenance=_provenance(
                profile=profile,
                trial=trial,
                extract_id=extract_id or nested_extract_id,
                snapshot_id=snapshot_id,
                ranker_identity=ranker_identity,
                text=text,
            ),
        )

    counts = {literal: text.count(literal) for literal in tested}
    remaining = [literal for literal in tested if counts[literal] > 0]
    status = "failed" if remaining else "ok"
    residue_gaps = [_RESIDUE_GAP] if remaining else []
    return _result(
        status,
        numerator=len(remaining),
        denominator=len(tested),
        tested_literals=tested,
        occurrence_counts=counts,
        remaining_literals=remaining,
        excluded_literals=parsed["excluded"],
        collapsed_duplicates=parsed["collapsed"],
        gaps=residue_gaps,
        provenance=_provenance(
            profile=profile,
            trial=trial,
            extract_id=extract_id or nested_extract_id,
            snapshot_id=snapshot_id,
            ranker_identity=ranker_identity,
            text=text,
        ),
    )


def _lookup(mapping: Mapping[str, Any], keys: tuple[str, ...]) -> tuple[Any, bool]:
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key], True
    return None, False


def _identity(mapping: Mapping[str, Any], keys: tuple[str, ...]) -> str | None:
    value, present = _lookup(mapping, keys)
    if not present or not isinstance(value, str) or value.strip() == "":
        return None
    return value


def _parse_literals(raw: Any) -> tuple[dict[str, Any] | None, str | None]:
    if isinstance(raw, (str, bytes, bytearray)) or isinstance(raw, (set, frozenset)):
        return None, _LIST_TYPE_GAP
    if not isinstance(raw, (list, tuple)):
        return None, _LIST_TYPE_GAP
    excluded: list[dict[str, Any]] = []
    tested: list[str] = []
    collapsed: list[str] = []
    for index, item in enumerate(raw):
        if not isinstance(item, str):
            return None, _LIST_TYPE_GAP
        if item.strip() == "":
            excluded.append({"index": index, "literal": item})
            continue
        if item in tested:
            collapsed.append(item)
            continue
        tested.append(item)
    return {"tested": tested, "excluded": excluded, "collapsed": collapsed}, None


def _extract_text(raw: Any) -> tuple[str | None, str | None, str | None]:
    if isinstance(raw, str):
        return raw, None, None
    if isinstance(raw, Mapping):
        nested_id = raw.get("extract_id")
        if not isinstance(nested_id, str) or nested_id.strip() == "":
            nested_id = None
        if "text" in raw and raw.get("text") is not None:
            text = raw.get("text")
        elif "preview" in raw and raw.get("preview") is not None:
            text = raw.get("preview")
        else:
            return None, nested_id, "missing"
        if not isinstance(text, str):
            return None, nested_id, "not_text"
        return text, nested_id, None
    return None, None, "not_text"


def _provenance(
    *,
    profile: str | None,
    trial: str | None,
    extract_id: str | None,
    snapshot_id: str | None,
    ranker_identity: str | None,
    text: str | None = None,
) -> dict[str, Any]:
    provenance: dict[str, Any] = {
        "source": "supplied_inputs",
        "live_store": "not_accessed",
        "model_calls": False,
        "file_writes": False,
        "mutates_inputs": False,
        "source_profile_id": profile,
        "selected_trial_id": trial,
        "extract_id": extract_id,
        "snapshot_id": snapshot_id,
        "ranker_identity": ranker_identity,
        "vector_identity": "not_used",
        "model_identity": None,
        "comparison": "exact_substring",
        "detection_scope": "declared_fictional_identifier_literals_only",
        "extract_sha256": None,
        "extract_char_count": None,
    }
    if text is not None:
        provenance["extract_sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
        provenance["extract_char_count"] = len(text)
    return provenance


def _result(
    status: str,
    *,
    gaps: list[str] | None = None,
    numerator: int | None = None,
    denominator: int | None = None,
    tested_literals: list[str] | None = None,
    occurrence_counts: dict[str, int] | None = None,
    remaining_literals: list[str] | None = None,
    excluded_literals: list[dict[str, Any]] | None = None,
    collapsed_duplicates: list[str] | None = None,
    reason: str | None = None,
    provenance: dict[str, Any] | None = None,
) -> dict[str, Any]:
    distinct_remaining = numerator
    parameters: dict[str, Any] = {
        "concept_id": CONCEPT_ID,
        "concept_number": 29,
        "comparison_rules": list(COMPARISON_RULES),
        "comparison": "exact_substring",
        "tested_literals": tested_literals,
        "occurrence_counts": occurrence_counts,
        "distinct_remaining": distinct_remaining,
        "remaining_literals": remaining_literals,
        "excluded_literals": excluded_literals if excluded_literals is not None else [],
        "collapsed_duplicates": collapsed_duplicates if collapsed_duplicates is not None else [],
        "reason": reason,
        "interpretation": (
            "status ok means none of the tested declared literals remained. "
            "It is not a general de-identification result. "
            "status failed with remaining literals is the detectable residue, "
            "not a pass."
        ),
    }
    metric = {
        "name": "distinct_tested_literals_remaining",
        "numerator": numerator,
        "denominator": denominator,
        "remaining": numerator,
        "occurrence_counts": occurrence_counts,
        "tested_literals": tested_literals,
    }
    return {
        "concept_id": CONCEPT_ID,
        "status": status,
        "metric": metric,
        "parameters": parameters,
        "provenance": provenance or _provenance(
            profile=None,
            trial=None,
            extract_id=None,
            snapshot_id=None,
            ranker_identity=None,
        ),
        "gaps": list(gaps or []),
    }
