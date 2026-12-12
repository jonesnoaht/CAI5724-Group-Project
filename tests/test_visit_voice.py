"""Voice bridge and login visibility. No Streamlit import."""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

import pytest

from src.visit_voice import (
    accept_login,
    answer_kept_trial,
    authenticate,
    fill_question,
    flatten_record,
    list_patients,
    list_studies,
    get_study,
    recognition_html,
    refuse_voice,
    synthesis_html,
    voice_may_edit,
)
from src.visit_voice.peers import EXPECTED_DISCUSSION, EXPECTED_RECORDS
from ux_review.contrast import contrast_ratio
from ux_review.review import BADGE_ROLES, _themes


@pytest.fixture
def accounts(tmp_path, monkeypatch):
    from src.visit_records.api import configure, create_account

    monkeypatch.delenv("CTH_PATIENT_STORE", raising=False)
    configure(tmp_path / "patients.sqlite")
    create_account("patient", "patient-pass-1", "patient", patient_id="CTH-01")
    create_account("other.patient", "patient-pass-2", "patient", patient_id="CTH-02")
    create_account("provider", "provider-pass-1", "provider")
    return tmp_path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "streamlit_app.py").read_text(encoding="utf-8")


def test_voice_cannot_edit_records_flags_or_selection():
    for action in ("records", "flags", "kept selection"):
        assert voice_may_edit(action) is False
        with pytest.raises(PermissionError):
            refuse_voice(action)


def test_speech_fills_an_editable_question():
    assert fill_question("  What does randomization mean?  ") == (
        "What does randomization mean?"
    )
    assert fill_question(None) == ""


def test_recognition_uses_the_browser_and_leaves_the_text_path():
    html = recognition_html()
    assert "SpeechRecognition" in html
    assert "speechSynthesis" not in html
    assert "Microphone denied" in html
    assert "Type the question" in html
    lowered = html.lower()
    for forbidden in ("save_profile", "save_attachment", "selected_trials", "keep("):
        assert forbidden not in lowered


def test_synthesis_speaks_the_same_answer_text():
    html = synthesis_html("The study randomizes treatment.")
    assert "speechSynthesis" in html
    assert "The study randomizes treatment." in html
    assert "<script" in html


def test_text_and_voice_share_one_answer_path():
    calls = []

    def peer(*, question, trial_id, trial, profile, via):
        calls.append(via)
        profile["touched"] = True
        return {
            "answer": "same",
            "sources": ["eligibility text"],
            "trial_id": trial_id,
            "missing": False,
        }

    profile = {"diagnosis": "recorded"}
    text = answer_kept_trial(
        question="What is the phase?",
        trial_id="NCT00000001",
        trial=None,
        profile=profile,
        via="text",
        peer=peer,
    )
    voice = answer_kept_trial(
        question="What is the phase?",
        trial_id="NCT00000001",
        trial=None,
        profile=dict(profile),
        via="voice",
        peer=peer,
    )
    assert calls == ["text", "voice"]
    assert text["answer"] == voice["answer"]
    assert text["sources"] == voice["sources"]
    assert "touched" not in profile


def test_voice_answer_does_not_accept_a_mutation():
    with pytest.raises(PermissionError):
        answer_kept_trial(
            question="change the flag",
            trial_id="NCT00000001",
            via="voice",
            peer=lambda **_kwargs: {"answer": "no", "sources": [], "trial_id": "NCT00000001", "missing": False},
            mutate="flags",
        )


def test_authenticate_has_no_role_argument(accounts):
    assert "role" not in inspect.signature(authenticate).parameters
    patient = authenticate("patient", "patient-pass-1")
    provider = authenticate("provider", "provider-pass-1")
    assert patient is not None and patient.role == "patient"
    assert provider is not None and provider.role == "provider"
    assert authenticate("patient", "wrong-password") is None
    assert accept_login(provider, "patient") is None
    assert accept_login(patient, "provider") is None
    assert accept_login(patient, "patient") is patient


