"""Deterministic user-flow review of the Close to Home Streamlit source."""

from __future__ import annotations

import ast
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ux_review.contrast import aa_text, aa_ui, contrast_ratio
from ux_review.contract import STEPS


@dataclass(frozen=True)
class Finding:
    id: str
    severity: str
    step: str
    summary: str
    file: str
    line: int
    evidence: str
    why: str
    next_check: str


@dataclass(frozen=True)
class ContrastPair:
    theme: str
    role: str
    foreground: str
    background: str
    ratio: float
    aa_normal: bool
    aa_large: bool
    aa_ui: bool


@dataclass
class Review:
    findings: list[Finding] = field(default_factory=list)
    contrast: list[ContrastPair] = field(default_factory=list)
    steps: list[dict] = field(default_factory=list)
    method: str = "source"

    @property
    def blocks(self) -> list[Finding]:
        return [item for item in self.findings if item.severity == "block"]

    @property
    def gate_failed(self) -> bool:
        return bool(self.blocks)


def line_of(source: str, needle: str, start: int = 0) -> int | None:
    index = source.find(needle, start)
    if index < 0:
        return None
    return source.count("\n", 0, index) + 1


def _between(source: str, start_marker: str, end_marker: str) -> tuple[str, int]:
    start = source.find(start_marker)
    if start < 0:
        return "", 1
    end = source.find(end_marker, start + len(start_marker))
    if end < 0:
        end = len(source)
    return source[start:end], source.count("\n", 0, start) + 1


def _add(findings: list[Finding], **kwargs) -> None:
    findings.append(Finding(**kwargs))


def _themes(source: str) -> dict[str, dict[str, str]]:
    module = ast.parse(source)
    for node in module.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "THEMES" for target in node.targets
        ):
            value = ast.literal_eval(node.value)
            if isinstance(value, dict):
                return value
    return {}


def _span_forces_text_color(css: str) -> bool:
    return bool(
        re.search(
            r"(?:^|,)\s*span\s*,[^}]*color:\s*var\(--cth-text\)\s*!important"
            r"|span\s*\{[^}]*color:\s*var\(--cth-text\)\s*!important",
            css,
            re.S,
        )
    ) or "span, li, td, th" in css and "color: var(--cth-text) !important" in css


