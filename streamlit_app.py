"""Close to Home — Clinical Trial Matching & Patient Education.

Modern SaaS-dashboard UI inspired by AIR TCG Manager:
- Gradient hero with stat badges
- Clean card grids with hover states
- Live status indicators
- Dark / light mode toggle
- High-contrast primary CTAs
- Provider + Patient pages

Run locally:  streamlit run streamlit_app.py
"""

from __future__ import annotations

import io
import json
import math
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components
import yaml
import folium
from streamlit_folium import st_folium

from src.clinicaltrials_client import ClinicalTrialsClient, TrialRecord
from src.patient_schema import PatientProfile, missing_required, REQUIRED_FIELDS
from src.intake import IntakeExtractor
from src.ranking import TrialRanker, RankedTrial, matches_cancer_type
from src.explanations import ExplanationGenerator
from src.qa_agent import QAAgent
from src.geo import city_coords, nearest_site
from src import ui_components as sac_ui
from src.conflict_review_panel import render_conflict_review_panel
from src.loaded_profiles import (
    form_values_from_profile,
    list_gold_profile_choices,
    profile_from_gold_file,
)

# ---------------------------------------------------------------------------
# Optional document parsers
# ---------------------------------------------------------------------------
try:
    import pypdf
    HAS_PYPDF = True
except ImportError:  # pragma: no cover
    HAS_PYPDF = False

try:
    import docx
    HAS_DOCX = True
except ImportError:  # pragma: no cover
    HAS_DOCX = False


# ---------------------------------------------------------------------------
# Theme engine — oncology teal + awareness ribbon pink
# ---------------------------------------------------------------------------
THEMES = {
    "light": {
        "bg": "#ffffff",        # clean white background
        "card": "#f8f9fa",      # very light gray card
        "text": "#1a2a4a",      # deep navy text (from logo house outline)
        "muted": "#5a6b8c",     # slate blue-gray
        "primary": "#1a2a4a",   # deep navy primary (logo color)
        "primary-dark": "#0f1a2a",
        "accent": "#ff6b5d",    # vibrant orange-coral (logo "Home" color)
        "ribbon": "#b91c1c",    # awareness ribbon; white label needs 4.5:1
        "border": "#d4d8e0",    # light steel border
        "success": "#2d6a4f",
        "warning": "#ff6b5d",   # navy text on this fill is 5.10:1; do not darken
        "danger": "#c0392b",    # white label is 5.44:1
        "surface": "#f0f2f5",   # light surface
        "gradient": "none",     # minimized: no gradient
    },
    "dark": {
        "bg": "#0a0f1e",        # deep navy background (near-black navy)
        "card": "#16213e",      # slightly lighter navy card
        "text": "#ffffff",      # pure white text
        "muted": "#8a9bb8",     # soft slate
        "primary": "#b91c1c",    # white label is 6.47:1
        "primary-dark": "#7f1d1d",  # pressed button; white label is 10.02:1
        "accent": "#ff8a7e",    # lighter orange accent
        "ribbon": "#b91c1c",    # awareness ribbon; white label is 6.47:1
        "border": "#2a3a5e",    # dark navy border
        "success": "#2d6a4f",
        "warning": "#9b1c1c",   # theme text is white; 8.15:1
        "danger": "#a82214",    # white label is 7.23:1
        "surface": "#0f1a2e",   # dark surface
        "gradient": "none",     # minimized: no gradient
    },
}

if "theme" not in st.session_state:
    st.session_state.theme = "light"

T = THEMES[st.session_state.theme]

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Close to Home — Clinical Trial Matching",
    layout="wide",
    initial_sidebar_state="expanded",
)
st.caption(
    "Prescreening aid for the course demo. A failed numeric cutoff stays not met. "
    "Similarity, a keep action, and this page are not an eligibility determination "
    "and not proof of security or clinical performance."
)

# ---------------------------------------------------------------------------
# Inject custom CSS
# ---------------------------------------------------------------------------
# Inject custom CSS (read from file, substitute theme variables — no f-strings)
_css_path = Path(__file__).parent / "src" / "styles.css"
_css = _css_path.read_text(encoding="utf-8")
_theme = {
    "__CTH_BG__": T["bg"],
    "__CTH_CARD__": T["card"],
    "__CTH_TEXT__": T["text"],
    "__CTH_MUTED__": T["muted"],
    "__CTH_PRIMARY__": T["primary"],
    "__CTH_PRIMARY_DARK__": T["primary-dark"],
    "__CTH_ACCENT__": T["accent"],
    "__CTH_RIBBON__": T["ribbon"],
    "__CTH_BORDER__": T["border"],
    "__CTH_SUCCESS__": T["success"],
    "__CTH_WARNING__": T["warning"],
    "__CTH_DANGER__": T["danger"],
    "__CTH_SURFACE__": T["surface"],
    "__CTH_GRADIENT__": T["gradient"],
    "__CTH_LOGO_BG__": "white" if st.session_state.theme == "dark" else "transparent",
}
for _k, _v in _theme.items():
    _css = _css.replace(_k, _v)
st.markdown(
    f"<style>{_css}</style>", unsafe_allow_html=True,
)
# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
@st.cache_resource
def load_config():
    path = Path("config.yaml")
    if path.exists():
        with open(path) as f:
            return yaml.safe_load(f)
    return {
        "search": {"default_radius_miles": 100, "max_results_shown": 10},
        "readability": {"max_grade": 8},
        "ui": {"app_title": "Close to Home"},
    }


CONFIG = load_config()

# ---------------------------------------------------------------------------
# City coordinates (lat, lon) for distance demo
# ---------------------------------------------------------------------------
# Patient town coordinates and the nearest-site math live in src/geo.py.
# Trial site coordinates come from each ClinicalTrials.gov location's geoPoint.


def trial_distance_miles(trial: TrialRecord, city: str, state: str):
    """Straight-line miles to the trial's nearest enrolling U.S. site, or None if unknown."""
    patient = city_coords(city, state)
    if patient is None:
        return None
    miles, _, _ = nearest_site(trial.locations, *patient)
    return miles


