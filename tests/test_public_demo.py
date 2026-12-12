"""Exercise both controls and the fixed example set without a patient store or model."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.demo_cases import CASE_IDS, demo_answer, load_cases
from src.visit_voice.bridge import new_transcript

APP = Path(__file__).resolve().parents[1] / "public_demo.py"


@pytest.fixture(scope="module")
def cases():
    return load_cases()


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_all_cases_use_only_their_reference_trials(cases, case_id):
    case = cases[case_id]
    assert case["id"] == case_id
    assert case["examples"]
    for nct, example in case["examples"].items():
        assert nct == example["trial"]["nct_id"] == example["key"]["nct"]
        for question in ("Study number", "What phase is this trial?", "Who sponsors this study?",
                         "Where is the nearest site?", "How many criteria were checked?"):
            result = demo_answer(case, nct, question, "voice")
            assert result["trial_id"] == nct
            assert nct in result["sources"][0]
            assert result["answer"] == demo_answer(case, nct, question, "text")["answer"]
        distance = demo_answer(case, nct, "Where is the nearest site?", "text")["answer"]
        expected = example["key"]["nearest_site_miles_straight_line"]
        if expected is None:
            assert "enough information" in distance
        else:
            assert f"{expected} miles" in distance
    with pytest.raises(KeyError):
        demo_answer(case, "NCT00000000", "Study number", "text")


@pytest.mark.parametrize("event", [None, "old", {"id": "same", "text": "Again"},
                                  {"id": "2", "text": " "}, {"id": [], "text": "Test"},
                                  {"id": "3", "text": "x" * 501}])
def test_invalid_or_repeated_transcript_is_ignored(event):
    assert new_transcript(event, "same") is None
    assert new_transcript({"id": "new", "text": " Again "}, "same") == ("new", "Again")


def test_demo_keeps_drafts_local_and_resets_on_case_change(tmp_path, monkeypatch):
    store = tmp_path / "private.sqlite"
    monkeypatch.setenv("CTH_PATIENT_STORE", str(store))

    def forbidden(*args, **kwargs):
        raise AssertionError("Public demo touched a private service")

    monkeypatch.setattr("src.navigator_client.navigator_key", forbidden)
    monkeypatch.setattr("src.navigator_client._open", forbidden)
    monkeypatch.setattr("src.visit_records.api._store_path", forbidden)
    app = AppTest.from_file(str(APP), default_timeout=10).run()
    assert not app.exception and not app.get("file_uploader")
    assert not app.get("component_instance") and not app.text_input
    app.button(key="choose_NCT06926868").click().run()
    mic = app.get("component_instance")[0].key
    app.session_state[mic] = {"id": "1", "text": "Study number"}
    app.run()
    assert app.text_input[0].value == "Study number"
    assert app.session_state["discussion_answer"] is None
    app.text_input[0].set_value("Who sponsors this study?")
    next(button for button in app.button if button.label == "Get answer").click().run()
    assert "Bristol-Myers Squibb" in app.session_state["discussion_answer"]["answer"]
    app.toggle[0].set_value(True).run()
    assert app.text_input[0].value == "Who sponsors this study?"
    app.session_state[mic] = {"id": "2", "text": "Do I qualify?"}
    app.run()
    assert app.session_state["discussion_answer"]["sources"] == []
    app.selectbox[0].select("CTH-15").run()
    assert app.session_state["discussion_answer"] is None
    assert not app.get("component_instance") and not app.text_input
    assert not app.exception and not store.exists()
