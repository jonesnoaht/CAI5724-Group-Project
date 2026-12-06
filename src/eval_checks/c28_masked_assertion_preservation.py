"""Concept 28: authored assertions changed by a proposed masking operation.

The check counts protected clinical assertions whose exact span does not
survive in a proposed masked copy of a synthetic note. Negated sentences are
included. A positive count is a completed measurement of change, not a passing
mask and not an eligibility finding.

Input schema
------------
``inputs`` is a mapping. Comparison parameters are fixed before any span is
scored.

Local copies:

- ``original_text``: synthetic-note copy before masking. ``original_note`` is
  an alias. The two must agree when both are supplied.
- ``masked_text``: proposed masked copy. ``masked_note`` and
  ``proposed_masked_text`` are aliases. ``None`` is absent. An empty string is
  a present mask that deleted the note text.

Protected-assertion manifest, one of:

- ``protected_assertions``: a list. Each item is ``{"id", "text"}`` or a bare
  sentence string. Optional ``negation_span`` is the exact negation substring
  to remove when testing a polarity flip. Optional ``evidence_label`` is kept
  unless the call is a fixture.
- ``protected_assertion_manifest``: the same list, or a mapping with
  ``assertions`` (alias ``protected_sentences``) and optional ``id`` /
  ``evidence_label``.

``fixture=True`` or ``test_only=True`` forces every assertion label to
``test-only``, even if a caller also sends ``evidence_label="authored"``.
Fixture assertions are not independently authored clinical references.

Optional provenance fields: ``profile_id`` (alias ``source_profile_id``),
``snapshot_id``, ``note_id``, ``manifest_id``.

``write_store``, ``mutate_profiles``, ``apply_to_store``, ``write_profiles``,
or ``mutate_original_records`` set true is refused. This function does not
write.

Output fields
-------------
``concept_id``, ``status``, ``metric``, ``parameters``, ``provenance``,
``gaps``.

``status`` is ``ok`` when every manifest assertion was in the original copy and
the masked copy was compared. That includes a changed count of zero and a
changed count above zero. ``gap`` means a missing manifest, missing masked
text, missing original text, or a protected sentence that is not in the
original copy. ``undefined`` means the manifest is present and empty, so the
denominator is 0. ``failed`` means an invariant violation: a store-write
request, a malformed manifest, disagreeing aliases, or a mutated input.

``metric`` names ``authored_assertions_changed_by_masking``. ``numerator`` and
``changed_count`` are the number of changed assertions. ``denominator`` is the
number of protected assertions compared. Changed rows identify ``id``,
``change`` (``negation_deleted``, ``omitted``, or ``altered``), ``label``,
``original_evidence``, and ``transformed_evidence``.

Necessary references
--------------------
Protected sentences must already be prespecified. This module does not infer
them from the masked text, the eligibility store, or a ranker. A sentence that
is not in the original local copy is an unattached reference, not a change.

Costly-operation guard
----------------------
Importing this module does not scan a store, call a model, or write a file.
``evaluate`` does not read or write files and does not call a model. A request
to write the store returns ``failed`` without writing.

Bounded example::

    evaluate({
        "profile_id": "CTH-FIXTURE",
        "original_text": "FIXTURE-NAME. No chest pain was reported.",
        "masked_text": "FIXTURE-NAME. Chest pain was reported.",
        "protected_assertions": [{
            "id": "negation",
            "text": "No chest pain was reported.",
            "evidence_label": "test-only",
        }],
        "evidence_label": "test-only",
        "fixture": True,
    })
"""

from __future__ import annotations

import copy
import re
from typing import Any, Mapping

CONCEPT_ID = "c28"
PRESERVATION_COMPARISON = "exact_protected_span_after_whitespace_normalization"
METRIC_NAME = "authored_assertions_changed_by_masking"

# Longest token first. Applied only to prespecified assertion text.
NEGATION_TOKENS = (
    "negative for",
    "absence of",
    "free of",
    "without",
    "denies",
    "denied",
    "never",
    "not",
    "no",
)

