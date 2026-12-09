"""Visit information-architecture gates for the Close to Home screen.

Wave 1 imports these names from ``src.visit_ia``. This module does not
import Streamlit and does not invent clinical fields.
"""

from __future__ import annotations

from .patient_schema import missing_required

PAGE_OPTIONS = ("Patient workspace", "Matching", "About & Safety")
WORKSPACE_TABS = ("Records", "Conflict review")


def missing_matching_inputs(profile) -> list[str]:
    """Return missing_required(profile). Do not treat search radius as an input."""
    return missing_required(profile)


def ranking_ready(profile) -> bool:
    """True only when missing_matching_inputs(profile) is empty."""
    return not missing_matching_inputs(profile)


def conflict_tab_status(*, record_imported: bool, conflict_count: int | None) -> str:
    """No record imported | Review pending | No detected conflicts | Conflicts detected.

    conflict_count is None when a record exists but has not been scanned.
    """
    if not record_imported:
        return "No record imported"
    if conflict_count is None:
        return "Review pending"
    if conflict_count > 0:
        return "Conflicts detected"
    return "No detected conflicts"


def conflict_tab_needs_attention(status: str) -> bool:
    """True only for the exact string Conflicts detected."""
    return status == "Conflicts detected"


def discussion_allowed(selected_trial_ids: list[str]) -> bool:
    """True only when the list has exactly one non-empty id."""
    return len(selected_trial_ids) == 1 and bool(selected_trial_ids[0])


def source_modal_may_mutate() -> bool:
    """Always False. Closing or opening the source modal must not change state."""
    return False


def authored_search_radius(miles) -> int | None:
    """A search setting from an authored file, or None when the file did not give one in range."""
    try:
        value = int(miles)
    except (TypeError, ValueError):
        return None
    if value < 10 or value > 3000:
        return None
    return value


def match_empty_reason(
    *,
    loaded: int,
    same_type: int,
    within_radius: int,
    radius: int,
    closest_id: str | None = None,
    closest_miles: float | None = None,
    source: str = "loaded",
) -> str:
    """Say why the match list is empty. A radius miss is not a missing trial load."""
    if loaded <= 0:
        if source == "corpus":
            return (
                "The local recruiting index has no stored studies. "
                "Matching was not run, and this is not a request to load vignette trials."
            )
        return (
            "No trials are loaded. Load the vignette trials on this page, "
            "then run matching again."
        )
    if same_type <= 0:
        return f"{loaded} trials are loaded. None list this cancer type."
    if within_radius <= 0:
        message = (
            "No loaded trials for this cancer type have an enrolling site within "
            f"{radius} miles."
        )
        if closest_id and closest_miles is not None:
            message += f" The closest is {closest_id}, about {closest_miles:.0f} miles."
        return message
    return ""


def decision_trace_lines(
    *,
    nct_id: str,
    diagnosis: str,
    diagnosis_listed: bool,
    title: str,
    condition: str,
    site_name: str,
    site_open_us: bool,
    distance_miles: float | None,
    radius_miles: int | None,
    similarity: float | None,
    rank_position: int | None,
    ranked_count: int | None,
    in_scope_count: int | None,
) -> list[str]:
    """The four decisions that kept one selected trial, from the values this search used."""
    diagnosis_line = (
        f"1. Saved diagnosis: {diagnosis or 'not stored'} is listed in the title or condition."
        if diagnosis_listed
        else f"1. Saved diagnosis: {diagnosis or 'not stored'} is not listed in the title or condition."
    )
    if title or condition:
        diagnosis_line += f" Title: {title or 'not stored'}. Condition: {condition or 'not stored'}."
    if site_open_us and site_name:
        site_line = f"2. Open U.S. site: {site_name}."
    elif site_name:
        site_line = f"2. Nearest recorded site: {site_name}. An open U.S. site was not confirmed."
    else:
        site_line = "2. Open U.S. site: none recorded for this study."
    if distance_miles is None or radius_miles is None:
        radius_line = "3. Radius comparison: distance or radius was not available for this search."
    elif distance_miles <= radius_miles:
        radius_line = (
            f"3. Radius comparison: {distance_miles:.1f} miles is inside the {radius_miles} mile search radius."
        )
    else:
        radius_line = (
            f"3. Radius comparison: {distance_miles:.1f} miles is outside the {radius_miles} mile search radius."
        )
    if similarity is None or rank_position is None:
        order_line = f"4. Statement similarity: {nct_id} has no similarity position in this result set."
    else:
        shown = f"{ranked_count} shown" if ranked_count else "the shown set"
        scope = f"{in_scope_count} in the diagnosis-and-radius set" if in_scope_count else "the scoped set"
        order_line = (
            f"4. Statement similarity: {nct_id} is position {rank_position} of {shown}, "
            f"score {similarity:.2f}, inside {scope}. The score is wording closeness."
        )
    return [diagnosis_line, site_line, radius_line, order_line]


