"""Ad-hoc Answers module (Question Answering).

Answers patient and provider questions about:
- selected trials,
- the patient's supplied history and records,
- terms in an optional dictionary.

Guardrails:
- Patient answers never add trials the clinician did not select.
- Every answer cites the passage it relies on, in full.
- The system says plainly when information is missing.
- Clinical decisions are routed back to the care team.
- This function does not write the chart and does not read other patients' files.

AI task: Question Answering (agentic LLM harness engineering).
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, is_dataclass
from typing import Optional

from .datasets import lookup_term


@dataclass
class QAAnswer:
    answer: str
    source_passage: str
    source_nct_id: Optional[str]
    grounded: bool  # True if answer came from supplied text
    missing_info: bool  # True if the answer had to say "I don't know"


_TRIAL_FIELDS = (
    "nct_id",
    "title",
    "condition",
    "brief_summary",
    "eligibility_criteria",
    "phase",
    "sponsor",
    "locations",
    "contacts",
    "url",
)

_PATIENT_FIELDS = (
    "profile",
    "notes",
    "form_values",
    "explanations",
    "pdf_text_layer",
    "pdf_ocr",
)

# Question glue, not searchable content. Length is not a filter: "age" and
# "egfr" must still be searched.
_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "to", "of", "in", "on", "for", "and", "or", "but", "if", "as", "at",
    "by", "with", "from", "about", "into", "over", "after", "before",
    "what", "which", "who", "whom", "whose", "why", "how", "when", "where",
    "does", "do", "did", "can", "could", "would", "should", "may", "might",
    "will", "shall", "this", "that", "these", "those", "it", "its", "i",
    "me", "my", "we", "our", "you", "your", "they", "their", "them",
    "please", "tell", "explain", "mean", "means", "meaning", "there",
    "here", "not", "no", "yes", "any", "some", "than", "then", "also",
    "just", "only", "have", "has", "had", "having", "show", "options",
}

_UNSELECTED_TRIAL_PHRASES = (
    "other trial",
    "another study",
    "different trial",
    "all trials",
)

_PATIENT_REFUSAL = (
    "I can only share information about the trials your care team has selected for you. "
    "Please ask your clinician about other options."
)

_MISSING = (
    "I don't have enough information to answer that from the materials you've provided. "
    "Please ask your care team, or share the specific trial or record you'd like me to look at."
)

_CARE_TEAM_NOTE = (
    "This quotes only the supplied record. Please speak with your care team "
    "if you need a clinical decision."
)


class QAAgent:
    """Grounded Q&A over the kept trial, supplied patient texts, and an optional dictionary.

    Both provider settings use the same offline reader. There is no network
    lookup and no chart write.
    """

    def __init__(self, llm_provider: str = "mock"):
        self.llm_provider = llm_provider

    def answer(
        self,
        question: str,
        selected_trials: list,
        patient_history: str | dict | None = "",
        user_role: str = "patient",
        dictionary: dict[str, str] | None = None,
    ) -> QAAnswer:
        """Answer a question from supplied text only.

        user_role matters: patients cannot request trials the care team did
        not keep. dictionary, when given, is term -> stored definition.
        Definitions are never invented.
        """
        if self.llm_provider == "mock":
            return self._mock_answer(
                question, selected_trials, patient_history, user_role, dictionary
            )
        return self._mock_answer(
            question, selected_trials, patient_history, user_role, dictionary
        )

    def _mock_answer(
        self,
        question: str,
        selected_trials: list,
        patient_history: str | dict | None,
        user_role: str,
        dictionary: dict[str, str] | None = None,
    ) -> QAAnswer:
        q_lower = (question or "").lower()

        if user_role == "patient" and any(
            phrase in q_lower for phrase in _UNSELECTED_TRIAL_PHRASES
        ):
            return QAAnswer(
                answer=_PATIENT_REFUSAL,
                source_passage="",
                source_nct_id=None,
                grounded=False,
                missing_info=False,
            )

        named = _named_field_passage(question, patient_history)
        if named:
            return _cite(named, None)

        defined = _dictionary_passage(question, dictionary)
        if defined:
            return _cite(defined, None)

        hit = _best_passage(question, selected_trials, patient_history)
        if hit is None:
            return QAAnswer(
                answer=_MISSING,
                source_passage="",
                source_nct_id=None,
                grounded=False,
                missing_info=True,
            )
        passage, nct_id = hit
        return _cite(passage, nct_id)


def _cite(passage: str, nct_id: Optional[str]) -> QAAnswer:
    return QAAnswer(
        answer=f"{passage}\n\n{_CARE_TEAM_NOTE}",
        source_passage=passage,
        source_nct_id=nct_id,
        grounded=True,
        missing_info=False,
    )


def _field(trial, name: str):
    if isinstance(trial, dict):
        return trial.get(name)
    return getattr(trial, name, None)


def _as_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float, bool)):
        return str(value)
    if is_dataclass(value) and not isinstance(value, type):
        return _as_text(asdict(value))
    if isinstance(value, dict):
        return " ".join(f"{key}: {_as_text(child)}" for key, child in value.items())
    if isinstance(value, (list, tuple)):
        return " ".join(_as_text(child) for child in value)
    if hasattr(value, "__dict__"):
        return _as_text(vars(value))
    return str(value)


def _contains_term(text_lower: str, term_lower: str) -> bool:
    parts = [part for part in term_lower.split() if part]
    if not parts:
        return False
    pattern = (
        r"(?<![a-z0-9])"
        + r"\s+".join(re.escape(part) for part in parts)
        + r"(?![a-z0-9])"
    )
    return re.search(pattern, text_lower) is not None


def _content_words(question: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+(?:[-'][a-z0-9]+)*", (question or "").lower())
    words: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        if token in _STOPWORDS or token in seen:
            continue
        seen.add(token)
        words.append(token)
    return words


def _score(words: list[str], text: str) -> int:
    lowered = text.lower()
    return sum(1 for word in words if _contains_term(lowered, word))


def _trial_passages(trial) -> list[tuple[Optional[str], str]]:
    nct = _field(trial, "nct_id")
    nct_id = str(nct) if nct else None
    passages: list[tuple[Optional[str], str]] = []
    for name in _TRIAL_FIELDS:
        value = _field(trial, name)
        if isinstance(value, str):
            text = value
        else:
            text = _as_text(value)
        if text.strip():
            passages.append((nct_id, text if isinstance(value, str) else text))
    return passages


def _history_items(patient_history) -> list[tuple[str, object]]:
    """Spec fields first, then any other keys the caller actually supplied.

    Extra keys are still this patient's supplied records. They are not read
    from vignette files.
    """
    if not isinstance(patient_history, dict):
        return []
    items: list[tuple[str, object]] = []
    seen: set[str] = set()
    for key in _PATIENT_FIELDS:
        if key in patient_history:
            items.append((key, patient_history[key]))
            seen.add(key)
    for key, value in patient_history.items():
        if key not in seen:
            items.append((str(key), value))
    return items


def _patient_passages(patient_history) -> list[str]:
    if patient_history is None:
        return []
    if isinstance(patient_history, str):
        return [patient_history] if patient_history.strip() else []
    if not isinstance(patient_history, dict):
        text = _as_text(patient_history)
        return [text] if text.strip() else []
    passages: list[str] = []
    for _key, value in _history_items(patient_history):
        for _name, text in _iter_saved_fields(value, ""):
            if text.strip():
                passages.append(text)
    return passages


def _name_needles(name: str) -> list[str]:
    raw = str(name).strip()
    if not raw:
        return []
    needles = [raw]
    if "_" in raw:
        needles.append(raw.replace("_", " "))
    return needles


def _iter_saved_fields(value, name: str, depth: int = 0) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    if isinstance(value, str):
        if value.strip():
            found.append((name, value))
        return found
    text = _as_text(value)
    if name and text.strip():
        found.append((name, text))
    if depth >= 3:
        return found
    if is_dataclass(value) and not isinstance(value, type):
        value = asdict(value)
    if isinstance(value, dict):
        for key, child in value.items():
            found.extend(_iter_saved_fields(child, str(key), depth + 1))
    return found


def _named_field_passage(question: str, patient_history) -> Optional[str]:
    if not isinstance(patient_history, dict):
        return None
    q_lower = (question or "").lower()
    candidates: list[tuple[str, str]] = []
    for key, value in _history_items(patient_history):
        for name, text in _iter_saved_fields(value, key):
            for needle in _name_needles(name):
                if needle.lower() in _STOPWORDS:
                    continue
                candidates.append((needle, text))
    candidates.sort(key=lambda item: len(item[0]), reverse=True)
    for needle, text in candidates:
        if _contains_term(q_lower, needle.lower()):
            return text
    return None


def _dictionary_passage(question: str, dictionary: dict[str, str] | None) -> Optional[str]:
    if not dictionary:
        return None
    q_lower = (question or "").lower()
    terms = sorted(
        (term for term in dictionary if str(term).strip()),
        key=lambda term: len(str(term).strip()),
        reverse=True,
    )
    for term in terms:
        needle = str(term).strip()
        if not _contains_term(q_lower, needle.lower()):
            continue
        stored = dictionary[term]
        if not isinstance(stored, str):
            continue
        resolved = lookup_term(dictionary, needle)
        # Helper only. A miss or a different term's definition is not a license
        # to invent; the stored string for the matched key is the citation.
        if resolved != stored:
            resolved = stored
        return f"{needle}: {resolved}"
    return None


def _best_passage(
    question: str,
    selected_trials: list | None,
    patient_history,
) -> Optional[tuple[str, Optional[str]]]:
    words = _content_words(question)
    if not words:
        return None
    best_score = 0
    best: Optional[tuple[str, Optional[str]]] = None
    for trial in selected_trials or []:
        for nct_id, text in _trial_passages(trial):
            score = _score(words, text)
            if score > best_score:
                best_score = score
                best = (text, nct_id)
    for text in _patient_passages(patient_history):
        score = _score(words, text)
        if score > best_score:
            best_score = score
            best = (text, None)
    return best
