"""Anonymous, synthetic-only Streamlit entry point. See the README deployment note."""

import streamlit as st

from src.demo_cases import criterion_counts, demo_answer, load_cases
from src.visit_voice.panel import question_panel, reset_discussion


@st.cache_data(show_spinner=False)
def examples():
    # Only the immutable, public teaching materials enter the shared cache.
    return load_cases()


def select_trial(nct=None):
    reset_discussion()
    st.session_state.demo_trial = nct


def trial_card(item):
    nct = item["nct"]
    with st.container(border=True):
        rank = item["expected_rank"]
        label = f"Reference rank {rank}" if rank is not None else "Unranked example"
        st.caption(f"{label}   ·   {nct}   ·   {item['phase']}")
        st.markdown(f"**{item['title']}**")
        miles = item["nearest_site_miles_straight_line"]
        if miles is None:
            st.write("No recruiting U.S. site in this example.")
        else:
            radius = "inside" if item["within_search_radius"] else "outside"
            st.write(f"{miles:,} miles to the nearest listed site, {radius} the search radius.")
        st.caption(criterion_counts(item))
        st.button("Discuss this trial", key=f"choose_{nct}", on_click=select_trial, args=(nct,))


@st.fragment
def discuss(case, nct):
    def ask(question, via):
        return demo_answer(case, nct, question, via)

    question_panel(nct, ask, examples=(
        ("Study phase", "What phase is this trial?"),
        ("Sponsor", "Who sponsors this study?"),
        ("Nearest site", "Where is the nearest site?"),
    ))


def main():
    st.set_page_config(page_title="Close to Home · Public demo", page_icon="CT")
    st.html(
        """
        <style>
          .block-container { padding-top: 4.5rem; max-width: 52rem; }
          .demo-brand { display: flex; align-items: center; flex-wrap: wrap; gap: 0.7rem;
                        border-bottom: 2px solid #9e3b2f; padding-bottom: 0.45rem; }
          .demo-brand h1 { margin: 0; line-height: 1.25; padding: 0; font-size: 2rem; letter-spacing: -0.04em; }
          .demo-brand .demo-badge { background: #9e3b2f; color: white; padding: 0.3rem 0.65rem;
                             border-radius: 0.4rem; font-size: 0.75rem; font-weight: 650; }
          .stApp [data-testid="stCaptionContainer"] p { color: inherit; opacity: 1; }
          .stApp [data-testid="stCaptionContainer"] { color: inherit; opacity: 0.86; }
          [data-testid="stBaseButton-primary"] { background: #9e3b2f; border-color: #9e3b2f; }
          [data-testid="stBaseButton-primary"]:hover { background: #7f2e24; }
        </style>
        <div class="demo-brand"><h1>Close to Home</h1><span class="demo-badge">Public demo</span></div>
        """,
    )
    st.caption("Fictional patients and saved examples only. No live ranking or eligibility decisions.")
    cases = examples()
    case_id = st.selectbox(
        "Synthetic patient", list(cases), index=list(cases).index("CTH-04"),
        format_func=lambda key: f"{key}  ·  {cases[key]['name']}  ·  {cases[key]['diagnosis']}",
        key="demo_case", on_change=select_trial,
    )
    case = cases[case_id]
    st.write(f"Age {case['age']}  ·  {case['city']}, {case['state']}  ·  {case['radius']:,}-mile search radius")
    nct = st.session_state.get("demo_trial")
    if nct not in case["examples"]:
        st.subheader("Compare trial examples")
        st.caption("Choose a study to ask questions by voice or text. "
                   "Ranks and criterion labels come from the synthetic answer keys.")
        for example in case["examples"].values():
            trial_card(example["key"])
    else:
        item = case["examples"][nct]["key"]
        st.button("← Compare trials", on_click=select_trial)
        st.subheader("Ask about this trial")
        st.markdown(f"**{item['title']}**")
        st.caption(f"{nct}   ·   {criterion_counts(item)}")
        with st.expander("See the criteria and evidence"):
            for row in item["criteria"]:
                st.markdown(f"**{row['status'].replace('_', ' ').capitalize()}** · {row['criterion']}")
                st.caption(row["evidence"])
        discuss(case, nct)
        st.markdown(f"[View {nct} on ClinicalTrials.gov](https://clinicaltrials.gov/study/{nct})")
    st.divider()
    st.caption(f"ClinicalTrials.gov snapshot from {case['date']}. Site availability may have changed. "
               "Distances are straight-line estimates from city centers. "
               "Questions use stored facts and examples. No live model is connected.")


if __name__ == "__main__":
    main()