_WRITE_FLAGS = (
    "write_store",
    "mutate_profiles",
    "apply_to_store",
    "write_profiles",
    "mutate_original_records",
)
_ORIGINAL_KEYS = ("original_text", "original_note")
_MASKED_KEYS = ("masked_text", "masked_note", "proposed_masked_text")
_MANIFEST_KEYS = (
    "protected_assertion_manifest",
    "protected_assertions",
    "protected_sentences",
    "manifest",
)
_CHANGED = ("negation_deleted", "omitted", "altered")


def evaluate(inputs: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return the concept-28 assertion-change record for ``inputs``."""
    if not isinstance(inputs, Mapping):
        return _result(
            "gap",
            _metric(None, None, None, [], []),
            _parameters("unspecified"),
            _provenance("unspecified", None, None, None, None),
            ["missing_inputs: evaluate expects a mapping of local copies and a protected-assertion manifest"],
        )

    watched = copy.deepcopy(inputs)
    result = _evaluate(inputs)
    if inputs != watched:
        result = dict(result)
        result["status"] = "failed"
        result["gaps"] = list(result["gaps"]) + [
            "inputs_mutated: evaluate must leave the caller's original records unchanged"
        ]
        result["provenance"] = dict(result["provenance"])
        result["provenance"]["file_writes"] = False
    return result


def _evaluate(inputs: Mapping[str, Any]) -> dict[str, Any]:
    label = _evidence_label(inputs, None, None)
    parameters = _parameters(label)
    profile_id = _first(inputs, ("source_profile_id", "profile_id"))
    snapshot_id = inputs.get("snapshot_id")
    note_id = inputs.get("note_id")

    if any(inputs.get(flag) is True for flag in _WRITE_FLAGS):
        provenance = _provenance(label, profile_id, snapshot_id, note_id, None)
        provenance["write_request"] = "refused"
        return _result(
            "failed",
            _metric(None, None, None, [], []),
            parameters,
            provenance,
            [
                "store_write_refused: masking comparison uses local copies and does not write the saved store or profiles"
            ],
        )

    original_state, original = _resolve_text(inputs, _ORIGINAL_KEYS)
    masked_state, masked = _resolve_text(inputs, _MASKED_KEYS)
    manifest_state, manifest_raw, manifest_meta = _resolve_manifest(inputs)

    failures = []
    if original_state == "invalid":
        failures.append("invalid_original_text: original local copy must be a string")
    if masked_state == "invalid":
        failures.append("invalid_masked_text: proposed masked text must be a string")
    if original_state == "disagree":
        failures.append("alias_disagreement: original text aliases disagree")
    if masked_state == "disagree":
        failures.append("alias_disagreement: masked text aliases disagree")
    if manifest_state == "invalid":
        failures.append("invalid_manifest: protected-assertion manifest must be a list or a mapping of assertions")
    if manifest_state == "disagree":
        failures.append("alias_disagreement: protected-assertion manifest aliases disagree")
    if failures:
        return _result(
            "failed",
            _metric(None, None, None, [], []),
            parameters,
            _provenance(label, profile_id, snapshot_id, note_id, manifest_meta),
            failures,
        )

    gaps = []
    if manifest_state == "absent":
        gaps.append(
            "missing_manifest: prespecified protected-assertion manifest is absent"
        )
    if masked_state == "absent":
        gaps.append("missing_masked_text: proposed masked text is absent")
    if original_state == "absent":
        gaps.append("missing_original_text: original local note copy is absent")
    if gaps:
        provenance = _provenance(label, profile_id, snapshot_id, note_id, manifest_meta)
        provenance["original_evidence"] = _text_evidence(original, "caller_local_copy")
        provenance["transformed_evidence"] = _text_evidence(masked, "caller_proposed_masked_copy")
        return _result(
            "gap",
            _metric(None, None, None, [], []),
            parameters,
            provenance,
            gaps,
        )

    if manifest_raw == []:
        provenance = _provenance(label, profile_id, snapshot_id, note_id, manifest_meta)
        provenance["original_evidence"] = _text_evidence(original, "caller_local_copy")
        provenance["transformed_evidence"] = _text_evidence(masked, "caller_proposed_masked_copy")
        return _result(
            "undefined",
            _metric(None, 0, None, [], []),
            parameters,
            provenance,
            ["empty_denominator: protected-assertion manifest contains no assertions"],
        )

    parsed, parse_failures = _parse_assertions(manifest_raw, inputs, manifest_meta)
    if parse_failures:
        return _result(
            "failed",
            _metric(None, None, None, [], []),
            parameters,
            _provenance(label, profile_id, snapshot_id, note_id, manifest_meta),
            parse_failures,
        )

    label = _evidence_label(inputs, manifest_meta, None)
    parameters = _parameters(label)
    original_norm = _normalize(original)
    masked_norm = _normalize(masked)
    unattached = [
        row["id"]
        for row in parsed
        if _normalize(row["text"]) not in original_norm
    ]
    provenance = _provenance(label, profile_id, snapshot_id, note_id, manifest_meta)
    provenance["original_evidence"] = _text_evidence(original, "caller_local_copy")
    provenance["transformed_evidence"] = _text_evidence(masked, "caller_proposed_masked_copy")
    provenance["preservation_comparison"] = PRESERVATION_COMPARISON
    provenance["assertion_ids"] = [row["id"] for row in parsed]
    if unattached:
        provenance["unattached_assertion_ids"] = unattached
        return _result(
            "gap",
            _metric(None, None, None, [], []),
            parameters,
            provenance,
            [
                f"assertion_absent_from_original: {assertion_id} is not in the original local copy"
                for assertion_id in unattached
            ],
        )

    changed = []
    preserved = []
    for row in parsed:
        outcome = _classify(row, masked_norm)
        record = {
            "id": row["id"],
            "change": outcome["change"],
            "text": row["text"],
            "label": row["label"],
            "original_evidence": row["text"],
            "transformed_evidence": outcome["transformed_evidence"],
        }
        if outcome.get("negation_token"):
            record["negation_token"] = outcome["negation_token"]
        if outcome["change"] == "preserved":
            preserved.append(record)
        else:
            changed.append(record)

    provenance["assertion_labels"] = {row["id"]: row["label"] for row in parsed}
    provenance["comparison"] = {
        "name": PRESERVATION_COMPARISON,
        "original_source": "caller_local_copy",
        "transformed_source": "caller_proposed_masked_copy",
        "changed_ids": [row["id"] for row in changed],
        "preserved_ids": [row["id"] for row in preserved],
    }
    return _result(
        "ok",
        _metric(len(changed), len(parsed), len(changed), changed, preserved),
        parameters,
        provenance,
        [],
    )


def _classify(row: dict[str, Any], masked_norm: str) -> dict[str, Any]:
    needle = _normalize(row["text"])
    if needle in masked_norm:
        return {
            "change": "preserved",
            "transformed_evidence": needle,
        }
    located = _locate_negation(needle, row.get("negation_span"))
    if isinstance(located, tuple):
        start, end, surface = located
        flipped = _normalize(needle[:start] + needle[end:])
        excerpt = _polarity_flip_excerpt(masked_norm, flipped, surface)
        if excerpt is not None:
            return {
                "change": "negation_deleted",
                "transformed_evidence": excerpt,
                "negation_token": surface,
            }
    if needle.lower() in masked_norm.lower():
        excerpt = _case_insensitive_excerpt(masked_norm, needle)
        return {
            "change": "altered",
            "transformed_evidence": excerpt,
        }
    return {
        "change": "omitted",
        "transformed_evidence": None,
    }


def _locate_negation(text: str, explicit: str | None):
    if explicit is not None:
        if not isinstance(explicit, str) or explicit == "":
            return None
        idx = text.find(explicit)
        if idx < 0:
            idx = _normalize(text).find(_normalize(explicit))
        if idx < 0:
            return None
        return (idx, idx + len(explicit), explicit.strip() or explicit)
    best = None
    for token in NEGATION_TOKENS:
        pattern = re.compile(r"\b" + re.escape(token) + r"\b", re.IGNORECASE)
        for match in pattern.finditer(text):
            span = (match.start(), match.end(), match.group(0))
            if best is None or span[0] < best[0] or (span[0] == best[0] and span[1] > best[1]):
                best = span
    return best


def _polarity_flip_excerpt(masked_norm: str, flipped: str, token: str) -> str | None:
    if not flipped:
        return None
    hay = masked_norm.lower()
    needle = flipped.lower()
    token_pattern = re.compile(r"\b" + re.escape(token.strip()) + r"\s*$", re.IGNORECASE)
    start = 0
    while True:
        idx = hay.find(needle, start)
        if idx < 0:
            return None
        if token_pattern.search(masked_norm[:idx]) is None:
            return masked_norm[idx:idx + len(flipped)]
        start = idx + 1


def _case_insensitive_excerpt(masked_norm: str, needle: str) -> str | None:
    idx = masked_norm.lower().find(needle.lower())
    if idx < 0:
        return None
    return masked_norm[idx:idx + len(needle)]


def _parse_assertions(raw: list[Any], inputs: Mapping[str, Any], manifest_meta: dict[str, Any] | None):
    if not isinstance(raw, list):
        return None, ["invalid_manifest: protected assertions must be a list"]
    parsed = []
    failures = []
    seen = set()
    for index, item in enumerate(raw):
        if isinstance(item, str):
            text = item
            assertion_id = item
            explicit = None
            item_label = None
        elif isinstance(item, Mapping):
            text = item.get("text", item.get("sentence"))
            assertion_id = item.get("id", text)
            explicit = item.get("negation_span")
            item_label = item.get("evidence_label", item.get("label"))
            if not isinstance(text, str) or text == "":
                failures.append(f"invalid_manifest: assertion {index} has no text")
                continue
            if not isinstance(assertion_id, str) or assertion_id == "":
                failures.append(f"invalid_manifest: assertion {index} has no id")
                continue
        else:
            failures.append(f"invalid_manifest: assertion {index} must be a string or a mapping")
            continue
        if assertion_id in seen:
            failures.append(f"duplicate_assertion_id: {assertion_id}")
            continue
        seen.add(assertion_id)
        parsed.append(
            {
                "id": assertion_id,
                "text": text,
                "negation_span": explicit,
                "label": _evidence_label(inputs, manifest_meta, item_label),
            }
        )
    if failures:
        return None, failures
    return parsed, []


def _resolve_text(inputs: Mapping[str, Any], keys: tuple[str, ...]):
    present = [(key, inputs[key]) for key in keys if key in inputs]
    if not present:
        return "absent", None
    if any(value is None for _, value in present):
        return "absent", None
    if any(not isinstance(value, str) for _, value in present):
        return "invalid", None
    normalized = {_normalize(value) for _, value in present}
    if len(normalized) > 1:
        return "disagree", None
    return "ok", present[0][1]


def _resolve_manifest(inputs: Mapping[str, Any]):
    present = [(key, inputs[key]) for key in _MANIFEST_KEYS if key in inputs]
    if not present:
        return "absent", None, None
    unpacked = []
    for key, value in present:
        if value is None:
            return "absent", None, None
        state, rows, meta = _unpack_manifest(value)
        if state != "ok":
            return state, None, None
        meta = dict(meta)
        meta["source_key"] = key
        unpacked.append((rows, meta))
    first_rows, first_meta = unpacked[0]
    for rows, _meta in unpacked[1:]:
        if _manifest_signature(rows) != _manifest_signature(first_rows):
            return "disagree", None, None
    return "ok", first_rows, first_meta


def _unpack_manifest(value: Any):
    if isinstance(value, list):
        return "ok", value, {}
    if isinstance(value, Mapping):
        rows = value.get("assertions", value.get("protected_sentences"))
        if not isinstance(rows, list):
            return "invalid", None, None
        meta = {
            "manifest_id": value.get("id", value.get("manifest_id")),
            "evidence_label": value.get("evidence_label", value.get("label")),
        }
        return "ok", rows, meta
    return "invalid", None, None


def _manifest_signature(rows: list[Any]):
    signature = []
    for item in rows:
        if isinstance(item, str):
            signature.append(("str", item))
        elif isinstance(item, Mapping):
            signature.append(("map", item.get("id"), item.get("text", item.get("sentence"))))
        else:
            signature.append(("other", repr(item)))
    return tuple(signature)


def _evidence_label(inputs: Mapping[str, Any] | None, manifest_meta: dict[str, Any] | None, item_label: Any):
    if isinstance(inputs, Mapping) and (inputs.get("fixture") is True or inputs.get("test_only") is True):
        return "test-only"
    for candidate in (
        item_label,
        None if not isinstance(manifest_meta, dict) else manifest_meta.get("evidence_label"),
        None if not isinstance(inputs, Mapping) else inputs.get("evidence_label"),
    ):
        normalized = _normalize_label(candidate)
        if normalized is not None:
            return normalized
    return "unspecified"


def _normalize_label(value: Any):
    if not isinstance(value, str):
        return None
    key = value.strip().lower().replace("_", "-")
    if key in {"test-only", "fixture", "test"}:
        return "test-only"
    if key in {"authored", "independently-authored"}:
        return "authored"
    if value.strip() == "":
        return None
    return value.strip()


def _parameters(label: str) -> dict[str, Any]:
    return {
        "preservation_comparison": PRESERVATION_COMPARISON,
        "whitespace_normalization": "strip and collapse internal whitespace to a single space",
        "case_sensitive_preservation": True,
        "negation_tokens": list(NEGATION_TOKENS),
        "negation_deleted_rule": (
            "polarity-flipped span is a case-insensitive substring and the removed "
            "negation token is not a whole word immediately before that span"
        ),
        "changed_reasons": list(_CHANGED),
        "evidence_label": label,
    }


def _provenance(label, profile_id, snapshot_id, note_id, manifest_meta):
    authored_claim = label == "authored"
    return {
        "source_profile_id": profile_id,
        "snapshot_id": snapshot_id,
        "note_id": note_id,
        "manifest_id": None if not isinstance(manifest_meta, dict) else manifest_meta.get("manifest_id"),
        "evidence_label": label,
        "independently_authored_clinical_reference": authored_claim,
        "measured_corpus_result": False,
        "reference_label_source": "caller" if authored_claim else "fixture" if label == "test-only" else "unspecified",
        "model_identity": None,
        "model_calls": False,
        "file_writes": False,
        "live_store": "not_accessed",
        "live_ranker": "not_accessed",
        "preservation_comparison": PRESERVATION_COMPARISON,
    }


def _text_evidence(text, source: str):
    if not isinstance(text, str):
        return {"text": None, "source": "absent"}
    return {
        "text": text,
        "normalized": _normalize(text),
        "source": source,
    }


def _metric(numerator, denominator, changed_count, changed, preserved):
    return {
        "name": METRIC_NAME,
        "numerator": numerator,
        "denominator": denominator,
        "changed_count": changed_count,
        "changed_assertions": changed,
        "preserved_assertions": preserved,
    }


def _result(status, metric, parameters, provenance, gaps):
    return {
        "concept_id": CONCEPT_ID,
        "status": status,
        "metric": metric,
        "parameters": parameters,
        "provenance": provenance,
        "gaps": gaps,
    }


def _normalize(text: str) -> str:
    return " ".join(text.split())


def _first(inputs: Mapping[str, Any], keys: tuple[str, ...]):
    for key in keys:
        if key in inputs and inputs[key] is not None:
            return inputs[key]
    return None
