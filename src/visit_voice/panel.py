"""Shared question controls. Each app supplies its own answer function."""

from uuid import uuid4

import streamlit as st

from ..visit_ia import captioned_replay
from .bridge import MAX_QUESTION, listen_widget, new_transcript


def reset_discussion():
    """Retire the frame, transcript and any cached answers together."""
    state = st.session_state
    state.discussion_answer = None
    state.discussion_trial_id = None
    state.discussion_cache = {}
    state.last_utterance = None
    state.spoken_draft = None
    state.voice_epoch = state.get("voice_epoch", 0) + 1


def question_panel(trial_id, ask, *, examples=()):
    """Render inside a fragment. Only a fresh final transcript can auto-submit."""
    state = st.session_state
    if state.get("discussion_trial_id") != trial_id:
        reset_discussion()
        state.discussion_trial_id = trial_id
    scope = f"{trial_id}_{state.get('voice_epoch', 0)}"
    mic = f"listen_{scope}"
    draft = f"question_{scope}"
    st.caption(
        "Use fictional details only. Your browser may send audio to a speech service. "
        "You can always type a question."
    )
    controls = st.container()
    left, right = st.columns(2)
    auto = left.toggle("Automatically ask after speaking", key=f"auto_{scope}")
    aloud = right.toggle("Read answers aloud", value=True, key=f"read_{scope}")

    # Streamlit puts the component value in Session State before rerunning the
    # fragment. Render the keyed frame once, after resolving any new answer.
    fresh = new_transcript(state.get(mic), state.get("last_utterance"))
    if fresh:
        state.last_utterance, state.spoken_draft = fresh
        state[draft] = state.spoken_draft
        state.discussion_answer = None

    example_clicked = False
    if examples:
        for column, (label, text) in zip(st.columns(len(examples)), examples):
            if column.button(label, key=f"example_{scope}_{label}", use_container_width=True):
                state[draft] = text
                state.spoken_draft = None
                example_clicked = True
    question = st.text_input(
        "Ask about this selected trial", key=draft, max_chars=MAX_QUESTION,
        placeholder="What phase is this study?",
    ).strip()
    submit = st.button("Get answer", key=f"ask_{scope}", type="primary")
    if submit and not question:
        st.info("Type or speak a question first.")
    play_id = ""
    if question and (submit or example_clicked or (fresh and auto)):
        state.discussion_answer = None
        via = "voice" if question == state.get("spoken_draft") else "text"
        try:
            with st.spinner("Checking the selected trial…"):
                result = ask(question, via)
        except PermissionError as exc:
            st.error(str(exc))
        else:
            if result["trial_id"] == trial_id:
                state.discussion_answer = result
                if aloud and not result.get("failed"):
                    play_id = uuid4().hex

    result = state.get("discussion_answer") or {}
    if result.get("trial_id") != trial_id:
        result = {}
    replay = captioned_replay(result.get("answer", ""))
    with controls:
        listen_widget(key=mic, answer="" if result.get("failed") else replay["spoken"], play_id=play_id)
    if result.get("failed"):
        st.error(replay["captions"])
    elif replay["captions"]:
        with st.container(border=True):
            st.markdown("**Answer**")
            st.text(replay["captions"])
            if result.get("sources"):
                with st.expander("Sources"):
                    for source in result["sources"]:
                        st.text(source)