def duplicate_trial_identity_count(trial_ids: list[str]) -> dict:
    """Extra rows in a returned set that repeat a trial identity.

    A site row or an eligibility-statement row is not a trial. Call this on
    trial identifiers after the visit retrieval path has collapsed those rows.
    """
    counts: dict[str, int] = {}
    for trial_id in trial_ids:
        counts[trial_id] = counts.get(trial_id, 0) + 1
    duplicated = sorted(trial_id for trial_id, count in counts.items() if count > 1)
    extra = sum(count - 1 for count in counts.values() if count > 1)
    return {
        "returned_rows": len(trial_ids),
        "unique_trials": len(counts),
        "duplicate_rows": extra,
        "duplicated_ids": duplicated,
    }


def radius_decision_discrepancy(visit_kept: set[str], independent_kept: set[str]) -> dict:
    """Compare two site-inclusion sets that were both decided in miles.

    visit_kept_outside_independent: the visit kept a study the independent
    mile check places outside the radius.
    independent_kept_visit_left_out: the independent mile check keeps a study
    the visit left out.
    """
    visit_only = sorted(visit_kept - independent_kept)
    independent_only = sorted(independent_kept - visit_kept)
    return {
        "visit_kept": len(visit_kept),
        "independent_kept": len(independent_kept),
        "visit_kept_outside_independent": len(visit_only),
        "independent_kept_visit_left_out": len(independent_only),
        "visit_only_ids": visit_only,
        "independent_only_ids": independent_only,
    }


MATCHING_INPUT_FIELDS = (
    "age",
    "sex",
    "diagnosis",
    "location_city",
    "location_state",
    "radius_miles",
)


def matching_input_receipt(snapshot: dict) -> list[str]:
    """The profile fields and radius a search used, copied at search time."""
    age = snapshot.get("age")
    radius = snapshot.get("radius_miles")
    return [
        f"Age: {age if age is not None else 'not stored'}",
        f"Sex: {snapshot.get('sex') or 'not stored'}",
        f"Diagnosis: {snapshot.get('diagnosis') or 'not stored'}",
        f"City: {snapshot.get('location_city') or 'not stored'}",
        f"State: {snapshot.get('location_state') or 'not stored'}",
        f"Search radius: {radius if radius is not None else 'not stored'} miles",
    ]


def matching_input_changes(snapshot: dict, live: dict) -> list[str]:
    """Field names whose live workspace value differs from the search snapshot."""
    return [field for field in MATCHING_INPUT_FIELDS if snapshot.get(field) != live.get(field)]


SOURCE_COMPARE_FIELDS = (
    ("age", "Age"),
    ("sex", "Sex"),
    ("diagnosis", "Diagnosis"),
    ("location_city", "City"),
    ("location_state", "State"),
)


def _blank_field(value) -> bool:
    return value in (None, "")


def field_source_comparison(saved: dict, read: dict) -> list[dict]:
    """Compare a saved profile with an unconfirmed note read.

    Matching keeps the saved values. A blank on either side is an omission.
    Two different stated values are a disagreement.
    """
    rows = []
    for key, label in SOURCE_COMPARE_FIELDS:
        left = saved.get(key)
        right = read.get(key)
        left_blank = _blank_field(left)
        right_blank = _blank_field(right)
        if left_blank and right_blank:
            mark = "omitted on both sides"
        elif left_blank or right_blank:
            mark = "omitted on one side"
        elif str(left) != str(right):
            mark = "disagreement"
        else:
            mark = "same"
        rows.append({"field": label, "saved": left, "read": right, "mark": mark})
    return rows


