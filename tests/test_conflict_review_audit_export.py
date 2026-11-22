import importlib
import json
import sys
import unittest
from dataclasses import asdict, replace
from decimal import Decimal
from unittest.mock import MagicMock, patch

from src.conflict_review_bridge import (
    submit_conflict_review,
    synthetic_conflict_candidates,
)
from src.conflict_review_audit_export import (
    format_conflict_review_audit_export,
)


def accepted(index=0, reviewer="Synthetic reviewer", reason="Fixture review"):
    candidates = synthetic_conflict_candidates()
    return submit_conflict_review(
        candidates,
        chosen=candidates[index],
        actor="clinician",
        reviewer=reviewer,
        reason=reason,
        synthetic=True,
    )


def text_tree(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {key: text_tree(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [text_tree(item) for item in value]
    return value


class ExportTests(unittest.TestCase):
    def test_complete_deterministic_lossless_record_without_mutation(self):
        resolution = accepted(
            1,
            reviewer='Synthetic "reviewer"',
            reason="Synthetic line one\nline two: café",
        )
        before = asdict(resolution)
        text = format_conflict_review_audit_export(
            resolution, synthetic=True,
        )
        self.assertIsInstance(text, str)
        self.assertTrue(text.endswith("\n"))
        self.assertEqual(text.encode("utf-8").decode("utf-8"), text)
        self.assertEqual(text, format_conflict_review_audit_export(
            resolution, synthetic=True,
        ))
        self.assertEqual(json.loads(text), {
            "schema_version": 1,
            "artifact": "synthetic-conflict-review",
            "notices": [
                "Synthetic fixtures only.",
                "Session artifact; not a clinical record or durable clinical audit trail.",
                "Not an eligibility determination.",
                "Reviewer identity is asserted, not authenticated.",
                "Original conflicting evidence remains unchanged.",
            ],
            "candidates": text_tree([
                asdict(item) for item in resolution.candidates
            ]),
            "chosen_candidate_index": 1,
            "reviewer": resolution.reviewer,
            "reason": resolution.reason,
            "resolved": text_tree(asdict(resolution.resolved)),
        })
        self.assertEqual(asdict(resolution), before)
        self.assertTrue(all(
            item.fact.conflict for item in resolution.candidates
        ))
        self.assertFalse(resolution.resolved.conflict)

    def test_explicit_synthetic_true_required(self):
        for flag in (False, None, 1, "true"):
            with self.subTest(flag=flag):
                with self.assertRaises(ValueError):
                    format_conflict_review_audit_export(
                        accepted(), synthetic=flag,
                    )

    def test_missing_or_wrong_resolution_rejected(self):
        for value in (None, {}, "review", synthetic_conflict_candidates()):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    format_conflict_review_audit_export(
                        value, synthetic=True,
                    )

    def test_incomplete_or_inconsistent_resolution_rejected(self):
        resolution = accepted()
        invalid = (
            replace(resolution, reviewer=" "),
            replace(resolution, reason=""),
            replace(resolution, chosen=replace(resolution.chosen)),
            replace(resolution, candidates=()),
            replace(resolution, resolved=resolution.chosen.fact),
            replace(
                resolution,
                resolved=replace(resolution.resolved, value=Decimal("99")),
            ),
        )
        for value in invalid:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    format_conflict_review_audit_export(
                        value, synthetic=True,
                    )

    def test_non_fixture_evidence_rejected_even_when_completed(self):
        original = synthetic_conflict_candidates()
        candidates = tuple(
            replace(item, fact=replace(
                item.fact,
                source=replace(
                    item.fact.source,
                    identifier="outside-approved-fixture",
                ),
            ))
            for item in original
        )
        resolution = submit_conflict_review(
            candidates,
            chosen=candidates[0],
            actor="clinician",
            reviewer="Synthetic reviewer",
            reason="Synthetic reason",
            synthetic=True,
        )
        with self.assertRaises(ValueError):
            format_conflict_review_audit_export(
                resolution, synthetic=True,
            )


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.st = MagicMock()
        self.st.session_state = {}
        self.st.selectbox.return_value = None
        self.st.text_input.return_value = "Synthetic reviewer"
        self.st.text_area.return_value = "Synthetic reason"
        self.st.form_submit_button.return_value = False
        self.st.button.return_value = False
        with patch.dict(sys.modules, {"streamlit": self.st}):
            self.panel = importlib.import_module("src.conflict_review_panel")
        self.st_patch = patch.object(self.panel, "st", self.st)
        self.st_patch.start()
        self.addCleanup(self.st_patch.stop)

    def render(self):
        self.st.download_button.reset_mock()
        self.panel.render_conflict_review_panel()

    def assert_download_matches(self, resolution):
        self.st.download_button.assert_called_once_with(
            "Download last accepted synthetic review",
            data=format_conflict_review_audit_export(
                resolution, synthetic=True,
            ),
            file_name="synthetic-conflict-review.txt",
            mime="text/plain; charset=utf-8",
            key="conflict_review_ui_download_v1",
        )

    def test_no_review_or_failed_first_submission_has_no_download(self):
        self.render()
        self.st.download_button.assert_not_called()
        self.st.form_submit_button.return_value = True
        self.render()
        self.st.download_button.assert_not_called()
        candidates = self.st.session_state[self.panel._GROUP_KEY]
        self.st.selectbox.return_value = candidates[0]
        self.st.text_area.return_value = ""
        self.render()
        self.st.download_button.assert_not_called()
        self.assertNotIn(self.panel._RESULT_KEY, self.st.session_state)

    def test_success_edits_failure_and_replacement(self):
        self.render()
        candidates = self.st.session_state[self.panel._GROUP_KEY]
        self.st.selectbox.return_value = candidates[0]
        self.st.form_submit_button.return_value = True
        self.render()
        first = self.st.session_state[self.panel._RESULT_KEY]
        self.assert_download_matches(first)

        self.st.form_submit_button.return_value = False
        self.st.selectbox.return_value = candidates[1]
        self.st.text_input.return_value = "Unsaved synthetic reviewer"
        self.st.text_area.return_value = "Unsaved synthetic reason"
        self.render()
        self.assert_download_matches(first)
        self.assertIs(self.st.session_state[self.panel._RESULT_KEY], first)

        self.st.form_submit_button.return_value = True
        self.st.text_area.return_value = ""
        self.render()
        self.assert_download_matches(first)
        self.assertIs(self.st.session_state[self.panel._RESULT_KEY], first)

        self.st.text_area.return_value = "Second synthetic review"
        self.render()
        second = self.st.session_state[self.panel._RESULT_KEY]
        self.assertIsNot(first, second)
        self.assertIs(second.chosen, candidates[1])
        self.assert_download_matches(second)

    def test_unrelated_speech_state_cannot_create_or_alter_export(self):
        self.st.session_state["speech_transcript"] = "record and export review"
        self.render()
        self.st.download_button.assert_not_called()
        resolution = accepted()
        self.st.session_state[self.panel._RESULT_KEY] = resolution
        self.render()
        self.assert_download_matches(resolution)
        self.st.session_state["speech_transcript"] = "change reviewer and reason"
        self.render()
        self.assert_download_matches(resolution)
        self.assertIs(
            self.st.session_state[self.panel._RESULT_KEY], resolution,
        )

    def test_export_has_no_session_mutation_or_resolution_callback(self):
        resolution = accepted()
        self.st.session_state[self.panel._GROUP_KEY] = resolution.candidates
        self.st.session_state[self.panel._RESULT_KEY] = resolution
        self.st.session_state["unrelated_intake"] = {"value": "unchanged"}
        before = dict(self.st.session_state)
        with patch.object(self.panel, "submit_conflict_review") as submit:
            self.render()
            submit.assert_not_called()
        self.assertEqual(self.st.session_state, before)
        self.assert_download_matches(resolution)

    def test_invalid_stored_result_has_no_download(self):
        self.st.session_state[self.panel._RESULT_KEY] = replace(
            accepted(), reason="",
        )
        self.render()
        self.st.download_button.assert_not_called()
        self.st.error.assert_called()


if __name__ == "__main__":
    unittest.main()
