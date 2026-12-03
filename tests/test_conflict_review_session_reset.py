import importlib
import sys
import unittest
from unittest.mock import patch

from src.conflict_review_bridge import (
    submit_conflict_review,
    synthetic_conflict_candidates,
)


def accepted(index=0):
    candidates = synthetic_conflict_candidates()
    return submit_conflict_review(
        candidates,
        chosen=candidates[index],
        actor="clinician",
        reviewer="Synthetic reviewer",
        reason="Fixture review",
        synthetic=True,
    )


class _Form:
    def __init__(self, owner, name):
        self.owner = owner
        self.name = name

    def __enter__(self):
        self.owner.form_depth += 1
        self.owner.forms.append(self.name)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.owner.form_depth -= 1
        return False


class StreamlitDouble:
    """Records widget calls. Button clicks only when explicitly armed."""

    def __init__(self):
        self.session_state = {}
        self.form_depth = 0
        self.forms = []
        self.button_calls = []
        self.button_clicked = False
        self.writes = []
        self.downloads = []
        self.texts = []
        self.selectbox_value = None
        self.text_input_value = ""
        self.text_area_value = ""
        self.submitted = False

    def form(self, name):
        return _Form(self, name)

    def button(self, label, **kwargs):
        self.button_calls.append({
            "label": label,
            "kwargs": dict(kwargs),
            "inside_form": self.form_depth > 0,
        })
        return self.button_clicked

    def write(self, value):
        self.writes.append(value)

    def text(self, value):
        self.texts.append(value)

    def download_button(self, label, **kwargs):
        self.downloads.append((label, kwargs))

    def selectbox(self, *args, **kwargs):
        return self.selectbox_value

    def text_input(self, *args, **kwargs):
        return self.text_input_value

    def text_area(self, *args, **kwargs):
        return self.text_area_value

    def form_submit_button(self, *args, **kwargs):
        return self.submitted

    def subheader(self, *args, **kwargs):
        return None

    def warning(self, *args, **kwargs):
        return None

    def caption(self, *args, **kwargs):
        return None

    def error(self, *args, **kwargs):
        return None

    def success(self, *args, **kwargs):
        return None

    def info(self, *args, **kwargs):
        return None