def test_patient_sees_only_own_profile_and_provider_sees_all(accounts):
    patient = authenticate("patient", "patient-pass-1")
    provider = authenticate("provider", "provider-pass-1")
    patient_ids = [row["patient_id"] for row in list_patients(patient, [])]
    provider_ids = [row["patient_id"] for row in list_patients(provider, [])]
    assert patient_ids == ["CTH-01"]
    assert provider_ids == ["CTH-01", "CTH-02"]
    assert all(row.get("label") and "path" in row for row in list_patients(provider, []))
    assert list_patients(None, []) == []


def test_expected_imports_are_documented():
    assert EXPECTED_RECORDS == "src.visit_records.api"
    assert EXPECTED_DISCUSSION == "src.visit_discussion.api"


def test_authored_details_are_labeled_fields_not_a_json_dump():
    rows = flatten_record(
        {
            "diagnosis": "recorded",
            "demographics": {"age": 62},
            "biomarkers": ["EGFR"],
        }
    )
    labels = [label for label, _value in rows]
    assert "diagnosis" in labels
    assert "demographics.age" in labels
    assert "biomarkers" in labels
    assert not any(label.startswith("{") for label, _value in rows)


def test_store_adapter_calls_list_and_get_when_present():
    class Store:
        def list_studies(self, *, limit, offset):
            return {"studies": [{"nct_id": "NCT1"}], "total": 3, "limit": limit, "offset": offset}

        def get_study(self, nct_id):
            return {"nct_id": nct_id, "title": "Saved"}

    page = list_studies(limit=1, offset=0, store=Store())
    assert page["studies"][0]["nct_id"] == "NCT1"
    assert page["total"] == 3
    assert get_study("NCT9", store=Store())["title"] == "Saved"


def test_store_adapter_uses_existing_index_when_names_are_absent():
    class Store:
        def indexed_nct_ids(self):
            return {"NCT2", "NCT1"}

        def load_corpus_trial(self, nct_id):
            return type("Trial", (), {"nct_id": nct_id, "title": nct_id, "condition": ""})()

    page = list_studies(limit=1, offset=1, store=Store())
    assert page["total"] == 2
    assert page["studies"][0]["nct_id"] == "NCT2"
    assert get_study("NCT1", store=Store()).nct_id == "NCT1"


def test_store_adapter_normalizes_a_list_page_into_a_dict():
    class Trial:
        def __init__(self, nct_id):
            self.nct_id = nct_id
            self.title = nct_id
            self.condition = ""

    class Store:
        def list_studies(self, *, limit, offset):
            return [Trial("NCT1")]

        def indexed_nct_ids(self):
            return {"NCT1", "NCT2"}

    page = list_studies(limit=1, offset=0, store=Store())
    assert page["studies"][0]["nct_id"] == "NCT1"
    assert page["total"] == 2
    assert page["limit"] == 1
    assert page["offset"] == 0


def test_page_radio_keeps_a_stable_key():
    # index= must not be an argument: Streamlit mixes it into an unkeyed radio id.
    radio = next(
        node for node in ast.walk(ast.parse(APP))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and node.func.attr == "radio" and node.args
        and isinstance(node.args[0], ast.Constant) and node.args[0].value == "Page"
    )
    kwargs = {arg.arg: arg.value for arg in radio.keywords}
    assert ast.literal_eval(kwargs["key"]) == "visit_page"
    assert "index" not in kwargs


def test_page_does_not_start_a_corpus_download_or_dump_json():
    assert "fetch_recruiting_oncology_trials" not in APP
    assert "Load the vignette trials" not in APP
    assert "st.json(" not in APP
    assert 'st.selectbox(\n        "Role"' not in APP
    assert 'options=["patient", "provider"]' not in APP
    assert "Patient login" in APP
    assert "Provider login" in APP
    assert "NCT lookup" in APP
    assert "All stored studies" in APP
    patient = APP.index("PAGE — PATIENT VIEW")
    about = APP.index("PAGE — ABOUT")
    region = APP[patient:about]
    gate = region.index("if not st.session_state.selected_trials")
    voice = region.index("Voice Input")
    assert gate < voice
    assert "discuss_kept_trial" in APP