def check_flow(app: str, css: str, app_path: str, css_path: str) -> list[Finding]:
    findings: list[Finding] = []
    patient, _patient_line = _between(app, "PAGE — PATIENT VIEW", "PAGE — ABOUT")

    voice_at = line_of(app, "Voice Input")
    gate_at = line_of(patient, "if not st.session_state.selected_trials")
    if voice_at is not None and gate_at is not None:
        patient_start = line_of(app, "PAGE — PATIENT VIEW") or 1
        absolute_gate = patient_start + gate_at - 1
        if voice_at < absolute_gate:
            _add(
                findings,
                id="voice_before_keep",
                severity="block",
                step="voice",
                summary="The microphone renders before the keep gate.",
                file=app_path,
                line=voice_at,
                evidence="Voice Input appears above the selected_trials emptiness check.",
                why=(
                    "The visit plan starts voice only after the clinician keeps a trial. "
                    "A patient can open Patient View and start listening while no trial is kept. "
                    "The later info box says speech is planned for after selection, so the screen disagrees with itself."
                ),
                next_check=(
                    "Start Listening is absent from the Patient View branch until after "
                    "the empty-selection stop. A headless walk with no kept trial has no microphone control."
                ),
            )

    defaults = (
        ("default_age", 'fv.get("age") or 62', "Age is prefilled with 62 when the note did not state an age."),
        ("default_sex", 'fv.get("sex") or "Female"', "Sex is prefilled with Female."),
        ("default_city", 'fv.get("city") or "Gainesville"', "City is prefilled with Gainesville."),
        ("default_state", 'fv.get("state") or "FL"', "State is prefilled with FL."),
    )
    for finding_id, needle, summary in defaults:
        at = line_of(app, needle)
        if at is not None:
            _add(
                findings,
                id=finding_id,
                severity="block",
                step="intake",
                summary=summary,
                file=app_path,
                line=at,
                evidence=needle,
                why="A missing field stays empty. A widget default is a chart fact the note did not state.",
                next_check="The intake widgets use an empty value when the field is missing, and saving does not write the old default.",
            )

    vignette = line_of(app, "62-year-old female with newly diagnosed")
    if vignette is not None:
        _add(
            findings,
            id="default_note_vignette",
            severity="block",
            step="intake",
            summary="The notes box is prefilled with a complete synthetic patient.",
            file=app_path,
            line=vignette,
            evidence="text_area value includes a 62-year-old stage IIIA NSCLC vignette.",
            why=(
                "Save reads that box and can fill empty profile fields from it. "
                "An untouched form therefore states a diagnosis, a biomarker, and a city."
            ),
            next_check="The notes control starts empty. A save with no typed note and no upload leaves required fields missing.",
        )

    append_at = line_of(app, "st.session_state.selected_trials.append")
    if append_at is not None:
        _add(
            findings,
            id="multi_keep",
            severity="block",
            step="keep",
            summary="Select adds a trial to a list instead of keeping one.",
            file=app_path,
            line=append_at,
            evidence="selected_trials.append(rt)",
            why="The keep decision is one trial. A list of selections opens patient explanation for more than the kept trial.",
            next_check="The select control replaces selected_trials with a one-item list, and Patient View has one trial.",
        )

    radio_at = line_of(app, "st.radio(")
    if radio_at is not None:
        window = app[app.find("st.radio(") : app.find("st.radio(") + 700]
        if re.search(r'st\.radio\(\s*""', window) and "collapsed" in window:
            _add(
                findings,
                id="nav_unlabeled",
                severity="block",
                step="intake",
                summary="Page navigation has an empty accessible name.",
                file=app_path,
                line=radio_at,
                evidence='st.radio("", ..., label_visibility="collapsed")',
                why=(
                    "The visible Navigate heading is a markdown div, not the radio's label. "
                    "A screen reader reaches an unnamed radio that is the only page switch."
                ),
                next_check="The radio label is a visible name such as Page, and keyboard focus lands on that name.",
            )

    if _span_forces_text_color(css):
        at = line_of(css, "color: var(--cth-text) !important") or 1
        _add(
            findings,
            id="badge_text_overridden",
            severity="block",
            step="match",
            summary="A global span color override paints badge text with the theme text color.",
            file=css_path,
            line=at,
            evidence="span { color: var(--cth-text) !important } beats .cth-badge.met { color: white }.",
            why=(
                "Met, not met, and uncertain badges are spans. The intended white label loses to the important rule. "
                "On the light theme a primary badge is navy text on navy. Criterion status is then carried by color alone, or by no contrast at all."
            ),
            next_check="Computed contrast of badge text on met, not met, uncertain, and primary fills is at least 4.5:1 in both themes, after the cascade.",
        )

    return findings


def check_panel(panel: str, panel_path: str) -> list[Finding]:
    findings: list[Finding] = []
    at = line_of(panel, "st.write({")
    if at is not None:
        _add(
            findings,
            id="conflict_review_raw_dict",
            severity="warn",
            step="conflicts",
            summary="Conflict evidence is shown as a Python dictionary.",
            file=panel_path,
            line=at,
            evidence="st.write({ field, value, unit, origin, ... })",
            why="The clinician resolving two ages needs a readable comparison, not a key dump. Raw keys are a second language in the middle of the visit.",
            next_check="Each candidate shows value, unit, source, and span as labeled text. The dict dump is absent.",
        )
    if "synthetic" in panel and "separate from typed intake" in panel:
        at = line_of(panel, "separate from typed intake") or 1
        _add(
            findings,
            id="conflict_panel_not_from_note",
            severity="gap",
            step="conflicts",
            summary="The conflict panel reviews a fixed synthetic pair, not the uploaded note.",
            file=panel_path,
            line=at,
            evidence="Caption: separate from typed intake and trial ranking.",
            why="The caption is honest. The visit flow still has no screen that reviews conflicts found in the note the clinician just uploaded.",
            next_check="A note with two ages produces two candidates in this panel, and the fixed pair is labeled as a fixture only when no note conflict exists.",
        )
    return findings


