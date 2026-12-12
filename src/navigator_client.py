"""Navigator Toolkit client for Close to Home.

Embeddings and criterion review use UF Navigator local models only.
Chinese-model names are refused. The key is read, never printed.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

NAVIGATOR_BASE = "https://api.ai.it.ufl.edu/v1"
NAVIGATOR_PROVIDER = "navigator"
EMBED_MODEL = "nomic-embed-text-v1.5"
CHAT_MODEL = "medgemma-27b-it"
ENDPOINT_MODEL = {
    "/embeddings": EMBED_MODEL,
    "/chat/completions": CHAT_MODEL,
}
_BLOCKED_NAME_PARTS = ("qwen", "deepseek", "baichuan", "yi-", "chatglm")
_PINS = {
    "api.ai.it.ufl.edu": "128.227.36.199",
    "clinicaltrials.gov": "34.107.134.59",
}
_DNS_INSTALLED = False


class NavigatorError(RuntimeError):
    """A Navigator refusal or transport failure. The message never includes the key."""

    def __init__(self, message: str, *, retryable: bool = False, status: int | None = None):
        super().__init__(message)
        self.retryable = retryable
        self.status = status


def install_pinned_dns() -> None:
    """Use IPv4 pins when the demo namespace resolver hangs or returns no IPv4."""
    global _DNS_INSTALLED
    if _DNS_INSTALLED or os.environ.get("CLOSE_TO_HOME_PIN_DNS") != "1":
        return
    original = socket.getaddrinfo

    def pinned(host, port, *args, **kwargs):
        ip = _PINS.get(host)
        if ip:
            return original(ip, port, socket.AF_INET, socket.SOCK_STREAM)
        return original(host, port, *args, **kwargs)

    socket.getaddrinfo = pinned
    _DNS_INSTALLED = True


def assert_navigator_route(*, provider: str, model: str, endpoint: str) -> None:
    """Reject an unsupported provider, model, or endpoint pairing before any request."""
    if NAVIGATOR_BASE != "https://api.ai.it.ufl.edu/v1":
        raise NavigatorError("Refusing Navigator base URL")
    cleaned_provider = provider.strip().lower() if isinstance(provider, str) else ""
    if cleaned_provider != NAVIGATOR_PROVIDER:
        raise NavigatorError(f"Refusing provider: {provider}")
    if not isinstance(model, str) or not model.strip():
        raise NavigatorError("Refusing model: missing")
    cleaned_model = model.strip()
    lowered = cleaned_model.lower()
    if any(part in lowered for part in _BLOCKED_NAME_PARTS):
        raise NavigatorError(f"Refusing Chinese model name: {cleaned_model}")
    expected = ENDPOINT_MODEL.get(endpoint)
    if expected is None or cleaned_model != expected:
        raise NavigatorError(f"Refusing model {cleaned_model} for {endpoint}")


def navigator_key() -> str:
    env = os.environ.get("NAVIGATOR_API_KEY", "").strip()
    if env:
        return env
    key_file = Path(__file__).resolve().parents[1] / ".trial_index" / "navigator.key"
    if key_file.is_file():
        return key_file.read_text(encoding="utf-8").strip()
    raw = subprocess.check_output(
        ["gpg", "--decrypt", str(Path.home() / ".authinfo.gpg")],
        stderr=subprocess.DEVNULL,
    ).decode()
    for line in raw.splitlines():
        parts = line.split()
        if (
            len(parts) >= 6
            and parts[0] == "machine"
            and parts[1] == "api.ai.it.ufl.edu"
            and "password" in parts
        ):
            return parts[parts.index("password") + 1]
    raise RuntimeError("Navigator key is not available.")


def retryable_http_status(code: int) -> bool:
    """Gateway and rate-limit failures can be retried. Auth failures cannot."""
    return code in {429, 502, 503, 504}


def _open(request, timeout):
    """HTTP transport. Tests replace this. Routing checks happen before it runs."""
    return urllib.request.urlopen(request, timeout=timeout)


def _post(path: str, payload: dict, timeout: int, *, attempts: int = 5) -> dict:
    model = payload.get("model")
    provider = payload.get("provider", NAVIGATOR_PROVIDER)
    if not isinstance(model, str):
        model = "" if model is None else str(model)
    if not isinstance(provider, str):
        provider = ""
    assert_navigator_route(provider=provider, model=model, endpoint=path)
    outbound = {key: value for key, value in payload.items() if key != "provider"}
    install_pinned_dns()
    body = json.dumps(outbound).encode()
    request = urllib.request.Request(
        f"{NAVIGATOR_BASE}{path}",
        data=body,
        headers={
            "Authorization": f"Bearer {navigator_key()}",
            "Content-Type": "application/json",
        },
    )
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            with _open(request, timeout) as response:
                return json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            last_error = exc
            detail = exc.read().decode("utf-8", "replace")
            if "budget_exceeded" in detail or "Budget has been exceeded" in detail:
                raise NavigatorError("Navigator budget_exceeded", retryable=False, status=exc.code) from exc
            retryable = retryable_http_status(exc.code)
            if not retryable or attempt == attempts:
                raise NavigatorError(
                    f"Navigator {path} returned HTTP {exc.code}",
                    retryable=retryable,
                    status=exc.code,
                ) from exc
        except (urllib.error.URLError, TimeoutError, socket.timeout) as exc:
            last_error = exc
            if attempt == attempts:
                raise NavigatorError(f"Navigator {path} did not answer", retryable=True) from exc
        time.sleep(min(8, 2 ** (attempt - 1)))
    raise NavigatorError(f"Navigator {path} did not answer", retryable=True) from last_error


def embed_texts(
    texts: list[str],
    *,
    model: str = EMBED_MODEL,
    provider: str = NAVIGATOR_PROVIDER,
) -> list[list[float]]:
    """Embed with Navigator nomic. Fail closed if a vector length changes."""
    assert_navigator_route(provider=provider, model=model, endpoint="/embeddings")
    if not texts:
        return []
    data = _post(
        "/embeddings",
        {"model": model.strip(), "provider": provider, "input": texts},
        timeout=90,
    )
    rows = sorted(data.get("data") or [], key=lambda row: row.get("index", 0))
    vectors = [row["embedding"] for row in rows]
    if len(vectors) != len(texts):
        raise NavigatorError("Navigator returned a different number of embeddings than inputs.")
    width = len(vectors[0])
    if any(len(vector) != width for vector in vectors):
        raise NavigatorError("Navigator embedding length changed within one batch.")
    return vectors


def chat_completion(
    messages: list[dict],
    *,
    model: str = CHAT_MODEL,
    provider: str = NAVIGATOR_PROVIDER,
    timeout: int = 120,
    max_tokens: int = 700,
    attempts: int = 5,
) -> str:
    """Chat completion on medgemma only. Other models are refused before the request."""
    assert_navigator_route(provider=provider, model=model, endpoint="/chat/completions")
    data = _post(
        "/chat/completions",
        {
            "model": model.strip(),
            "provider": provider,
            "temperature": 0,
            "max_tokens": max_tokens,
            "messages": messages,
        },
        timeout=timeout,
        attempts=attempts,
    )
    try:
        content = data["choices"][0]["message"].get("content") or ""
    except (KeyError, IndexError, TypeError) as exc:
        raise NavigatorError("Navigator chat returned no content", retryable=True) from exc
    if not str(content).strip():
        raise NavigatorError("Navigator chat returned no content", retryable=True)
    return str(content)


def review_criteria(
    profile_text: str,
    statements: list[str],
    *,
    model: str = CHAT_MODEL,
    provider: str = NAVIGATOR_PROVIDER,
) -> list[dict]:
    """Ask MedGemma to label retrieved statements. This is not an eligibility determination."""
    assert_navigator_route(provider=provider, model=model, endpoint="/chat/completions")
    numbered = "\n".join(f"{i + 1}. {text}" for i, text in enumerate(statements))
    content = chat_completion(
        [
            {
                "role": "system",
                "content": (
                    "You label oncology eligibility statements against a saved profile. "
                    "Return only a JSON array. Each item has statement_index, status, and evidence. "
                    "status is met, not_met, or uncertain. "
                    "A missing profile fact is uncertain, not met and not absent. "
                    "Do not say the patient is eligible, qualifies, or should enroll."
                ),
            },
            {
                "role": "user",
                "content": f"Saved profile:\n{profile_text}\n\nStatements:\n{numbered}",
            },
        ],
        model=model,
        provider=provider,
        timeout=120,
    )
    return _parse_review(content, len(statements))


def _parse_review(content: str, count: int) -> list[dict]:
    text = content.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1]
        text = text.rsplit("```", 1)[0]
    start = text.find("[")
    end = text.rfind("]")
    if start < 0 or end < start:
        return [
            {"statement_index": i, "status": "uncertain", "evidence": "The reviewer did not return a statement label."}
            for i in range(count)
        ]
    rows = json.loads(text[start : end + 1])
    by_index = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        index = int(row.get("statement_index") or 0) - 1
        status = row.get("status") or "uncertain"
        if status not in {"met", "not_met", "uncertain"}:
            status = "uncertain"
        by_index[index] = {
            "statement_index": index,
            "status": status,
            "evidence": str(row.get("evidence") or "")[:240],
        }
    return [
        by_index.get(
            i,
            {"statement_index": i, "status": "uncertain", "evidence": "No label was returned for this statement."},
        )
        for i in range(count)
    ]
