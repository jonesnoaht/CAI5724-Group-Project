"""Browser speech for the kept-trial question. Voice cannot mutate visit state."""

from __future__ import annotations

import html
import json
from pathlib import Path

_COMPONENT = Path(__file__).resolve().parent / 'listen_component'
MAX_QUESTION = 500

_BLOCKED = ("records", "flags", "kept selection", "save_profile", "save_attachment")


def voice_may_edit(action: str) -> bool:
    """Voice never edits records, flags, or the kept selection."""
    return False


def refuse_voice(action: str) -> None:
    raise PermissionError(f"Voice cannot edit {action}")


def fill_question(transcript: str | None) -> str:
    """Speech recognition fills the editable question. It does not submit a mutation."""
    if transcript is None:
        return ""
    return str(transcript).strip()


def recognition_html() -> str:
    """Return the same microphone markup the app serves."""
    return (_COMPONENT / "index.html").read_text(encoding="utf-8")


def synthesis_html(text: str) -> str:
    """Speak the same answer text the page shows. Does not change visit state."""
    spoken = json.dumps(text or "").replace("<", "\\u003c")
    visible = html.escape(text or "")
    return f"""
<div>{visible}</div>
<script>
(function () {{
  const text = {spoken};
  if (window.speechSynthesis && text) {{
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(new SpeechSynthesisUtterance(text));
  }}
}})();
</script>
"""


def blocked_actions() -> tuple[str, ...]:
    return _BLOCKED


_LISTEN = None


def listen_widget(*, key: str, answer: str = "", play_id: str = ""):
    """Keep one frame alive across fragment runs. A key change ends its audio."""
    global _LISTEN
    if _LISTEN is None:
        import streamlit.components.v1 as components
        _LISTEN = components.declare_component("cth_listen", path=str(_COMPONENT))
    return _LISTEN(key=key, answer=answer, play_id=play_id, max_length=MAX_QUESTION)


def new_transcript(event, last_id):
    """Ignore stale component values and malformed or overlong client input."""
    if not isinstance(event, dict):
        return None
    event_id, text = event.get("id"), event.get("text")
    if not isinstance(event_id, str) or not 1 <= len(event_id) <= 64 or event_id == last_id:
        return None
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_QUESTION:
        return None
    return event_id, fill_question(text)
