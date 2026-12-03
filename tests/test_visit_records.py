"""Owned patient records, revisions, and attachments."""

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

from src.visit_records.api import (
    AccessDenied,
    InvalidAttachment,
    MAX_ATTACHMENT_BYTES,
    RecordNotFound,
    RevisionConflict,
    assign_template,
    authenticate,
    configure,
    confirm_record,
    create_account,
    dependent_state,
    get_profile,
    list_attachments,
    list_patients,
    open_attachment,
    save_attachment,
    save_discussion_state,
    save_match_state,
    save_profile,
    set_clock,
)

ROOT = Path(__file__).resolve().parents[1]
PASSWORD = "synthetic-password-zeta-9f3a"
VIEW_KEYS = {
    "patient_id",
    "revision",
    "template_id",
    "demographics",
    "diagnosis",
    "stage",
    "biomarkers",
    "medications",
    "labs",
    "units",
    "dates",
    "location",
    "narrative",
}


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.delenv("CTH_PATIENT_STORE", raising=False)
    path = tmp_path / "patients.sqlite"
    configure(path, session_ttl_seconds=3600)
    set_clock(lambda: 1_700_000_000.0)
    yield path
    set_clock(time.time)


def _accounts():
    create_account("patient.a", PASSWORD, "patient", patient_id="pt-a")
    create_account("patient.b", PASSWORD, "patient", patient_id="pt-b")
    create_account("provider.one", PASSWORD, "provider")
    return (
        authenticate("patient.a", PASSWORD),
        authenticate("patient.b", PASSWORD),
        authenticate("provider.one", PASSWORD),
    )


def test_patient_cannot_read_or_edit_another_patient_and_provider_sees_both(store):
    patient_a, patient_b, provider = _accounts()
    rev_a = get_profile(patient_a, "pt-a")["revision"]
    save_profile(patient_a, "pt-a", {"diagnosis": "owned by A"}, rev_a)
    rev_b = get_profile(patient_b, "pt-b")["revision"]
    save_profile(patient_b, "pt-b", {"diagnosis": "owned by B"}, rev_b)

    with pytest.raises(AccessDenied):
        get_profile(patient_a, "pt-b")
    with pytest.raises(AccessDenied):
        save_profile(patient_a, "pt-b", {"diagnosis": "stolen"}, rev_b + 1)
    assert [item["patient_id"] for item in list_patients(patient_a)] == ["pt-a"]
    assert get_profile(patient_b, "pt-b")["diagnosis"] == "owned by B"

    assert {item["patient_id"] for item in list_patients(provider)} == {"pt-a", "pt-b"}
    assert get_profile(provider, "pt-a")["diagnosis"] == "owned by A"
    assert get_profile(provider, "pt-b")["diagnosis"] == "owned by B"


def test_save_survives_restart_and_rejects_a_stale_revision(store):
    patient_a, _patient_b, _provider = _accounts()
    rev = get_profile(patient_a, "pt-a")["revision"]
    new_rev = save_profile(
        patient_a,
        "pt-a",
        {"diagnosis": "persisted diagnosis", "narrative": "kept"},
        rev,
    )
    assert new_rev == rev + 1
    configure(store, session_ttl_seconds=3600)
    reopened = authenticate("patient.a", PASSWORD)
    profile = get_profile(reopened, "pt-a")
    assert profile["diagnosis"] == "persisted diagnosis"
    assert profile["narrative"] == "kept"
    assert profile["revision"] == new_rev

    env = {
        **dict(**{key: value for key, value in __import__("os").environ.items()}),
        "PYTHONPATH": str(ROOT),
        "CTH_PATIENT_STORE": str(store),
    }
    completed = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import json, os\n"
                "from src.visit_records.api import authenticate, get_profile\n"
                "principal = authenticate('patient.a', %r)\n"
                "print(json.dumps(get_profile(principal, 'pt-a')['diagnosis']))\n"
            )
            % PASSWORD,
        ],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    assert json.loads(completed.stdout.strip()) == "persisted diagnosis"

    with pytest.raises(RevisionConflict) as conflict:
        save_profile(reopened, "pt-a", {"diagnosis": "stale write"}, rev)
    assert conflict.value.current == new_rev
    assert get_profile(reopened, "pt-a")["diagnosis"] == "persisted diagnosis"