class SessionResetTests(unittest.TestCase):
    def setUp(self):
        self.st = StreamlitDouble()
        with patch.dict(sys.modules, {"streamlit": self.st}):
            self.panel = importlib.import_module("src.conflict_review_panel")
        self.st_patch = patch.object(self.panel, "st", self.st)
        self.st_patch.start()
        self.addCleanup(self.st_patch.stop)

    def reset(self, session_state):
        function = getattr(self.panel, "reset_conflict_review_session", None)
        self.assertTrue(
            callable(function),
            "reset_conflict_review_session is missing",
        )
        return function(session_state)

    def test_reset_removes_only_result_key_and_keeps_identity(self):
        resolution = accepted()
        candidates = synthetic_conflict_candidates()
        intake = {"age_years": object()}
        ranking = [object()]
        selection = [object()]
        speech = "do not clear speech"
        choice = object()
        reviewer_widget = object()
        reason_widget = object()
        unrelated = object()
        state = {
            self.panel._RESULT_KEY: resolution,
            self.panel._GROUP_KEY: candidates,
            "profile": intake,
            "form_values": {"age_years": "45"},
            "ranked": ranking,
            "selected_trials": selection,
            "speech_transcript": speech,
            "conflict_review_ui_choice_v1": choice,
            "conflict_review_ui_reviewer_v1": reviewer_widget,
            "conflict_review_ui_reason_v1": reason_widget,
            "unrelated": unrelated,
        }
        result = self.reset(state)
        self.assertIsNone(result)
        self.assertNotIn(self.panel._RESULT_KEY, state)
        self.assertIs(state[self.panel._GROUP_KEY], candidates)
        self.assertIs(state["profile"], intake)
        self.assertEqual(state["form_values"], {"age_years": "45"})
        self.assertIs(state["ranked"], ranking)
        self.assertIs(state["selected_trials"], selection)
        self.assertIs(state["speech_transcript"], speech)
        self.assertIs(state["conflict_review_ui_choice_v1"], choice)
        self.assertIs(state["conflict_review_ui_reviewer_v1"], reviewer_widget)
        self.assertIs(state["conflict_review_ui_reason_v1"], reason_widget)
        self.assertIs(state["unrelated"], unrelated)
        self.assertEqual(
            set(state),
            {
                self.panel._GROUP_KEY,
                "profile",
                "form_values",
                "ranked",
                "selected_trials",
                "speech_transcript",
                "conflict_review_ui_choice_v1",
                "conflict_review_ui_reviewer_v1",
                "conflict_review_ui_reason_v1",
                "unrelated",
            },
        )

    def test_reset_without_result_is_idempotent(self):
        candidates = synthetic_conflict_candidates()
        speech = "still here"
        state = {
            self.panel._GROUP_KEY: candidates,
            "speech_transcript": speech,
        }
        before = dict(state)
        first = self.reset(state)
        second = self.reset(state)
        self.assertIsNone(first)
        self.assertIsNone(second)
        self.assertEqual(state, before)
        self.assertIs(state[self.panel._GROUP_KEY], candidates)
        self.assertIs(state["speech_transcript"], speech)
        self.assertNotIn(self.panel._RESULT_KEY, state)

    def test_reset_does_not_call_submit_or_resolve(self):
        state = {
            self.panel._RESULT_KEY: accepted(),
            self.panel._GROUP_KEY: synthetic_conflict_candidates(),
        }
        with (
            patch("src.conflict_review_panel.submit_conflict_review") as panel_submit,
            patch("src.conflict_review_bridge.submit_conflict_review") as bridge_submit,
            patch("src.conflict_review_bridge.resolve_conflict") as bridge_resolve,
            patch("src.close_to_home.core.resolve_conflict") as core_resolve,
        ):
            result = self.reset(state)
        self.assertIsNone(result)
        self.assertNotIn(self.panel._RESULT_KEY, state)
        panel_submit.assert_not_called()
        bridge_submit.assert_not_called()
        bridge_resolve.assert_not_called()
        core_resolve.assert_not_called()

    def test_reset_button_only_when_review_exists_outside_form(self):
        self.panel.render_conflict_review_panel()
        self.assertEqual(self.st.button_calls, [])
        self.assertIn("conflict_review_form_v1", self.st.forms)

        self.st.session_state[self.panel._RESULT_KEY] = None
        self.panel.render_conflict_review_panel()
        self.assertEqual(self.st.button_calls, [])

        resolution = accepted()
        self.st.session_state[self.panel._RESULT_KEY] = resolution
        self.panel.render_conflict_review_panel()
        self.assertEqual(self.st.button_calls, [{
            "label": "Reset last accepted synthetic review",
            "kwargs": {"key": "conflict_review_ui_reset_v1"},
            "inside_form": False,
        }])
        self.assertIs(self.st.session_state[self.panel._RESULT_KEY], resolution)

    def test_reset_click_hides_last_accepted_display_and_download(self):
        candidates = synthetic_conflict_candidates()
        resolution = accepted()
        choice = object()
        speech = "leave speech"
        self.st.session_state[self.panel._GROUP_KEY] = candidates
        self.st.session_state[self.panel._RESULT_KEY] = resolution
        self.st.session_state["conflict_review_ui_choice_v1"] = choice
        self.st.session_state["speech_transcript"] = speech
        self.st.button_clicked = True
        with (
            patch("src.conflict_review_panel.submit_conflict_review") as panel_submit,
            patch("src.close_to_home.core.resolve_conflict") as core_resolve,
        ):
            self.panel.render_conflict_review_panel()
        panel_submit.assert_not_called()
        core_resolve.assert_not_called()
        self.assertNotIn(self.panel._RESULT_KEY, self.st.session_state)
        self.assertIs(self.st.session_state[self.panel._GROUP_KEY], candidates)
        self.assertIs(self.st.session_state["conflict_review_ui_choice_v1"], choice)
        self.assertIs(self.st.session_state["speech_transcript"], speech)
        self.assertEqual(self.st.downloads, [])
        self.assertNotIn(
            "Last accepted review — not unsaved form edits",
            self.st.writes,
        )
        self.assertNotIn("Chosen original evidence", self.st.writes)
        self.assertIn(
            "Original evidence — remains conflicting after review",
            self.st.writes,
        )
        self.assertTrue(any(
            isinstance(item, str) and item.startswith("Value:")
            for item in self.st.writes
        ))
        self.assertTrue(any(
            isinstance(item, str) and item.startswith("Source:")
            for item in self.st.writes
        ))

    def test_speech_transcript_cannot_clear_or_create_a_review(self):
        self.st.session_state["speech_transcript"] = (
            "Reset last accepted synthetic review and record a new one"
        )
        with patch.object(self.panel, "submit_conflict_review") as submit:
            self.panel.render_conflict_review_panel()
            submit.assert_not_called()
        self.assertNotIn(self.panel._RESULT_KEY, self.st.session_state)
        self.assertEqual(self.st.button_calls, [])

        resolution = accepted()
        candidates = self.st.session_state[self.panel._GROUP_KEY]
        self.st.session_state[self.panel._RESULT_KEY] = resolution
        self.st.session_state["speech_transcript"] = "clear the accepted review"
        self.st.button_clicked = False
        self.panel.render_conflict_review_panel()
        self.assertIs(self.st.session_state[self.panel._RESULT_KEY], resolution)
        self.assertIs(self.st.session_state[self.panel._GROUP_KEY], candidates)
        self.assertEqual(
            self.st.session_state["speech_transcript"],
            "clear the accepted review",
        )
        self.assertFalse(any(call["inside_form"] for call in self.st.button_calls))
