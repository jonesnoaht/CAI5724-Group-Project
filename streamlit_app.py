"""Close to Home — course prescreening visit.

Pages come from src.visit_ia.PAGE_OPTIONS. Records and Conflict review are
workspace tabs. Matching is its own page. Discuss selected trials is a pane
on that page, not a modal and not a separate page.
"""

from __future__ import annotations

import hashlib
import io
import json
import sqlite3
from types import SimpleNamespace
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components
import yaml
import folium
from streamlit_folium import st_folium

from src.eligibility_store import (
    INDEX_PATH,
    corpus_status,
    lists_saved_diagnosis,
    load_corpus_trial,
    nct_ids_with_statements,
    retrieve_for_profile,
    scope_stored_trials,
)
from src.navigator_client import install_pinned_dns
from src.patient_schema import PatientProfile, missing_required
from src.intake import IntakeExtractor
from src.ranking import matches_cancer_type
from src.geo import city_coords, nearest_site, site_coords
from src.honesty_bridge import age_cutoff_status
from src import ui_components as sac_ui
from src.conflict_review_bridge import submit_conflict_review
from src.plain_text_profile import apply_plain_text_mentions, conflict_groups_from_text
from src.pdf_dual_read import compare_pdf_bytes
from src.loaded_profiles import (
    list_gold_profile_choices,
    profile_from_gold_file,
    profile_from_vignette_file,
    source_record_for_gold_file,
)
from src.visit_ia import (
    PAGE_OPTIONS,
    WORKSPACE_TABS,
    authored_search_radius,
    conflict_tab_needs_attention,
    conflict_tab_status,
    criterion_agreement_tally,
    discussion_allowed,
    decision_trace_lines,
    evidence_coverage_lines,
    evidence_key_lines,
    field_source_comparison,
    match_empty_reason,
    matching_input_changes,
    matching_input_receipt,
    missing_matching_inputs,
    ranking_ready,
    source_modal_may_mutate,
    visit_export_text,
    record_criterion_review,
    note_span_answer,
    confirmed_visit_summary,
    captioned_replay,
    eligibility_word_groups,
    front_door_receipt,
    fhir_patient_read,
)
from src.visit_records.api import (
    AccessDenied,
    list_attachments as list_stored_attachments,
    list_saved_trials,
    open_attachment as open_stored_attachment,
    save_attachment as store_attachment,
    save_kept_trial,
)
from src.visit_records.attachments import ALLOWED_CONTENT_TYPES
from src.visit_voice import (
    accept_login,
    authenticate,
    discuss_kept_trial,
    fill_question,
    flatten_record,
    get_profile,
    get_study,
    list_patients,
    list_studies,
    listen_widget,
    save_attachment,
    save_profile,
    synthesis_html,
)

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


THEMES = {
    "light": {
        "bg": "#F6F7FA",
        "card": "#ffffff",
        "text": "#1a2a4a",
        "muted": "#4A5368",
        "primary": "#9E3B2F",
        "primary-dark": "#7F2E24",
        "accent": "#9E3B2F",
        "ribbon": "#b91c1c",
        "border": "#CBD2E0",
        "success": "#1F5E3A",
        "warning": "#ff6b5d",
        "danger": "#8e1b1b",
        "surface": "#EEF1F7",
        "gradient": "none",
    },
    "dark": {
        "bg": "#0a0f1e",
        "card": "#16213e",
        "text": "#ffffff",
        "muted": "#8a9bb8",
        "primary": "#8e1b1b",
        "primary-dark": "#5c1212",
        "accent": "#ff8a7e",
        "ribbon": "#8e1b1b",
        "border": "#2a3a5e",
        "success": "#2d6a4f",
        "warning": "#6b3a00",
        "danger": "#8e1b1b",
        "surface": "#0f1a2e",
        "gradient": "none",
    },
}

if "theme" not in st.session_state:
    st.session_state.theme = "light"

T = THEMES[st.session_state.theme]

st.set_page_config(
    page_title="Close to Home — Clinical Trial Matching",
    page_icon="CT",
    layout="wide",
    initial_sidebar_state="collapsed",
)
st.caption(
    "Course prescreening aid. A failed numeric cutoff stays not met. "
    "Similarity, a keep action, and this page are not an eligibility determination."
)

install_pinned_dns()

_ROOT = Path(__file__).resolve().parent
_css_path = _ROOT / "src" / "styles.css"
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
st.markdown(f"<style>{_css}</style>", unsafe_allow_html=True)


@st.cache_resource
def load_config():
    path = _ROOT / "config.yaml"
    if path.exists():
        with open(path) as f:
            return yaml.safe_load(f)
    return {
        "search": {"default_radius_miles": 100, "max_results_shown": 10},
        "readability": {"max_grade": 8},
        "llm": {"provider": "mock"},
        "ui": {"app_title": "Close to Home"},
    }


CONFIG = load_config()
_LLM = (CONFIG.get("llm") or {}).get("provider") or "mock"
_DEFAULT_RADIUS = int((CONFIG.get("search") or {}).get("default_radius_miles") or 100)
_MAX_RESULTS = int((CONFIG.get("search") or {}).get("max_results_shown") or 10)


def trial_distance_miles(trial: TrialRecord, city: str, state: str):
    """Straight-line miles to the nearest enrolling U.S. site, or None."""
    patient = city_coords(city, state)
    if patient is None:
        return None
    miles, _, _ = nearest_site(trial.locations, *patient)
    return miles


def site_label(trial: TrialRecord, profile) -> str:
    """Facility, city, state for the nearest enrolling site, else '?'."""
    loc = None
    patient = None
    if profile and profile.location_city and profile.location_state:
        patient = city_coords(profile.location_city, profile.location_state)
    if patient is not None:
        _, loc, _ = nearest_site(trial.locations, *patient)
    if loc is None and trial.locations:
        loc = trial.locations[0]
    if not loc:
        return "?"
    return ", ".join(
        x for x in (loc.get("facility"), loc.get("city"), loc.get("state")) if x
    ) or "?"


def create_trial_map(profile: PatientProfile, trials: list, radius_miles: int) -> folium.Map:
    """Map the saved place and nearby trial sites. Radius is a search setting."""
    patient = city_coords(profile.location_city, profile.location_state)
    if patient is None:
        return folium.Map(location=[39.8283, -98.5795], zoom_start=4, tiles="OpenStreetMap")

    plat, plon = patient
    m = folium.Map(location=[plat, plon], zoom_start=7, tiles="OpenStreetMap")
    folium.Marker(
        [plat, plon],
        popup=f"<b>Saved place</b><br>{profile.location_city}, {profile.location_state}",
        tooltip="Saved place",
        icon=folium.Icon(color="red", icon="user", prefix="fa"),
    ).add_to(m)
    folium.Circle(
        location=[plat, plon],
        radius=radius_miles * 1609.34,
        color="#1b3a5b",
        fill=True,
        fill_opacity=0.15,
        weight=2,
        popup=f"{radius_miles}-mile search radius (not a patient fact)",
    ).add_to(m)
    for rt in trials[:10]:
        t = rt.trial
        d = getattr(rt, "distance_miles", None)
        if d is None:
            continue
        _, loc, coords = nearest_site(t.locations, plat, plon)
        if coords is None:
            continue
        tlat, tlon = coords
        site = ", ".join(
            x for x in (loc.get("facility"), loc.get("city"), loc.get("state")) if x
        )
        folium.Marker(
            [tlat, tlon],
            popup=(
                f"<b>{t.nct_id}</b><br>{t.title[:60]}...<br>{site}<br>"
                f"{d:.0f} miles away (straight line)<br>Score: {rt.score:.2f}"
            ),
            tooltip=f"{t.nct_id} ({d:.0f} mi)",
            icon=folium.Icon(color="green", icon="hospital-o", prefix="fa"),
        ).add_to(m)
        folium.PolyLine(
            [(plat, plon), (tlat, tlon)],
            color="#c8503b",
            weight=2,
            opacity=0.5,
        ).add_to(m)
    return m


def create_assigned_trial_map(profile, trials: list) -> folium.Map:
    """Map the saved place and sites for physician-assigned trials only."""
    patient = None
    place = ""
    if profile is not None and profile.location_city and profile.location_state:
        place = f"{profile.location_city}, {profile.location_state}"
        patient = city_coords(profile.location_city, profile.location_state)
    if patient is None:
        m = folium.Map(location=[39.8283, -98.5795], zoom_start=4, tiles="OpenStreetMap")
    else:
        plat, plon = patient
        m = folium.Map(location=[plat, plon], zoom_start=7, tiles="OpenStreetMap")
        folium.Marker(
            [plat, plon],
            popup=f"<b>Saved place</b><br>{place}",
            tooltip="Saved place",
            icon=folium.Icon(color="red", icon="user", prefix="fa"),
        ).add_to(m)
    for trial in trials:
        loc = None
        coords = None
        miles = None
        if patient is not None:
            miles, loc, coords = nearest_site(trial.locations, *patient)
        if coords is None:
            for item in trial.locations or []:
                coords = site_coords(item)
                if coords is not None:
                    loc = item
                    break
        if coords is None:
            continue
        site = ", ".join(
            x for x in (
                (loc or {}).get("facility"),
                (loc or {}).get("city"),
                (loc or {}).get("state"),
            )
            if x
        )
        distance = f"<br>{miles:.0f} miles away (straight line)" if miles is not None else ""
        folium.Marker(
            list(coords),
            popup=f"<b>{trial.nct_id}</b><br>{(trial.title or '')[:80]}<br>{site}{distance}",
            tooltip=trial.nct_id,
            icon=folium.Icon(color="green", icon="hospital-o", prefix="fa"),
        ).add_to(m)
        if patient is not None:
            folium.PolyLine(
                [list(patient), list(coords)],
                color="#c8503b",
                weight=2,
                opacity=0.5,
            ).add_to(m)
    return m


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
        document = docx.Document(io.BytesIO(data))
        return "\n".join(p.text for p in document.paragraphs)
    return "[Unsupported file type. Please upload .txt, .pdf, or .docx.]"


def auto_extract_from_text(notes: str, radius_miles: int) -> PatientProfile:
    extractor = IntakeExtractor(provider=_LLM)
    extracted = extractor.extract(notes, radius_miles=radius_miles)
    return apply_plain_text_mentions(extracted, notes)


def _init_state() -> None:
    st.session_state.setdefault("trials", [])
    st.session_state.setdefault("profile", None)
    st.session_state.setdefault("ranked", [])
    st.session_state.setdefault("search_summary", None)
    st.session_state.setdefault("selected_trials", [])
    st.session_state.setdefault("page", PAGE_OPTIONS[0])
    st.session_state.setdefault("uploaded_notes_text", "")
    st.session_state.setdefault("ingested_vignette_path", "")
    st.session_state.setdefault("form_nonce", 0)
    st.session_state.setdefault("intake_editing", False)
    st.session_state.setdefault("intake_step", "inputs")
    st.session_state.setdefault("pending_intake", None)
    st.session_state.setdefault("conflict_count", None)
    st.session_state.setdefault("conflict_groups", ())
    st.session_state.setdefault("search_radius_miles", 100)
    st.session_state.setdefault("discussion_answer", None)
    st.session_state.setdefault("discussion_trial_id", None)
    st.session_state.setdefault("stt_question", "")
    st.session_state.setdefault("profile_start", "Create a new profile")
    st.session_state.setdefault("selected_profile_label", "")
    st.session_state.setdefault("selected_gold_path", "")
    st.session_state.setdefault("visit_session", None)
    st.session_state.setdefault("stored_offset", 0)
    st.session_state.setdefault("record_edits", {})
    st.session_state.setdefault("session_review_notes", {})
    st.session_state.setdefault("provider_review_budget", 0)


def _catalog() -> list[dict]:
    """Authored profiles already on disk. This does not write those files."""
    rows = []
    for label, path in list_gold_profile_choices(_ROOT):
        rows.append({"patient_id": path.stem, "label": label, "path": str(path)})
    return rows


def _visible_profiles() -> list[dict]:
    return list_patients(st.session_state.get("visit_session"), _catalog())


def _open_saved_profile(row: dict) -> None:
    """Open a saved profile. No separate Load click."""
    overlay = get_profile(st.session_state.get("visit_session"), row["patient_id"])
    label = row.get("label") or row.get("patient_id") or "Saved profile"
    path = Path(row.get("path") or "")
    if path.is_file():
        _select_existing_profile(path, label)
    if isinstance(overlay, dict):
        fields = overlay.get("fields") if isinstance(overlay.get("fields"), dict) else overlay
        if isinstance(fields, dict):
            st.session_state.record_edits = {
                key: "" if value is None else str(value)
                for key, value in fields.items()
                if key not in {"patient_id", "revision", "template_id"}
            }


