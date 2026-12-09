"""Visit voice bridge and peer loaders.

The records store is ``src.visit_records.api``. The discussion store is
``src.visit_discussion.api``. This package calls those imports when they
exist. It does not copy their stores into the page.
"""

from src.visit_voice.bridge import (
    fill_question,
    listen_widget,
    recognition_html,
    refuse_voice,
    synthesis_html,
    voice_may_edit,
)
from src.visit_voice.discuss import discuss_kept_trial
from src.visit_voice.fields import flatten_record
from src.visit_voice.peers import (
    EXPECTED_DISCUSSION,
    EXPECTED_RECORDS,
    accept_login,
    answer_kept_trial,
    authenticate,
    get_profile,
    list_patients,
    save_attachment,
    save_profile,
)
from src.visit_voice.storefront import get_study, list_studies

__all__ = [
    "EXPECTED_DISCUSSION",
    "EXPECTED_RECORDS",
    "accept_login",
    "answer_kept_trial",
    "authenticate",
    "discuss_kept_trial",
    "fill_question",
    "flatten_record",
    "get_profile",
    "get_study",
    "list_patients",
    "list_studies",
    "listen_widget",
    "recognition_html",
    "refuse_voice",
    "save_attachment",
    "save_profile",
    "synthesis_html",
    "voice_may_edit",
]
