"""Kept-trial discussion. Transport is stubbed and must not reach Navigator."""

import io
import json
from types import SimpleNamespace

import pytest
import urllib.error

from src.navigator_client import NAVIGATOR_BASE, NavigatorError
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


def _http_error(code):
    return urllib.error.HTTPError(
        f"{NAVIGATOR_BASE}/chat/completions",
        code,
        "err",
        hdrs={},
        fp=io.BytesIO(b'{"error":"hidden-body"}'),
    )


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


def _principal(role="patient", patient_id="patient-1"):
    return SimpleNamespace(principal_id="user-1", role=role, patient_id=patient_id)


def _kept(**overrides):
    row = {
        "patient_id": "patient-1",
        "trial_id": "NCT10000001",
        "kept": True,
        "kept_by": "clinician-1",
        "title": "Chance assignment study",
        "summary": "Randomization assigns participants by chance. The drug name in this fixture is pembrolizumab.",
        "eligibility_criteria": "Age >= 18 years and documented disease.",
    }
    row.update(overrides)
    return row


def _supported_open():
    payload = {
        "supported": True,
        "answer": "Randomization assigns participants by chance.",
        "citation_ids": ["NCT10000001"],
    }

    def _open(request, timeout):
        body = json.loads(request.data.decode())
        assert body["model"] == "medgemma-27b-it"
        assert request.full_url == "https://api.ai.it.ufl.edu/v1/chat/completions"
        return _chat(json.dumps(payload))

    return _open


def test_wrong_model_is_refused_before_keep_check(block_live):
    with pytest.raises(NavigatorError, match="Refusing model"):
        answer_kept_trial(
            None,
            "patient-1",
            "NCT10000001",
            "What does randomization mean?",
            _kept(),
            [],
            [],
            model="gemma-4-31b-it",
        )
    assert block_live == {"open": 0, "key": 0}


def test_patient_cannot_discuss_another_record(block_live):
    with pytest.raises(PermissionError):
        answer_kept_trial(
            _principal(),
            "patient-2",
            "NCT10000001",
            "What does randomization mean?",
            _kept(patient_id="patient-2"),
            ["Age >= 18 years and documented disease."],
            [],
        )
    assert block_live["open"] == 0


def test_unkept_trial_is_refused(block_live):
    with pytest.raises(PermissionError):
        answer_kept_trial(
            _principal(),
            "patient-1",
            "NCT10000001",
            "What does randomization mean?",
            _kept(kept=False),
            [],
            [],
        )
    assert block_live["key"] == 0


def test_two_current_kept_trials_are_refused(block_live):
    with pytest.raises(PermissionError, match="one current kept trial"):
        answer_kept_trial(
            _principal(role="provider", patient_id=None),
            "patient-1",
            "NCT10000001",
            "What does randomization mean?",
            [_kept(), _kept(trial_id="NCT10000002")],
            [],
            [],
        )
    assert block_live["open"] == 0


def test_trial_id_must_be_the_kept_trial(block_live):
    with pytest.raises(PermissionError):
        answer_kept_trial(
            _principal(),
            "patient-1",
            "NCT10000002",
            "What does randomization mean?",
            _kept(),
            [],
            [],
        )
    assert block_live["open"] == 0


def test_provider_may_discuss_the_one_kept_trial(monkeypatch):
    monkeypatch.setattr("src.navigator_client._open", _supported_open())
    result = answer_kept_trial(
        _principal(role="provider", patient_id=None),
        "patient-1",
        "NCT10000001",
        "What does randomization mean in this study?",
        _kept(),
        [{"source_id": "criterion-age", "statement": "Age >= 18 years and documented disease."}],
        [{"name": "age", "value": "62", "source_id": "fact-age"}],
    )
    assert result.grounded is True
    assert result.evidence_limited is False
    assert result.answer == "Randomization assigns participants by chance."
    assert [item.source_id for item in result.citations] == ["NCT10000001"]
    assert TOKEN not in result.answer
    assert TOKEN not in (result.error or "")


