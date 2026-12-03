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
EMBED_MODEL = "nomic-embed-text-v1.5"
CHAT_MODEL = "medgemma-27b-it"
ALLOWED_MODELS = {EMBED_MODEL, CHAT_MODEL, "gemma-4-31b-it", "sfr-embedding-mistral"}
_PINS = {
    "api.ai.it.ufl.edu": "128.227.36.199",
    "clinicaltrials.gov": "34.107.134.59",
}
_DNS_INSTALLED = False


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


def _refuse(model: str) -> None:
    lowered = model.lower()
    if any(name in lowered for name in ("qwen", "deepseek", "baichuan", "yi-", "chatglm")):
        raise RuntimeError(f"Refusing Chinese model name: {model}")
    if model not in ALLOWED_MODELS:
        raise RuntimeError(f"Model is not on the Navigator local allowlist: {model}")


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


def _post(path: str, payload: dict, timeout: int) -> dict:
    install_pinned_dns()
    _refuse(str(payload.get("model") or ""))
    body = json.dumps(payload).encode()
    request = urllib.request.Request(
        f"{NAVIGATOR_BASE}{path}",
        data=body,
        headers={
            "Authorization": f"Bearer {navigator_key()}",
            "Content-Type": "application/json",
        },
    )
    last_error: Exception | None = None
    for attempt in range(5):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            last_error = exc
            detail = exc.read().decode("utf-8", "replace")
            if "budget_exceeded" in detail or "Budget has been exceeded" in detail:
                raise RuntimeError("Navigator budget_exceeded") from exc
            if not retryable_http_status(exc.code) or attempt == 4:
                raise RuntimeError(f"Navigator {path} returned HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, socket.timeout) as exc:
            last_error = exc
            if attempt == 4:
                raise RuntimeError(f"Navigator {path} did not answer") from exc
        time.sleep(min(8, 2 ** attempt))
    raise RuntimeError(f"Navigator {path} did not answer") from last_error


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed with Navigator nomic. Fail closed if a vector length changes."""
    if not texts:
        return []
    data = _post("/embeddings", {"model": EMBED_MODEL, "input": texts}, timeout=90)
    rows = sorted(data.get("data") or [], key=lambda row: row.get("index", 0))
    vectors = [row["embedding"] for row in rows]
    if len(vectors) != len(texts):
        raise RuntimeError("Navigator returned a different number of embeddings than inputs.")
    width = len(vectors[0])
    if any(len(vector) != width for vector in vectors):
        raise RuntimeError("Navigator embedding length changed within one batch.")
    return vectors


def review_criteria(profile_text: str, statements: list[str]) -> list[dict]:
    """Ask MedGemma to label retrieved statements. This is not an eligibility determination."""
    numbered = "\n".join(f"{i + 1}. {text}" for i, text in enumerate(statements))
    payload = {
        "model": CHAT_MODEL,
        "temperature": 0,
        "max_tokens": 700,
        "messages": [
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
    }
    data = _post("/chat/completions", payload, timeout=120)
    content = data["choices"][0]["message"].get("content") or ""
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
