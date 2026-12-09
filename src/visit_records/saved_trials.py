"""Trials a clinician saved for one patient. Speech cannot write this table."""

from __future__ import annotations

from .auth import assert_can_access, now_iso
from .errors import AccessDenied
from .migrations import connect


def _trial_fields(trial) -> tuple[str, str]:
    if isinstance(trial, dict):
        nct_id = str(trial.get("nct_id") or trial.get("trial_id") or "").strip()
        title = str(trial.get("title") or "").strip()
    else:
        inner = getattr(trial, "trial", None)
        source = inner if inner is not None else trial
        nct_id = str(getattr(source, "nct_id", "") or "").strip()
        title = str(getattr(source, "title", "") or "").strip()
    if not nct_id:
        raise ValueError("a saved trial needs an NCT id")
    return nct_id, title or nct_id


def save_kept_trial(store_path, principal, patient_id: str, trial) -> dict:
    """Insert or refresh one kept trial for this patient. Patients cannot save."""
    current = assert_can_access(store_path, principal, patient_id)
    if current.role != "provider":
        raise AccessDenied("a patient cannot save a trial")
    nct_id, title = _trial_fields(trial)
    saved_at = now_iso()
    with connect(store_path) as conn:
        conn.execute(
            """
            INSERT INTO saved_trials (patient_id, nct_id, title, saved_by, saved_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(patient_id, nct_id) DO UPDATE SET
                title = excluded.title,
                saved_by = excluded.saved_by,
                saved_at = excluded.saved_at
            """,
            (patient_id, nct_id, title, current.username, saved_at),
        )
    return {
        "patient_id": patient_id,
        "nct_id": nct_id,
        "title": title,
        "saved_by": current.username,
        "saved_at": saved_at,
    }


def list_saved_trials(store_path, principal, patient_id: str) -> list[dict]:
    """Return this patient's saved trials. Another patient's id is refused."""
    assert_can_access(store_path, principal, patient_id)
    with connect(store_path) as conn:
        rows = conn.execute(
            """
            SELECT patient_id, nct_id, title, saved_by, saved_at
            FROM saved_trials
            WHERE patient_id = ?
            ORDER BY saved_at, nct_id
            """,
            (patient_id,),
        ).fetchall()
    return [dict(row) for row in rows]