def evidence_key_lines(
    *,
    facts: list[str],
    decisions: list[str],
    discussion: str | None,
) -> list[tuple[str, list[str]]]:
    """Label three kinds of output for one selected trial.

    Saved study facts, computed matching decisions, and generated discussion
    text stay in separate groups.
    """
    return [
        ("Saved study facts", facts or ["No saved study facts are on this selection."]),
        ("Computed matching decisions", decisions or ["No matching decision is stored for this selection."]),
        (
            "Generated discussion text",
            [discussion] if discussion else ["No discussion text is stored for this trial."],
        ),
    ]


def evidence_coverage_lines(
    *,
    profile_id: str,
    store_fingerprint: str,
    checks: list[str],
) -> list[str]:
    """Name the profile, store, and checks behind one displayed result."""
    return [
        f"Synthetic profile: {profile_id or 'not stored'}",
        f"Saved store fingerprint: {store_fingerprint or 'not stored'}",
        "Authored checks: " + (", ".join(checks) if checks else "none recorded for this result"),
    ]


def scope_recall(retained: set[str], reference: set[str]) -> dict:
    """Retained studies over an independently authored in-scope set.

    The reference set is built before reading the ranker's returned ids.
    A zero reference set is undefined, not zero.
    """
    numerator = len(retained & reference)
    denominator = len(reference)
    if denominator == 0:
        fraction = "undefined"
    else:
        fraction = f"{numerator}/{denominator}"
    return {
        "numerator": numerator,
        "denominator": denominator,
        "fraction": fraction,
    }


def criterion_agreement_tally(pairs: list[tuple[str, str | None]]) -> dict:
    """Agreement between displayed flags and an independent check.

    A missing independent status means that criterion was not checked.
    It is not counted as agreement or disagreement. Zero checked criteria
    is undefined.
    """
    checked = [(displayed, independent) for displayed, independent in pairs if independent]
    agree = sum(1 for displayed, independent in checked if displayed == independent)
    checked_n = len(checked)
    if checked_n == 0:
        fraction = "undefined"
    else:
        fraction = f"{agree}/{checked_n}"
    return {"agree": agree, "checked": checked_n, "fraction": fraction}


def visit_export_text(sections: list[tuple[str, list[str]]]) -> str:
    """Readable text of the current visit. Missing sections stay named."""
    lines = ["Close to Home visit reading"]
    for title, rows in sections:
        lines.append("")
        lines.append(title)
        if rows:
            lines.extend(rows)
        else:
            lines.append("not stored")
    lines.append("")
    lines.append("Clear run does not change a file already downloaded.")
    return "\n".join(lines) + "\n"


def note_span_answer(note: str, question: str, saved: dict[str, str]) -> dict:
    """Answer a clinician note question from captured sentences only."""
    import re

    captured = (note or "").strip()
    asked = (question or "").strip()
    if not captured:
        return {
            "status": "gap",
            "answer": "No captured note is stored.",
            "sentences": [],
        }
    if not asked:
        return {
            "status": "gap",
            "answer": "A question is required.",
            "sentences": [],
        }
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", captured) if part.strip()]
    words = {word.lower() for word in re.findall(r"[A-Za-z]{4,}", asked)}
    hits = [
        sentence
        for sentence in sentences
        if any(word in sentence.lower() for word in words)
    ]
    saved_lines = []
    named_fields = []
    for field, value in saved.items():
        text = str(value or "").strip()
        if not text or field.lower() not in asked.lower():
            continue
        named_fields.append((field, text))
        saved_lines.append(f"Saved {field}: {text}.")
    if named_fields:
        hits = [
            sentence
            for sentence in sentences
            if any(field.lower() in sentence.lower() for field, _text in named_fields)
            and any(text.lower() not in sentence.lower() for _field, text in named_fields)
        ]
    if saved_lines and not hits:
        return {
            "status": "ok",
            "answer": " ".join(saved_lines) + " No disagreeing captured sentence was found.",
            "sentences": [],
        }
    if not hits:
        return {
            "status": "ok",
            "answer": "That sentence was not captured.",
            "sentences": [],
        }
    prefix = ""
    if saved_lines:
        prefix = " ".join(saved_lines) + " The captured note disagrees: "
    return {
        "status": "ok",
        "answer": prefix + " ".join(hits),
        "sentences": hits,
    }