def site_label(trial: TrialRecord, profile) -> str:
    """'Facility, City, State' for the nearest enrolling U.S. site (the one the
    distance refers to), else the first listed site, else '?'."""
    loc = None
    patient = city_coords(profile.location_city, profile.location_state) if profile else None
    if patient is not None:
        _, loc, _ = nearest_site(trial.locations, *patient)
    if loc is None and trial.locations:
        loc = trial.locations[0]
    if not loc:
        return "?"
    return ", ".join(x for x in (loc.get("facility"), loc.get("city"), loc.get("state")) if x) or "?"


# ---------------------------------------------------------------------------
# Trial map
# ---------------------------------------------------------------------------

def create_trial_map(profile: PatientProfile, trials: list) -> folium.Map:
    """Create a folium map showing patient location and nearby trial sites."""
    patient = city_coords(profile.location_city, profile.location_state)
    if patient is None:
        # Default center if city not found
        m = folium.Map(location=[39.8283, -98.5795], zoom_start=4, tiles="OpenStreetMap")
        return m

    plat, plon = patient
    radius = profile.search_radius_miles or 100

    m = folium.Map(location=[plat, plon], zoom_start=7, tiles="OpenStreetMap")

    # Patient marker
    folium.Marker(
        [plat, plon],
        popup=f"<b>Patient Location</b><br>{profile.location_city}, {profile.location_state}",
        tooltip="Patient",
        icon=folium.Icon(color="red", icon="user", prefix="fa"),
    ).add_to(m)

    # Radius circle
    folium.Circle(
        location=[plat, plon],
        radius=radius * 1609.34,  # miles to meters
        color="#1b3a5b",
        fill=True,
        fill_opacity=0.15,
        weight=2,
        popup=f"{radius}-mile search radius",
    ).add_to(m)

    # Trial markers
    for rt in trials[:10]:
        t = rt.trial
        d = getattr(rt, "distance_miles", None)
        if d is None:
            continue
        # Marker at the nearest enrolling site (same site the distance refers to)
        _, loc, coords = nearest_site(t.locations, plat, plon)
        if coords is None:
            continue
        tlat, tlon = coords
        site = ", ".join(x for x in (loc.get("facility"), loc.get("city"), loc.get("state")) if x)
        folium.Marker(
            [tlat, tlon],
            popup=(
                f"<b>{t.nct_id}</b><br>"
                f"{t.title[:60]}...<br>"
                f"{site}<br>"
                f"{d:.0f} miles away (straight line)<br>"
                f"Score: {rt.score:.2f}"
            ),
            tooltip=f"{t.nct_id} ({d:.0f} mi)",
            icon=folium.Icon(color="green", icon="hospital-o", prefix="fa"),
        ).add_to(m)
        # Draw line from patient to trial
        folium.PolyLine(
            [(plat, plon), (tlat, tlon)],
            color="#c8503b",
            weight=2,
            opacity=0.5,
            popup=f"{d:.0f} miles",
        ).add_to(m)

    return m


# ---------------------------------------------------------------------------
# Document parsing
# ---------------------------------------------------------------------------
def pdf_dual_reads(data: bytes) -> tuple[str, str]:
    """Return the PDF text layer and a separate OCR read.

    The OCR read stays empty when no OCR engine is available. It is never
    copied from the text layer.
    """
    text_layer = ""
    if HAS_PYPDF:
        reader = pypdf.PdfReader(io.BytesIO(data))
        parts = []
        for page in reader.pages:
            try:
                parts.append(page.extract_text() or "")
            except Exception:
                parts.append("")
        text_layer = "\n".join(parts)
    ocr_text = ""
    try:
        import pytesseract  # noqa: F401
    except ImportError:
        return text_layer, ocr_text
    return text_layer, ocr_text


def parse_uploaded_file(uploaded_file) -> str:
    name = uploaded_file.name.lower()
    data = uploaded_file.read()

    if name.endswith((".txt", ".md")):
        return data.decode("utf-8", errors="ignore")

    if name.endswith(".pdf"):
        if not HAS_PYPDF:
            return "[PDF parsing requires pypdf. Install requirements.txt.]"
        reader = pypdf.PdfReader(io.BytesIO(data))
        parts = []
        for page in reader.pages:
            try:
                parts.append(page.extract_text() or "")
            except Exception:
                parts.append("")
        return "\n".join(parts)

    if name.endswith(".docx"):
        if not HAS_DOCX:
            return "[DOCX parsing requires python-docx. Install requirements.txt.]"
        d = docx.Document(io.BytesIO(data))
        return "\n".join(p.text for p in d.paragraphs)

    return "[Unsupported file type. Please upload .txt, .pdf, or .docx.]"


def auto_extract_from_text(notes: str, radius_miles: int) -> PatientProfile:
    extractor = IntakeExtractor(provider=CONFIG["llm"]["provider"])
    return extractor.extract(notes, radius_miles=radius_miles)


# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------
def _init_state():
    st.session_state.setdefault("trials", [])
    st.session_state.setdefault("profile", None)
    st.session_state.setdefault("ranked", [])
    st.session_state.setdefault("search_summary", None)
    st.session_state.setdefault("selected_trials", [])
    st.session_state.setdefault("explanation", None)
    st.session_state.setdefault("page", "Provider Dashboard")
    st.session_state.setdefault("followups_answered", {})
    st.session_state.setdefault("uploaded_notes_text", "")
    st.session_state.setdefault("form_values", {})
    st.session_state.setdefault("applied_vignette_path", "")
    st.session_state.setdefault("form_nonce", 0)


_init_state()

# ---------------------------------------------------------------------------
# Hero header — logo centered at top of page
# ---------------------------------------------------------------------------
col_logo1, col_logo2, col_logo3 = st.columns([1, 2, 1])
with col_logo2:
    st.image("src/assets/close-to-home-logo.png", width=500)

# Stat badges row (mock/demo stats — replace with real counts after matching)
scol1, scol2, scol3 = st.columns(3)
with scol1:
    sac_ui.stat_card(
        value=str(len(st.session_state.trials)),
        label="Trials indexed",
        color="primary",
    )
