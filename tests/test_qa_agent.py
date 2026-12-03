"""Production QA must call Navigator. The mock answer path is gone."""

import json
from types import SimpleNamespace

import pytest

from src.navigator_client import NavigatorError
from src.qa_agent import QAAgent
from src.visit_discussion.api import answer_kept_trial

TOKEN = "test-token"


class _Response:
    def __init__(self, payload):
        self._payload = payload

    def read(self):
        return json.dumps(self._payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


def _chat(content):
    return _Response({"choices": [{"message": {"content": content}}]})


@pytest.fixture(autouse=True)
def block_live(monkeypatch):
    calls = {"open": 0, "key": 0}

    def boom(*_args, **_kwargs):
        calls["open"] += 1
        raise AssertionError("live Navigator API must not be called")

    def key():
        calls["key"] += 1
        return TOKEN

    monkeypatch.setattr("src.navigator_client._open", boom)
    monkeypatch.setattr("src.navigator_client.navigator_key", key)
    monkeypatch.setattr("src.navigator_client.time.sleep", lambda *_a, **_k: None)
    return calls


def _principal():
    return SimpleNamespace(principal_id="user-1", role="patient", patient_id="patient-1")


def _kept():
    return {
        "patient_id": "patient-1",
        "trial_id": "NCT10000001",
        "kept": True,
        "kept_by": "clinician-1",
        "title": "Chance assignment study",
        "summary": "Randomization assigns participants by chance.",
        "eligibility_criteria": "Age >= 18 years.",
    }


@pytest.mark.parametrize("provider", ["mock", "openai", "anthropic", "gemini"])
def test_other_providers_are_refused_before_request(block_live, provider):
    with pytest.raises(NavigatorError, match="Refusing provider"):
        QAAgent(llm_provider=provider)
    assert block_live == {"open": 0, "key": 0}


def test_other_models_are_refused_before_request(block_live):
    with pytest.raises(NavigatorError, match="Refusing model"):
        QAAgent(model="gpt-4o-mini")
    assert block_live == {"open": 0, "key": 0}


def test_production_source_has_no_mock_answer():
    text = open("src/qa_agent.py", encoding="utf-8").read()
    assert "_mock_answer" not in text
    assert "llm_provider: str = \"mock\"" not in text
    assert "Based on the available information" not in text


def test_answer_uses_navigator_not_a_local_draft(monkeypatch, block_live):
    seen = {}

    def _open(request, timeout):
        seen["url"] = request.full_url
        seen["body"] = json.loads(request.data.decode())
        payload = {
            "supported": True,
            "answer": "Randomization assigns participants by chance.",
            "citation_ids": ["NCT10000001"],
        }
        return _chat(json.dumps(payload))

    monkeypatch.setattr("src.navigator_client._open", _open)
    result = QAAgent().answer(
        "What does randomization mean in this study?",
        selected_trials=[],
        patient_history="unconfirmed note that must not be cited",
        user_role="patient",
        principal=_principal(),
        patient_id="patient-1",
        trial_id="NCT10000001",
        kept_trial=_kept(),
        criteria=["Age >= 18 years."],
        confirmed_facts=[{"name": "age", "value": "62", "source_id": "fact-age"}],
    )
    assert result.grounded is True
    assert result.failed is False
    assert result.answer == "Randomization assigns participants by chance."
    assert result.citations[0].source_id == "NCT10000001"
    assert seen["url"] == "https://api.ai.it.ufl.edu/v1/chat/completions"
    assert seen["body"]["model"] == "medgemma-27b-it"
    assert "unconfirmed note" not in seen["body"]["messages"][1]["content"]
    assert TOKEN not in result.answer
    assert block_live["open"] == 0


def test_agent_does_not_bypass_ownership(block_live):
    with pytest.raises(PermissionError):
        QAAgent().answer(
            "What does randomization mean?",
            principal=_principal(),
            patient_id="patient-2",
            trial_id="NCT10000001",
            kept_trial=_kept(),
        )
    assert block_live["open"] == 0
    assert block_live["key"] == 0


def test_agent_matches_public_function(monkeypatch):
    payload = json.dumps(
        {
            "supported": True,
            "answer": "Randomization assigns participants by chance.",
            "citation_ids": ["NCT10000001"],
        }
    )

    def _open(request, timeout):
        return _chat(payload)

    monkeypatch.setattr("src.navigator_client._open", _open)
    kwargs = dict(
        principal=_principal(),
        patient_id="patient-1",
        trial_id="NCT10000001",
        kept_trial=_kept(),
        criteria=["Age >= 18 years."],
        confirmed_facts=[],
    )
    via_agent = QAAgent().answer("What does randomization mean?", **kwargs)
    via_api = answer_kept_trial(
        kwargs["principal"],
        kwargs["patient_id"],
        kwargs["trial_id"],
        "What does randomization mean?",
        kwargs["kept_trial"],
        kwargs["criteria"],
        kwargs["confirmed_facts"],
    )
    assert via_agent == via_api
