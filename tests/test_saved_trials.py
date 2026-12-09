"""Saved trials are scoped to one patient login."""

from pathlib import Path

import pytest

from src.visit_records.api import (
    AccessDenied,
    authenticate,
    configure,
    create_account,
    list_saved_trials,
    save_kept_trial,
    set_clock,
)

ROOT = Path(__file__).resolve().parents[1]
PASSWORD = "synthetic-password-zeta-9f3a"


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.delenv("CTH_PATIENT_STORE", raising=False)
    path = tmp_path / "patients.sqlite"
    configure(path, session_ttl_seconds=3600)
    set_clock(lambda: 1_700_000_000.0)
    yield path
    set_clock(__import__("time").time)


def _accounts():
    create_account("patient.a", PASSWORD, "patient", patient_id="pt-a")
    create_account("patient.b", PASSWORD, "patient", patient_id="pt-b")
    create_account("provider.one", PASSWORD, "provider")
    return (
        authenticate("patient.a", PASSWORD),
        authenticate("patient.b", PASSWORD),
        authenticate("provider.one", PASSWORD),
    )


def test_provider_save_is_listed_only_for_that_patient(store):
    patient_a, patient_b, provider = _accounts()
    save_kept_trial(provider, "pt-a", {"nct_id": "NCT00000001", "title": "Kept study"})
    listed = list_saved_trials(patient_a, "pt-a")
    assert listed == [
        {
            "patient_id": "pt-a",
            "nct_id": "NCT00000001",
            "title": "Kept study",
            "saved_by": "provider.one",
            "saved_at": listed[0]["saved_at"],
        }
    ]
    assert list_saved_trials(patient_b, "pt-b") == []
    with pytest.raises(AccessDenied):
        list_saved_trials(patient_b, "pt-a")


def test_patient_cannot_save_a_trial(store):
    patient_a, _patient_b, _provider = _accounts()
    with pytest.raises(AccessDenied):
        save_kept_trial(patient_a, "pt-a", {"nct_id": "NCT00000002", "title": "No"})


def test_saving_the_same_nct_id_stays_one_row(store):
    _patient_a, _patient_b, provider = _accounts()
    save_kept_trial(provider, "pt-a", {"nct_id": "NCT00000001", "title": "First title"})
    save_kept_trial(provider, "pt-a", {"nct_id": "NCT00000001", "title": "Updated title"})
    listed = list_saved_trials(provider, "pt-a")
    assert len(listed) == 1
    assert listed[0]["title"] == "Updated title"
    assert listed[0]["nct_id"] == "NCT00000001"
