"""Visit steps the review walks. Status comes from the current source, not from this list."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    id: str
    title: str
    expectation: str
    markers: tuple[str, ...]


STEPS: tuple[Step, ...] = (
    Step(
        "intake",
        "Intake",
        "A typed profile or uploaded note leaves missing fields empty.",
        ("Step 1 — Patient Intake", "file_uploader"),
    ),
    Step(
        "conflicts",
        "Conflict review",
        "Conflicting evidence stays visible. A resolution names a reviewer and a reason.",
        ("render_conflict_review_panel",),
    ),
    Step(
        "confirm",
        "Clinician confirms the profile",
        "Matching waits for an identified clinician confirmation. A save is not a guess.",
        ("Save patient profile",),
    ),
    Step(
        "match",
        "Criterion-level match",
        "Each shown trial keeps met, not met, and uncertain visible. A score is not the status.",
        ("Criterion flags", "criterion_badge"),
    ),
    Step(
        "keep",
        "Keep one trial",
        "The clinician keeps one trial. That action is not an eligibility determination.",
        ("selected_trials",),
    ),
    Step(
        "explain",
        "Patient explanation",
        "Plain-language explanation opens only after the keep, and says it is not enrollment.",
        ("Patient View", "patient_version"),
    ),
    Step(
        "voice",
        "Voice after the keep",
        "The microphone is unavailable before the keep. It cannot change intake, flags, or the selection.",
        ("Voice Input", "SpeechRecognition"),
    ),
    Step(
        "questions",
        "Sourced questions",
        "A patient question uses the kept trial. An unsourced claim is refused.",
        ('user_role="patient"', "Get answer"),
    ),
    Step(
        "export",
        "Readable export",
        "The export carries the profile, the kept trial, and the prescreening limit.",
        ("Download my summary", "prescreening aid"),
    ),
    Step(
        "safety",
        "Safety disclosure",
        "The demo states what it is not: not an eligibility gate, not proof of security or clinical performance.",
        ("About & Safety", "not an eligibility"),
    ),
    Step(
        "dual_read",
        "PDF text layer and OCR",
        "Every PDF is read both ways. A disagreement is flagged. Neither result silently wins.",
        ("OCR", "text layer"),
    ),
    Step(
        "cleanup",
        "Clear run-scoped state",
        "After export, chart copies, transcripts, and session state can be cleared. The export remains.",
        ("Clear run", "session state"),
    ),
)
