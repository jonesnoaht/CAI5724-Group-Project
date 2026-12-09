"""Visit shell wiring. Reads source and the voice bridge. Does not import Streamlit."""

from pathlib import Path

from src.visit_ia import PAGE_OPTIONS, WORKSPACE_TABS
from src.visit_voice import answer_kept_trial, list_patients, authenticate
from ux_review.review import _span_forces_text_color, _themes, contrast_pairs

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "streamlit_app.py").read_text(encoding="utf-8")
CSS = (ROOT / "src" / "styles.css").read_text(encoding="utf-8")


@pytest.fixture
def accounts(tmp_path, monkeypatch):
    from src.visit_records.api import configure, create_account

    monkeypatch.delenv("CTH_PATIENT_STORE", raising=False)
    configure(tmp_path / "patients.sqlite")
    create_account("patient", "patient-pass-1", "patient", patient_id="CTH-01")
    create_account("provider", "provider-pass-1", "provider")
    return tmp_path


def test_page_labels_stay():
    assert PAGE_OPTIONS == ("Patient workspace", "Matching", "About & Safety")
    assert WORKSPACE_TABS == ("Records", "Conflict review")
    assert "PAGE_OPTIONS" in APP
    assert "WORKSPACE_TABS" in APP


def test_login_discussion_and_store_are_wired():
    assert "authenticate(" in APP
    assert "list_patients(" in APP
    assert "discuss_kept_trial(" in APP
    assert "list_studies(" in APP
    assert "get_study(" in APP
    assert "save_profile(" in APP
    patient = APP.index("PAGE — PATIENT VIEW")
    about = APP.index("PAGE — ABOUT")
    region = APP[patient:about]
    assert region.index("if not st.session_state.selected_trials") < region.index("Voice Input")
    assert "st.json(" not in APP


def test_text_and_voice_return_the_same_shape(accounts):
    def peer(*, question, trial_id, trial, profile, via):
        return {
            "answer": question,
            "sources": [trial_id],
            "trial_id": trial_id,
            "missing": False,
            "via": via,
        }

    session = authenticate("provider", "provider-pass-1")
    assert session is not None
    assert list_patients(session, [{"patient_id": "CTH-01"}, {"patient_id": "CTH-02"}])
    text = answer_kept_trial(
        question="phase",
        trial_id="NCT1",
        via="text",
        peer=peer,
    )
    voice = answer_kept_trial(
        question="phase",
        trial_id="NCT1",
        via="voice",
        peer=peer,
    )
    assert text["sources"] == voice["sources"]
    assert text["answer"] == voice["answer"]


def test_badge_text_is_not_forced_and_dark_pairs_pass():
    assert not _span_forces_text_color(CSS)
    rows = contrast_pairs(_themes(APP), CSS)
    dark_blocks = [
        row for row in rows
        if row.theme == "dark" and row.role in {
            "body text",
            "button label",
            "met badge",
            "not-met badge",
            "uncertain badge",
            "primary badge",
        }
    ]
    assert dark_blocks
    assert all(row.ratio >= 4.5 for row in dark_blocks)
