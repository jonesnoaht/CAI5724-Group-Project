"""Patient and provider sessions stay on the record store, not the trial index."""

import sqlite3
import time
from pathlib import Path

import pytest

from src.visit_records.api import (
    AccessDenied,
    authenticate,
    configure,
    create_account,
    current_principal,
    get_profile,
    logout,
    set_clock,
)

ROOT = Path(__file__).resolve().parents[1]
PASSWORD = "synthetic-password-zeta-9f3a"


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.delenv("CTH_PATIENT_STORE", raising=False)
    path = tmp_path / "patients.sqlite"
    configure(path, session_ttl_seconds=3600)
    set_clock(time.time)
    yield path
    set_clock(time.time)


def test_unknown_user_and_wrong_password_do_not_authenticate(store):
    create_account("patient.a", PASSWORD, "patient", patient_id="pt-a")
    assert authenticate("missing.user", PASSWORD) is None
    assert authenticate("patient.a", "not-the-password") is None
    assert authenticate("CTH-01", "CTH-01") is None


def test_password_is_hashed_and_absent_from_the_principal_and_the_file(store):
    create_account("patient.a", PASSWORD, "patient", patient_id="pt-a")
    principal = authenticate("patient.a", PASSWORD)
    assert principal is not None
    assert principal.role == "patient"
    assert principal.patient_id == "pt-a"
    assert principal.token != "patient.a"
    assert len(principal.token) >= 32
    assert PASSWORD not in repr(principal)
    blob = store.read_bytes()
    assert PASSWORD.encode() not in blob
    row = sqlite3.connect(store).execute(
        "SELECT password_hash, password_salt FROM users WHERE username = ?",
        ("patient.a",),
    ).fetchone()
    assert row[0] != PASSWORD
    assert row[0] != row[1]


def test_logout_and_expired_session_are_rejected(store):
    create_account("patient.a", PASSWORD, "patient", patient_id="pt-a")
    now = {"t": 1_700_000_000.0}
    set_clock(lambda: now["t"])
    configure(store, session_ttl_seconds=60)
    principal = authenticate("patient.a", PASSWORD)
    assert current_principal(principal.token).username == "patient.a"
    now["t"] += 61
    assert current_principal(principal.token) is None
    with pytest.raises(AccessDenied):
        get_profile(principal, "pt-a")

    now["t"] += 1
    configure(store, session_ttl_seconds=3600)
    again = authenticate("patient.a", PASSWORD)
    logout(again.token)
    assert current_principal(again.token) is None
    logout(again.token)
    with pytest.raises(AccessDenied):
        get_profile(again, "pt-a")


def test_forged_role_does_not_widen_the_session(store):
    from dataclasses import replace

    create_account("patient.a", PASSWORD, "patient", patient_id="pt-a")
    create_account("patient.b", PASSWORD, "patient", patient_id="pt-b")
    principal = authenticate("patient.a", PASSWORD)
    forged = replace(principal, role="provider", patient_id=None)
    with pytest.raises(AccessDenied):
        get_profile(forged, "pt-b")


def test_patient_store_is_not_the_trial_index(store):
    assert ".trial_index" not in store.parts
    trial = ROOT / ".trial_index"
    before = None
    if trial.exists():
        before = [(path, path.stat().st_mtime_ns) for path in trial.rglob("*")]
    create_account("provider.one", PASSWORD, "provider")
    assert authenticate("provider.one", PASSWORD).role == "provider"
    if before is not None:
        after = [(path, path.stat().st_mtime_ns) for path in trial.rglob("*")]
        assert after == before
