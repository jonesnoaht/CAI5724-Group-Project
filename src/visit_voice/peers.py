"""Call the records and discussion peers. Stand-ins run only when those modules are absent.

Expected imports, owned by other leaves:

- ``src.visit_records.api``: authenticate, list_patients, get_profile,
  save_profile, save_attachment
- ``src.visit_discussion.api``: answer_kept_trial

The stand-in does not write authored JSON and does not open the trial index.
A caller cannot pass a role that grants provider. Role is stored on the account.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

EXPECTED_RECORDS = "src.visit_records.api"
EXPECTED_DISCUSSION = "src.visit_discussion.api"

# Stand-in accounts used only when src.visit_records.api is not importable.
# These are not a role selector and not the records store.
_STAND_IN_ACCOUNTS = {
    "patient": {"secret": "patient", "role": "patient", "patient_id": "CTH-01"},
    "provider": {"secret": "provider", "role": "provider", "patient_id": None},
}


@dataclass(frozen=True)
class Session:
    username: str
    role: str
    patient_id: str | None
    token: str | None = None


def _records_module():
    try:
        from src.visit_records import api as records_api
    except ImportError:
        return None
    return records_api


def _discussion_callable():
    try:
        from src.visit_discussion.api import answer_kept_trial as peer
    except ImportError:
        return None
    return peer


def authenticate(username: str, secret: str) -> Session | None:
    """Return the account session. There is no role argument."""
    peer = _records_module()
    if peer is not None and hasattr(peer, "authenticate"):
        result = peer.authenticate(username, secret)
        if result is None:
            return None
        if isinstance(result, Session):
            return result
        return Session(
            username=str(getattr(result, "username", username)),
            role=str(getattr(result, "role", "")),
            patient_id=getattr(result, "patient_id", None),
            token=getattr(result, "token", None),
        )
    account = _STAND_IN_ACCOUNTS.get((username or "").strip())
    if account is None or secret != account["secret"]:
        return None
    return Session(username.strip(), account["role"], account["patient_id"])


def accept_login(session: Session | None, channel: str) -> Session | None:
    """A patient form cannot accept a provider session, and the reverse."""
    if session is None or channel not in ("patient", "provider"):
        return None
    if session.role != channel:
        return None
    return session


def _picker_rows(rows: list, profiles: list[dict]) -> list[dict]:
    """Give each authorized record the label and path the profile picker reads."""
    by_id = {
        item.get("patient_id"): item
        for item in profiles or []
        if isinstance(item, dict) and item.get("patient_id")
    }
    root = Path(__file__).resolve().parents[2] / "data" / "vignettes" / "gold_profiles"
    out = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        patient_id = str(row.get("patient_id") or "")
        merged = dict(by_id.get(patient_id, {}))
        merged.update(row)
        merged["patient_id"] = patient_id
        merged.setdefault("label", patient_id or "Saved profile")
        path = merged.get("path") or ""
        if not path and patient_id:
            candidate = root / f"{patient_id}.json"
            if candidate.is_file():
                path = str(candidate)
        merged["path"] = path
        out.append(merged)
    return out


def list_patients(session: Session | None, profiles: list[dict]) -> list[dict]:
    if session is None:
        return []
    peer = _records_module()
    if peer is not None and hasattr(peer, "list_patients"):
        try:
            rows = list(peer.list_patients(session, profiles))
        except TypeError:
            rows = list(peer.list_patients(session))
        return _picker_rows(rows, profiles)
    if session.role == "provider":
        return list(profiles)
    if session.role == "patient" and session.patient_id:
        return [row for row in profiles if row.get("patient_id") == session.patient_id]
    return []


def get_profile(session: Session | None, patient_id: str):
    """Call the records peer. The stand-in does not invent a second store."""
    peer = _records_module()
    if peer is None or not hasattr(peer, "get_profile"):
        return None
    return peer.get_profile(session, patient_id)


def save_profile(session: Session | None, patient_id: str, fields: dict) -> dict:
    peer = _records_module()
    if peer is not None and hasattr(peer, "save_profile"):
        revision = 0
        if hasattr(peer, "get_profile"):
            current = peer.get_profile(session, patient_id)
            if isinstance(current, dict) and isinstance(current.get("revision"), int):
                revision = current["revision"]
        try:
            new_revision = peer.save_profile(session, patient_id, fields, revision)
        except TypeError:
            return peer.save_profile(session, patient_id, fields)
        return {
            "patient_id": patient_id,
            "fields": dict(fields),
            "persisted": True,
            "revision": new_revision,
        }
    return {
        "patient_id": patient_id,
        "fields": dict(fields),
        "persisted": False,
        "expected_import": EXPECTED_RECORDS,
    }


def save_attachment(session: Session | None, patient_id: str, name: str, data: bytes) -> dict:
    peer = _records_module()
    if peer is not None and hasattr(peer, "save_attachment"):
        try:
            return peer.save_attachment(session, patient_id, name, "application/octet-stream", data)
        except TypeError:
            return peer.save_attachment(session, patient_id, name, data)
    return {
        "patient_id": patient_id,
        "name": name,
        "bytes": len(data or b""),
        "persisted": False,
        "expected_import": EXPECTED_RECORDS,
    }


def _fallback_answer(*, question, trial_id, trial, profile, via):
    """Same text path the page already had, used only when the discussion peer is absent."""
    from src.qa_agent import QAAgent

    history = "" if profile is None else str(profile)
    trials = [trial] if trial is not None else []
    answer = QAAgent(llm_provider="mock").answer(
        question, trials, history, user_role="patient"
    )
    sources = [answer.source_passage] if answer.source_passage else []
    return {
        "answer": answer.answer,
        "sources": sources,
        "trial_id": trial_id,
        "missing": bool(answer.missing_info),
        "via": via,
    }


def answer_kept_trial(
    *,
    question: str,
    trial_id: str,
    trial=None,
    profile=None,
    via: str = "text",
    peer=None,
    mutate: str | None = None,
) -> dict:
    """Text and voice share this call. Voice cannot pass a mutation."""
    from src.visit_voice.bridge import refuse_voice

    if mutate:
        refuse_voice(mutate)
    if via not in ("text", "voice"):
        raise ValueError("via must be text or voice")
    if via == "voice":
        # Answering is allowed. Editing is not. Refuse if a caller asked to edit.
        pass
    payload = dict(profile) if isinstance(profile, dict) else profile
    impl = peer or _discussion_callable() or _fallback_answer
    if impl is _fallback_answer:
        return _fallback_answer(
            question=question,
            trial_id=trial_id,
            trial=trial,
            profile=payload,
            via=via,
        )
    try:
        result = impl(
            question=question,
            trial_id=trial_id,
            trial=trial,
            profile=payload,
            via=via,
        )
    except TypeError:
        result = impl(question, trial_id)
    if not isinstance(result, dict):
        result = {
            "answer": str(getattr(result, "answer", result)),
            "sources": list(getattr(result, "sources", []) or []),
            "trial_id": trial_id,
            "missing": bool(getattr(result, "missing", False)),
        }
    return result