def test_patient_edit_invalidates_confirmation_match_and_discussion(store):
    patient_a, patient_b, provider = _accounts()
    rev = get_profile(patient_a, "pt-a")["revision"]
    confirm_record(provider, "pt-a", rev)
    save_match_state(provider, "pt-a", rev, {"kept": ["NCT00000001"]})
    save_discussion_state(provider, "pt-a", rev, {"answer": "synthetic discussion"})
    status = dependent_state(patient_a, "pt-a")
    assert status["confirmation"]["valid"] is True
    assert status["match"]["valid"] is True
    assert status["discussion"]["valid"] is True

    with pytest.raises(RevisionConflict):
        save_profile(patient_a, "pt-a", {"diagnosis": "nope"}, rev - 1)
    assert dependent_state(patient_a, "pt-a")["confirmation"]["valid"] is True

    new_rev = save_profile(patient_a, "pt-a", {"narrative": "edited after confirm"}, rev)
    assert dependent_state(patient_a, "pt-a") == {
        "confirmation": None,
        "match": None,
        "discussion": None,
    }
    profile = get_profile(patient_a, "pt-a")
    assert profile["revision"] == new_rev
    assert "NCT00000001" not in json.dumps(profile)
    assert set(profile) == VIEW_KEYS
    with pytest.raises(AccessDenied):
        dependent_state(patient_b, "pt-a")


def test_template_copy_is_not_a_login_and_does_not_change_source_files(store):
    _patient_a, _patient_b, provider = _accounts()
    gold = ROOT / "data" / "vignettes" / "gold_profiles" / "CTH-01.json"
    note = ROOT / "data" / "vignettes" / "CTH-01.json"
    before = (gold.read_bytes(), note.read_bytes())
    rev = get_profile(provider, "pt-a")["revision"]
    new_rev = assign_template(provider, "CTH-01", "pt-a", rev)
    assert gold.read_bytes() == before[0]
    assert note.read_bytes() == before[1]
    profile = get_profile(provider, "pt-a")
    assert profile["revision"] == new_rev
    assert profile["patient_id"] == "pt-a"
    assert profile["patient_id"] != "CTH-01"
    assert profile["template_id"] == "CTH-01"
    assert profile["demographics"]["age"] == 67
    assert profile["location"]["city"] == "Glasgow"
    assert profile["location"]["state"] == "MT"
    assert profile["diagnosis"].startswith("Non-small cell lung cancer")
    assert profile["stage"] == "IVB"
    assert any("EGFR" in item for item in profile["biomarkers"])
    assert any("levothyroxine" in item for item in profile["medications"])
    assert profile["dates"]["labs"] == "2026-10-14"
    assert "67 y/o F" in profile["narrative"]
    assert "full_profile" not in profile
    assert authenticate("CTH-01", "CTH-01") is None
    with pytest.raises(AccessDenied):
        assign_template(authenticate("patient.b", PASSWORD), "CTH-01", "pt-a", new_rev)


def test_attachments_keep_provenance_and_stay_isolated(store):
    patient_a, patient_b, provider = _accounts()
    payload = b"ANC 3.2\nhemoglobin 11.8 g/dL\n"
    attachment_id = save_attachment(
        patient_a,
        "pt-a",
        "labs 2026-10-14.txt",
        "text/plain",
        payload,
    )
    assert attachment_id != "labs 2026-10-14.txt"
    assert "labs" not in attachment_id
    assert "/" not in attachment_id
    listed = list_attachments(patient_a, "pt-a")
    assert len(listed) == 1
    item = listed[0]
    assert item["attachment_id"] == attachment_id
    assert item["original_name"] == "labs 2026-10-14.txt"
    assert item["content_hash"] == hashlib.sha256(payload).hexdigest()
    assert item["uploaded_at"] == "2023-11-14T22:13:20Z"
    assert item["extracted_text"] == payload.decode()
    assert item["provenance"]["uploaded_by"] == "patient.a"
    assert item["provenance"]["sha256"] == item["content_hash"]
    assert "data" not in item
    assert open_attachment(patient_a, "pt-a", attachment_id) == payload
    assert open_attachment(provider, "pt-a", attachment_id) == payload

    with pytest.raises(AccessDenied):
        list_attachments(patient_b, "pt-a")
    with pytest.raises(AccessDenied):
        open_attachment(patient_b, "pt-a", attachment_id)
    with pytest.raises(RecordNotFound):
        open_attachment(patient_b, "pt-b", attachment_id)
    with pytest.raises(InvalidAttachment):
        save_attachment(
            patient_a,
            "pt-a",
            "run.bin",
            "application/octet-stream",
            b"not-a-note",
        )
    with pytest.raises(InvalidAttachment):
        save_attachment(
            patient_a,
            "pt-a",
            "huge.txt",
            "text/plain",
            b"x" * (MAX_ATTACHMENT_BYTES + 1),
        )
    assert list_attachments(provider, "pt-a")[0]["attachment_id"] == attachment_id
    assert list_attachments(patient_b, "pt-b") == []