with scol2:
    sac_ui.stat_card(
        value=str(len(st.session_state.ranked) if st.session_state.ranked else 0),
        label="Matches found",
        color="success",
    )
with scol3:
    sac_ui.stat_card(
        value="● LIVE",
        label="System status",
        color="success",
    )

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    pass
    st.markdown(
        f"""
        <div class="theme-toggle">
            <span style="font-weight:700; color:var(--cth-text);">Theme</span>
            <span style="font-size:1.4rem;">
                {"🌙" if st.session_state.theme == "light" else "☀️"}
            </span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button(
        "Switch to " + ("Dark Mode" if st.session_state.theme == "light" else "Light Mode"),
        use_container_width=True,
    ):
        st.session_state.theme = "dark" if st.session_state.theme == "light" else "light"
        st.rerun()

    st.markdown('<div class="cth-section"><span class="cth-section-dot"></span>Data</div>', unsafe_allow_html=True)
    mock_mode = st.checkbox("Use mock (offline) trials", value=True)
    if st.button("Load / refresh trial snapshot", use_container_width=True):
        client = ClinicalTrialsClient(mock=mock_mode)
        with st.spinner("Loading trials..."):
            st.session_state.trials = client.fetch_recruiting_oncology_trials(
                save_snapshot=not mock_mode
            )
        st.success(f"{len(st.session_state.trials)} trials loaded.")

    if st.button("Load the vignette trials", use_container_width=True):
        # The answer-key trials for CTH-01 to CTH-15, with site coordinates, from the repo
        try:
            st.session_state.trials = ClinicalTrialsClient.load_vignette_trials()
            st.success(f"{len(st.session_state.trials)} vignette trials loaded (saved ClinicalTrials.gov records).")
        except (FileNotFoundError, ValueError, KeyError) as exc:
            st.error(f"Could not load the vignette trials: {exc}")

    st.markdown('<div class="cth-section"><span class="cth-section-dot"></span>Navigate</div>', unsafe_allow_html=True)
    page = st.radio(
        "Page",
        ["Provider Dashboard", "Patient View", "About & Safety"],
        index=["Provider Dashboard", "Patient View", "About & Safety"].index(
            st.session_state.page
        ),
    )
    st.session_state.page = page

    if not st.session_state.trials:
        st.info("Click 'Load / refresh trial snapshot' or 'Load the vignette trials' to begin.")

# ---------------------------------------------------------------------------
# Helper: build profile from form dict
# ---------------------------------------------------------------------------
def profile_from_form(form: dict) -> PatientProfile:
    return PatientProfile(
        age=form.get("age") or None,
        sex=form.get("sex") or None,
        location_city=form.get("city") or None,
        location_state=form.get("state") or None,
        search_radius_miles=form.get("radius", 100),
        diagnosis=form.get("diagnosis") or None,
        icd_10_cm=form.get("icd_10_cm") or None,
        cancer_type=form.get("cancer_type") or None,
        stage=form.get("stage") or None,
        disease_status=form.get("disease_status") or None,
        biomarkers=[b.strip() for b in form.get("biomarkers", "").split(",") if b.strip()],
        performance_status=form.get("performance_status") or None,
        prior_therapies=[t.strip() for t in form.get("prior_therapies", "").split(",") if t.strip()],
        comorbidities=[c.strip() for c in form.get("comorbidities", "").split(",") if c.strip()],
        key_labs={},
        missing_fields=[],
        source="form",
    )


def _apply_loaded_vignette(path: Path) -> None:
    """Point matching at an authored synthetic profile. Do not read the note."""
    profile = profile_from_gold_file(path)
    note_path = path.parent.parent / path.name
    notes = ""
    if note_path.is_file():
        raw = json.loads(note_path.read_text(encoding="utf-8"))
        notes = raw.get("patient_notes") or ""
    st.session_state.profile = profile
    st.session_state.form_values = form_values_from_profile(profile)
    st.session_state.uploaded_notes_text = notes
    st.session_state.applied_vignette_path = str(path)
    st.session_state.form_nonce = st.session_state.get("form_nonce", 0) + 1
    st.session_state.ranked = []
    st.session_state.search_summary = None
    st.session_state.selected_trials = []
    st.session_state.explanation = None
    st.session_state.followups_answered = {}


def _render_loaded_vignette_select() -> None:
    choices = list_gold_profile_choices(Path(__file__).resolve().parent)
    label_to_path = {label: path for label, path in choices}
    placeholder = "—"
    selected = st.selectbox(
        "Select a loaded vignette profile",
        options=[placeholder, *label_to_path],
        key="loaded_vignette_choice",
        help=(
            "Authored synthetic profiles already on disk. "
            "This is the stored profile, not a reading of the note, "
            "and it is not an eligibility decision."
        ),
    )
    if not selected or selected == placeholder:
        return
    path = label_to_path[selected]
    if st.session_state.get("applied_vignette_path") != str(path):
        _apply_loaded_vignette(path)
        st.rerun()


# ===========================================================================
# PAGE — PROVIDER DASHBOARD
# ===========================================================================
if st.session_state.page == "Provider Dashboard":
    st.subheader("Provider steps")
    st.markdown("1. Conflict review\n2. Patient intake\n3. Match")

    st.subheader("1. Conflict review")
    render_conflict_review_panel()

    st.subheader("2. Patient intake")
    st.write(
        "Upload a clinical note (PDF, TXT, or DOCX) to auto-populate the form, "
        "or enter details manually. You can edit any field after upload."
    )

    # ---- File upload card -------------------------------------------------
    with st.container(border=True):
        st.subheader("Upload clinical note")
        up = st.file_uploader(
            "Choose a referral letter, clinic note, or summary",
            type=["pdf", "txt", "docx"],
            help="Uploaded notes stay on this machine and are not published.",
        )
        if up is not None:
            raw = up.getvalue()
            if up.name.lower().endswith(".pdf"):
                text_layer, ocr_text = pdf_dual_reads(raw)
                st.text_area("PDF text layer", value=text_layer, height=140, disabled=True)
                st.text_area("PDF OCR read", value=ocr_text, height=140, disabled=True)
                if not ocr_text.strip():
                    st.caption(
                        "The OCR read is empty. It was not copied from the text layer."
                    )
                reads_disagree = (
                    bool(text_layer.strip())
                    and bool(ocr_text.strip())
                    and text_layer.strip() != ocr_text.strip()
                )
                if reads_disagree:
                    st.warning(
                        "The PDF text layer and the OCR read disagree. "
                        "This is a confirmation item. Neither read is applied "
                        "until you confirm one."
                    )
                    choice = st.radio(
                        "Confirm which PDF read to keep",
                        [
                            "Do not apply either read",
                            "Use the text layer",
                            "Use the OCR read",
                        ],
                        key="pdf_read_confirmation",
                    )
                    if choice == "Use the text layer":
                        text = text_layer
                    elif choice == "Use the OCR read":
                        text = ocr_text
                    else:
                        text = ""
                else:
                    text = text_layer
                st.session_state.uploaded_notes_text = text
            else:
                up.seek(0)
                text = parse_uploaded_file(up)
                st.session_state.uploaded_notes_text = text
            with st.expander("Preview extracted text", expanded=False):
                st.text_area(
                    "Extracted note text",
                    value=st.session_state.uploaded_notes_text,
                    height=180,
                    disabled=True,
                )

            if st.button("Auto-fill intake form from note", type="primary", use_container_width=True):
                extracted = auto_extract_from_text(
                    text, radius_miles=CONFIG["search"]["default_radius_miles"]
                )
                st.session_state.form_values = {
                    "age": extracted.age,
                    "sex": extracted.sex,
                    "city": extracted.location_city,
                    "state": extracted.location_state,
                    "radius": extracted.search_radius_miles or 100,
                    "diagnosis": extracted.diagnosis or "",
                    "icd_10_cm": extracted.icd_10_cm or "",
                    "cancer_type": extracted.cancer_type or "",
                    "stage": extracted.stage or "",
                    "disease_status": extracted.disease_status or "",
                    "performance_status": extracted.performance_status or "",
                    "biomarkers": ", ".join(extracted.biomarkers),
                    "prior_therapies": ", ".join(extracted.prior_therapies),
                    "comorbidities": ", ".join(extracted.comorbidities),
                }
                st.session_state.form_nonce = st.session_state.get("form_nonce", 0) + 1
                st.success("Form auto-filled from note. Review and edit below.")
                st.rerun()

    # ---- Loaded vignette, above the intake form ---------------------------
    _render_loaded_vignette_select()

    # ---- Intake form card -------------------------------------------------
    fv = st.session_state.form_values

    with st.container(border=True):
        st.markdown('<div class="cth-section"><span class="cth-section-dot"></span>Patient details</div>', unsafe_allow_html=True)
        with st.form(f"intake_form_{st.session_state.form_nonce}"):
            c1, c2, c3 = st.columns(3)
            with c1:
                age_raw = fv.get("age")
                age_value = None if age_raw in (None, "") else int(age_raw)
                age = st.number_input(
                    "Age",
                    min_value=0,
                    max_value=120,
                    value=age_value,
                    step=1,
                )
                sex_options = ["", "Female", "Male", "Other", "Prefer not to say"]
                sex_value = fv.get("sex") or ""
                if sex_value not in sex_options:
                    sex_options = [sex_value, *sex_options]
                sex = st.selectbox(
                    "Sex",
                    sex_options,
                    index=sex_options.index(sex_value),
                )
                city = st.text_input("City", value=fv.get("city") or "")
                state = st.text_input("State", value=fv.get("state") or "")
            with c2:
                diagnosis = st.text_input(
                    "Diagnosis (free text)", value=fv.get("diagnosis") or ""
                )
                cancer_type = st.text_input(
                    "Cancer type", value=fv.get("cancer_type") or ""
                )
                stage = st.text_input("Stage", value=fv.get("stage") or "")
                disease_status = st.text_input(
                    "Disease status", value=fv.get("disease_status") or ""
                )
            with c3:
                icd_10_cm = st.text_input("ICD-10-CM", value=fv.get("icd_10_cm") or "")
                performance_status = st.text_input(
                    "ECOG performance status", value=fv.get("performance_status") or ""
                )
                biomarkers = st.text_input(
                    "Biomarkers (comma-separated)", value=fv.get("biomarkers") or ""
                )
                prior_therapies = st.text_input(
                    "Prior therapies (comma-separated)", value=fv.get("prior_therapies") or ""
                )
            comorbidities = st.text_input(
                "Comorbidities (comma-separated)", value=fv.get("comorbidities") or ""
            )
            radius = st.number_input(
                "Search radius (miles)",
                min_value=10,
                max_value=3000,
                value=int(fv.get("radius") or CONFIG["search"]["default_radius_miles"]),
                step=10,
            )
            notes = st.text_area(
                "Additional clinical notes (free text)",
                value=st.session_state.uploaded_notes_text or "",
                height=120,
            )
            reviewer_identity = st.text_input(
                "Reviewer identity",
                value=st.session_state.get("reviewer_identity", ""),
            )
            submitted = st.form_submit_button("Save patient profile", type="primary", use_container_width=True)

    if submitted:
        if not reviewer_identity.strip():
            st.error("Reviewer identity is required before the profile can be saved.")
        else:
            st.session_state.reviewer_identity = reviewer_identity.strip()
            form = {
                "age": None if age is None else int(age),
                "sex": sex,
                "city": city,
                "state": state,
                "radius": int(radius),
                "diagnosis": diagnosis,
                "icd_10_cm": icd_10_cm,
                "cancer_type": cancer_type,
                "stage": stage,
                "disease_status": disease_status,
                "performance_status": performance_status,
                "biomarkers": biomarkers,
                "prior_therapies": prior_therapies,
                "comorbidities": comorbidities,
            }
            profile = profile_from_form(form)
            extractor = IntakeExtractor(provider=CONFIG["llm"]["provider"])
            extracted = extractor.extract(notes, radius_miles=int(radius))
            for field in [
                "age", "sex", "location_city", "location_state", "diagnosis",
                "icd_10_cm", "cancer_type", "stage", "disease_status",
                "performance_status",
            ]:
                if getattr(profile, field) in (None, ""):
                    setattr(profile, field, getattr(extracted, field))
            if not profile.biomarkers and extracted.biomarkers:
                profile.biomarkers = extracted.biomarkers
            if not profile.prior_therapies and extracted.prior_therapies:
                profile.prior_therapies = extracted.prior_therapies
            profile.missing_fields = missing_required(profile)
            st.session_state.profile = profile
            st.session_state.ranked = []
            st.session_state.search_summary = None
            st.session_state.selected_trials = []
            st.session_state.explanation = None
            st.success("Patient profile saved.")

    profile = st.session_state.profile
    if not profile:
        st.info("Complete the intake form above to begin matching.")
        st.stop()

    # ---- Follow-up questions ---------------------------------------------
    miss = missing_required(profile)
    if miss:
        st.subheader("Required information needed")
        st.write(
            "The following required fields are missing before matching can run: "
            + ", ".join(miss)
        )
        with st.form("followup_form"):
            answers = {}
            for field in miss:
                prompts = {
                    "age": "What is the patient's age?",
                    "sex": "What is the patient's sex?",
                    "diagnosis": "What is the patient's cancer diagnosis?",
                    "location_city": "What city is the patient in?",
                    "location_state": "What state is the patient in?",
                }
                answers[field] = st.text_input(
                    prompts.get(field, f"Please provide {field}.")
                )
            fup_submitted = st.form_submit_button("Submit answers", type="primary")
        if fup_submitted:
            for field, val in answers.items():
                if val.strip():
                    setattr(profile, field, val.strip())
            profile.missing_fields = missing_required(profile)
            st.session_state.profile = profile
            st.session_state.ranked = []
            st.session_state.search_summary = None
            st.session_state.selected_trials = []
            st.session_state.explanation = None
            st.success("Answers recorded. Run matching below.")
            st.rerun()
        st.stop()

    # ---- Matching ---------------------------------------------------------
    st.subheader("3. Match")
    st.write(
        f"Patient: {profile.age}-year-old {profile.sex} | "
        f"{profile.diagnosis or 'diagnosis pending'} | "
        f"{profile.location_city}, {profile.location_state} | "
        f"Radius: {profile.search_radius_miles} miles"
    )

    if st.button("Find matching trials", type="primary", use_container_width=True):
        # Close-to-home filter first, so ranking (and any model calls) only see nearby trials
        patient_coords = city_coords(profile.location_city, profile.location_state)
        nearby, farther, not_enrolling = [], [], []
        for t in st.session_state.trials:
            if patient_coords is None:
                nearby.append(t)  # town not in the coordinate table: distance unknown, no filtering
                continue
            miles, _, _ = nearest_site(t.locations, *patient_coords)
            if miles is None:
                not_enrolling.append(t)          # no U.S. site enrolling now
            elif profile.search_radius_miles is not None and miles > profile.search_radius_miles:
                farther.append((t, miles))
            else:
                nearby.append(t)
        ranker = TrialRanker(llm_provider=CONFIG["llm"]["provider"])
        with st.spinner("Scoring trials against patient profile..."):
            ranked = ranker.rank(
                profile,
                nearby,
                top_k=CONFIG["search"]["max_results_shown"],
            )
        for rt in ranked:
            rt.distance_miles = trial_distance_miles(
                rt.trial, profile.location_city or "", profile.location_state or ""
            )
        same_type = lambda t: matches_cancer_type(profile.cancer_type, t)  # noqa: E731
        st.session_state.search_summary = {
            "location_known": patient_coords is not None,
            "radius": profile.search_radius_miles,
            "farther": sorted((m, t.nct_id) for t, m in farther if same_type(t)),
            "not_enrolling": [t.nct_id for t in not_enrolling if same_type(t)],
        }
        st.session_state.ranked = ranked
        st.session_state.selected_trials = []
        st.session_state.explanation = None

    ranked = st.session_state.ranked
    summary = st.session_state.get("search_summary")
    if summary and not summary["location_known"]:
        st.warning(
            f"{profile.location_city}, {profile.location_state} is not in the app's town table "
            "(src/geo.py), so distances are unknown and the radius filter is off."
        )
    if summary and summary["not_enrolling"]:
        st.caption(
            "Not shown: " + ", ".join(summary["not_enrolling"])
            + " (a trial for this cancer type, but no U.S. site is currently enrolling)."
        )
    if not ranked:
        if summary is None:
            st.info("Click 'Find matching trials' to see results.")
        else:
            if summary["radius"] is None:
                msg = "No loaded trials for this cancer type have an enrolling U.S. site."
            else:
                msg = (f"No loaded trials for this cancer type have an enrolling site within "
                       f"{summary['radius']} miles.")
            if summary["farther"]:
                closest_mi, closest_id = summary["farther"][0]
                msg += (
                    f" {len(summary['farther'])} are farther away; the closest is {closest_id}, "
                    f"about {closest_mi:.0f} miles (straight line). A larger search radius would include it."
                )
            st.warning(msg)
        st.stop()

    # ---- Metric strip -----------------------------------------------------
    met_n = sum(1 for rt in ranked for c in rt.criteria if c.status == "met")
    not_met_n = sum(1 for rt in ranked for c in rt.criteria if c.status == "not_met")
    uncertain_n = sum(1 for rt in ranked for c in rt.criteria if c.status == "uncertain")
    m1, m2, m3 = st.columns(3)
    with m1:
        sac_ui.stat_card(
            value=str(len(ranked)),
            label="Trials within radius",
            color="primary",
        )
    with m2:
        sac_ui.stat_card(
            value=f"{met_n} / {not_met_n} / {uncertain_n}",
            label="Met, not met, and uncertain",
            color="primary",
        )
    with m3:
        closest = min(
            (rt.distance_miles for rt in ranked if getattr(rt, "distance_miles", None) is not None),
            default=None,
        )
        closest_txt = f"{closest:.0f} mi" if closest is not None else "—"
        sac_ui.stat_card(
            value=closest_txt,
            label="Closest trial site",
            color="primary",
        )

    # ---- Trial map -------------------------------------------------------
    st.subheader("Trial location map")
    st.write(
        "Map shows patient location (red marker), trial sites (green markers), "
        "and the search radius circle."
    )
    if profile.location_city and profile.location_state:
        trial_map = create_trial_map(profile, ranked)
        st_folium(trial_map, width=700, height=450, key="trial_map")
    else:
        st.info("Enter patient city and state to display the trial map.")
    st.divider()

    # ---- Trial cards grid -------------------------------------------------
    st.subheader(f"Top {len(ranked)} matches")

    for i in range(0, len(ranked), 2):
        row = ranked[i : i + 2]
        cols = st.columns(len(row))
        for col, rt in zip(cols, row):
            with col:
                t = rt.trial
                d = getattr(rt, "distance_miles", None)
                dist_txt = f"{d:.1f} miles away" if d is not None else "distance unknown"

                is_selected = any(
                    s.trial.nct_id == t.nct_id for s in st.session_state.selected_trials
                )
                card_class = "cth-card selected" if is_selected else "cth-card"
                st.markdown(f'<div class="{card_class}">', unsafe_allow_html=True)
                st.markdown(f"### {t.nct_id}")
                st.caption(t.title)

                mc1, mc2 = st.columns(2)
                with mc1:
                    sac_ui.stat_card(
                        value=f"{rt.score:.2f}",
                        label="Match score",
                        color="primary",
                    )
                with mc2:
                    sac_ui.stat_card(
                        value=f"{rt.confidence:.0%}",
                        label="Confidence",
                        color="success",
                    )

                st.markdown(
                    f'<div class="cth-progress-track">'
                    f'<div class="cth-progress-fill" style="width:{rt.confidence*100:.0f}%; background:var(--cth-primary);"></div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

                st.write(f"**Condition:** {t.condition}")
                st.write(f"**Phase:** {t.phase or 'Not specified'}")
                st.write(f"**Sponsor:** {t.sponsor or 'Not specified'}")
                st.write(f"**Nearest site:** {site_label(t, profile)}")
                st.write(f"**Distance:** {dist_txt}")
                st.link_button("View on ClinicalTrials.gov", t.url or "#", use_container_width=True)

                st.write("**Criterion flags:**")
                for cf in rt.criteria[:7]:
                    sac_ui.criterion_badge(cf.status, cf.criterion_text)
                st.caption(
                    f"Rank score, not a qualification: {rt.confidence:.0%}. "
                    "This number does not decide eligibility."
                )

                btn_label = (
                    f"✓ Selected: {t.nct_id}"
                    if is_selected
                    else f"▶ Select {t.nct_id}"
                )
                if st.button(
                    btn_label,
                    key=f"select_{i}_{row.index(rt)}",
                    use_container_width=True,
                ):
                    # One kept trial. Select replaces the list; it does not add.
                    if not is_selected:
                        st.session_state.selected_trials = [rt]
                    else:
                        st.session_state.selected_trials = []
                    st.session_state.explanation = None
                    st.rerun()

                st.markdown('</div>', unsafe_allow_html=True)

    if st.session_state.selected_trials:
        nct_ids = ", ".join(s.trial.nct_id for s in st.session_state.selected_trials)
        st.success(
            f"{len(st.session_state.selected_trials)} trial(s) selected for patient view: "
            f"{nct_ids}. Go to the 'Patient View' page to see the plain-language explanations."
        )

    # ---- Download provider summary ---------------------------------------
    if st.session_state.selected_trials:
        summary_parts = []
        for rt in st.session_state.selected_trials:
            t = rt.trial
            d = getattr(rt, "distance_miles", None)
            distance_line = f"{d:.1f} miles" if d is not None else "unknown"
            met = [c for c in rt.criteria if c.status == "met"]
            not_met = [c for c in rt.criteria if c.status == "not_met"]
            uncertain = [c for c in rt.criteria if c.status == "uncertain"]
            summary_parts.append(
                f"Selected Trial: {t.nct_id} — {t.title}\n"
                f"Condition: {t.condition}\n"
                f"Nearest site: {site_label(t, profile)}\n"
                f"Distance: {distance_line}\n"
                f"Phase: {t.phase} | Sponsor: {t.sponsor}\n"
                f"URL: {t.url}\n"
                f"Match score: {rt.score:.2f} | Confidence: {rt.confidence:.2f}\n"
                f"Criteria met: {len(met)} | Not met: {len(not_met)} | "
                f"Uncertain: {len(uncertain)}\n"
            )
        summary = (
            "Close to Home — Provider Summary\n"
            f"Reviewer identity: {st.session_state.get('reviewer_identity', '')}\n"
            f"Patient: {profile.age}-year-old {profile.sex}, {profile.location_city}, {profile.location_state}\n"
            f"Diagnosis: {profile.diagnosis} | Stage: {profile.stage} | "
            f"Biomarkers: {', '.join(profile.biomarkers) or 'none'}\n\n"
            + "\n".join(summary_parts)
            + "\nThis is a prescreening aid, not an eligibility determination."
        )
        nct_ids = "_".join(s.trial.nct_id for s in st.session_state.selected_trials)
        st.download_button(
            "Download provider summary (.txt)",
            data=summary,
            file_name=f"{nct_ids}_provider_summary.txt",
            use_container_width=True,
        )
        if st.button("Clear run", key="clear_run_after_export"):
            st.session_state.profile = None
            st.session_state.uploaded_notes_text = ""
            st.session_state.stt_question = ""
            st.session_state.explanations = {}
            st.session_state.explanation = None
            st.session_state.form_values = {}
            st.info(
                "Run-scoped profile, notes, and transcripts were cleared. "
                "An already downloaded file is unchanged."
            )

# ===========================================================================
# PAGE — PATIENT VIEW
# ===========================================================================
elif st.session_state.page == "Patient View":
    st.markdown('<div class="cth-section"><span class="cth-section-dot"></span>Patient View</div>', unsafe_allow_html=True)
    st.write(
        "Plain-language information about the trials your care team selected for you. "
        "This is educational — it does not confirm eligibility or guarantee enrollment."
    )

    if not st.session_state.selected_trials:
        st.info(
            "No trials have been selected yet. Ask your care team to choose one "
            "on the Provider Dashboard."
        )
        st.stop()

    profile = st.session_state.profile

    # Trial selector toggle buttons
    trial_options = [s.trial for s in st.session_state.selected_trials]
    trial_labels = [f"{s.trial.nct_id} — {s.trial.title[:45]}" for s in st.session_state.selected_trials]
    if "patient_selected_idx" not in st.session_state:
        st.session_state.patient_selected_idx = 0
    st.session_state.patient_selected_idx = min(
        st.session_state.patient_selected_idx, len(trial_options) - 1
    )
    btn_cols = st.columns(len(trial_options))
    for btn_col, (idx, label) in zip(btn_cols, enumerate(trial_labels)):
        with btn_col:
            is_active = idx == st.session_state.patient_selected_idx
            btn_label = f"✓ {label}" if is_active else label
            if st.button(
                btn_label,
                key=f"patient_toggle_{idx}",
                use_container_width=True,
            ):
                st.session_state.patient_selected_idx = idx
                st.session_state.explanations = {}
                st.rerun()
    rt = st.session_state.selected_trials[st.session_state.patient_selected_idx]
    t = rt.trial

    # Explanation cache keyed by NCT ID
    if "explanations" not in st.session_state:
        st.session_state.explanations = {}
    nct_id = t.nct_id
    if nct_id not in st.session_state.explanations:
        gen = ExplanationGenerator(llm_provider=CONFIG["llm"]["provider"], max_grade=CONFIG["readability"]["max_grade"])
        met = [cf.criterion_text for cf in rt.criteria if cf.status == "met"]
        uncertain = [cf.criterion_text for cf in rt.criteria if cf.status == "uncertain"]
        not_met = [cf.criterion_text for cf in rt.criteria if cf.status == "not_met"]
        profile_summary = (
            f"{profile.age}-year-old {profile.sex}, "
            f"{profile.diagnosis}, stage {profile.stage}, "
            f"biomarkers: {', '.join(profile.biomarkers) or 'none reported'}"
        )
        st.session_state.explanations[nct_id] = gen.generate(
            profile_summary=profile_summary,
            trial=t,
            met_criteria=met,
            uncertain_criteria=uncertain,
            not_met_criteria=not_met,
        )
    ex = st.session_state.explanations[nct_id]

    # Patient header card
    sac_ui.card(
        title=f"About {t.title}",
        description=f"Study ID: {t.nct_id}  |  Condition: {t.condition}",
        color="primary",
    )
    d = getattr(rt, "distance_miles", None)
    if d is not None:
        st.write(
            f"**Nearest study site:** {site_label(t, profile)} "
            f"— about {d:.0f} miles from you in a straight line."
        )

    st.divider()
    st.subheader("What this study is about (in plain language)")
    sac_ui.card(
        title="Plain-language explanation",
        description=ex.patient_version,
        color="primary",
    )

    st.divider()
    # Speech fills the question box only. It does not change the chart or the kept trial.
    st.markdown('<div class="cth-section"><span class="cth-section-dot"></span>Voice Input</div>', unsafe_allow_html=True)
    st.write(
        "Click the microphone button and speak your question. "
        "The transcript can fill the question box. It does not change the chart "
        "or the trial your care team kept."
    )
    stt_html = """
    <div style="border:1px solid var(--cth-border); border-radius:8px; padding:1rem; margin:0.5rem 0 1rem 0; background:var(--cth-card);">
        <h4 style="margin-top:0;">Start listening</h4>
        <button id="startBtn" style="background:var(--cth-primary);color:white;border:none;padding:0.6rem 1.2rem;border-radius:6px;cursor:pointer;font-weight:700;">Start listening</button>
        <button id="stopBtn" style="background:var(--cth-danger);color:white;border:none;padding:0.6rem 1.2rem;border-radius:6px;cursor:pointer;font-weight:700;display:none;">Stop</button>
        <div id="transcript" style="margin-top:0.75rem; min-height:2rem; padding:0.5rem; background:var(--cth-surface); border-radius:6px; font-style:italic; color:var(--cth-muted);"></div>
        <button id="useBtn" style="margin-top:0.5rem; background:var(--cth-success);color:white;border:none;padding:0.5rem 1rem;border-radius:6px;cursor:pointer;font-weight:700;display:none;">✓ Use this text</button>
    </div>
    <script>
        const startBtn = document.getElementById('startBtn');
        const stopBtn = document.getElementById('stopBtn');
        const transcriptDiv = document.getElementById('transcript');
        const useBtn = document.getElementById('useBtn');

        let recognition;
        let finalTranscript = '';

        if ('webkitSpeechRecognition' in window || 'SpeechRecognition' in window) {
            const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
            recognition = new SpeechRecognition();
            recognition.continuous = true;
            recognition.interimResults = true;
            recognition.lang = 'en-US';

            recognition.onresult = (event) => {
                let interim = '';
                for (let i = event.resultIndex; i < event.results.length; ++i) {
                    if (event.results[i].isFinal) {
                        finalTranscript += event.results[i][0].transcript;
                    } else {
                        interim += event.results[i][0].transcript;
                    }
                }
                transcriptDiv.textContent = (finalTranscript + interim).trim();
            };

            recognition.onend = () => {
                startBtn.style.display = 'inline-block';
                stopBtn.style.display = 'none';
                if (finalTranscript.trim()) {
                    useBtn.style.display = 'inline-block';
                }
            };

            startBtn.onclick = () => {
                finalTranscript = '';
                transcriptDiv.innerHTML = '';
                useBtn.style.display = 'none';
                recognition.start();
                startBtn.style.display = 'none';
                stopBtn.style.display = 'inline-block';
            };

            stopBtn.onclick = () => {
                recognition.stop();
            };

            useBtn.onclick = () => {
                Streamlit.setComponentValue(finalTranscript.trim());
            };
        } else {
            transcriptDiv.textContent = "Speech recognition is not supported in this browser.";
            startBtn.style.display = 'none';
        }
    </script>
    """
    stt_result = components.html(stt_html, height=220)
    if stt_result:
        st.session_state.stt_question = stt_result

    st.subheader("Questions?")
    default_q = st.session_state.get("stt_question", "")
    if default_q:
        st.session_state.stt_question = ""  # clear after use
    q = st.text_input(
        "Ask about this trial, your history, or comparable studies",
        placeholder="e.g. What does randomization mean in this study?",
        value=default_q,
    )

    def _patient_question_context(profile, trial):
        """This patient's session records, plus a local dictionary file if one exists.

        Does not open other patients' vignette files and does not download terms.
        """
        form_values = st.session_state.get("form_values") or {}
        history = {
            "uploaded_notes_text": st.session_state.get("uploaded_notes_text") or "",
            "form_values": dict(form_values) if isinstance(form_values, dict) else form_values,
        }
        if profile is not None:
            history["profile"] = profile.to_dict()

        explanations = st.session_state.get("explanations") or {}
        explanation = explanations.get(getattr(trial, "nct_id", None))
        explanation_parts = []
        if isinstance(explanation, str) and explanation.strip():
            explanation_parts.append(explanation)
        elif explanation is not None:
            for attr in ("patient_version", "clinician_version"):
                value = (
                    explanation.get(attr)
                    if isinstance(explanation, dict)
                    else getattr(explanation, attr, None)
                )
                if isinstance(value, str) and value.strip():
                    explanation_parts.append(value)
        if explanation_parts:
            history["explanation"] = "\n\n".join(explanation_parts)

        pdf_reads = {}
        for key, value in st.session_state.items():
            if not isinstance(key, str) or not isinstance(value, str) or not value.strip():
                continue
            lowered = key.lower()
            if "confirmation" in lowered:
                continue
            if any(token in lowered for token in ("text_layer", "text-layer", "ocr", "pdf_text")):
                pdf_reads[key] = value
        if pdf_reads:
            history["pdf_reads"] = pdf_reads

        dictionary = None
        from src.datasets import load_nci_dictionary

        root = Path(__file__).resolve().parent
        for name in ("nci_dictionary.json", "nci_dictionary.csv", "cancer_terms.json"):
            path = root / "data" / name
            if path.is_file():
                dictionary = load_nci_dictionary(path)
                break
        return history, dictionary

    if st.button("Get answer") and q:
        agent = QAAgent(llm_provider=CONFIG["llm"]["provider"])
        history, dictionary = _patient_question_context(profile, t)
        # t is the kept TrialRecord. Pass the object, not a reduced copy.
        ans = agent.answer(
            q,
            [t],
            history,
            user_role="patient",
            dictionary=dictionary,
        )
        sac_ui.card(
            title="Answer",
            description=ans.answer,
            color="primary",
        )
        if ans.source_passage:
            st.caption(f"Source: {ans.source_passage[:200]}")
        if ans.missing_info:
            sac_ui.alert(
                "Missing information",
                description="I don't have enough information to answer that from the materials provided. Please ask your care team.",
                color="warning",
            )

    st.divider()
    patient_summary = (
        "Close to Home — Patient Summary\n\n"
        f"Trial: {t.nct_id} — {t.title}\n"
        f"Condition: {t.condition}\n"
        f"Nearest site: {site_label(t, profile)}\n\n"
        f"--- Plain-language explanation ---\n{ex.patient_version}\n\n"
        f"Readability level: approximately grade {ex.flesch_kincaid_grade:.0f}\n\n"
        "This summary does not confirm eligibility or guarantee enrollment. "
        "Please talk with your care team to learn more."
    )
    st.download_button(
        "Download my summary (.txt)",
        data=patient_summary,
        file_name=f"{t.nct_id}_patient_summary.txt",
        use_container_width=True,
    )

    st.divider()
    st.info(
        "Speech on this screen fills the question box only. It does not change "
        "the chart or the trial your care team kept."
    )

# ===========================================================================
# PAGE — ABOUT & SAFETY
# ===========================================================================
else:
    st.markdown('<div class="cth-section"><span class="cth-section-dot"></span>About & Safety</div>', unsafe_allow_html=True)
    st.markdown(
        """
### Close to Home
A clinical trial matching and patient education prototype for community oncology
practice. Built for the CAI 5724 AI Design Project.

**What it does**
- Helps providers find recruiting oncology trials that may fit a specific patient.
- Shows criterion-by-criterion reasoning (met / not met / uncertain) so clinicians can verify.
- Translates trial information into plain language for patients.
- Answers patient questions using only the trial information already selected.

**How it works (4 AI modules)**
1. **Intake Extraction** — turns clinician notes into a structured patient profile.
2. **Trial Ranking** — searches ClinicalTrials.gov, scores eligibility, and flags each criterion.
3. **Plain-Language Explanation** — writes clinician and patient summaries at a middle-school reading level.
4. **Ad-hoc Answers** — cited Q&A with guardrails so patients only see selected trials.

**Data sources (all public / de-identified / synthetic)**
- ClinicalTrials.gov API
- mCODE / TrialGPT synthetic oncology benchmark
- NCI Dictionary of Cancer Terms

**Important safety notices**
- This is a **prescreening and comprehension aid**, not an eligibility gatekeeper.
- It does **not** determine final eligibility or enrollment.
- Uncertain criteria never remove a trial on their own.
- Patient answers never show trials the clinician has not selected.
- When no trials match, the app does not invent drug-access suggestions.

**Team:** Noah Jones, Cameron Wilson, Guynacci Bonhomme, James Jobczynski
"""
    )