def _render_login_forms() -> None:
    """Two logins on the main page. Neither form is a role selector."""
    st.markdown("### Sign in")
    st.markdown(
        "Sign in with a patient login or a provider login. There is no role selector."
    )
    patient_col, provider_col = st.columns(2)
    with patient_col:
        st.markdown("**Patient login**")
        with st.form("patient_login"):
            patient_name = st.text_input("Patient username", key="patient_username")
            patient_secret = st.text_input("Patient secret", type="password", key="patient_secret")
            patient_submit = st.form_submit_button("Sign in as patient")
        if patient_submit:
            session = accept_login(authenticate(patient_name, patient_secret), "patient")
            if session is None:
                st.error("That patient login was not accepted.")
            else:
                st.session_state.visit_session = session
                _reset_match_state()
                visible = list_patients(session, _catalog())
                if len(visible) == 1:
                    _open_saved_profile(visible[0])
                st.rerun()
    with provider_col:
        st.markdown("**Provider login**")
        with st.form("provider_login"):
            provider_name = st.text_input("Provider username", key="provider_username")
            provider_secret = st.text_input("Provider secret", type="password", key="provider_secret")
            provider_submit = st.form_submit_button("Sign in as provider")
        if provider_submit:
            session = accept_login(authenticate(provider_name, provider_secret), "provider")
            if session is None:
                st.error("That provider login was not accepted.")
            else:
                st.session_state.visit_session = session
                _reset_match_state()
                st.rerun()


def _signed_in_caption() -> None:
    session = st.session_state.get("visit_session")
    if session is None:
        st.caption("Sign in with a patient login or a provider login. There is no role selector.")
        return
    who = session.patient_id or "all saved patients"
    st.caption(f"Signed in as {session.username}. Visible records: {who}.")
    if st.button("Sign out", key="sign_out"):
        st.session_state.visit_session = None
        _start_new_profile()
        st.rerun()


def _confirmed_facts(profile) -> list[dict]:
    facts = []
    for name in ("age", "sex", "diagnosis", "location_city", "location_state"):
        value = getattr(profile, name, None)
        if value is None or value == "":
            continue
        facts.append({"name": name, "value": str(value), "source_id": f"saved-{name}"})
    return facts


def _criterion_rows(chosen) -> list[dict]:
    rows = []
    for index, flag in enumerate(getattr(chosen, "criteria", []) or [], start=1):
        text = getattr(flag, "criterion_text", "") or ""
        if not text:
            continue
        rows.append({
            "source_id": getattr(flag, "criterion_id", "") or f"criterion-{index}",
            "statement": text,
            "status": getattr(flag, "status", ""),
        })
    return rows


def _ask_kept_trial(question: str, trial, trial_id: str, via: str, chosen) -> None:
    """Text and voice use the Navigator kept-trial call. Voice does not edit records."""
    session = st.session_state.get("visit_session")
    patient_id = Path(st.session_state.get("selected_gold_path") or "").stem or (
        getattr(session, "patient_id", None) or ""
    )
    try:
        result = discuss_kept_trial(
            session=session,
            patient_id=patient_id,
            trial_id=trial_id,
            question=question,
            trial=trial,
            criteria=_criterion_rows(chosen),
            confirmed_facts=_confirmed_facts(st.session_state.profile),
            via=via,
        )
    except PermissionError as exc:
        st.error(str(exc))
        return
    st.session_state.discussion_answer = result
    st.session_state.discussion_trial_id = trial_id


def _render_record_fields(record: dict, *, editable: bool) -> None:
    """Authored details as labeled fields. Not a JSON dump."""
    full = record.get("full_profile") or {}
    rows = flatten_record(full)
    if not rows:
        st.info("This record has no authored detail fields.")
        return
    st.markdown("**Authored record details**")
    if not editable:
        for label, value in rows:
            st.write(f"{label}: {value or 'not provided'}")
        return
    edits = dict(st.session_state.get("record_edits") or {})
    with st.form("authored_record_fields"):
        updated = {}
        for label, value in rows:
            updated[label] = st.text_input(label, value=edits.get(label, value))
        reviewer = st.text_input("Reviewer identity")
        saved = st.form_submit_button("Save record details")
    if saved:
        if not reviewer.strip():
            st.error("A reviewer identity is required before the record details are saved.")
            return
        session = st.session_state.get("visit_session")
        patient_id = Path(st.session_state.get("selected_gold_path") or "").stem or (
            getattr(session, "patient_id", None) or ""
        )
        try:
            receipt = save_profile(session, patient_id, updated)
        except Exception as exc:
            st.error(f"The record details were not saved: {exc}")
            return
        st.session_state.record_edits = dict(updated)
        if receipt.get("persisted"):
            st.success("Record details were saved through the records store.")
        else:
            st.success(
                "Record details are held for this session. "
                "The records store import is src.visit_records.api.save_profile."
            )


def _render_stored_studies() -> None:
    """Paginated saved studies and NCT lookup. No corpus download and no Load click."""
    st.subheader("All stored studies")
    page_size = 10
    offset = int(st.session_state.get("stored_offset") or 0)
    try:
        page = list_studies(limit=page_size, offset=offset)
    except (OSError, sqlite3.OperationalError, ValueError) as exc:
        st.error(f"The saved store did not open: {exc}")
        return
    total = int(page.get("total") or 0)
    shown = page.get("studies") or []
    end = min(offset + page_size, total)
    st.caption(
        f"{total} stored studies. "
        + (f"Showing {offset + 1}–{end}." if total else "The saved store has no studies.")
    )
    if not shown and total == 0:
        st.info(match_empty_reason(loaded=0, same_type=0, within_radius=0, radius=0, source="corpus"))
    for study in shown:
        st.write(f"{study.get('nct_id') or ''} — {study.get('title') or 'untitled'}")
    previous, nxt = st.columns(2)
    with previous:
        if st.button("Previous studies", disabled=offset <= 0, key="stored_prev"):
            st.session_state.stored_offset = max(0, offset - page_size)
            st.rerun()
    with nxt:
        if st.button("Next studies", disabled=offset + page_size >= total, key="stored_next"):
            st.session_state.stored_offset = offset + page_size
            st.rerun()
    nct_query = st.text_input("NCT lookup", key="nct_lookup")
    query = (nct_query or "").strip()
    if not query:
        return
    try:
        study = get_study(query)
    except (OSError, sqlite3.OperationalError, ValueError) as exc:
        st.error(f"NCT lookup did not open {query}: {exc}")
        return
    if study is None:
        st.warning(f"No stored study for {query}.")
        return
    title = study.get("title") if isinstance(study, dict) else getattr(study, "title", "")
    condition = study.get("condition") if isinstance(study, dict) else getattr(study, "condition", "")
    st.write(f"Opened {query} from the saved store.")
    st.write(f"Title: {title or 'not stored'}")
    st.write(f"Condition: {condition or 'not stored'}")


def _blank(raw) -> str | None:
    text = "" if raw is None else str(raw).strip()
    return text or None


def _parse_age(raw) -> int | None:
    text = "" if raw is None else str(raw).strip()
    if not text:
        return None
    try:
        value = int(text)
    except ValueError:
        return None
    if value < 0 or value > 120:
        return None
    return value


def _shown(value) -> str:
    if value is None:
        return ""
    return str(value)


def _intake_seed() -> dict:
    profile = st.session_state.profile
    if profile is None:
        return {"age": "", "sex": "", "diagnosis": "", "city": "", "state": ""}
    return {
        "age": _shown(profile.age),
        "sex": profile.sex or "",
        "diagnosis": profile.diagnosis or "",
        "city": profile.location_city or "",
        "state": profile.location_state or "",
    }


def _profile_from_pending(pending: dict) -> PatientProfile:
    """Save only what was typed. Do not invent missing matching inputs."""
    profile = PatientProfile(
        age=_parse_age(pending.get("age")),
        sex=_blank(pending.get("sex")),
        diagnosis=_blank(pending.get("diagnosis")),
        location_city=_blank(pending.get("city")),
        location_state=_blank(pending.get("state")),
        search_radius_miles=None,
        key_labs={},
        source="form",
    )
    profile.missing_fields = missing_required(profile)
    return profile


def _clear_discussion() -> None:
    st.session_state.discussion_answer = None
    st.session_state.discussion_trial_id = None
    st.session_state.stt_question = ""


def _reset_match_state() -> None:
    st.session_state.ranked = []
    st.session_state.search_summary = None
    st.session_state.selected_trials = []
    _clear_discussion()


def _visit_export_bytes() -> bytes:
    profile = st.session_state.get("profile")
    profile_rows = []
    if profile is not None:
        for name in ("age", "sex", "diagnosis", "location_city", "location_state"):
            value = getattr(profile, name, None)
            if value not in (None, ""):
                profile_rows.append(f"{name}: {value}")
    summary = st.session_state.get("search_summary") or {}
    receipt = []
    inputs = summary.get("inputs") if isinstance(summary, dict) else None
    if isinstance(inputs, dict):
        receipt = [f"{key}: {value}" for key, value in inputs.items()]
    chosen = (st.session_state.get("selected_trials") or [None])[0]
    trial = getattr(chosen, "trial", None)
    kept = []
    if trial is not None:
        kept = [
            f"nct_id: {getattr(trial, 'nct_id', '') or 'not stored'}",
            f"title: {getattr(trial, 'title', '') or 'not stored'}",
        ]
    stored = st.session_state.get("discussion_answer") or {}
    answer = []
    if isinstance(stored, dict) and stored.get("answer"):
        answer = [stored.get("answer") or ""]
        answer.extend(f"Source: {item}" for item in stored.get("sources") or [])
    text = visit_export_text([
        ("Saved profile", profile_rows),
        ("Search receipt", receipt),
        ("Kept trial", kept),
        ("Discussion answer", answer),
    ])
    return text.encode("utf-8")


def _clear_run() -> None:
    """Drop session copies of this visit. A file already downloaded is unchanged."""
    st.session_state.profile = None
    st.session_state.intake_editing = False
    st.session_state.intake_step = "inputs"
    st.session_state.pending_intake = None
    st.session_state.pdf_dual_read = None
    _clear_record_state()
    _reset_match_state()
    st.session_state.session_review_notes = {}
    for key in list(st.session_state.keys()):
        if str(key).startswith(("review_criterion_", "review_followup_")):
            del st.session_state[key]


def _render_pdf_dual_read(reads: dict | None) -> None:
    """Show the PDF text layer and the OCR read. A disagreement stays unconfirmed."""
    if not reads:
        return
    st.subheader("PDF text layer and OCR")
    st.write("Text layer")
    st.text((reads.get("text_layer") or "")[:2000] or "(empty text layer)")
    st.write("OCR")
    if not reads.get("ocr_available"):
        st.info(
            "OCR is not installed on this machine. "
            "The text layer is not copied into the OCR read."
        )
    else:
        st.text((reads.get("ocr") or "")[:2000] or "(empty OCR read)")
    if reads.get("disagree"):
        st.warning(
            "The text layer and OCR disagree. Confirm which read to keep. "
            "Neither read is written into the saved profile."
        )


def _clear_record_state() -> None:
    st.session_state.uploaded_notes_text = ""
    st.session_state.ingested_vignette_path = ""
    st.session_state.conflict_count = None
    st.session_state.conflict_groups = ()
    st.session_state.ingested_conflict_resolution = None
    st.session_state.unconfirmed_extract = None
    st.session_state.unconfirmed_extract_error = ""
    st.session_state.unconfirmed_vignette_profile = None


def _start_new_profile() -> None:
    """Drop the session profile so the wizard starts blank. Does not edit files."""
    st.session_state.profile = None
    st.session_state.intake_editing = True
    st.session_state.intake_step = "inputs"
    st.session_state.pending_intake = None
    st.session_state.form_nonce = st.session_state.get("form_nonce", 0) + 1
    st.session_state.selected_profile_label = ""
    st.session_state.selected_gold_path = ""
    _clear_record_state()
    _reset_match_state()


def _select_existing_profile(path: Path, label: str) -> None:
    """Load an authored file as the session profile. Missing fields stay missing."""
    profile = profile_from_gold_file(path)
    profile.missing_fields = missing_required(profile)
    st.session_state.profile = profile
    st.session_state.intake_editing = False
    st.session_state.intake_step = "inputs"
    st.session_state.pending_intake = None
    st.session_state.form_nonce = st.session_state.get("form_nonce", 0) + 1
    st.session_state.selected_profile_label = label
    st.session_state.selected_gold_path = str(path)
    radius = authored_search_radius(profile.search_radius_miles)
    if radius is not None:
        st.session_state.search_radius_miles = radius
        st.session_state.search_radius_source = "authored file"
    _reset_match_state()
    record = source_record_for_gold_file(path)
    notes = record.get("patient_notes") or ""
    if not isinstance(notes, str):
        notes = ""
    vignette_id = str(record.get("vignette_id") or path.stem)
    vignette_path = _ROOT / "data" / "vignettes" / f"{vignette_id}.json"
    _store_ingested_note(
        notes,
        vignette_path=str(vignette_path) if vignette_path.is_file() else "",
    )