def test_unsupported_question_cites_sources_and_does_not_call_model(block_live):
    result = answer_kept_trial(
        _principal(),
        "patient-1",
        "NCT10000001",
        "Do I qualify for this trial, or is there another study?",
        _kept(),
        ["Age >= 18 years and documented disease."],
        [{"name": "age", "value": "62"}],
    )
    assert result.evidence_limited is True
    assert result.failed is False
    assert result.retryable is False
    assert result.grounded is False
    assert "not answered from the kept-trial evidence" in result.answer
    assert "qualify" not in result.answer.lower()
    assert "pembrolizumab" not in result.answer.lower()
    assert any("Age >= 18 years" in item.text for item in result.citations)
    assert any("pembrolizumab" in item.text for item in result.citations)
    assert block_live["open"] == 0


def test_other_trial_id_in_the_question_is_evidence_limited(block_live):
    result = answer_kept_trial(
        _principal(),
        "patient-1",
        "NCT10000001",
        "How does this compare with NCT99999999?",
        _kept(),
        [],
        [],
    )
    assert result.evidence_limited is True
    assert result.citations
    assert block_live["open"] == 0


def test_unsourced_model_claim_is_not_returned(monkeypatch):
    def _open(request, timeout):
        return _chat(
            json.dumps(
                {
                    "supported": True,
                    "answer": "You qualify because the hidden clinic already enrolled you.",
                    "citation_ids": ["NCT10000001"],
                }
            )
        )

    monkeypatch.setattr("src.navigator_client._open", _open)
    result = answer_kept_trial(
        _principal(),
        "patient-1",
        "NCT10000001",
        "What does randomization mean in this study?",
        _kept(),
        ["Age >= 18 years and documented disease."],
        [],
    )
    assert result.evidence_limited is True
    assert result.grounded is False
    assert "qualify" not in result.answer.lower()
    assert "enrolled" not in result.answer.lower()
    assert any("Age >= 18 years" in item.text for item in result.citations)


def test_unknown_citation_is_not_treated_as_support(monkeypatch):
    def _open(request, timeout):
        return _chat(
            json.dumps(
                {
                    "supported": True,
                    "answer": "The study pays travel from a source that was not supplied.",
                    "citation_ids": ["made-up-source"],
                }
            )
        )

    monkeypatch.setattr("src.navigator_client._open", _open)
    result = answer_kept_trial(
        _principal(),
        "patient-1",
        "NCT10000001",
        "Does the study pay travel?",
        _kept(),
        [],
        [],
    )
    assert result.evidence_limited is True
    assert "pays travel" not in result.answer
    assert result.citations


def test_model_http_failure_is_a_retryable_visible_failure(monkeypatch):
    opened = []

    def _open(request, timeout):
        opened.append(request.full_url)
        raise _http_error(503)

    monkeypatch.setattr("src.navigator_client._open", _open)
    result = answer_kept_trial(
        _principal(),
        "patient-1",
        "NCT10000001",
        "What does randomization mean in this study?",
        _kept(),
        ["Age >= 18 years and documented disease."],
        [],
    )
    assert result.failed is True
    assert result.retryable is True
    assert result.grounded is False
    assert result.evidence_limited is False
    assert result.citations == ()
    assert result.answer == "Navigator did not return an answer. Retry the question."
    assert "pembrolizumab" not in result.answer
    assert "hidden-body" not in result.answer
    assert TOKEN not in result.answer
    assert len(opened) == 5


def test_unusable_model_text_is_not_shown(monkeypatch):
    def _open(request, timeout):
        return _chat("The patient should enroll at the downtown clinic tomorrow.")

    monkeypatch.setattr("src.navigator_client._open", _open)
    result = answer_kept_trial(
        _principal(),
        "patient-1",
        "NCT10000001",
        "What does randomization mean in this study?",
        _kept(),
        [],
        [],
    )
    assert result.failed is True
    assert result.retryable is True
    assert "enroll" not in result.answer.lower()
    assert "downtown" not in result.answer.lower()
    assert "pembrolizumab" not in result.answer


def test_auth_failure_is_visible_and_not_retried(monkeypatch):
    opened = []

    def _open(request, timeout):
        opened.append(1)
        raise _http_error(401)

    monkeypatch.setattr("src.navigator_client._open", _open)
    result = answer_kept_trial(
        _principal(),
        "patient-1",
        "NCT10000001",
        "What does randomization mean in this study?",
        _kept(),
        [],
        [],
    )
    assert result.failed is True
    assert result.retryable is False
    assert "pembrolizumab" not in result.answer
    assert len(opened) == 1