def test_dark_block_text_clears_each_actual_background():
    themes = _themes(APP)
    backgrounds = ("bg", "card", "surface")
    for name, colors in themes.items():
        for background in backgrounds:
            ratio = contrast_ratio(colors["text"], colors[background])
            assert ratio >= 4.5, (name, background, ratio)
        for role, token in BADGE_ROLES:
            key = token.removeprefix("--cth-")
            foreground = colors["text"] if role == "uncertain badge" else "#ffffff"
            ratio = contrast_ratio(foreground, colors[key])
            if role == "ribbon badge":
                continue
            assert ratio >= 4.5, (name, role, ratio)
        assert contrast_ratio("#ffffff", colors["primary"]) >= 4.5


def test_visit_voice_modules_parse():
    package = ROOT / "src" / "visit_voice"
    assert package.is_dir()
    for path in package.glob("*.py"):
        ast.parse(path.read_text(encoding="utf-8"))


def test_listen_component_returns_the_transcript_to_the_page():
    html = (ROOT / "src" / "visit_voice" / "listen_component" / "index.html").read_text()
    assert "Start Listening" in html
    assert "streamlit:setComponentValue" in html
    assert "Microphone denied" in html


def test_discuss_kept_trial_uses_the_navigator_signature(monkeypatch):
    seen = {}

    def fake(principal, patient_id, trial_id, question, kept_trial, criteria, confirmed_facts, **kwargs):
        seen["patient_id"] = patient_id
        seen["trial_id"] = trial_id
        seen["kept"] = kept_trial["kept"]
        seen["kept_by"] = kept_trial["kept_by"]
        seen["via_not_in_api"] = "via" not in kwargs
        from types import SimpleNamespace
        return SimpleNamespace(
            answer="Randomization assigns participants by chance.",
            citations=[],
            missing_info=False,
            evidence_limited=False,
            failed=False,
            retryable=False,
        )

    monkeypatch.setattr("src.visit_discussion.api.answer_kept_trial", fake)
    from types import SimpleNamespace
    from src.visit_voice.discuss import discuss_kept_trial

    result = discuss_kept_trial(
        session=SimpleNamespace(username="provider", role="provider", patient_id=None),
        patient_id="CTH-01",
        trial_id="NCT10000001",
        question="What does randomization mean in this study?",
        trial=SimpleNamespace(title="Chance assignment", brief_summary="", eligibility_criteria="Age >= 18."),
        criteria=[{"source_id": "criterion-1", "statement": "Age >= 18."}],
        confirmed_facts=[{"name": "age", "value": "62", "source_id": "saved-age"}],
        via="voice",
    )
    assert seen["kept"] is True
    assert seen["kept_by"] == "provider"
    assert result["via"] == "voice"
    assert result["answer"].startswith("Randomization")
    assert result["failed"] is False


def test_private_questions_reset_on_logout_and_require_login(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    from src.clinicaltrials_client import TrialRecord
    from src.demo_cases import load_cases
    from src.ranking import RankedTrial
    from src.visit_records import api

    monkeypatch.setattr(api, "_configured", tmp_path / "demo.sqlite")
    api.create_account("example", "example-login-1", "patient", patient_id="CTH-04")
    app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=15).run()
    app.text_input(key="patient_username").set_value("example")
    app.text_input(key="patient_secret").set_value("example-login-1")
    next(button for button in app.button if button.label == "Sign in as patient").click().run()
    token = app.session_state["visit_session"].token
    app.radio(key="visit_page").set_value("Matching").run()
    assert not any(element.key and element.key.startswith("listen_") for element in app.get("component_instance"))

    # Supply the selected match without a corpus download or live ranking call.
    example = load_cases()["CTH-04"]["examples"]["NCT06926868"]
    app.session_state["selected_trials"] = [RankedTrial(TrialRecord(**example["trial"]), 0.5, 0.9)]
    app.run()
    mic = next(element.key for element in app.get("component_instance") if (element.key or "").startswith("listen_"))
    next(toggle for toggle in app.toggle if "Automatically ask" in toggle.label).set_value(True).run()
    app.session_state[mic] = {"id": "1", "text": "What phase is this study?"}
    app.run()
    assert app.session_state["discussion_answer"]["via"] == "voice"
    assert "Phase 2 and Phase 3" in app.session_state["discussion_answer"]["answer"]
    assert len(app.get("download_button")) == 1
    app.button(key="sign_out").click().run()
    assert not app.exception
    assert app.session_state["discussion_answer"] is None
    assert app.session_state["discussion_cache"] == {}
    assert api.current_principal(token) is None