def _render_decision_trace(kept, profile, radius) -> None:
    """Show the four decisions that kept the one selected trial."""
    trial = kept.trial
    summary = st.session_state.get("search_summary") or {}
    ranked = st.session_state.ranked or []
    position = next(
        (
            index
            for index, item in enumerate(ranked, start=1)
            if getattr(getattr(item, "trial", None), "nct_id", None) == trial.nct_id
        ),
        None,
    )
    patient = None
    if profile and profile.location_city and profile.location_state:
        patient = city_coords(profile.location_city, profile.location_state)
    site_name = ""
    site_open = False
    miles = getattr(kept, "distance_miles", None)
    if patient is not None:
        found_miles, loc, _coords = nearest_site(trial.locations or [], *patient)
        if loc is not None:
            site_open = True
            site_name = ", ".join(
                part
                for part in (loc.get("facility"), loc.get("city"), loc.get("state"))
                if part
            )
            if miles is None:
                miles = found_miles
    if not site_name:
        site_name = site_label(trial, profile)
        site_open = site_name not in ("", "?")
    lines = decision_trace_lines(
        nct_id=trial.nct_id,
        diagnosis=profile.diagnosis or "",
        diagnosis_listed=lists_saved_diagnosis(profile, trial),
        title=trial.title or "",
        condition=trial.condition or "",
        site_name="" if site_name == "?" else site_name,
        site_open_us=site_open and site_name not in ("", "?"),
        distance_miles=miles,
        radius_miles=int(radius) if radius is not None else summary.get("radius"),
        similarity=getattr(kept, "score", None),
        rank_position=position,
        ranked_count=len(ranked) or None,
        in_scope_count=summary.get("within_radius"),
    )
    st.subheader("Decision trace")
    st.caption("These are the steps this search used for the one selected trial.")
    for line in lines:
        st.write(line)


def _keep_one_trial(ranked_trial) -> None:
    previous = st.session_state.selected_trials
    previous_id = ""
    if previous:
        trial = getattr(previous[0], "trial", None)
        previous_id = getattr(trial, "nct_id", "") or ""
    st.session_state.selected_trials = [ranked_trial]
    new_id = ranked_trial.trial.nct_id
    if previous_id != new_id:
        _clear_discussion()
        st.session_state.discussion_trial_id = new_id
    st.rerun()


def _conflict_count_arg(record_imported: bool) -> int | None:
    """conflict_tab_status accepts only None, 0, or a count greater than 0."""
    if not record_imported:
        return None
    stored = st.session_state.get("conflict_count", None)
    if stored is None:
        return None
    count = int(stored)
    if count > 0:
        return count
    return 0


def _read_unconfirmed(text: str) -> None:
    """Call the note readers. Do not write their output into the saved profile."""
    try:
        extracted = auto_extract_from_text(text, radius_miles=_DEFAULT_RADIUS)
        extracted = apply_plain_text_mentions(extracted, text)
    except Exception as exc:  # noqa: BLE001 — ingest must still store the note
        st.session_state.unconfirmed_extract = None
        st.session_state.unconfirmed_extract_error = str(exc)
        return
    st.session_state.unconfirmed_extract = extracted
    st.session_state.unconfirmed_extract_error = ""


def _store_ingested_note(text: str, vignette_path: str = "") -> None:
    """Store a record. Ingest does not confirm fields or replace the saved profile."""
    st.session_state.uploaded_notes_text = text
    st.session_state.ingested_vignette_path = vignette_path
    st.session_state.conflict_count = None
    st.session_state.conflict_groups = ()
    st.session_state.ingested_conflict_resolution = None
    if vignette_path:
        st.session_state.unconfirmed_vignette_profile = profile_from_vignette_file(
            vignette_path
        )
    else:
        st.session_state.unconfirmed_vignette_profile = None
    if text.strip():
        _read_unconfirmed(text)
    else:
        st.session_state.unconfirmed_extract = None
        st.session_state.unconfirmed_extract_error = ""


def _render_intake_inputs() -> None:
    seed = _intake_seed()
    sex_options = ["", "Female", "Male", "Other", "Prefer not to say"]
    sex_seed = seed["sex"] if seed["sex"] in sex_options else ""
    if seed["sex"] and seed["sex"] not in sex_options:
        sex_options = [seed["sex"], *sex_options]
        sex_seed = seed["sex"]
    nonce = st.session_state.get("form_nonce", 0)
    with st.form(f"intake_inputs_{nonce}"):
        st.markdown("**Matching inputs**")
        st.caption("Required to run matching. Not required to save an incomplete profile.")
        left, right = st.columns(2)
        with left:
            age = st.text_input("Age", value=seed["age"])
            sex = st.selectbox("Sex", sex_options, index=sex_options.index(sex_seed))
            diagnosis = st.text_input("Diagnosis", value=seed["diagnosis"])
        with right:
            city = st.text_input("City", value=seed["city"])
            state = st.text_input("State", value=seed["state"])
        reviewed = st.form_submit_button("Review profile", type="primary")
    if reviewed:
        st.session_state.pending_intake = {
            "age": age,
            "sex": sex,
            "diagnosis": diagnosis,
            "city": city,
            "state": state,
        }
        st.session_state.intake_step = "review"
        st.rerun()


def _render_intake_review() -> None:
    pending = st.session_state.pending_intake or {}
    draft = _profile_from_pending(pending)
    missing = missing_required(draft)
    st.markdown("**Review before save**")
    st.write(f"Age: {pending.get('age') or 'not provided'}")
    st.write(f"Sex: {pending.get('sex') or 'not provided'}")
    st.write(f"Diagnosis: {pending.get('diagnosis') or 'not provided'}")
    st.write(f"City: {pending.get('city') or 'not provided'}")
    st.write(f"State: {pending.get('state') or 'not provided'}")
    if missing:
        st.warning(
            "Incomplete profile. Saving will keep these missing and will not invent values: "
            + ", ".join(missing)
        )
    else:
        st.success("All five matching inputs are present. Nothing else will be invented.")
    save_col, back_col = st.columns(2)
    with save_col:
        save = st.button("Save profile", type="primary", use_container_width=True)
    with back_col:
        back = st.button("Back to inputs", use_container_width=True)
    if back:
        st.session_state.intake_step = "inputs"
        st.session_state.form_nonce = st.session_state.get("form_nonce", 0) + 1
        st.rerun()
    if save:
        profile = _profile_from_pending(pending)
        st.session_state.profile = profile
        st.session_state.intake_editing = False
        st.session_state.intake_step = "inputs"
        st.session_state.pending_intake = None
        st.session_state.form_nonce = st.session_state.get("form_nonce", 0) + 1
        st.session_state.ranked = []
        st.session_state.search_summary = None
        st.session_state.selected_trials = []
        _clear_discussion()
        st.rerun()


def _render_intake_wizard() -> None:
    st.subheader("Patient profile")
    st.caption(
        "Inline wizard. Blank means not provided. "
        "Search radius and key labs are not on this form."
    )
    if (
        st.session_state.get("intake_step") == "review"
        and st.session_state.get("pending_intake")
    ):
        _render_intake_review()
    else:
        _render_intake_inputs()
    if st.session_state.profile is not None and st.button("Close editor"):
        st.session_state.intake_editing = False
        st.session_state.intake_step = "inputs"
        st.rerun()


def _render_saved_summary(profile: PatientProfile) -> None:
    missing = missing_required(profile)
    st.subheader("Incomplete profile" if missing else "Saved profile")
    st.write(
        f"Age: {_shown(profile.age) or 'not provided'} · "
        f"Sex: {profile.sex or 'not provided'} · "
        f"Diagnosis: {profile.diagnosis or 'not provided'} · "
        f"City: {profile.location_city or 'not provided'} · "
        f"State: {profile.location_state or 'not provided'}"
    )
    if missing:
        st.caption("Incomplete. Missing: " + ", ".join(missing) + ". Nothing was invented.")
    chosen = st.session_state.get("selected_profile_label") or ""
    if chosen:
        st.caption(
            f"Selected existing profile: {chosen}. "
            "These values come from the synthetic authored file, not from a new note read."
        )
    edit_col, new_col = st.columns(2)
    with edit_col:
        edit = st.button("Edit profile", use_container_width=True)
    with new_col:
        create_new = st.button("Create a new profile", use_container_width=True)
    if edit:
        st.session_state.intake_editing = True
        st.session_state.intake_step = "inputs"
        st.session_state.pending_intake = None
        st.session_state.form_nonce = st.session_state.get("form_nonce", 0) + 1
        st.rerun()
    if create_new:
        _start_new_profile()
        st.rerun()
    _render_existing_profile_picker(button_label="Use this profile instead")
    _render_saved_versus_note(profile)


def _render_saved_versus_note(profile: PatientProfile) -> None:
    """Show the saved profile beside the unconfirmed note read. Matching stays on the saved profile."""
    st.subheader("Saved profile and note read")
    st.caption(
        "Matching uses the saved profile. "
        "The note read is unconfirmed and does not replace those values."
    )
    extract = st.session_state.get("unconfirmed_extract")
    if extract is None:
        st.info("No unconfirmed note read is stored for this profile.")
        return
    saved = {
        "age": profile.age,
        "sex": profile.sex or "",
        "diagnosis": profile.diagnosis or "",
        "location_city": profile.location_city or "",
        "location_state": profile.location_state or "",
    }
    read = {
        "age": extract.age,
        "sex": extract.sex or "",
        "diagnosis": extract.diagnosis or "",
        "location_city": extract.location_city or "",
        "location_state": extract.location_state or "",
    }
    header = st.columns(4)
    header[0].write("Field")
    header[1].write("Saved profile")
    header[2].write("Unconfirmed note read")
    header[3].write("Mark")
    for row in field_source_comparison(saved, read):
        cols = st.columns(4)
        cols[0].write(row["field"])
        cols[1].write(_shown(row["saved"]) or "not stated")
        cols[2].write(_shown(row["read"]) or "not stated")
        cols[3].write(row["mark"])


def _render_unconfirmed_read() -> None:
    error = st.session_state.get("unconfirmed_extract_error") or ""
    if error:
        st.caption(f"The note could be stored, but the unconfirmed read failed: {error}")
    extract = st.session_state.get("unconfirmed_extract")
    if extract is None:
        return
    st.caption("Unconfirmed read. Ingest does not confirm fields. The saved profile was not changed.")
    st.write(
        f"Age: {_shown(extract.age) or 'not stated'} · "
        f"Sex: {extract.sex or 'not stated'} · "
        f"Diagnosis: {extract.diagnosis or 'not stated'} · "
        f"City: {extract.location_city or 'not stated'} · "
        f"State: {extract.location_state or 'not stated'}"
    )
    stated = st.session_state.get("unconfirmed_vignette_profile")
    if stated is not None:
        st.caption("Vignette file read via profile_from_vignette_file. It was not saved as intake.")


@st.dialog("Source record")
def _show_source_record(record: dict) -> None:
    """Show a source record. Closing this dialog does not change visit state."""
    if record.get("synthetic"):
        st.caption(
            "Synthetic source record. Closing this dialog does not save intake, "
            "ingest, delete, replace, or select a record."
        )
    else:
        st.caption(
            "Note from this session. Closing this dialog does not save intake, "
            "ingest, delete, replace, or select a record."
        )
    label = record.get("vignette_id") or "This session"
    kind = record.get("input_format") or "note"
    st.write(f"{label} · {str(kind).replace('_', ' ')}")
    notes = record.get("patient_notes") or ""
    if notes:
        st.text_area("Source note", value=notes, height=280, disabled=True)
    else:
        st.info("No source note is stored for this profile.")
    full = record.get("full_profile") or {}
    if full:
        st.markdown("**Authored record details**")
        st.caption("Shown for reading. Closing this dialog does not save these fields.")
        for label, value in flatten_record(full):
            st.write(f"{label}: {value or 'not provided'}")


def _active_gold_path() -> Path | None:
    raw = st.session_state.get("selected_gold_path") or ""
    if not raw:
        return None
    path = Path(raw)
    return path if path.is_file() else None


def _view_source_record() -> None:
    gold = _active_gold_path()
    if gold is not None:
        _show_source_record(source_record_for_gold_file(gold))
        return
    notes = st.session_state.get("uploaded_notes_text") or ""
    _show_source_record(
        {
            "vignette_id": "",
            "synthetic": False,
            "input_format": "uploaded note",
            "patient_notes": notes,
            "full_profile": {},
        }
    )


