"""Answer a question about the one current kept trial.

The backend checks ownership and the keep decision before any model call.
Unsupported questions stay evidence-limited. A model failure is a visible
retryable error, never a locally written answer.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass

from ..trial_facts import trial_fact
from .evidence import eligibility_excerpt
from ..navigator_client import (
    CHAT_MODEL,
    NAVIGATOR_PROVIDER,
    NavigatorError,
    assert_navigator_route,
    chat_completion,
)

_ASSURANCE = re.compile(
    r"\b(you qualify|qualifies|qualified|you are eligible|is eligible|are eligible|"
    r"should enroll|should join|good candidate)\b",
    re.I,
)
_OTHER_TRIAL = re.compile(
    r"\b(other trials?|another (?:study|trial)|different trial|all trials|other studies)\b",
    re.I,
)
_NCT = re.compile(r"\bNCT\d+\b", re.I)
_EVIDENCE_LIMITED = "This question is not answered from the kept-trial evidence."
_RETRYABLE_FAILURE = "Navigator did not return an answer. Retry the question."
_FAILURE = "Navigator did not return an answer."


@dataclass(frozen=True)
class Citation:
    source_id: str
    text: str


@dataclass(frozen=True)
class DiscussionAnswer:
    answer: str
    citations: tuple[Citation, ...]
    source_passage: str
    source_nct_id: str | None
    grounded: bool
    missing_info: bool
    evidence_limited: bool
    retryable: bool
    failed: bool
    error: str | None = None


def answer_kept_trial(
    principal,
    patient_id,
    trial_id,
    question,
    kept_trial,
    criteria,
    confirmed_facts,
    *,
    model: str = CHAT_MODEL,
    provider: str = NAVIGATOR_PROVIDER,
    answer_cache: dict[str, DiscussionAnswer] | None = None,
) -> DiscussionAnswer:
    """Check access on every request, including local lookups and cache hits."""
    assert_navigator_route(provider=provider, model=model, endpoint="/chat/completions")
    kept = _require_one_kept(principal, patient_id, trial_id, kept_trial)
    question = " ".join(_text(question).split())
    if len(question) > 500 or _unsupported(question, trial_id):
        return _limited(_citations(kept, trial_id, criteria, confirmed_facts, ""), trial_id)

    facts = {_get(item, "name"): _get(item, "value") for item in _fact_items(confirmed_facts)}
    fields = {key: _get(kept, key) for key in ("title", "phase", "sponsor", "locations")}
    fact = trial_fact(question, {"nct_id": trial_id, **fields},
                      facts.get("location_city"), facts.get("location_state"))
    if fact is not None:
        return _checked_answer(
            {"supported": bool(fact.answer), "answer": fact.answer, "citation_ids": [trial_id]},
            (Citation(trial_id, fact.source),), trial_id,
        )

    citations = _citations(kept, trial_id, criteria, confirmed_facts, question)
    if not citations:
        return _limited(citations, trial_id)
    messages = _messages(question, citations)
    if answer_cache is not None:
        # The caller owns this bounded session dictionary. Include all inputs, even
        # fields excluded from the excerpt, so a revised record invalidates a hit.
        payload = [patient_id, trial_id, _get(principal, "username", "principal_id"),
                   _get(principal, "role"), model, messages, kept, criteria, confirmed_facts]
        key = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
        if key in answer_cache:
            return answer_cache[key]
    try:
        content = chat_completion(
            messages, model=model, provider=provider, timeout=15, attempts=2, max_tokens=320,
        )
    except NavigatorError as exc:
        return _failure(exc, trial_id)
    parsed = _parse_model(content)
    if parsed is None:
        return _failure(NavigatorError("Navigator chat was not usable", retryable=True), trial_id)
    result = _checked_answer(parsed, citations, trial_id)
    if answer_cache is not None and result.grounded:
        if len(answer_cache) >= 16:
            answer_cache.pop(next(iter(answer_cache)))
        answer_cache[key] = result
    return result


def _get(obj, *names, default=None):
    if obj is None:
        return default
    if isinstance(obj, dict):
        for name in names:
            if name in obj and obj[name] is not None:
                return obj[name]
        return default
    for name in names:
        if hasattr(obj, name):
            value = getattr(obj, name)
            if value is not None:
                return value
    return default


def _text(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _require_one_kept(principal, patient_id, trial_id, kept_trial):
    patient_id = _text(patient_id)
    trial_id = _text(trial_id)
    if not patient_id or not trial_id:
        raise PermissionError("A clinician must keep a trial first")
    _require_owner(principal, patient_id)
    rows = _kept_rows(kept_trial)
    if len(rows) != 1:
        raise PermissionError("Discussion allows one current kept trial")
    row = rows[0]
    extra = _get(row, "kept_trial_ids", "current_kept_ids")
    if isinstance(extra, (list, tuple)) and len(extra) != 1:
        raise PermissionError("Discussion allows one current kept trial")
    if isinstance(extra, (list, tuple)) and _text(extra[0]) != trial_id:
        raise PermissionError("A clinician must keep a trial first")
    if _get(row, "kept", "selected") is not True and _text(_get(row, "status")).lower() != "kept":
        raise PermissionError("A clinician must keep a trial first")
    keeper = _text(_get(row, "kept_by", "selected_by", "keeper"))
    if not keeper:
        raise PermissionError("A clinician must keep a trial first")
    owner = _text(_get(row, "patient_id", "owner_id"))
    if owner != patient_id:
        raise PermissionError("This principal cannot discuss this patient record")
    ids = [_text(_get(row, name)) for name in ("trial_id", "nct_id", "identifier") if _text(_get(row, name))]
    if not ids or any(item != trial_id for item in ids):
        raise PermissionError("A clinician must keep a trial first")
    return row


def _require_owner(principal, patient_id: str) -> None:
    role = _text(_get(principal, "role")).lower()
    if role in {"provider", "clinician"}:
        return
    if role != "patient":
        raise PermissionError("This principal cannot discuss this patient record")
    owned: list[str] = []
    single = _text(_get(principal, "patient_id", "owned_patient_id"))
    if single:
        owned.append(single)
    many = _get(principal, "owned_patient_ids", "patient_ids")
    if isinstance(many, (list, tuple, set)):
        owned.extend(_text(item) for item in many if _text(item))
    if patient_id not in owned:
        raise PermissionError("This principal cannot discuss this patient record")


def _kept_rows(kept_trial) -> list:
    if kept_trial is None:
        raise PermissionError("A clinician must keep a trial first")
    if isinstance(kept_trial, (list, tuple)):
        return list(kept_trial)
    nested = _get(kept_trial, "kept_trials", "trials")
    if isinstance(nested, (list, tuple)):
        return list(nested)
    return [kept_trial]


def _citations(kept, trial_id: str, criteria, confirmed_facts, question) -> tuple[Citation, ...]:
    rows: list[Citation] = []
    statements = [_item_text(item) for item in _items(criteria)]
    eligibility = _text(_get(kept, "eligibility_criteria", "eligibility"))
    overview = " ".join(part for part in (
        _text(_get(kept, "title")), _text(_get(kept, "summary", "brief_summary")),
    ) if part)
    excerpt = eligibility_excerpt(eligibility, question, statements)
    if overview:
        rows.append(Citation(trial_id, overview))
    if excerpt:
        rows.append(Citation("eligibility", excerpt))
    for index, item in enumerate(_items(criteria), start=1):
        text = _item_text(item)
        # Don't re-add individual lines from the full record without their
        # inclusion/exclusion headings. Keep independent reviewer evidence.
        if not text or text in eligibility or text in overview:
            continue
        source_id = _text(_get(item, "source_id", "id")) or f"criterion-{index}"
        rows.append(Citation(source_id, text))
    for index, item in enumerate(_fact_items(confirmed_facts), start=1):
        text = _item_text(item)
        if not text:
            continue
        source_id = _text(_get(item, "source_id", "id")) or f"fact-{index}"
        rows.append(Citation(source_id, text))
    return tuple(rows)


def _items(value) -> list:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]


def _fact_items(value) -> list:
    if value is None:
        return []
    if isinstance(value, dict) and not any(key in value for key in ("text", "value", "statement", "name", "fact")):
        return [{"name": key, "value": item} for key, item in value.items()]
    return _items(value)


def _item_text(item) -> str:
    if item is None:
        return ""
    if not isinstance(item, (dict, list, tuple)) and not hasattr(item, "text"):
        if isinstance(item, str):
            return item.strip()
        if not isinstance(item, dict) and not hasattr(item, "__dict__") and not hasattr(item, "value"):
            return _text(item)
    text = _text(_get(item, "text", "statement", "content"))
    if text:
        return text
    name = _text(_get(item, "name", "fact"))
    value = _text(_get(item, "value"))
    if name and value:
        return f"{name}: {value}"
    return value or name or _text(item if isinstance(item, str) else None)


def _unsupported(question, trial_id: str) -> bool:
    text = _text(question)
    if not text:
        return True
    if _ASSURANCE.search(text) or _OTHER_TRIAL.search(text):
        return True
    for found in _NCT.findall(text):
        if found.upper() != trial_id.upper():
            return True
    return False


def _messages(question, citations: tuple[Citation, ...]) -> list[dict]:
    evidence = "\n".join(f"[{item.source_id}] {item.text}" for item in citations) or "(no evidence)"
    return [
        {
            "role": "system",
            "content": (
                "You answer a question about one kept clinical trial. "
                "Use only the evidence in the user message. Use at most three short sentences. "
                "Eligibility excerpts may be incomplete. Never infer that a requirement "
                "or exclusion is absent from a missing passage. Preserve exceptions. "
                "Return only a JSON object with keys supported, answer, and citation_ids. "
                "supported is true only when the evidence states the answer. "
                "citation_ids must be source ids copied from the evidence. "
                "If the evidence does not state the answer, set supported to false, "
                "answer to an empty string, and citation_ids to an empty array. "
                "Do not say the patient is eligible, qualifies, or should enroll. "
                "Do not add trials, facts, or sources that are not in the evidence."
            ),
        },
        {
            "role": "user",
            "content": f"Evidence:\n{evidence}\n\nQuestion:\n{_text(question)}",
        },
    ]


def _parse_model(content: str) -> dict | None:
    text = content.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1]
        text = text.rsplit("```", 1)[0]
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end < start:
        return None
    try:
        row = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(row, dict):
        return None
    return row


def _checked_answer(parsed: dict, citations: tuple[Citation, ...], trial_id: str) -> DiscussionAnswer:
    supported = parsed.get("supported") is True
    answer = _text(parsed.get("answer")) if isinstance(parsed.get("answer"), str) else ""
    raw_ids = parsed.get("citation_ids") or []
    if not isinstance(raw_ids, (list, tuple)) or not all(isinstance(i, str) for i in raw_ids):
        raw_ids = []
    by_id = {item.source_id: item for item in citations}
    used = tuple(by_id[item] for item in raw_ids if item in by_id)
    unsafe = (
        not supported
        or not answer
        or len(used) != len(tuple(raw_ids))
        or not used
        or _ASSURANCE.search(answer) is not None
        or any(found.upper() != trial_id.upper() for found in _NCT.findall(answer))
    )
    if unsafe:
        return _limited(citations, trial_id)
    return DiscussionAnswer(
        answer=answer,
        citations=used,
        source_passage=_passage(used),
        source_nct_id=trial_id,
        grounded=True,
        missing_info=False,
        evidence_limited=False,
        retryable=False,
        failed=False,
    )


def _limited(citations: tuple[Citation, ...], trial_id: str) -> DiscussionAnswer:
    return DiscussionAnswer(
        answer=_EVIDENCE_LIMITED,
        citations=citations,
        source_passage=_passage(citations),
        source_nct_id=trial_id if citations else None,
        grounded=False,
        missing_info=True,
        evidence_limited=True,
        retryable=False,
        failed=False,
    )


def _failure(exc: NavigatorError, trial_id: str) -> DiscussionAnswer:
    message = _RETRYABLE_FAILURE if exc.retryable else _FAILURE
    return DiscussionAnswer(
        answer=message,
        citations=(),
        source_passage="",
        source_nct_id=trial_id,
        grounded=False,
        missing_info=True,
        evidence_limited=False,
        retryable=bool(exc.retryable),
        failed=True,
        error=message,
    )


def _passage(citations: tuple[Citation, ...]) -> str:
    return " ".join(item.text for item in citations)[:500]