def confirmed_visit_summary(saved: dict[str, str], trial_title: str, trial_summary: str) -> list[str]:
    """Summarize the saved profile and the kept trial. The note is not a source."""
    lines = []
    for name in ("age", "sex", "diagnosis", "location_city", "location_state"):
        value = str(saved.get(name) or "").strip()
        lines.append(f"{name}: {value or 'not stored'}")
    lines.append(f"Kept trial title: {trial_title.strip() or 'not stored'}")
    lines.append(f"Kept trial summary: {trial_summary.strip() or 'not stored'}")
    return lines


def captioned_replay(answer: str) -> dict:
    """Replay an already checked answer. Captions and speech use that same text."""
    text = (answer or "").strip()
    if not text:
        return {"status": "gap", "captions": "", "spoken": ""}
    return {"status": "ok", "captions": text, "spoken": text}


def eligibility_word_groups(statements: list[str]) -> list[list[str]]:
    """Group similar eligibility wording. A numbered cutoff stays in its own group."""
    import re

    unique: list[str] = []
    seen: set[str] = set()
    for text in statements:
        cleaned = (text or "").strip()
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        unique.append(cleaned)
    groups: list[list[str]] = []
    for text in unique:
        if re.search(r"\d", text):
            groups.append([text])
            continue
        words = {word.lower() for word in re.findall(r"[A-Za-z]{5,}", text)}
        placed = False
        for group in groups:
            if re.search(r"\d", group[0]):
                continue
            other = {word.lower() for word in re.findall(r"[A-Za-z]{5,}", group[0])}
            if words and words & other:
                group.append(text)
                placed = True
                break
        if not placed:
            groups.append([text])
    return groups


def front_door_receipt(*, typed: str, chart_name: str, photo_name: str) -> dict:
    """One entry, three separate inputs. This entry does not answer the patient."""
    return {
        "typed": (typed or "").strip(),
        "chart_name": (chart_name or "").strip(),
        "photo_name": (photo_name or "").strip(),
        "photo_transcribed": False,
        "answers_patient": False,
    }


def fhir_patient_read(payload: dict) -> dict:
    """Read stated Patient fields. The narrative HTML is not a source."""
    if not isinstance(payload, dict) or payload.get("resourceType") != "Patient":
        return {"status": "gap", "fields": {}, "saved": False}
    names = payload.get("name") or []
    given = ""
    family = ""
    if isinstance(names, list) and names and isinstance(names[0], dict):
        given_list = names[0].get("given") or []
        given = " ".join(str(part) for part in given_list if part)
        family = str(names[0].get("family") or "")
    addresses = payload.get("address") or []
    city = ""
    if isinstance(addresses, list) and addresses and isinstance(addresses[0], dict):
        city = str(addresses[0].get("city") or "")
    fields = {
        "name": " ".join(part for part in (given, family) if part),
        "gender": str(payload.get("gender") or ""),
        "birthDate": str(payload.get("birthDate") or ""),
        "city": city,
    }
    return {"status": "ok", "fields": fields, "saved": False}


def record_criterion_review(*, status: str, text: str, reviewer: str, reason: str) -> dict:
    """Keep the displayed finding and store the reviewer's reason beside it."""
    from src.close_to_home.core import Criterion, Finding, review

    finding = Finding(
        criterion=Criterion(
            identifier=(text or "criterion")[:80],
            kind="stated",
            threshold=None,
            unit=None,
            source=None,
        ),
        fact=None,
        status=status,
        reason=text,
    )
    recorded = review(finding, actor="clinician", reviewer=reviewer, reason=reason)
    return {
        "original_status": recorded.original.status,
        "original_text": recorded.original.reason,
        "reviewer": recorded.reviewer,
        "reason": recorded.reason,
    }