def _render_note_question() -> None:
    """Clinician question over the captured note. It does not wait for a kept trial."""
    st.subheader("Ask the stored note")
    st.caption(
        "This reads captured note sentences only. "
        "A saved profile value wins when the question names that field. "
        "A patient-facing trial question stays on Matching after one trial is kept."
    )
    question = st.text_input("Question about the stored note", key="note_question")
    if st.button("Read the stored note", key="note_question_ask"):
        profile = st.session_state.get("profile")
        saved = {}
        if profile is not None:
            for name in ("age", "sex", "diagnosis", "location_city", "location_state"):
                value = getattr(profile, name, None)
                if value not in (None, ""):
                    saved[name] = str(value)
        st.session_state.note_question_result = note_span_answer(
            st.session_state.get("uploaded_notes_text") or "",
            question,
            saved,
        )
    result = st.session_state.get("note_question_result")
    if isinstance(result, dict) and result.get("answer"):
        st.write(result["answer"])


def _render_records_tab() -> None:
    gold = _active_gold_path()
    label = st.session_state.get("selected_profile_label") or ""
    if gold is not None:
        st.caption(
            f"Source record for {label or gold.stem}. "
            "Other profiles' vignettes are not listed here. "
            "Viewing this record does not change the saved profile."
        )
        if st.button("View this profile's source record", key="view_source_record"):
            _view_source_record()
        _render_record_fields(source_record_for_gold_file(gold), editable=True)
        _render_note_question()
        return
    st.caption(
        "This profile has no authored vignette. "
        "Upload a note for this profile. Other profiles' vignettes are not listed here."
    )
    uploaded = st.file_uploader(
        "Upload a referral letter, clinic note, or summary",
        type=["pdf", "txt", "docx", "md"],
        help="Uploaded notes stay on this machine. Uploading does not fill the saved profile.",
        key="record_upload",
    )
    if uploaded is not None:
        token = f"{uploaded.name}:{getattr(uploaded, 'size', 0)}"
        if st.session_state.get("ingested_upload_token") != token:
            name = uploaded.name.lower()
            raw = uploaded.getvalue()
            if name.endswith(".pdf"):
                reads = compare_pdf_bytes(raw)
                st.session_state.pdf_dual_read = reads
                note_text = reads["text_layer"]
            else:
                st.session_state.pdf_dual_read = None
                note_text = parse_uploaded_file(uploaded)
            _store_ingested_note(note_text, vignette_path="")
            session = st.session_state.get("visit_session")
            if session is not None:
                save_attachment(session, label or "session", uploaded.name, raw)
            st.session_state.ingested_upload_token = token
            st.rerun()
    note = st.session_state.get("uploaded_notes_text") or ""
    _render_pdf_dual_read(st.session_state.get("pdf_dual_read"))
    if note:
        st.write(f"A note is stored for this profile ({len(note)} characters).")
    else:
        st.write("No record has been ingested for this profile.")
    _render_note_question()
    _render_unconfirmed_read()
    if note:
        if st.button("View source record", key="view_uploaded_source"):
            _view_source_record()


def _render_conflict_tab() -> None:
    st.write(
        "Matching uses the saved profile. This tab reports inconsistent statements in the note."
    )
    notes = (st.session_state.get("uploaded_notes_text") or "").strip()
    record_imported = bool(notes)
    status = conflict_tab_status(
        record_imported=record_imported,
        conflict_count=_conflict_count_arg(record_imported),
    )
    st.write(status)
    if conflict_tab_needs_attention(status):
        st.warning("Attention: conflicting statements were detected in the ingested note.")
    if not record_imported:
        st.info("No record imported. Ingest a note on the Records tab before review.")
        return
    if st.session_state.get("conflict_count", None) is None:
        st.info("Review pending until this note is scanned. Scanning does not change the saved profile.")
        if st.button("Scan the ingested note", key="scan_conflicts"):
            groups = conflict_groups_from_text(st.session_state.get("uploaded_notes_text") or "")
            st.session_state.conflict_groups = groups
            st.session_state.conflict_count = len(groups) if len(groups) > 0 else 0
            st.rerun()
        return

    groups = tuple(st.session_state.get("conflict_groups") or ())
    if not groups:
        st.info(
            "No detected conflicts. The ingested note has no conflicting age or creatinine mentions."
        )
        return
    st.caption(
        "Recording a choice does not write intake, ranking, or trial selection."
    )
    labels = [
        f"{group[0].field.replace('_', ' ')} ({len(group)} mentions)"
        for group in groups
    ]
    picked = st.selectbox(
        "Conflict in the ingested note",
        options=list(range(len(groups))),
        format_func=lambda index: labels[index],
        key="ingested_conflict_group",
    )
    group = groups[picked]
    for item in group:
        unit = item.fact.unit or ""
        st.write(f"{item.fact.value} {unit} — {item.span.text}")
    with st.form("ingested_conflict_form"):
        chosen_index = st.selectbox(
            "Mention to record",
            options=list(range(len(group))),
            format_func=lambda index: (
                f"{group[index].fact.value} {group[index].fact.unit or ''}"
            ),
        )
        reviewer = st.text_input("Reviewer identity")
        reason = st.text_area("Reason")
        recorded = st.form_submit_button("Record this resolution")
    if recorded:
        try:
            resolution = submit_conflict_review(
                group,
                chosen=group[chosen_index],
                actor="clinician",
                reviewer=reviewer,
                reason=reason,
                synthetic=True,
            )
        except (ValueError, PermissionError) as error:
            st.error(f"No resolution was recorded: {error}")
        else:
            st.session_state["ingested_conflict_resolution"] = {
                "reviewer": resolution.reviewer,
                "reason": resolution.reason,
                "value": str(resolution.resolved.value),
                "unit": resolution.resolved.unit,
            }
            st.success("Resolution recorded for this session. The saved profile was not changed.")
    saved = st.session_state.get("ingested_conflict_resolution")
    if saved:
        st.write(
            f"Last recorded choice: {saved['value']} {saved['unit'] or ''} "
            f"by {saved['reviewer']}. Intake, ranking, and trial selection were not changed."
        )


def _render_existing_profile_picker(button_label: str) -> None:
    """Selecting a saved profile opens it. There is no Load click."""
    del button_label
    if st.session_state.get("visit_session") is None:
        st.info("Sign in before opening a saved profile.")
        return
    visible = _visible_profiles()
    if not visible:
        st.info("No saved profile is visible for this login.")
        return
    labels = [row.get("label") or row.get("patient_id") or "Saved profile" for row in visible]
    current = st.session_state.get("selected_profile_label") or labels[0]
    if current not in labels:
        current = labels[0]
    picked = st.selectbox(
        "Existing profile",
        labels,
        index=labels.index(current),
        help="Saved profiles for this login. Selecting one opens that record.",
    )
    row = next(
        item
        for item in visible
        if (item.get("label") or item.get("patient_id") or "Saved profile") == picked
    )
    path = row.get("path") or ""
    if path and st.session_state.get("selected_gold_path") != path:
        try:
            _open_saved_profile(row)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            st.error(f"That profile was not opened: {exc}")
        else:
            st.rerun()


def _render_profile_start() -> None:
    st.subheader("Patient profile")
    choice = st.radio(
        "Profile start",
        ["Create a new profile", "Select an existing profile"],
        horizontal=True,
        key="profile_start",
    )
    if choice == "Select an existing profile":
        _render_existing_profile_picker("Use this profile")
        return
    _render_intake_wizard()


def _open_patient_id() -> str:
    session = st.session_state.get("visit_session")
    if session is not None and getattr(session, "role", "") == "patient":
        return getattr(session, "patient_id", "") or ""
    return Path(st.session_state.get("selected_gold_path") or "").stem


def _render_saved_trials_for_login() -> list:
    """Trials saved for the signed-in patient. Another patient's list is not shown."""
    session = st.session_state.get("visit_session")
    if session is None or getattr(session, "role", "") != "patient":
        return []
    patient_id = getattr(session, "patient_id", "") or ""
    st.subheader("Trials assigned by a physician")
    if not patient_id:
        st.info("This login has no patient record.")
        return []
    try:
        rows = list_saved_trials(session, patient_id)
    except AccessDenied:
        st.info("Those trials are not visible for this login.")
        return []
    if not rows:
        st.info("No trials have been assigned for this patient.")
        return []
    records = []
    for row in rows:
        nct_id = row["nct_id"]
        stored = load_corpus_trial(nct_id)
        stored_url = getattr(stored, "url", None) if stored is not None else None
        if isinstance(stored_url, str) and stored_url.startswith("https://"):
            url = stored_url
        else:
            url = f"https://clinicaltrials.gov/study/{nct_id}"
        st.write(f"{nct_id} — {row['title']}")
        st.link_button(
            "View on ClinicalTrials.gov",
            url,
            key=f"assigned_link_{nct_id}",
        )
        if stored is not None:
            records.append(stored)
    st.subheader("Assigned trial map")
    st.caption("The map shows the saved place and sites stored for the assigned trials.")
    st_folium(
        create_assigned_trial_map(st.session_state.get("profile"), records),
        width=700,
        height=450,
        key="assigned_trial_map",
    )
    if not records:
        st.caption("No stored site coordinates for these assigned trials.")
    return rows



# PAGE — PATIENT VIEW
def _render_discussion_pane() -> None:
    st.subheader("Discuss selected trials")
    st.caption(
        "A typed question and a spoken question use the same Navigator answer. "
        "The spoken reply uses that answer text. "
        "This pane does not write intake, resolve a conflict, rerank, or change the selection."
    )
    if not st.session_state.selected_trials:
        session = st.session_state.get("visit_session")
        if session is not None and getattr(session, "role", "") == "patient":
            st.info("A physician has not assigned a trial for this login yet.")
        else:
            st.info("Select one trial on this page before asking a question.")
    else:
        chosen = st.session_state.selected_trials[0]
        trial = getattr(chosen, "trial", None)
        trial_id = getattr(trial, "nct_id", "") or ""
        if not discussion_allowed([trial_id]):
            st.info("Select one trial on this page before asking a question.")
        else:
            st.markdown(
                '<div class="cth-section"><span class="cth-section-dot"></span>Voice Input</div>',
                unsafe_allow_html=True,
            )
            st.write("Voice Input supplies a question for this trial only. A denied microphone leaves the typed question usable.")
            spoken_now = listen_widget()
            if spoken_now:
                st.session_state.stt_question = spoken_now
            st.write(f"Selected trial: {trial_id} — {getattr(trial, 'title', '')}")
            if st.session_state.get("discussion_trial_id") not in (None, trial_id):
                st.session_state.discussion_answer = None
            question_key = f"discussion_question_{trial_id}"
            spoken = fill_question(st.session_state.get("stt_question") or "")
            if spoken:
                st.session_state[question_key] = spoken
                st.session_state.stt_question = ""
            question = st.text_input(
                "Ask about this selected trial",
                key=question_key,
                placeholder="What does randomization mean in this study?",
            )
            ask_text = st.button("Get answer", key="discussion_get_answer")
            ask_voice = st.button("Ask spoken question", key="discussion_ask_voice")
            if ask_text and question.strip():
                _ask_kept_trial(question.strip(), trial, trial_id, "text", chosen)
            if ask_voice and question.strip():
                _ask_kept_trial(question.strip(), trial, trial_id, "voice", chosen)
                st.session_state.pending_speech = True
            stored = st.session_state.get("discussion_answer")
            if (
                isinstance(stored, dict)
                and stored.get("trial_id") == trial_id
                and st.session_state.get("discussion_trial_id") == trial_id
            ):
                replay = captioned_replay(stored.get("answer") or "")
                if st.button("Replay with captions", key=f"replay_{trial_id}"):
                    st.session_state.pending_speech = True
                    replay = captioned_replay(stored.get("answer") or "")
                if st.session_state.get("pending_speech") and replay["spoken"]:
                    components.html(synthesis_html(replay["spoken"]), height=0)
                    st.session_state.pending_speech = False
                sac_ui.card(title="Answer", description=replay["captions"] or stored.get("answer") or "", color="primary")
                if replay["captions"]:
                    st.write("Captions: " + replay["captions"])
                elif replay["status"] == "gap":
                    st.caption("No checked answer is stored to replay.")
                for source in stored.get("sources") or []:
                    st.caption(f"Source: {source[:200]}")
                if stored.get("failed"):
                    st.caption("Navigator did not return an answer. Retry the question.")
                if stored.get("missing"):
                    sac_ui.alert(
                        "Missing information",
                        description="I don't have enough information to answer that from the selected trial. Please ask the care team.",
                        color="warning",
                    )
            elif stored:
                st.caption("The previous answer belonged to a different trial and is not shown.")
