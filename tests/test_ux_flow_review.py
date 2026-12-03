"""Rules of the flow review, checked on fixtures and on a schema run of this tree."""

from pathlib import Path

from ux_review.contrast import contrast_ratio
from ux_review.review import review_sources, review_tree

ROOT = Path(__file__).resolve().parents[1]

CLEAN_APP = '''
THEMES = {
    "light": {
        "bg": "#ffffff", "card": "#ffffff", "text": "#1a2a4a", "muted": "#1a2a4a",
        "primary": "#1a2a4a", "primary-dark": "#0f1a2a", "accent": "#1a2a4a",
        "ribbon": "#1a2a4a", "border": "#d4d8e0", "success": "#1a2a4a",
        "warning": "#1a2a4a", "danger": "#1a2a4a", "surface": "#ffffff",
    },
}
st.radio(
    "Page",
    ["Provider Dashboard"],
)
# PAGE — PATIENT VIEW
if not st.session_state.selected_trials:
    st.stop()
st.markdown("Voice Input")
selected_trials = [kept]
# PAGE — ABOUT
'''

CLEAN_CSS = '''
.stButton > button { color: white; background: var(--cth-primary); }
.cth-badge.met { background: var(--cth-success); color: white; }
'''


def test_black_on_white_is_21_to_1():
    assert round(contrast_ratio("#000000", "#ffffff"), 2) == 21.0


def test_identical_colors_are_1_to_1():
    assert round(contrast_ratio("#ff6b5d", "#ff6b5d"), 2) == 1.0


def test_voice_after_keep_is_not_a_block():
    review = review_sources(CLEAN_APP, CLEAN_CSS, panel="synthetic separate from typed intake")
    assert "voice_before_keep" not in {item.id for item in review.findings}


def test_voice_before_keep_blocks():
    app = CLEAN_APP.replace(
        "if not st.session_state.selected_trials:\n    st.stop()\nst.markdown(\"Voice Input\")",
        "st.markdown(\"Voice Input\")\nif not st.session_state.selected_trials:\n    st.stop()",
    )
    review = review_sources(app, CLEAN_CSS)
    assert any(item.id == "voice_before_keep" and item.severity == "block" for item in review.findings)


def test_prefilled_age_blocks():
    app = CLEAN_APP + '\nage = st.number_input("Age", value=int(fv.get("age") or 62))\n'
    review = review_sources(app, CLEAN_CSS)
    assert any(item.id == "default_age" for item in review.findings)


def test_live_review_names_the_page_radio():
    review = review_tree(ROOT)
    assert not any(item.id == "nav_unlabeled" and item.severity == "block" for item in review.findings)
    assert review.findings == []
    review = review_tree(ROOT)
    assert {step["id"] for step in review.steps} >= {
        "intake",
        "keep",
        "voice",
        "dual_read",
        "cleanup",
    }
    for item in review.findings:
        assert item.severity in {"block", "warn", "gap"}
        assert item.file
        assert item.next_check
