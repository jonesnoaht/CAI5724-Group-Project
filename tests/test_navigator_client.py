"""Navigator routing tests. HTTP is stubbed; these must not call the live API."""

import io
import json
from pathlib import Path

import pytest
import urllib.error

from src.navigator_client import (
    CHAT_MODEL,
    EMBED_MODEL,
    NAVIGATOR_BASE,
    NavigatorError,
    chat_completion,
    embed_texts,
    review_criteria,
)

ROOT = Path(__file__).resolve().parents[1]


class _Response:
    def __init__(self, payload):
        self._payload = payload

    def read(self):
        return json.dumps(self._payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


def _http_error(code, body=b"{}"):
    return urllib.error.HTTPError(
        f"{NAVIGATOR_BASE}/embeddings",
        code,
        "err",
        hdrs={},
        fp=io.BytesIO(body),
    )


@pytest.fixture(autouse=True)
def block_live(monkeypatch):
    calls = {"open": 0, "key": 0}

    def boom(*_args, **_kwargs):
        calls["open"] += 1
        raise AssertionError("live Navigator API must not be called")

    def key():
        calls["key"] += 1
        return "test-token"

    monkeypatch.setattr("src.navigator_client._open", boom)
    monkeypatch.setattr("src.navigator_client.navigator_key", key)
    monkeypatch.setattr("src.navigator_client.time.sleep", lambda *_a, **_k: None)
    return calls


def test_example_config_pins_navigator_models():
    text = (ROOT / "config.example.yaml").read_text(encoding="utf-8")
    assert "provider: navigator" in text
    assert "model: medgemma-27b-it" in text
    assert "model: nomic-embed-text-v1.5" in text
    assert "base_url: https://api.ai.it.ufl.edu/v1" in text
    assert "provider: mock" not in text
    assert "gpt-4o-mini" not in text
    assert "sentence-transformers" not in text
    assert "sk-" not in text


def test_constants_are_the_only_accepted_pair():
    assert NAVIGATOR_BASE == "https://api.ai.it.ufl.edu/v1"
    assert EMBED_MODEL == "nomic-embed-text-v1.5"
    assert CHAT_MODEL == "medgemma-27b-it"
    import src.navigator_client as client

    assert not hasattr(client, "ALLOWED_MODELS")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"model": "medgemma-27b-it"},
        {"model": "gemma-4-31b-it"},
        {"model": "sfr-embedding-mistral"},
        {"model": "qwen2.5"},
        {"provider": "openai"},
        {"provider": "anthropic"},
        {"provider": "mock"},
    ],
)
def test_embed_texts_rejects_other_routes_before_request(block_live, kwargs):
    with pytest.raises(NavigatorError):
        embed_texts(["age 62"], **kwargs)
    assert block_live == {"open": 0, "key": 0}


@pytest.mark.parametrize(
    "kwargs",
    [
        {"model": "nomic-embed-text-v1.5"},
        {"model": "gemma-4-31b-it"},
        {"model": "sfr-embedding-mistral"},
        {"provider": "mock"},
        {"provider": "openai"},
    ],
)
def test_review_criteria_rejects_other_routes_before_request(block_live, kwargs):
    with pytest.raises(NavigatorError):
        review_criteria("age 62", ["Age >= 18 years"], **kwargs)
    assert block_live == {"open": 0, "key": 0}


def test_embed_texts_posts_only_nomic(monkeypatch, block_live):
    seen = {}

    def _open(request, timeout):
        seen["url"] = request.full_url
        seen["body"] = json.loads(request.data.decode())
        seen["timeout"] = timeout
        return _Response({"data": [{"index": 0, "embedding": [0.1, 0.2]}]})

    monkeypatch.setattr("src.navigator_client._open", _open)
    vectors = embed_texts(["age 62"])
    assert vectors == [[0.1, 0.2]]
    assert seen["url"] == "https://api.ai.it.ufl.edu/v1/embeddings"
    assert seen["body"] == {"model": "nomic-embed-text-v1.5", "input": ["age 62"]}
    assert block_live["open"] == 0
    assert block_live["key"] == 1


def test_review_criteria_posts_only_medgemma(monkeypatch):
    seen = {}

    def _open(request, timeout):
        seen["url"] = request.full_url
        seen["body"] = json.loads(request.data.decode())
        return _Response(
            {
                "choices": [
                    {
                        "message": {
                            "content": '[{"statement_index": 1, "status": "uncertain", "evidence": "age not compared"}]'
                        }
                    }
                ]
            }
        )

    monkeypatch.setattr("src.navigator_client._open", _open)
    rows = review_criteria("age 62", ["Age >= 18 years"])
    assert rows[0]["status"] == "uncertain"
    assert seen["url"] == "https://api.ai.it.ufl.edu/v1/chat/completions"
    assert seen["body"]["model"] == "medgemma-27b-it"
    assert seen["body"]["temperature"] == 0
    assert "provider" not in seen["body"]


def test_chat_completion_refuses_embed_model_before_request(block_live):
    with pytest.raises(NavigatorError):
        chat_completion([{"role": "user", "content": "hi"}], model=EMBED_MODEL)
    assert block_live == {"open": 0, "key": 0}


def test_retryable_http_failure_does_not_invent_vectors(monkeypatch):
    opened = []

    def _open(request, timeout):
        opened.append(request.full_url)
        raise _http_error(503, b"upstream")

    monkeypatch.setattr("src.navigator_client._open", _open)
    with pytest.raises(NavigatorError) as caught:
        embed_texts(["age 62"])
    assert caught.value.retryable is True
    assert caught.value.status == 503
    assert len(opened) == 5
    assert "upstream" not in str(caught.value)


def test_auth_http_failure_is_not_retried(monkeypatch):
    opened = []

    def _open(request, timeout):
        opened.append(1)
        raise _http_error(401, b"no")

    monkeypatch.setattr("src.navigator_client._open", _open)
    with pytest.raises(NavigatorError) as caught:
        embed_texts(["age 62"])
    assert caught.value.retryable is False
    assert len(opened) == 1