def check_supporting(app: str, css: str, app_path: str, css_path: str) -> list[Finding]:
    findings: list[Finding] = []
    score_at = line_of(app, "Avg. match confidence")
    flags_at = line_of(app, "Criterion flags")
    if score_at and flags_at and score_at < flags_at:
        _add(
            findings,
            id="score_leads_results",
            severity="warn",
            step="match",
            summary="Results lead with an average confidence percent.",
            file=app_path,
            line=score_at,
            evidence="Avg. match confidence is above the criterion flags.",
            why="A single green percent is easy to read as eligibility. Criterion status is the finding. The score is a rank.",
            next_check="The first result summary counts met, not met, and uncertain. Confidence is secondary and labeled as a rank, not a qualification.",
        )
    if "#MainMenu {visibility: hidden;}" in css:
        _add(
            findings,
            id="chrome_hidden",
            severity="warn",
            step="intake",
            summary="Streamlit header, footer, and main menu are hidden.",
            file=css_path,
            line=line_of(css, "#MainMenu") or 1,
            evidence="#MainMenu, footer, header { visibility: hidden }",
            why="Hiding the header also hides Streamlit's sidebar control on a narrow screen. A community visit is often a laptop at the desk, and sometimes a smaller window.",
            next_check="The sidebar can be opened from the keyboard on a 390px viewport without a hidden header control.",
        )
    if "@keyframes pulse" in css and "prefers-reduced-motion" not in css:
        _add(
            findings,
            id="pulse_no_reduced_motion",
            severity="warn",
            step="match",
            summary="The live badge pulses, and the stylesheet has no reduced-motion query.",
            file=css_path,
            line=line_of(css, "@keyframes pulse") or 1,
            evidence="opacity animates to 0.6 with no prefers-reduced-motion rule.",
            why="A pulsing status in a clinical list competes with the criterion the clinician is reading, and it ignores a stated motion preference.",
            next_check="prefers-reduced-motion: reduce disables the pulse, and the badge stays at full opacity.",
        )
    if "font-size: 0.7rem" in css:
        _add(
            findings,
            id="metric_label_size",
            severity="warn",
            step="match",
            summary="Metric labels are 0.7rem, about 11px.",
            file=css_path,
            line=line_of(css, "font-size: 0.7rem") or 1,
            evidence=".cth-metric .label { font-size: 0.7rem }",
            why="Body text under 12px is hard to read at a desk visit, and these labels name the numbers the page leads with.",
            next_check="Metric labels are at least 12px, and their contrast against the card is at least 4.5:1.",
        )
    if 'page_icon="🏠"' in app or "🎤" in app:
        _add(
            findings,
            id="emoji_as_icon",
            severity="warn",
            step="voice",
            summary="Emoji stand in for icons on the page and the voice section.",
            file=app_path,
            line=line_of(app, "🎤") or line_of(app, 'page_icon="🏠"') or 1,
            evidence="page_icon and the Voice Input heading use emoji.",
            why="Emoji size and color change with the platform font. They are not a reliable icon, and they do not carry an accessible name beyond the surrounding text.",
            next_check="Controls use SVG or text labels. The voice section heading has no emoji.",
        )
    save_at = line_of(app, "Save patient profile")
    if save_at and "Reviewer identity" not in app:
        _add(
            findings,
            id="profile_save_unidentified",
            severity="warn",
            step="confirm",
            summary="Saving the profile does not record who confirmed it.",
            file=app_path,
            line=save_at,
            evidence="Save patient profile has no reviewer field. The conflict form does.",
            why="The keep and the confirmation are clinician actions. An unnamed save cannot be told apart from an untouched default form.",
            next_check="Profile confirmation requires a reviewer name, and the export includes that name.",
        )
    return findings