# PAGE — ABOUT

def _render_patient_own_records(session) -> None:
    """This login's saved fields and uploads. Other patients are not listed."""
    patient_id = getattr(session, "patient_id", "") or ""
    if st.session_state.get("patient_records_bound") != patient_id:
        for key in (
            "patient_record_note_text",
            "patient_record_upload",
            "patient_record_photo_upload",
            "patient_record_fhir_upload",
        ):
            st.session_state.pop(key, None)
        st.session_state.patient_records_bound = patient_id
        st.session_state.patient_note_owner = ""
        st.session_state.patient_saved_note_text = ""
        st.session_state.pop("patient_note_saved_token", None)
        st.session_state.pop("patient_chart_saved_token", None)
    st.subheader("My records")
    st.caption(
        "The saved profile, stored source attachments, and temporary previews are separate. "
        "Other patients' records are not listed. "
        "Uploading or previewing does not change the saved profile."
    )
    conflict_text = None
    files = []
    if not patient_id:
        st.info("This login has no patient record.")
    else:
        try:
            files = list_stored_attachments(session, patient_id)
        except AccessDenied:
            files = None
        else:
            parts = []
            if st.session_state.get("patient_note_owner") == patient_id:
                parts.append(st.session_state.get("patient_saved_note_text") or "")
            for item in files:
                extracted = item.get("extracted_text") or ""
                if extracted:
                    parts.append(extracted)
            conflict_text = "\n".join(part for part in parts if str(part).strip())
    if files is None:
        st.warning("Conflict status is not available for this login.")
        groups = ()
    else:
        imported = bool((conflict_text or "").strip())
        groups = conflict_groups_from_text(conflict_text or "") if imported else ()
        status = conflict_tab_status(
            record_imported=imported,
            conflict_count=len(groups) if imported else None,
        )
        if conflict_tab_needs_attention(status):
            st.warning(status)
        else:
            st.write(status)
    with st.expander("Saved patient profile", expanded=True):
        profile = st.session_state.get("profile")
        if profile is not None:
            st.write(
                f"Age: {_shown(profile.age) or 'not provided'} · "
                f"Sex: {profile.sex or 'not provided'} · "
                f"Diagnosis: {profile.diagnosis or 'not provided'} · "
                f"City: {profile.location_city or 'not provided'} · "
                f"State: {profile.location_state or 'not provided'}"
            )
        gold = _active_gold_path()
        if gold is not None:
            _render_record_fields(source_record_for_gold_file(gold), editable=False)
        elif profile is None:
            st.write("No saved profile is open for this login.")
    st.markdown("**Add a record**")
    note = st.text_area("Typed note", key="patient_record_note_text")
    if st.button("Save note as source attachment", key="patient_record_note_save"):
        body = (note or "").strip()
        if not body:
            st.error("The note is empty.")
        elif not patient_id:
            st.error("This login has no patient record.")
        elif "text/plain" not in ALLOWED_CONTENT_TYPES:
            st.error("This store does not accept a plain-text note.")
        else:
            data = body.encode("utf-8")
            token = f"{patient_id}:{hashlib.sha256(data).hexdigest()}"
            if st.session_state.get("patient_note_saved_token") == token:
                st.info("That note is already stored for this login.")
            else:
                try:
                    store_attachment(session, patient_id, "typed-note.txt", "text/plain", data)
                except (AccessDenied, ValueError) as exc:
                    st.error(str(exc))
                else:
                    st.session_state.patient_note_saved_token = token
                    st.session_state.patient_note_owner = patient_id
                    st.session_state.patient_saved_note_text = body
                    st.rerun()
    uploaded = st.file_uploader(
        "Chart file",
        type=["pdf", "txt", "md"],
        accept_multiple_files=False,
        help="Saving stores the file for this login. It does not fill the saved profile.",
        key="patient_record_upload",
    )
    if uploaded is not None and Path(uploaded.name).suffix.lower() == ".pdf":
        st.caption("Temporary chart preview — not stored until you save it.")
        _render_pdf_dual_read(compare_pdf_bytes(uploaded.getvalue()))
    if st.button("Save chart file as source attachment", key="patient_record_chart_save"):
        if uploaded is None:
            st.error("Choose a chart file before saving it.")
        elif not patient_id:
            st.error("This login has no patient record.")
        else:
            kind = {
                ".pdf": "application/pdf",
                ".txt": "text/plain",
                ".md": "text/plain",
            }.get(Path(uploaded.name).suffix.lower())
            if kind is None or kind not in ALLOWED_CONTENT_TYPES:
                st.error("This store accepts a PDF or a text note.")
            else:
                data = uploaded.getvalue()
                token = f"{patient_id}:{uploaded.name}:{hashlib.sha256(data).hexdigest()}"
                if st.session_state.get("patient_chart_saved_token") == token:
                    st.info("That chart file is already stored for this login.")
                else:
                    try:
                        store_attachment(session, patient_id, uploaded.name, kind, data)
                    except (AccessDenied, ValueError) as exc:
                        st.error(str(exc))
                    else:
                        st.session_state.patient_chart_saved_token = token
                        st.rerun()
    photo = st.file_uploader(
        "Photo — temporary preview only",
        type=["png", "jpg", "jpeg"],
        accept_multiple_files=False,
        key="patient_record_photo_upload",
    )
    if photo is not None:
        st.image(photo.getvalue(), caption="Temporary preview — not saved or transcribed")
    fhir_file = st.file_uploader(
        "FHIR JSON — temporary preview only",
        type=["json"],
        accept_multiple_files=False,
        key="patient_record_fhir_upload",
    )
    if fhir_file is not None:
        st.caption("Temporary FHIR preview — not saved to your profile")
        try:
            payload = json.loads(fhir_file.getvalue().decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            st.error("That file is not valid JSON.")
        else:
            kind = payload.get("resourceType") if isinstance(payload, dict) else "not an object"
            st.write(f"resourceType: {kind or 'missing'}")
            st.info("Patient-specific fields are withheld. This file is not bound to this login.")
    with st.expander("Source records and attachments", expanded=False):
        if files is None:
            st.info("This login cannot open those records.")
        elif not files:
            st.write("No uploaded record is stored for this login.")
        else:
            for item in files:
                name = item.get("original_name") or "uploaded record"
                size = item.get("byte_size")
                size_text = f"{size} bytes" if size is not None else "size not stored"
                st.write(f"{name} — {size_text}")
                extracted = item.get("extracted_text") or ""
                if extracted:
                    st.text(extracted[:2000])
                if item.get("content_type") == "application/pdf" and patient_id:
                    try:
                        raw = open_stored_attachment(session, patient_id, item.get("attachment_id") or "")
                    except (AccessDenied, LookupError, ValueError):
                        st.caption("The stored PDF could not be opened for this login.")
                    else:
                        _render_pdf_dual_read(compare_pdf_bytes(raw))
    with st.expander("Conflict report", expanded=False):
        if not patient_id:
            st.info("This login has no patient record.")
        elif files is None:
            st.info("Conflict status is not available for this login.")
        elif not groups:
            st.write("No conflicting age or creatinine mentions are stored for this login.")
        else:
            for group in groups:
                for item in group:
                    unit = item.fact.unit or ""
                    st.write(f"{item.fact.value} {unit} — {item.span.text}")


def _render_workspace() -> None:
    if st.session_state.get("visit_session") is None:
        st.info("Sign in with the patient login or the provider login in the sidebar.")
        return
    session = st.session_state.get("visit_session")
    if getattr(session, "role", "") == "patient":
        visible = _visible_profiles()
        first = visible[0] if visible else {}
        first_path = first.get("path") or ""
        if len(visible) == 1 and first_path and st.session_state.get("selected_gold_path") != first_path:
            try:
                _open_saved_profile(visible[0])
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                st.error(f"The saved profile was not opened: {exc}")
            else:
                st.rerun()
        trials_tab, records_tab = st.tabs(["Assigned trials", "My records"])
        with trials_tab:
            _use_assigned_for_discussion(_render_saved_trials_for_login())
            _render_discussion_pane()
        with records_tab:
            _render_patient_own_records(session)
        return
    _render_saved_trials_for_login()
    visible = _visible_profiles()
    first = visible[0] if visible else {}
    first_path = first.get("path") or ""
    if len(visible) == 1 and first_path and st.session_state.get("selected_gold_path") != first_path:
        try:
            _open_saved_profile(visible[0])
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            st.error(f"The saved profile was not opened: {exc}")
        else:
            st.rerun()
    saved = st.session_state.profile is not None
    editing = bool(st.session_state.get("intake_editing"))
    if not saved:
        st.info("Ingest and review wait on a saved profile.")
        _render_profile_start()
        return
    if editing:
        _render_intake_wizard()
    else:
        _render_saved_summary(st.session_state.profile)
    _render_front_door()
    records_tab, conflict_tab = st.tabs(list(WORKSPACE_TABS))
    with records_tab:
        _render_records_tab()
    with conflict_tab:
        _render_conflict_tab()


def _render_front_door() -> None:
    """Typed text, a chart file, and a photo stay separate. No patient answer."""
    st.subheader("Visit entry")
    st.caption(
        "One entry can hold a typed note, a chart file, and a photo. "
        "Each input stays in its own slot. This entry does not answer a patient question. "
        "A photo is not transcribed."
    )
    typed = st.text_area("Typed note for this entry", key="front_door_typed")
    chart = st.file_uploader(
        "Chart file for this entry",
        type=["pdf", "txt", "docx", "md"],
        key="front_door_chart",
    )
    photo = st.file_uploader(
        "Photo for this entry",
        type=["png", "jpg", "jpeg"],
        key="front_door_photo",
    )
    if st.button("Keep these entry inputs separate", key="front_door_keep"):
        receipt = front_door_receipt(
            typed=typed,
            chart_name=getattr(chart, "name", "") or "",
            photo_name=getattr(photo, "name", "") or "",
        )
        st.session_state.front_door = receipt
    receipt = st.session_state.get("front_door")
    if isinstance(receipt, dict):
        st.write(f"Typed note: {receipt.get('typed') or 'not stored'}")
        st.write(f"Chart file: {receipt.get('chart_name') or 'not stored'}")
        st.write(f"Photo: {receipt.get('photo_name') or 'not stored'}")
        st.write("Photo transcribed: no.")
        st.write("Patient answer from this entry: no.")
    fhir_file = st.file_uploader("FHIR Patient JSON", type=["json"], key="fhir_patient_upload")
    if st.button("Read FHIR Patient", key="fhir_patient_read_button") and fhir_file is not None:
        try:
            payload = json.loads(fhir_file.getvalue().decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            st.session_state.fhir_patient_read = {"status": "gap", "fields": {}, "saved": False}
        else:
            st.session_state.fhir_patient_read = fhir_patient_read(payload)
    fhir_read = st.session_state.get("fhir_patient_read")
    if isinstance(fhir_read, dict) and fhir_read.get("status") == "ok":
        for name, value in (fhir_read.get("fields") or {}).items():
            st.write(f"FHIR {name}: {value or 'not stored'}")
        st.caption("Unconfirmed FHIR Patient read. The saved profile was not changed.")
    elif isinstance(fhir_read, dict) and fhir_read.get("status") == "gap":
        st.caption("That file is not a FHIR Patient resource. The saved profile was not changed.")


def _store_fingerprint(path: Path) -> str:
    """SHA-256 of the saved store file. Computed once, at search time."""
    if not path.is_file():
        return ""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _coverage_snapshot(profile, radius: int) -> dict:
    profile_id = Path(st.session_state.get("selected_gold_path") or "").stem
    if not profile_id:
        profile_id = st.session_state.get("selected_profile_label") or ""
    return {
        "profile_id": profile_id,
        "store_fingerprint": _store_fingerprint(INDEX_PATH),
        "checks": [
            "diagnosis listed in the title or condition",
            "open U.S. site inside the search radius, in miles",
            "statement similarity order inside that set",
        ],
        "radius_miles": int(radius),
        "diagnosis": profile.diagnosis or "",
    }


ALLOWLISTED_PREVIEW_FIELDS = (
    "diagnosis_used_in_matching",
    "nct_id",
)
_EXPECTED_CRITERION_STATUSES = ("met", "not_met", "uncertain")


def _is_sha256(value) -> bool:
    if not isinstance(value, str) or len(value) != 64:
        return False
    return all(character in "0123456789abcdef" for character in value)


def _nonnegative_int(value, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{label} must be a nonnegative integer")
    return value


def similarity_margin_reading(selected_score, following_score) -> dict:
    """Selected similarity minus the next displayed candidate, in similarity units."""
    if following_score is None:
        return {
            "available": False,
            "margin": None,
            "label": "Similarity margin unavailable: no following displayed candidate.",
        }
    if selected_score is None:
        return {
            "available": False,
            "margin": None,
            "label": "Similarity margin unavailable: the selected similarity is not stored.",
        }
    margin = float(selected_score) - float(following_score)
    return {
        "available": True,
        "margin": margin,
        "label": (
            f"Similarity margin: {margin} similarity units "
            "(selected similarity minus the next displayed candidate)."
        ),
    }


def following_displayed_similarity(displayed: list, selected_nct_id: str):
    """Score of the next card in display order. Not the next-highest score."""
    for index, (nct_id, _score) in enumerate(displayed):
        if nct_id == selected_nct_id:
            if index + 1 >= len(displayed):
                return None
            return displayed[index + 1][1]
    return None


def review_budget_excess(uncertain_count: int, budget: int) -> dict:
    """Nonnegative provider review budget and the excess of uncertain criteria over it."""
    budget_n = _nonnegative_int(budget, "provider review budget")
    uncertain_n = _nonnegative_int(uncertain_count, "uncertain criteria count")
    excess = uncertain_n - budget_n
    if excess < 0:
        excess = 0
    return {
        "budget": budget_n,
        "uncertain": uncertain_n,
        "excess": excess,
        "label": (
            f"Provider review budget: {budget_n}. "
            f"Uncertain criteria: {uncertain_n}. "
            f"Excess over budget: {excess}. "
            "All criterion evidence stays visible."
        ),
    }


def allowlisted_match_preview(*, diagnosis: str | None, nct_id: str | None, narrative: str = "") -> dict:
    """Preview from diagnosis already used in matching and saved NCT identity.

    The allowlist is those two fields. Unrestricted narrative is not copied.
    """
    del narrative
    diagnosis_text = diagnosis or ""
    saved_nct = nct_id or ""
    allowlist = list(ALLOWLISTED_PREVIEW_FIELDS)
    if not diagnosis_text or not saved_nct:
        return {
            "available": False,
            "allowlist": allowlist,
            "gap": (
                "Allowlisted preview gap: diagnosis already used in matching or saved NCT identity is missing. "
                "Unrestricted narrative is not copied in its place."
            ),
        }
    return {
        "available": True,
        "allowlist": allowlist,
        "diagnosis_used_in_matching": diagnosis_text,
        "nct_id": saved_nct,
        "label": (
            f"Allowlist: {', '.join(ALLOWLISTED_PREVIEW_FIELDS)}. "
            f"Diagnosis used in matching: {diagnosis_text}. "
            f"Saved NCT identity: {saved_nct}."
        ),
    }


def in_scope_distance_distribution(summary: dict | None) -> dict:
    """One nearest open U.S. site per in-scope study, from the search summary only."""
    gap = (
        "Distance distribution gap: the full in-scope population is not on this search summary. "
        "The displayed cards are not that population."
    )
    if not isinstance(summary, dict) or "in_scope_site_miles" not in summary:
        return {"available": False, "gap": gap}
    rows = summary.get("in_scope_site_miles")
    if not isinstance(rows, list) or any(not isinstance(row, dict) or "miles" not in row for row in rows):
        return {"available": False, "gap": gap}
    parts = []
    for row in rows:
        miles = row.get("miles")
        miles_text = "unavailable" if miles is None else repr(miles)
        parts.append(f"{row.get('nct_id') or 'unknown study'} {miles_text}")
    mile_text = ", ".join(parts) if parts else "none"
    return {
        "available": True,
        "study_count": len(rows),
        "miles": [row.get("miles") for row in rows],
        "label": (
            f"In-scope study count: {len(rows)}. "
            f"Miles, one nearest open U.S. site per study: {mile_text}. "
            "This population is the in-scope set stored on the search summary, not the displayed cards."
        ),
    }


def stored_run_fingerprint_binding(summary: dict | None) -> dict:
    """Bind the SHA-256 already stored on this search receipt. Do not hash a later file."""
    coverage = {}
    if isinstance(summary, dict) and isinstance(summary.get("coverage"), dict):
        coverage = summary["coverage"]
    fingerprint = coverage.get("store_fingerprint") or ""
    if _is_sha256(fingerprint):
        return {
            "available": True,
            "sha256": fingerprint,
            "label": (
                "This selected run is bound to the store fingerprint already stored on this search receipt: "
                f"{fingerprint}. "
                "This is not a new hash of a later store file."
            ),
        }
    return {
        "available": False,
        "gap": (
            "Store fingerprint binding gap: this search receipt does not already store a SHA-256. "
            "A later file is not hashed and claimed as this result."
        ),
    }


def receipt_radius(summary: dict | None):
    """Radius stored on the search receipt. A later widget value is not a substitute."""
    if not isinstance(summary, dict):
        return None
    radius = summary.get("radius")
    inputs = summary.get("inputs") if isinstance(summary.get("inputs"), dict) else {}
    input_radius = inputs.get("radius_miles") if isinstance(inputs, dict) else None
    if radius is not None and input_radius is not None and radius != input_radius:
        return None
    if radius is not None:
        return radius
    return input_radius


def selected_site_radius_comparison(summary: dict | None, miles) -> dict:
    """Unrounded stored miles, receipt radius, and the visit's existing <= comparison."""
    gap = (
        "Radius comparison gap: the selected site's unrounded miles or the radius used by this search "
        "is not stored. A different distance is not computed in its place."
    )
    radius = receipt_radius(summary)
    if miles is None or radius is None:
        return {"available": False, "gap": gap}
    inside = float(miles) <= float(radius)
    relation = "<=" if inside else ">"
    word = "inside" if inside else "outside"
    return {
        "available": True,
        "miles": miles,
        "radius": radius,
        "inside": inside,
        "label": (
            f"Selected site unrounded miles: {miles}. "
            f"Radius: {radius} miles. "
            f"Comparison already used by the visit: {miles} {relation} {radius} ({word})."
        ),
    }


def criterion_status_counts(statuses) -> dict:
    """Separate met, not_met, and uncertain counts, plus unexpected status names."""
    counts = {name: 0 for name in _EXPECTED_CRITERION_STATUSES}
    unexpected: dict[str, int] = {}
    for status in statuses or []:
        if status in counts:
            counts[status] += 1
        else:
            name = status if isinstance(status, str) else repr(status)
            unexpected[name] = unexpected.get(name, 0) + 1
    unexpected_text = ", ".join(f"{name} ({count})" for name, count in sorted(unexpected.items())) or "none"
    return {
        "met": counts["met"],
        "not_met": counts["not_met"],
        "uncertain": counts["uncertain"],
        "unexpected": unexpected,
        "label": (
            f"met: {counts['met']}. "
            f"not_met: {counts['not_met']}. "
            f"uncertain: {counts['uncertain']}. "
            f"Unexpected status names: {unexpected_text}."
        ),
    }


def session_review_note(
    *,
    profile_id: str,
    trial_id: str,
    criterion_identity: str,
    intended_follow_up: str,
) -> dict:
    """Session-only note. Not written into the authored profile or the discussion."""
    profile_key = (profile_id or "").strip()
    trial_key = (trial_id or "").strip()
    if not profile_key or not trial_key:
        return {
            "available": False,
            "session_only": True,
            "gap": (
                "Session review note gap: a profile id and a trial id are both required. "
                "This note is not written into the authored profile or the discussion."
            ),
        }
    return {
        "available": True,
        "session_only": True,
        "profile_id": profile_key,
        "trial_id": trial_key,
        "criterion_identity": criterion_identity or "",
        "intended_follow_up": intended_follow_up or "",
        "label": "Session-only. This note is not written into the authored profile or the discussion.",
    }


def store_session_review_note(notes: dict, note: dict) -> dict:
    """Key a session note by profile id and trial id. Does not write a file."""
    if not note.get("available"):
        return notes
    profile_id = note["profile_id"]
    trial_id = note["trial_id"]
    bucket = notes.setdefault(profile_id, {})
    bucket[trial_id] = {
        "criterion_identity": note.get("criterion_identity") or "",
        "intended_follow_up": note.get("intended_follow_up") or "",
        "session_only": True,
    }
    return notes


def _flag_statuses(ranked) -> list:
    statuses = []
    for item in ranked or []:
        for flag in getattr(item, "criteria", []) or []:
            statuses.append(getattr(flag, "status", None))
    return statuses


def _coerce_budget(raw) -> int:
    if isinstance(raw, bool):
        return 0
    if isinstance(raw, int) and raw >= 0:
        return raw
    if isinstance(raw, float) and raw.is_integer() and raw >= 0:
        return int(raw)
    return 0


def _write_reading(reading: dict) -> None:
    text = reading.get("label") or reading.get("gap") or ""
    if text:
        st.write(text)


def _render_search_readings(summary: dict, ranked) -> None:
    """Readings grounded in this search summary and the displayed flags."""
    st.subheader("Search readings")
    _write_reading(in_scope_distance_distribution(summary))
    _write_reading(stored_run_fingerprint_binding(summary))
    counts = criterion_status_counts(_flag_statuses(ranked))
    st.write("Displayed criterion flags. " + counts["label"])
    budget = _coerce_budget(st.session_state.get("provider_review_budget", 0))
    st.number_input(
        "Provider review budget",
        min_value=0,
        step=1,
        key="provider_review_budget",
        help="Nonnegative integer. The excess is uncertain criteria over this budget. Criterion evidence stays visible.",
    )
    budget = _coerce_budget(st.session_state.get("provider_review_budget", 0))
    _write_reading(review_budget_excess(counts["uncertain"], budget))
    st.caption("All criterion evidence stays visible. This budget does not hide flags.")


def _render_selected_readings(kept, summary, ranked) -> None:
    """Readings for the one selected trial. Shipped decision trace and evidence key stay above this."""
    st.subheader("Selected-trial readings")
    selected_id = getattr(getattr(kept, "trial", None), "nct_id", "") or ""
    displayed = [
        (
            getattr(getattr(item, "trial", None), "nct_id", None),
            getattr(item, "score", None),
        )
        for item in ranked or []
    ]
    following = following_displayed_similarity(displayed, selected_id)
    _write_reading(similarity_margin_reading(getattr(kept, "score", None), following))
    inputs: dict = {}
    if isinstance(summary, dict):
        raw_inputs = summary.get("inputs")
        if isinstance(raw_inputs, dict):
            inputs = raw_inputs
    preview = allowlisted_match_preview(
        diagnosis=inputs.get("diagnosis") or "",
        nct_id=selected_id,
    )
    st.write("Allowlist: " + ", ".join(preview["allowlist"]))
    _write_reading(preview)
    _write_reading(selected_site_radius_comparison(summary, getattr(kept, "distance_miles", None)))
    _write_reading(stored_run_fingerprint_binding(summary))
    selected_counts = criterion_status_counts(_flag_statuses([kept]))
    st.write("Selected trial criterion flags. " + selected_counts["label"])
    _render_confirmed_summary(kept)
    _render_criterion_review(kept, selected_id)
    budget = _coerce_budget(st.session_state.get("provider_review_budget", 0))
    selected_excess = review_budget_excess(selected_counts["uncertain"], budget)
    st.write("Selected trial. " + selected_excess["label"])
    _render_session_review_note(summary, selected_id, kept)


def _render_confirmed_summary(kept) -> None:
    """Saved profile and kept-trial text only. The ingested note is not copied in."""
    profile = st.session_state.get("profile")
    saved = {}
    if profile is not None:
        for name in ("age", "sex", "diagnosis", "location_city", "location_state"):
            value = getattr(profile, name, None)
            if value not in (None, ""):
                saved[name] = str(value)
    trial = getattr(kept, "trial", None)
    lines = confirmed_visit_summary(
        saved,
        getattr(trial, "title", "") or "",
        getattr(trial, "brief_summary", "") or "",
    )
    st.subheader("Confirmed summary")
    for line in lines:
        st.write(line)
    st.caption("This summary uses the saved profile and the kept trial. It does not copy the ingested note.")


def _render_criterion_review(kept, trial_id: str) -> None:
    """A clinician reason sits beside the original flag. The flag status stays."""
    flags = list(getattr(kept, "criteria", []) or [])
    if not flags:
        st.caption("No criterion flag is stored for a review.")
        return
    st.subheader("Criterion review")
    options = [flag.criterion_text for flag in flags if flag.criterion_text]
    if not options:
        st.caption("No criterion wording is stored for a review.")
        return
    key = f"criterion_review_{trial_id}"
    choice = st.selectbox("Criterion to review", options, key=f"{key}_choice")
    reviewer = st.text_input("Reviewer identity", key=f"{key}_reviewer")
    reason = st.text_input("Review reason", key=f"{key}_reason")
    reviews = st.session_state.setdefault("criterion_reviews", {})
    if st.button("Record criterion review", key=f"{key}_save"):
        flag = next(item for item in flags if item.criterion_text == choice)
        try:
            recorded = record_criterion_review(
                status=flag.status,
                text=flag.criterion_text,
                reviewer=reviewer,
                reason=reason,
            )
        except (PermissionError, ValueError) as exc:
            st.error(str(exc))
        else:
            reviews.setdefault(trial_id, {})[choice] = recorded
    stored = (reviews.get(trial_id) or {}).get(choice)
    if stored:
        st.write(
            f"Original flag: {stored['original_status']}. "
            f"Reviewer: {stored['reviewer']}. "
            f"Reason: {stored['reason']}."
        )
        st.caption("The displayed flag status is unchanged.")


def _render_session_review_note(summary, trial_id: str, kept) -> None:
    """Session-state note only. Does not write the authored profile or the discussion."""
    st.subheader("Session review note")
    coverage: dict = {}
    if isinstance(summary, dict):
        raw_coverage = summary.get("coverage")
        if isinstance(raw_coverage, dict):
            coverage = raw_coverage
    profile_id = str(coverage.get("profile_id") or "")
    if not profile_id or not trial_id:
        _write_reading(
            session_review_note(
                profile_id=profile_id,
                trial_id=trial_id,
                criterion_identity="",
                intended_follow_up="",
            )
        )
        return
    options = [
        flag.criterion_text
        for flag in (getattr(kept, "criteria", []) or [])
        if getattr(flag, "criterion_text", "")
    ]
    key_suffix = f"{profile_id}_{trial_id}"
    if options:
        criterion_identity = st.selectbox(
            "Criterion identity",
            options,
            key=f"review_criterion_{key_suffix}",
        )
    else:
        criterion_identity = st.text_input(
            "Criterion identity",
            key=f"review_criterion_{key_suffix}",
        )
    intended_follow_up = st.text_input(
        "Intended follow-up",
        key=f"review_followup_{key_suffix}",
    )
    notes = st.session_state.setdefault("session_review_notes", {})
    if st.button("Keep session review note", key=f"review_keep_{key_suffix}"):
        note = session_review_note(
            profile_id=profile_id,
            trial_id=trial_id,
            criterion_identity=criterion_identity,
            intended_follow_up=intended_follow_up,
        )
        store_session_review_note(notes, note)
    stored = (notes.get(profile_id) or {}).get(trial_id)
    if stored:
        st.write(
            f"Session-only note for profile {profile_id}, trial {trial_id}. "
            f"Criterion identity: {stored.get('criterion_identity') or ''}. "
            f"Intended follow-up: {stored.get('intended_follow_up') or ''}."
        )
        st.caption("Session-only. This note is not written into the authored profile or the discussion.")
    else:
        st.caption("Session-only. This note is not written into the authored profile or the discussion.")


def _kept_for_assigned(nct_id: str, title: str):
    """One discussion row for a physician-assigned trial. Not a corpus pick."""
    stored = load_corpus_trial(nct_id)
    if stored is None:
        from src.clinicaltrials_client import TrialRecord

        stored = TrialRecord(
            nct_id=nct_id,
            title=title or nct_id,
            condition="",
            brief_summary="",
            eligibility_criteria="",
            locations=[],
        )
    return SimpleNamespace(trial=stored, distance_miles=None, score=None, criteria=[])


def _use_assigned_for_discussion(rows: list) -> None:
    """The question pane uses one assigned trial. It does not open the match list."""
    if not rows:
        st.session_state.selected_trials = []
        return
    ids = [row["nct_id"] for row in rows]
    labels = {row["nct_id"]: f"{row['nct_id']} — {row['title']}" for row in rows}
    chosen_id = st.selectbox(
        "Assigned trial",
        ids,
        format_func=lambda nct: labels[nct],
        key="assigned_discussion_trial",
    )
    current = st.session_state.selected_trials or []
    current_id = ""
    if current:
        current_id = getattr(getattr(current[0], "trial", None), "nct_id", "") or ""
    if current_id != chosen_id:
        title = next(row["title"] for row in rows if row["nct_id"] == chosen_id)
        st.session_state.selected_trials = [_kept_for_assigned(chosen_id, title)]
        if current_id:
            _clear_discussion()


def _render_matching_body() -> None:
    session = st.session_state.get("visit_session")
    if session is not None and getattr(session, "role", "") == "patient":
        st.subheader("Matching")
        st.caption(
            "This page shows trials a physician assigned to this login. "
            "It does not search the trial store."
        )
        _use_assigned_for_discussion(_render_saved_trials_for_login())
        return
    st.subheader("Matching")
    _render_stored_studies()
    st.caption("Search radius lives on this page. It is not a patient fact and it is not filled from the note.")
    if "search_radius_miles" not in st.session_state:
        st.session_state.search_radius_miles = 100
    radius = st.number_input(
        "Search radius (miles)",
        min_value=10,
        max_value=3000,
        step=10,
        help="Search radius is a search setting, not a patient fact.",
        key="search_radius_miles",
    )
    profile = st.session_state.profile
    if profile is None or not ranking_ready(profile):
        subject = profile if profile is not None else PatientProfile()
        missing = missing_matching_inputs(subject)
        st.warning(
            "Matching cannot run. missing_matching_inputs: "
            + (", ".join(missing) if missing else "a saved profile")
        )
        return

    st.write(
        "Saved profile: "
        f"age {_shown(profile.age) or 'not provided'}, "
        f"sex {profile.sex or 'not provided'}, "
        f"{profile.diagnosis or 'diagnosis not provided'}, "
        f"{profile.location_city or 'city not provided'}, "
        f"{profile.location_state or 'state not provided'}."
    )
    coverage = corpus_status()
    expected = coverage["expected_total"]
    coverage_line = (
        f"Stored records: {coverage['trials']} recruiting cancer studies. "
        f"{coverage.get('embedded_trials', 0)} of them have eligibility-statement embeddings "
        f"({coverage['statements']} statements)."
    )
    if expected and coverage["trials"] >= expected:
        coverage_line += (
            " The record download is complete. Embeddings stopped when Navigator rejected "
            "further requests, so a study without embeddings cannot be ranked."
        )
    elif expected:
        coverage_line += f" ClinicalTrials.gov listed {expected} when the download started."
    st.caption(coverage_line)
    st.caption(
        "Find matching trials keeps studies that list this diagnosis and have an open U.S. site "
        "inside the radius, then orders that set by statement similarity. "
        "The store is a local SQLite file, not the plan's Qdrant index. "
        "Similarity is not an eligibility determination."
    )
    if st.session_state.get("search_radius_source") == "authored file":
        st.caption(
            "This radius started from the authored file's search setting. "
            "It is not a fact from the note. You can change it."
        )
    if st.button("Find matching trials", type="primary", use_container_width=True):
        if not ranking_ready(profile):
            st.error(
                "The ranker was not run. missing_matching_inputs: "
                + ", ".join(missing_matching_inputs(profile))
            )
        else:
            patient_coords = city_coords(profile.location_city, profile.location_state)
            coverage = corpus_status()
            search_source = "corpus"
            scope = scope_stored_trials(profile, int(radius), patient_coords)
            allowed = {trial.nct_id for trial, _miles in scope["within"]}
            embedded = nct_ids_with_statements(allowed)
            unembedded = sorted(allowed - embedded)
            distance_by_id = {
                trial.nct_id: miles for trial, miles in scope["within"] if miles is not None
            }
            ranker_note = ""
            ranked = []
            if coverage["statements"] > 0 and allowed:
                try:
                    with st.spinner("Reviewing studies that list this diagnosis and have a site inside the radius..."):
                        ranked = retrieve_for_profile(profile, allowed_nct_ids=allowed)
                except (OSError, ValueError, RuntimeError, sqlite3.OperationalError) as exc:
                    ranked = []
                    ranker_note = f"The statement index did not complete: {exc}"
            elif coverage["trials"] <= 0 and coverage["statements"] <= 0:
                ranker_note = ""
            for rt in ranked:
                original = load_corpus_trial(rt.trial.nct_id)
                if original is not None:
                    rt.trial = original
                rt.distance_miles = distance_by_id.get(rt.trial.nct_id)
            st.session_state.trials = [item[0] for item in scope["within"]]
            st.session_state.trials_source = (
                f"Saved store, {len(scope['within'])} studies inside the diagnosis and radius set"
            )
            loaded = [None] * scope["loaded"]
            same_type = scope["same_type"]
            nearby = [trial for trial, _miles in scope["within"]]
            farther = scope["farther"]
            not_enrolling = scope["not_enrolling"]
            closest = scope["closest"]
            with st.spinner("Fingerprinting the saved store for this result..."):
                coverage_receipt = _coverage_snapshot(profile, int(radius))
            st.session_state.search_summary = {
                "location_known": patient_coords is not None,
                "radius": int(radius),
                "loaded": len(loaded),
                "same_type": len(same_type),
                "within_radius": len(nearby),
                "in_scope_site_miles": [
                    {"nct_id": trial.nct_id, "miles": miles}
                    for trial, miles in scope["within"]
                ],
                "closest_id": closest[1] if closest else None,
                "closest_miles": closest[0] if closest else None,
                "farther": sorted((miles, trial.nct_id) for trial, miles in farther),
                "not_enrolling": [trial.nct_id for trial in not_enrolling],
                "index_error": ranker_note,
                "source": search_source,
                "shown": len(ranked),
                "diagnosis_excluded": int(scope["diagnosis_excluded"]),
                "unembedded": unembedded,
                "inputs": {
                    "age": profile.age,
                    "sex": profile.sex or "",
                    "diagnosis": profile.diagnosis or "",
                    "location_city": profile.location_city or "",
                    "location_state": profile.location_state or "",
                    "radius_miles": int(radius),
                },
                "coverage": coverage_receipt,
            }
            st.session_state.ranked = ranked
            st.session_state.selected_trials = []
            _clear_discussion()

    source = st.session_state.get("trials_source") or "none"
    st.write(f"Trials loaded: {len(st.session_state.trials or [])}. Source: {source}.")

    ranked = st.session_state.ranked
    summary = st.session_state.get("search_summary")
    if summary and summary.get("inputs"):
        st.subheader("Search inputs")
        st.caption(
            "These are the values this search used. "
            "A later edit of the workspace does not change this receipt."
        )
        for line in matching_input_receipt(summary["inputs"]):
            st.write(line)
        live = {
            "age": profile.age,
            "sex": profile.sex or "",
            "diagnosis": profile.diagnosis or "",
            "location_city": profile.location_city or "",
            "location_state": profile.location_state or "",
            "radius_miles": int(radius),
        }
        changed = matching_input_changes(summary["inputs"], live)
        if changed:
            st.info(
                "The workspace now differs from this search in: "
                + ", ".join(changed)
                + ". The matches below still come from this receipt."
            )
    if summary and summary.get("index_error"):
        st.error(summary["index_error"])
    if summary and not summary["location_known"]:
        st.warning(
            f"{profile.location_city}, {profile.location_state} is not in the app's town table "
            "(src/geo.py), so distances are unknown and the radius filter is off."
        )
    if summary and summary.get("diagnosis_excluded"):
        st.caption(
            f"{summary['diagnosis_excluded']} stored studies do not list this diagnosis "
            "in the title or condition, so they are not in this search."
        )
    if summary and summary.get("not_enrolling"):
        hidden = summary["not_enrolling"]
        shown_ids = ", ".join(hidden[:8])
        extra = f" and {len(hidden) - 8} more" if len(hidden) > 8 else ""
        st.caption(
            f"Not shown: {len(hidden)} studies list this diagnosis but have no open U.S. site. "
            f"Examples: {shown_ids}{extra}."
        )
    if summary:
        _render_search_readings(summary, ranked or [])
    if not ranked:
        if summary is None:
            st.info(
                "Click Find matching trials. The search uses the saved store. "
                "It does not download the corpus."
            )
        else:
            st.warning(
                match_empty_reason(
                    loaded=int(summary.get("loaded") or 0),
                    same_type=int(summary.get("same_type") or 0),
                    within_radius=int(summary.get("within_radius") or 0),
                    radius=int(summary.get("radius") or radius),
                    closest_id=summary.get("closest_id"),
                    closest_miles=summary.get("closest_miles"),
                    source=summary.get("source") or "loaded",
                )
            )
        return

    met_n = sum(1 for rt in ranked for cf in rt.criteria if cf.status == "met")
    not_n = sum(1 for rt in ranked for cf in rt.criteria if cf.status == "not_met")
    uns_n = sum(1 for rt in ranked for cf in rt.criteria if cf.status == "uncertain")
    c1, c2, c3 = st.columns(3)
    with c1:
        sac_ui.stat_card(
            value=str(int((summary or {}).get("within_radius") or len(ranked))),
            label="Trials within radius",
            color="primary",
        )
    with c2:
        sac_ui.stat_card(
            value=f"{met_n} / {not_n} / {uns_n}",
            label="Criterion flags: met / not met / uncertain",
            color="success",
        )
    with c3:
        closest = (summary or {}).get("closest_miles")
        if closest is None:
            closest = min(
                (rt.distance_miles for rt in ranked if getattr(rt, "distance_miles", None) is not None),
                default=None,
            )
        sac_ui.stat_card(
            value=f"{closest:.0f} mi" if closest is not None else "—",
            label="Closest trial site",
            color="primary",
        )

    st.subheader("Trial location map")
    st.write("Map shows the saved place, trial sites, and the search radius. The radius is not a patient fact.")
    trial_map = create_trial_map(profile, ranked, int(radius))
    st_folium(trial_map, width=700, height=450, key="trial_map")
    st.divider()
    coverage = (summary or {}).get("coverage") or {}
    if coverage:
        st.subheader("Evidence coverage")
        st.caption("This result was examined for this profile, this store, and these checks.")
        for line in evidence_coverage_lines(
            profile_id=coverage.get("profile_id") or "",
            store_fingerprint=coverage.get("store_fingerprint") or "",
            checks=list(coverage.get("checks") or []),
        ):
            st.write(line)
    st.subheader(f"Top {len(ranked)} matches")
    if summary and summary.get("unembedded"):
        missing = summary["unembedded"]
        st.caption(
            f"{len(missing)} studies list this diagnosis and have a site inside the radius, "
            "but they have no stored eligibility statements, so they are not ranked: "
            + ", ".join(missing[:8])
            + ("." if len(missing) <= 8 else f", and {len(missing) - 8} more.")
        )
    shown = int((summary or {}).get("shown") or len(ranked))
    in_scope = int((summary or {}).get("within_radius") or shown)
    if in_scope > shown:
        st.caption(
            f"Showing {shown} ranked studies. {in_scope} list this diagnosis and have a site inside the radius. "
            "A study that is not shown may have ranked lower, or it may have no stored statements."
        )
    st.caption("Select one trial. Selection replaces the previous choice.")

    for i in range(0, len(ranked), 2):
        row = ranked[i : i + 2]
        cols = st.columns(len(row))
        for col, rt in zip(cols, row):
            with col:
                t = rt.trial
                d = getattr(rt, "distance_miles", None)
                dist_txt = f"{d:.1f} miles away" if d is not None else "distance unknown"
                is_selected = any(
                    getattr(getattr(item, "trial", None), "nct_id", None) == t.nct_id
                    for item in st.session_state.selected_trials
                )
                st.markdown(f'<div class="cth-card{" selected" if is_selected else ""}">', unsafe_allow_html=True)
                st.markdown(f"### {t.nct_id}")
                st.caption(t.title)
                st.write("**Criterion flags:**")
                failed_flags = [cf for cf in rt.criteria if cf.status == "not_met"]
                other_flags = [cf for cf in rt.criteria if cf.status != "not_met"]
                for cf in failed_flags + other_flags:
                    sac_ui.criterion_badge(cf.status, cf.criterion_text)
                st.write(f"**Similarity:** {rt.score:.2f}. This is not a chance of qualifying.")
                if failed_flags:
                    st.write(f"**Failed criteria shown:** {len(failed_flags)}")
                if rt.reason_summary:
                    st.caption(rt.reason_summary)
                st.write(f"**Condition:** {t.condition}")
                st.write(f"**Phase:** {t.phase or 'Not specified'}")
                st.write(f"**Sponsor:** {t.sponsor or 'Not specified'}")
                st.write(f"**Nearest site:** {site_label(t, profile)}")
                st.write(f"**Distance:** {dist_txt}")
                if t.url:
                    st.link_button("View on ClinicalTrials.gov", t.url, use_container_width=True)
                label = f"Selected: {t.nct_id}" if is_selected else f"Select {t.nct_id}"
                if st.button(label, key=f"select_{t.nct_id}_{i}", use_container_width=True):
                    _keep_one_trial(rt)
                st.markdown("</div>", unsafe_allow_html=True)

    _render_word_groups(ranked)

    if len(st.session_state.selected_trials) == 1:
        kept = st.session_state.selected_trials[0]
        st.success(f"One trial selected: {kept.trial.nct_id}. Discuss it in the pane below.")
        session = st.session_state.get("visit_session")
        patient_id = _open_patient_id()
        if session is not None and getattr(session, "role", "") == "provider":
            if not patient_id:
                st.info("Open a patient record before assigning a trial.")
            elif st.button("Save this trial for this patient", key="save_kept_trial_for_patient"):
                try:
                    save_kept_trial(session, patient_id, kept.trial)
                except (AccessDenied, ValueError) as exc:
                    st.error(str(exc))
                else:
                    st.info(f"Saved {kept.trial.nct_id} for {patient_id}.")
        _render_decision_trace(kept, profile, radius)
        _render_evidence_key(kept, profile, radius)
        _render_selected_readings(kept, summary, ranked)
    if st.session_state.selected_trials and st.button("Clear selected trial"):
        st.session_state.selected_trials = []
        _clear_discussion()
        st.rerun()


def _render_word_groups(ranked) -> None:
    """Curator grouping of displayed criterion wording. It does not change the cards."""
    statements = []
    for item in ranked or []:
        for flag in getattr(item, "criteria", []) or []:
            text = getattr(flag, "criterion_text", "") or ""
            if text:
                statements.append(text)
    groups = eligibility_word_groups(statements)
    st.subheader("Eligibility wording groups")
    st.caption("Similar sentences are grouped for review. A numbered cutoff stays alone. This grouping does not change the match.")
    if not groups:
        st.write("No criterion wording is stored for this result.")
        return
    for index, group in enumerate(groups, start=1):
        st.write(f"Group {index}: " + " | ".join(group))


def _criterion_agreement_line(kept, profile) -> str:
    pairs = []
    for flag in getattr(kept, "criteria", []) or []:
        independent = age_cutoff_status(profile.age, flag.criterion_text or "")
        pairs.append((flag.status, None if independent is None else independent[0]))
    tally = criterion_agreement_tally(pairs)
    return (
        "Independently checked criteria that agree with the displayed flags: "
        f"{tally['fraction']} "
        f"(agree={tally['agree']}, checked={tally['checked']}). "
        "The check is the age cutoff. Similarity stays wording closeness."
    )


def _render_evidence_key(kept, profile, radius) -> None:
    """Label saved facts, computed decisions, and discussion text as different outputs."""
    trial = kept.trial
    stored = st.session_state.get("discussion_answer")
    discussion = None
    if (
        isinstance(stored, dict)
        and stored.get("trial_id") == trial.nct_id
        and st.session_state.get("discussion_trial_id") == trial.nct_id
        and (stored.get("answer") or "")
    ):
        discussion = stored.get("answer") or ""
    miles = getattr(kept, "distance_miles", None)
    distance = f"{miles:.1f} miles" if miles is not None else "not stored"
    facts = [
        f"NCT id: {trial.nct_id}",
        f"Title: {trial.title or 'not stored'}",
        f"Condition: {trial.condition or 'not stored'}",
        f"Phase: {trial.phase or 'not stored'}",
        f"Sponsor: {trial.sponsor or 'not stored'}",
    ]
    decisions = [
        (
            "Saved diagnosis is listed in the title or condition."
            if lists_saved_diagnosis(profile, trial)
            else "Saved diagnosis is not listed in the title or condition."
        ),
        f"Nearest open U.S. site distance: {distance}. Search radius: {int(radius)} miles.",
        f"Similarity {getattr(kept, 'score', 0):.2f} is wording closeness.",
        _criterion_agreement_line(kept, profile),
        (
            "Criterion flags: "
            + ", ".join(
                f"{status} {sum(1 for flag in kept.criteria if flag.status == status)}"
                for status in ("met", "not_met", "uncertain")
            )
        ),
    ]
    st.subheader("Evidence key")
    st.caption("These three groups are different kinds of output for this selected trial.")
    for name, lines in evidence_key_lines(facts=facts, decisions=decisions, discussion=discussion):
        st.write(f"**{name}**")
        for line in lines:
            st.write(line)


def _render_about() -> None:
    st.markdown(
        '<div class="cth-section"><span class="cth-section-dot"></span>About & Safety</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        """
### Close to Home
A clinical trial matching and patient education prototype for community oncology
practice. Built for the CAI 5724 AI Design Project.

This is a course prescreening aid, not an eligibility determination.

**What it does**
- Helps a care team find recruiting oncology trials that may fit a saved profile.
- Shows criterion-by-criterion reasoning (met / not met / uncertain) so a person can verify.
- Answers questions about the one selected trial.

**How it works (4 AI modules)**
1. **Intake Extraction** — can read a note. Ingest does not confirm fields.
2. **Trial Ranking** — scores loaded trials against the saved profile.
3. **Plain-Language Explanation** — writes summaries at a middle-school reading level.
4. **Ad-hoc Answers** — cited Q&A limited to the one selected trial.

**Data sources (all public / de-identified / synthetic)**
- ClinicalTrials.gov API
- mCODE / TrialGPT synthetic oncology benchmark
- NCI Dictionary of Cancer Terms

**Important safety notices**
- This is a **course prescreening aid**, not an eligibility gatekeeper.
- It does **not** determine final eligibility or enrollment.
- Uncertain criteria never remove a trial on their own.
- Discussion never shows a trial that was not selected.
- When no trials match, the app does not invent drug-access suggestions.
- Conflict review reports inconsistent statements in the note. Matching uses the saved profile.

**Developer check, not a clinical step**
`python -m ux_review` is a developer check and not a clinical step. It reads the visit contract from the repository. It is not part of patient care and it does not decide eligibility.

**Team:** Noah Jones, Cameron Wilson, Guynacci Bonhomme, James Jobczynski
"""
    )


_init_state()

_logo_left, _logo_mid, _logo_right = st.columns([1, 2, 1])
with _logo_mid:
    st.image(str(_ROOT / "src" / "assets" / "close-to-home-logo.png"), width=500)

_s1, _s2, _s3 = st.columns(3)
with _s1:
    sac_ui.stat_card(value=str(len(st.session_state.trials)), label="Trials indexed", color="primary")
with _s2:
    sac_ui.stat_card(
        value=str(len(st.session_state.ranked) if st.session_state.ranked else 0),
        label="Matches found",
        color="success",
    )
with _s3:
    sac_ui.stat_card(value="● LIVE", label="System status", color="success")

with st.sidebar:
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

    st.download_button(
        "Download this visit reading",
        data=_visit_export_bytes(),
        file_name="close-to-home-visit.txt",
        mime="text/plain",
        use_container_width=True,
    )
    if st.button("Clear run", use_container_width=True):
        _clear_run()
        st.rerun()
    st.caption(
        "Clear run removes the session profile, notes, and transcripts. "
        "A file already downloaded is unchanged."
    )
    _signed_in_caption()

    st.markdown(
        '<div class="cth-section"><span class="cth-section-dot"></span>Data</div>',
        unsafe_allow_html=True,
    )
    st.caption("Matching reads the saved store. This page does not start a corpus download.")

if st.session_state.get("page") not in PAGE_OPTIONS:
    st.session_state.page = PAGE_OPTIONS[0]
# Unkeyed st.radio folds `index` into the element id. Index follows the current
# page, so the next run mints a new widget and the click is dropped. A stable
# key keeps one id across page changes.
if st.session_state.get("visit_page") not in PAGE_OPTIONS:
    st.session_state.visit_page = st.session_state.page
_session = st.session_state.get("visit_session")
if _session is None:
    _who = "Not signed in"
else:
    _who = f"Signed in as {_session.role}: {_session.username}"
_page_options = PAGE_OPTIONS
if _session is not None and getattr(_session, "role", "") == "patient":
    _page_options = tuple(item for item in PAGE_OPTIONS if item != "Matching")
if st.session_state.get("visit_page") not in _page_options:
    st.session_state.visit_page = _page_options[0]
st.markdown(
    f'<div class="cth-brand"><div class="cth-brand-name">Close to Home</div>'
    f'<div class="cth-brand-who">{_who}</div></div>',
    unsafe_allow_html=True,
)
if _session is None:
    _render_login_forms()
else:
    page = st.radio(
        "Page",
        _page_options,
        horizontal=True,
        key="visit_page",
    )
    st.session_state.page = page
    if page == PAGE_OPTIONS[0]:
        _render_workspace()
    elif page == PAGE_OPTIONS[1]:
        _render_matching_body()
        _render_discussion_pane()
    else:
        _render_about()

