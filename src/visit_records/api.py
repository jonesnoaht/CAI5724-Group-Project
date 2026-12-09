"""Patient and provider record API.

Other leaves call these functions. Checks run on the server side of this
store. The gold-profile JSON files are templates, not logins. This store is
not the public trial index.
"""

from __future__ import annotations

import os
import re
import secrets
from pathlib import Path

from . import attachments, auth, repository
from .attachments import MAX_ATTACHMENT_BYTES
from .auth import Principal, set_clock
from .errors import (
    AccessDenied,
    InvalidAttachment,
    InvalidRecord,
    RecordNotFound,
    RevisionConflict,
)

_TEMPLATE_ID = re.compile(r"CTH-\d{2}")
_configured: Path | None = None

__all__ = [
    "AccessDenied",
    "InvalidAttachment",
    "InvalidRecord",
    "MAX_ATTACHMENT_BYTES",
    "Principal",
    "RecordNotFound",
    "RevisionConflict",
    "assign_template",
    "authenticate",
    "configure",
    "confirm_record",
    "create_account",
    "current_principal",
    "dependent_state",
    "get_profile",
    "list_attachments",
    "list_patients",
    "logout",
    "open_attachment",
    "save_attachment",
    "save_discussion_state",
    "save_match_state",
    "save_profile",
    "set_clock",
]


def configure(store_path, *, session_ttl_seconds: int = 8 * 3600) -> None:
    """Point this process at the private patient SQLite file."""
    global _configured
    path = Path(store_path)
    if ".trial_index" in path.parts:
        raise RuntimeError("patient store must not be the public trial index")
    auth.set_session_ttl(session_ttl_seconds)
    _configured = path


def authenticate(username, password):
    return auth.authenticate(_store_path(), username, password)


def logout(token) -> None:
    auth.logout(_store_path(), token)


def current_principal(token):
    return auth.current_principal(_store_path(), token)


def list_patients(principal) -> list:
    return repository.list_patients(_store_path(), principal)


def get_profile(principal, patient_id) -> dict:
    return repository.get_profile(_store_path(), principal, patient_id)


def save_profile(principal, patient_id, fields, revision):
    return repository.save_profile(_store_path(), principal, patient_id, fields, revision)


def save_attachment(principal, patient_id, filename, content_type, data):
    return attachments.save_attachment(
        _store_path(), principal, patient_id, filename, content_type, data
    )


def list_attachments(principal, patient_id):
    return attachments.list_attachments(_store_path(), principal, patient_id)


def open_attachment(principal, patient_id, attachment_id):
    return attachments.open_attachment(_store_path(), principal, patient_id, attachment_id)


def create_account(username: str, password: str, role: str, *, patient_id: str | None = None):
    """Create a patient or provider account. Returns the owned patient id, if any."""
    if role == "patient" and patient_id is None:
        patient_id = "pt_" + secrets.token_hex(8)
    return repository.create_account(_store_path(), username, password, role, patient_id)


def assign_template(principal, template_id: str, patient_id: str, revision: int) -> int:
    """Copy a CTH gold profile into an owned record. Does not write the source file."""
    from ..loaded_profiles import editable_record_from_gold_file

    path = _template_path(template_id)
    fields = editable_record_from_gold_file(path)
    return repository.save_profile(
        _store_path(),
        principal,
        patient_id,
        fields,
        revision,
        template_id=template_id,
        set_template=True,
    )


def confirm_record(principal, patient_id, revision) -> None:
    repository.confirm_record(_store_path(), principal, patient_id, revision)


def save_match_state(principal, patient_id, revision, state: dict) -> None:
    repository.save_dependent(_store_path(), principal, patient_id, revision, "match", state)


def save_discussion_state(principal, patient_id, revision, state: dict) -> None:
    repository.save_dependent(
        _store_path(), principal, patient_id, revision, "discussion", state
    )


def save_kept_trial(principal, patient_id: str, trial) -> dict:
    from .saved_trials import save_kept_trial as _save

    return _save(_store_path(), principal, patient_id, trial)


def list_saved_trials(principal, patient_id: str) -> list[dict]:
    from .saved_trials import list_saved_trials as _list

    return _list(_store_path(), principal, patient_id)


def dependent_state(principal, patient_id) -> dict:
    return repository.dependent_state(_store_path(), principal, patient_id)


def _store_path() -> Path:
    if _configured is not None:
        path = _configured
    else:
        env = os.environ.get("CTH_PATIENT_STORE")
        if env:
            path = Path(env)
        else:
            path = Path(__file__).resolve().parents[2] / ".patient_store" / "records.sqlite"
    if ".trial_index" in path.parts:
        raise RuntimeError("patient store must not be the public trial index")
    return path


def _template_path(template_id: str) -> Path:
    if not isinstance(template_id, str) or _TEMPLATE_ID.fullmatch(template_id) is None:
        raise RecordNotFound(template_id)
    path = Path(__file__).resolve().parents[2] / "data" / "vignettes" / "gold_profiles" / f"{template_id}.json"
    if not path.is_file():
        raise RecordNotFound(template_id)
    return path