def check_coverage(app: str, panel: str) -> list[Finding]:
    findings: list[Finding] = []
    combined = app + "\n" + panel
    if "OCR" not in combined and "text layer" not in combined:
        _add(
            findings,
            id="dual_read_absent",
            severity="gap",
            step="dual_read",
            summary="This screen does not compare a PDF text layer with OCR.",
            file="streamlit_app.py",
            line=1,
            evidence="No OCR or text-layer comparison in the app or the conflict panel.",
            why="The semester plan flags disagreements between the two reads. This branch extracts one text blob.",
            next_check="An uploaded PDF shows both reads, and a disagreement is a confirmation item rather than a silent winner.",
        )
    if "Clear run" not in combined and "clear run-scoped" not in combined.lower():
        _add(
            findings,
            id="cleanup_absent",
            severity="gap",
            step="cleanup",
            summary="The visit has no control that clears run-scoped state after export.",
            file="streamlit_app.py",
            line=1,
            evidence="No clear-run control in the reviewed sources.",
            why="The plan ends the visit by clearing chart copies, transcripts, and session state. The export remains.",
            next_check="After download, a clear action removes session profile, notes, and transcripts, and the downloaded file is unchanged.",
        )
    return findings


BADGE_ROLES = (
    ("primary badge", "--cth-primary"),
    ("met badge", "--cth-success"),
    ("not-met badge", "--cth-danger"),
    ("uncertain badge", "--cth-warning"),
    ("ribbon badge", "--cth-ribbon"),
)


def contrast_pairs(themes: dict[str, dict[str, str]], css: str) -> list[ContrastPair]:
    rows: list[ContrastPair] = []
    forced = _span_forces_text_color(css)
    for theme_name, colors in themes.items():
        text = colors["text"]
        muted = colors["muted"]
        pairs = [
            ("body text", text, colors["bg"]),
            ("muted text", muted, colors["bg"]),
            ("muted on card", muted, colors["card"]),
            ("muted on surface", muted, colors["surface"]),
            ("button label", "#ffffff", colors["primary"]),
            ("button label on press", "#ffffff", colors["primary-dark"]),
        ]
        for role, token in BADGE_ROLES:
            background = colors[token.removeprefix("--cth-")]
            foreground = text if forced or role == "uncertain badge" else "#ffffff"
            if role == "uncertain badge":
                foreground = text
            pairs.append((role, foreground, background))
        for role, foreground, background in pairs:
            ratio = contrast_ratio(foreground, background)
            rows.append(
                ContrastPair(
                    theme=theme_name,
                    role=role,
                    foreground=foreground,
                    background=background,
                    ratio=round(ratio, 2),
                    aa_normal=aa_text(ratio),
                    aa_large=aa_text(ratio, large=True),
                    aa_ui=aa_ui(ratio),
                )
            )
    return rows


def failing_contrast_findings(rows: list[ContrastPair], css_path: str) -> list[Finding]:
    findings: list[Finding] = []
    for row in rows:
        if row.aa_normal:
            continue
        severity = "block" if row.role in {
            "body text",
            "button label",
            "met badge",
            "not-met badge",
            "uncertain badge",
            "primary badge",
        } else "warn"
        if row.role == "button label" and row.aa_large and row.aa_ui:
            severity = "warn"
        _add(
            findings,
            id=f"contrast_{row.theme}_{row.role.replace(' ', '_').replace('-', '_')}",
            severity=severity,
            step="match" if "badge" in row.role else "intake",
            summary=f"{row.theme} {row.role} is {row.ratio}:1.",
            file=css_path,
            line=1,
            evidence=f"{row.foreground} on {row.background}",
            why="Normal text needs 4.5:1. Large text and user-interface components need 3:1. A failed pair is not a theme preference.",
            next_check=f"contrast_ratio({row.foreground!r}, {row.background!r}) is at least 4.5 for text, or the control is large and at least 3:1.",
        )
    return findings


def step_status(findings: list[Finding]) -> list[dict]:
    rows = []
    for step in STEPS:
        tagged = [item for item in findings if item.step == step.id]
        if any(item.severity == "block" for item in tagged):
            status = "block"
        elif any(item.severity == "warn" for item in tagged):
            status = "warn"
        elif any(item.severity == "gap" for item in tagged):
            status = "gap"
        else:
            status = "pass"
        rows.append(
            {
                "id": step.id,
                "title": step.title,
                "expectation": step.expectation,
                "status": status,
                "finding_ids": [item.id for item in tagged],
            }
        )
    return rows


