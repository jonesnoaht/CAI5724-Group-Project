"""Ad-hoc answers for the one kept trial.

Production answering calls Navigator. Other providers are refused before a
request. There is no offline answer generator on this path.
"""

from __future__ import annotations

from .navigator_client import CHAT_MODEL, NAVIGATOR_PROVIDER, assert_navigator_route
from .visit_discussion.api import DiscussionAnswer, answer_kept_trial

QAAnswer = DiscussionAnswer


class QAAgent:
    """Grounded Q&A for the current kept trial.

    The public answer function enforces keep and ownership. This class does
    not invent a passage when Navigator is unavailable.
    """

    def __init__(self, llm_provider: str = NAVIGATOR_PROVIDER, model: str = CHAT_MODEL):
        assert_navigator_route(provider=llm_provider, model=model, endpoint="/chat/completions")
        self.llm_provider = llm_provider.strip().lower()
        self.model = model.strip()

    def answer(
        self,
        question: str,
        selected_trials: list | None = None,
        patient_history: str = "",
        user_role: str = "patient",
        *,
        principal=None,
        patient_id=None,
        trial_id=None,
        kept_trial=None,
        criteria=None,
        confirmed_facts=None,
    ) -> QAAnswer:
        """Answer through Navigator. Unused legacy arguments do not become evidence."""
        del selected_trials, patient_history, user_role
        assert_navigator_route(
            provider=self.llm_provider,
            model=self.model,
            endpoint="/chat/completions",
        )
        return answer_kept_trial(
            principal,
            patient_id,
            trial_id,
            question,
            kept_trial,
            criteria,
            confirmed_facts,
            model=self.model,
            provider=self.llm_provider,
        )
