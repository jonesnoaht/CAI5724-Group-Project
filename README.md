# Close to Home: Clinical Trial Matching & Patient Education

AI Design Project — CAI 5724 (University of Florida)

## Team
- Noah Jones (Med coding experience)
- Cameron Wilson (Low coding — FDA Oncology Center of Excellence / USPHS)
- Guynacci Bonhomme (Low coding)
- James Jobczynski (Low coding — Baptist Health)

## Problem
Community and rural oncologists lack a point-of-care way to match a specific patient to open clinical trials. Eligibility screening is a manual 30+ minute chart-review task per patient per trial. Meanwhile, patient-facing trial materials are written at Flesch-Kincaid grade 16–19, far above the recommended grade 6–8. This prototype addresses both sides: **ranking trials for an individual patient with criterion-by-criterion reasoning**, and **plain-language explanations** for patients.

## System (4 AI modules)
1. **Intake Extraction** — turns free-text/form input into a structured patient profile, flagging missing fields.
2. **Trial Ranking** — pre-filters recruiting U.S. oncology trials via the ClinicalTrials.gov API, scores eligibility with embeddings + fixed numeric checks, outputs met / not-met / uncertain flags per criterion.
3. **Plain-Language Explanation** — clinician and patient-facing summaries; patient version targets grade ≤8 readability with an automatic rewrite loop.
4. **Ad-hoc Answers** — cited, grounded Q&A with guardrails so patient answers never add unselected trials.

## Data (all public / de-identified / synthetic)
- ClinicalTrials.gov API — https://clinicaltrials.gov/api-info
- mCODE / TrialGPT synthetic oncology benchmark
- NCI Dictionary of Cancer Terms (English + Spanish)

**Brand assets**: `src/assets/close-to-home-logo.png` — logo displayed in header and sidebar.

## Getting started (local development)

```bash
# 1. Create a virtual environment
python -m venv .venv
source .venv/bin/activate   # macOS/Linux
# .venv\Scripts\activate    # Windows

# 2. Install dependencies
pip install -r requirements.txt
# Includes streamlit-antd-components for Ant Design UI cards, badges, and stat cards
# Includes streamlit-folium for the trial location map
# Logo: src/assets/close-to-home-logo.png (navy/orange brand palette)

# 3. Copy the config template and add your keys
cp config.example.yaml config.yaml
# Edit config.yaml with your settings (LLM API key, search radius, etc.)

# 4. Run the matching MVP notebook
# open notebooks/01_matching_mvp.ipynb in Jupyter, or run:
python -m src.clinicaltrials_client --fetch-sample

# 5. Launch the Streamlit demo
streamlit run streamlit_app.py
```

## Git workflow (build locally, push to branch)
```bash
git checkout -b bionic/dev-phase-1
# ... make changes ...
git add .
git commit -m "Phase 1: matching MVP foundation"
git push origin bionic/dev-phase-1
```

## Documentation

The docs site source is `docs/` with `mkdocs.yml` and `.readthedocs.yaml`. Build it locally with:

```bash
nix-shell -p 'python312.withPackages (ps: [ ps.mkdocs ps.mkdocs-material ])' --run 'mkdocs build -d /tmp/close-to-home-mkdocs-site'
```

Read the Docs builds that same config when this branch is connected to a project. Connecting the GitHub repository is a separate step on readthedocs.org.

The visit walkthrough is `docs/provider-walkthrough.md`. The running page radio is **Patient workspace**, **Matching**, and **About & Safety**. Screenshots in `docs/images/` are from an earlier Provider Dashboard.

## Visit shell

Class app: `https://nixos-1.tail3ccf11.ts.net:8443/`. Class docs: `https://nixos-1.tail3ccf11.ts.net/`.

The page has a patient login and a provider login. A patient sees only that patient's saved profile. A provider sees the saved profiles. There is no role selector that grants provider. Authored record details are labeled editable fields. A saved profile opens when it is selected.

Find matching trials uses the saved store. The Matching page includes a paginated list of stored studies and an NCT lookup. The page does not start a corpus download.

Discussion of the one kept trial has a text question and a voice question. Speech recognition fills the editable question. Both paths use the same answer call. Browser speech synthesis speaks the answer, and the page shows that text and its sources. Voice cannot edit records, flags, or the kept selection. The text path still works if the microphone is denied.

Partial in this checkout: FHIR and C-CDA intake, a private Qdrant index, prose-criterion labeling, the curator explanation store, pill-bottle photos, visual page retrieval, a full visit export, and TrialGPT or mCODE evaluation numbers.

## UX flow review

The visit review lives in `ux_review/`. It checks the keep gate, invented intake defaults, and contrast. It does not call a model.

```bash
./.venv/bin/python -m ux_review
```

Read `ux_review/README.md` before changing patient-facing screens. A blocking finding is a failed change even if the screen looks better.
