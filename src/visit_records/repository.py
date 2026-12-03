"""Owned patient records. Authorization is checked here, not by the caller."""

from __future__ import annotations

import json
import re
import sqlite3

from ..patient_schema import RecordFieldError, empty_record_fields, normalize_record_fields
from .auth import assert_can_access, hash_password, now_iso
from .errors import InvalidRecord, RecordNotFound, RevisionConflict
from .migrations import connect

_USERNAME = re.compile(r"[A-Za-z0-9._@-]{3,64}")
_PATIENT_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


def create_account(store_path, username: str, password: str, role: str, patient_id: str | None) -> str | None:
    if not isinstance(username, str) or _USERNAME.fullmatch(username) is None:
        raise ValueError("invalid username")
    if not isinstance(password, str) or len(password) < 8:
        raise ValueError("password must be at least 8 characters")
    if role not in {"patient", "provider"}:
        raise ValueError("role must be patient or provider")
    if role == "provider":
        if patient_id is not None:
            raise ValueError("a provider account does not own a patient record")
        owned = None
    else:
        if patient_id is not None and _PATIENT_ID.fullmatch(patient_id) is None:
            raise ValueError("invalid patient_id")
        owned = patient_id
    salt, digest, params = hash_password(password)
    created = now_iso()
    blank = empty_record_fields()
    with connect(store_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            if owned is not None:
                _insert_patient(conn, owned, blank, created)
            conn.execute(
                """
                INSERT INTO users (
                    username, password_hash, password_salt, hash_params, role, patient_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (username, digest, salt, params, role, owned, created),
            )
            conn.commit()
        except sqlite3.IntegrityError as exc:
            conn.rollback()
            raise ValueError("account already exists") from exc
        except Exception:
            conn.rollback()
            raise
    return owned


def list_patients(store_path, principal) -> list:
    from .auth import require_principal
    from .errors import AccessDenied

    current = require_principal(store_path, principal)
    with connect(store_path) as conn:
        if current.role == "patient":
            if not current.patient_id:
                raise AccessDenied("not allowed to access this record")
            rows = conn.execute(
                """
                SELECT patient_id, revision, diagnosis
                FROM patients WHERE patient_id = ? ORDER BY patient_id
                """,
                (current.patient_id,),
            ).fetchall()
        elif current.role == "provider":
            rows = conn.execute(
                """
                SELECT patient_id, revision, diagnosis
                FROM patients ORDER BY patient_id
                """
            ).fetchall()
        else:
            raise AccessDenied("not allowed to access this record")
        return [
            {
                "patient_id": row["patient_id"],
                "revision": row["revision"],
                "diagnosis": row["diagnosis"],
            }
            for row in rows
        ]


def get_profile(store_path, principal, patient_id: str) -> dict:
    assert_can_access(store_path, principal, patient_id)
    with connect(store_path) as conn:
        row = _patient_row(conn, patient_id)
        if row is None:
            raise RecordNotFound(patient_id)
        return _view(row)


def save_profile(store_path, principal, patient_id: str, fields: dict, revision: int, *, template_id=None, set_template: bool = False) -> int:
    assert_can_access(store_path, principal, patient_id)
    if isinstance(revision, bool) or not isinstance(revision, int):
        raise InvalidRecord("revision must be an integer")
    try:
        normalized = normalize_record_fields(fields)
    except RecordFieldError as exc:
        raise InvalidRecord(str(exc)) from exc
    with connect(store_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = _patient_row(conn, patient_id)
            if row is None:
                raise RecordNotFound(patient_id)
            if row["revision"] != revision:
                raise RevisionConflict(patient_id, revision, row["revision"])
            merged = _view(row)
            merged.update(normalized)
            new_revision = revision + 1
            stored_template = template_id if set_template else row["template_id"]
            updated = conn.execute(
                """
                UPDATE patients SET
                    revision = ?,
                    template_id = ?,
                    demographics = ?,
                    diagnosis = ?,
                    stage = ?,
                    biomarkers = ?,
                    medications = ?,
                    labs = ?,
                    units = ?,
                    dates = ?,
                    location = ?,
                    narrative = ?,
                    updated_at = ?
                WHERE patient_id = ? AND revision = ?
                """,
                (
                    new_revision,
                    stored_template,
                    _dump(merged["demographics"]),
                    merged["diagnosis"],
                    merged["stage"],
                    _dump(merged["biomarkers"]),
                    _dump(merged["medications"]),
                    _dump(merged["labs"]),
                    _dump(merged["units"]),
                    _dump(merged["dates"]),
                    _dump(merged["location"]),
                    merged["narrative"],
                    now_iso(),
                    patient_id,
                    revision,
                ),
            )
            if updated.rowcount != 1:
                current = _patient_row(conn, patient_id)
                current_rev = current["revision"] if current else revision
                raise RevisionConflict(patient_id, revision, current_rev)
            conn.execute(
                """
                UPDATE dependents SET
                    confirmed_revision = NULL,
                    confirmed_at = NULL,
                    confirmed_by = NULL,
                    match_revision = NULL,
                    match_state = NULL,
                    discussion_revision = NULL,
                    discussion_state = NULL
                WHERE patient_id = ?
                """,
                (patient_id,),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return new_revision


def confirm_record(store_path, principal, patient_id: str, revision: int) -> None:
    current = assert_can_access(store_path, principal, patient_id)
    with connect(store_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = _patient_row(conn, patient_id)
            if row is None:
                raise RecordNotFound(patient_id)
            if row["revision"] != revision:
                raise RevisionConflict(patient_id, revision, row["revision"])
            conn.execute(
                """
                UPDATE dependents SET
                    confirmed_revision = ?,
                    confirmed_at = ?,
                    confirmed_by = ?
                WHERE patient_id = ?
                """,
                (revision, now_iso(), current.username, patient_id),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def save_dependent(store_path, principal, patient_id: str, revision: int, column: str, payload: dict) -> None:
    assert_can_access(store_path, principal, patient_id)
    if column not in {"match", "discussion"}:
        raise InvalidRecord("unknown dependent state")
    if not isinstance(payload, dict):
        raise InvalidRecord("dependent state must be an object")
    statement = {
        "match": "UPDATE dependents SET match_revision = ?, match_state = ? WHERE patient_id = ?",
        "discussion": "UPDATE dependents SET discussion_revision = ?, discussion_state = ? WHERE patient_id = ?",
    }[column]
    with connect(store_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = _patient_row(conn, patient_id)
            if row is None:
                raise RecordNotFound(patient_id)
            if row["revision"] != revision:
                raise RevisionConflict(patient_id, revision, row["revision"])
            conn.execute(statement, (revision, _dump(payload), patient_id))
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def dependent_state(store_path, principal, patient_id: str) -> dict:
    assert_can_access(store_path, principal, patient_id)
    with connect(store_path) as conn:
        row = _patient_row(conn, patient_id)
        state = conn.execute(
            "SELECT * FROM dependents WHERE patient_id = ?",
            (patient_id,),
        ).fetchone()
        if row is None or state is None:
            raise RecordNotFound(patient_id)
        current = row["revision"]
        return {
            "confirmation": _confirmation(state, current),
            "match": _dependent(state["match_revision"], state["match_state"], current),
            "discussion": _dependent(state["discussion_revision"], state["discussion_state"], current),
        }


def _insert_patient(conn, patient_id: str, fields: dict, created: str) -> None:
    conn.execute(
        """
        INSERT INTO patients (
            patient_id, revision, template_id, demographics, diagnosis, stage,
            biomarkers, medications, labs, units, dates, location, narrative, updated_at
        ) VALUES (?, 1, NULL, ?, NULL, NULL, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            patient_id,
            _dump(fields["demographics"]),
            _dump(fields["biomarkers"]),
            _dump(fields["medications"]),
            _dump(fields["labs"]),
            _dump(fields["units"]),
            _dump(fields["dates"]),
            _dump(fields["location"]),
            fields["narrative"],
            created,
        ),
    )
    conn.execute("INSERT INTO dependents (patient_id) VALUES (?)", (patient_id,))


def _patient_row(conn, patient_id: str):
    return conn.execute(
        "SELECT * FROM patients WHERE patient_id = ?",
        (patient_id,),
    ).fetchone()


def _view(row) -> dict:
    return {
        "patient_id": row["patient_id"],
        "revision": row["revision"],
        "template_id": row["template_id"],
        "demographics": json.loads(row["demographics"]),
        "diagnosis": row["diagnosis"],
        "stage": row["stage"],
        "biomarkers": json.loads(row["biomarkers"]),
        "medications": json.loads(row["medications"]),
        "labs": json.loads(row["labs"]),
        "units": json.loads(row["units"]),
        "dates": json.loads(row["dates"]),
        "location": json.loads(row["location"]),
        "narrative": row["narrative"],
    }


def _confirmation(state, current: int):
    stored = state["confirmed_revision"]
    if stored is None:
        return None
    return {
        "revision": stored,
        "confirmed_at": state["confirmed_at"],
        "confirmed_by": state["confirmed_by"],
        "valid": stored == current,
    }


def _dependent(stored, payload, current: int):
    if stored is None:
        return None
    return {"revision": stored, "valid": stored == current, "state": json.loads(payload or "{}")}


def _dump(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