def review_sources(
    app: str,
    css: str,
    panel: str = "",
    *,
    app_path: str = "streamlit_app.py",
    css_path: str = "src/styles.css",
    panel_path: str = "src/conflict_review_panel.py",
) -> Review:
    findings = check_flow(app, css, app_path, css_path)
    findings.extend(check_supporting(app, css, app_path, css_path))
    if panel:
        findings.extend(check_panel(panel, panel_path))
    findings.extend(check_coverage(app, panel))
    themes = _themes(app)
    rows = contrast_pairs(themes, css) if themes else []
    contrast_findings = failing_contrast_findings(rows, css_path)
    # badge_text_overridden already explains the mechanism. Keep the measured failures.
    findings.extend(contrast_findings)
    order = {"block": 0, "warn": 1, "gap": 2}
    findings.sort(key=lambda item: (order.get(item.severity, 9), item.step, item.id))
    return Review(findings=findings, contrast=rows, steps=step_status(findings))


def review_tree(root: Path) -> Review:
    root = Path(root)
    app_path = root / "streamlit_app.py"
    css_path = root / "src" / "styles.css"
    panel_path = root / "src" / "conflict_review_panel.py"
    return review_sources(
        app_path.read_text(encoding="utf-8"),
        css_path.read_text(encoding="utf-8"),
        panel_path.read_text(encoding="utf-8") if panel_path.exists() else "",
        app_path=str(app_path.relative_to(root)),
        css_path=str(css_path.relative_to(root)),
        panel_path=str(panel_path.relative_to(root)) if panel_path.exists() else "",
    )


def to_json(review: Review) -> dict:
    return {
        "method": review.method,
        "gate_failed": review.gate_failed,
        "block_count": len(review.blocks),
        "finding_count": len(review.findings),
        "steps": review.steps,
        "findings": [asdict(item) for item in review.findings],
        "contrast": [asdict(item) for item in review.contrast],
    }


def write_reports(review: Review, directory: Path) -> tuple[Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    json_path = directory / "latest.json"
    md_path = directory / "latest.md"
    json_path.write_text(json.dumps(to_json(review), indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(review), encoding="utf-8")
    return json_path, md_path


def render_markdown(review: Review) -> str:
    lines = [
        "# Close to Home user-flow review",
        "",
        "Method: source review of the Streamlit app, stylesheet, and conflict panel. This run did not open a browser and did not call a model.",
        "",
        f"Gate: {'fail' if review.gate_failed else 'pass'} ({len(review.blocks)} blocking findings).",
        "",
        "## Flow",
        "",
        "| Step | Status | Findings |",
        "| --- | --- | --- |",
    ]
    for step in review.steps:
        joined = ", ".join(step["finding_ids"]) or "—"
        lines.append(f"| {step['title']} | {step['status']} | {joined} |")
    lines.extend(["", "## Findings", ""])
    if not review.findings:
        lines.append("No findings.")
    for item in review.findings:
        lines.extend(
            [
                f"### {item.severity}: {item.id}",
                "",
                item.summary,
                "",
                f"- File: `{item.file}:{item.line}`",
                f"- Evidence: {item.evidence}",
                f"- Why: {item.why}",
                f"- Next check: {item.next_check}",
                "",
            ]
        )
    failing = [row for row in review.contrast if not row.aa_normal]
    lines.extend(["## Contrast pairs under 4.5:1", ""])
    if not failing:
        lines.append("None.")
    else:
        lines.extend(
            [
                "| Theme | Role | Pair | Ratio | Large text 3:1 | UI 3:1 |",
                "| --- | --- | --- | --- | --- | --- |",
            ]
        )
        for row in failing:
            lines.append(
                f"| {row.theme} | {row.role} | {row.foreground} on {row.background} | {row.ratio}:1 | "
                f"{'pass' if row.aa_large else 'fail'} | {'pass' if row.aa_ui else 'fail'} |"
            )
    lines.append("")
    return "\n".join(lines) + "\n"
