"""Shared language-model settings for the AI modules.

API key and base URL are read from, in order:
  1. environment variables CLOSE_TO_HOME_LLM_KEY and CLOSE_TO_HOME_LLM_BASE_URL
  2. .streamlit/secrets.toml in the project folder (read directly, so terminal
     scripts and `streamlit run` see the same values)
  3. Streamlit secrets, when running inside Streamlit (covers Community Cloud)
The base URL falls back to OpenAI only when none of these sets it.

The model name comes from the caller if given, otherwise from `llm.model` in
config.yaml, otherwise gpt-4o-mini.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

try:
    import tomllib
except ImportError:  # Python < 3.11
    tomllib = None

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SECRETS_FILE = PROJECT_ROOT / ".streamlit" / "secrets.toml"
CONFIG_FILE = PROJECT_ROOT / "config.yaml"
DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"
KEY_VAR = "CLOSE_TO_HOME_LLM_KEY"
URL_VAR = "CLOSE_TO_HOME_LLM_BASE_URL"


def _secrets_file() -> dict:
    if tomllib is None:
        return {}
    try:
        return tomllib.loads(SECRETS_FILE.read_text())
    except OSError:  # no secrets file
        return {}
    except ValueError as exc:  # TOMLDecodeError
        print(f"[WARNING] {SECRETS_FILE} is not valid TOML ({exc}); its values are ignored. "
              'Each line must look like  NAME = "value"  with straight double quotes.')
        return {}


def _streamlit_secrets() -> dict:
    if "streamlit" not in sys.modules:  # don't import Streamlit in terminal runs
        return {}
    try:
        import streamlit as st
        return {k: st.secrets.get(k) for k in (KEY_VAR, URL_VAR)}
    except Exception:  # noqa: BLE001  (no secrets configured)
        return {}


def _config_model() -> str | None:
    try:
        import yaml
        with CONFIG_FILE.open() as f:
            return ((yaml.safe_load(f) or {}).get("llm") or {}).get("model")
    except Exception:  # noqa: BLE001
        return None


def llm_settings(model: str | None = None) -> dict:
    """Return {"api_key", "base_url", "model"} for the OpenAI-compatible client."""
    key, url = os.environ.get(KEY_VAR), os.environ.get(URL_VAR)
    for source in (_secrets_file, _streamlit_secrets):
        if key and url:
            break
        values = source()
        key = key or values.get(KEY_VAR)
        url = url or values.get(URL_VAR)
    return {
        "api_key": key,
        "base_url": url or DEFAULT_BASE_URL,
        "model": model or _config_model() or DEFAULT_MODEL,
    }
