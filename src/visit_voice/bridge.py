"""Browser speech for the kept-trial question. Voice cannot mutate visit state."""

from __future__ import annotations

import html
import json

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
    """Speech recognition only. A denied microphone leaves the typed question usable."""
    return """
<div>
  <button type="button" id="cth-listen">Start Listening</button>
  <button type="button" id="cth-stop" hidden>Stop</button>
  <p id="cth-mic-note"></p>
  <div id="cth-transcript"></div>
</div>
<script>
(function () {
  const note = document.getElementById('cth-mic-note');
  const transcript = document.getElementById('cth-transcript');
  const start = document.getElementById('cth-listen');
  const stop = document.getElementById('cth-stop');
  const Ctor = window.SpeechRecognition || window.webkitSpeechRecognition;
  function denied(message) {
    note.textContent = message + ' Microphone denied. Type the question in the field below.';
    start.hidden = true;
  }
  if (!Ctor) {
    denied('Speech recognition is not available in this browser.');
    return;
  }
  const recognition = new Ctor();
  recognition.lang = 'en-US';
  recognition.interimResults = false;
  recognition.onerror = function (event) {
    if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
      denied('Microphone denied.');
    }
  };
  recognition.onresult = function (event) {
    let text = '';
    for (let i = 0; i < event.results.length; i++) {
      text += event.results[i][0].transcript;
    }
    transcript.textContent = text.trim();
    if (window.Streamlit && window.Streamlit.setComponentValue) {
      window.Streamlit.setComponentValue(text.trim());
    }
  };
  start.onclick = function () {
    recognition.start();
    start.hidden = true;
    stop.hidden = false;
  };
  stop.onclick = function () { recognition.stop(); };
})();
</script>
"""


def synthesis_html(text: str) -> str:
    """Speak the same answer text the page shows. Does not change visit state."""
    spoken = json.dumps(text or "")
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


def listen_widget() -> str:
    """Return the browser transcript. An empty string means no transcript yet."""
    global _LISTEN
    if _LISTEN is None:
        import streamlit.components.v1 as components
        from pathlib import Path

        _LISTEN = components.declare_component(
            "cth_listen",
            path=str(Path(__file__).resolve().parent / "listen_component"),
        )
    value = _LISTEN(default="")
    if isinstance(value, str):
        return value.strip()
    return ""
