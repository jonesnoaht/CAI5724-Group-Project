from dataclasses import dataclass, replace
from decimal import Decimal
from math import isfinite


@dataclass(frozen=True)
class Source:
    identifier: str
    version: str
    retrieved_at: str
    observed_at: str | None
    span: str

    def __post_init__(self):
        for value in (
            self.identifier, self.version, self.retrieved_at, self.span,
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError("Source attribution must be nonempty")


@dataclass(frozen=True)
class Fact:
    value: Decimal | str | None
    unit: str | None
    origin: str
    source: Source | None
    confirmed_by: str | None = None
    conflict: bool = False


@dataclass(frozen=True)
class Criterion:
    identifier: str
    kind: str
    threshold: Decimal | None
    unit: str | None
    source: Source | None


@dataclass(frozen=True)
class Finding:
    criterion: Criterion
    fact: Fact | None
    status: str
    reason: str


@dataclass(frozen=True)
class Trial:
    identifier: str
    source: Source
    findings: tuple[Finding, ...]
    similarity: float


@dataclass(frozen=True)
class Run:
    trials: tuple[Trial, ...]
    outcome: str
    selected: str | None = None
    selected_by: str | None = None


@dataclass(frozen=True)
class Review:
    original: Finding
    reviewer: str
    reason: str


@dataclass(frozen=True)
class AccessEntry:
    identifier: str
    source: Source


@dataclass(frozen=True)
class AccessSuggestion:
    entry: AccessEntry
    label: str = "Not a trial; not an approval."


def _clinician(actor, reviewer):
    if actor != "clinician":
        raise PermissionError("Only clinician actions may mutate domain state")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("An identified clinician is required")


def _number(value):
    return isinstance(value, Decimal) and value.is_finite()


def confirm(candidate: Fact, *, actor: str, reviewer: str) -> Fact:
    _clinician(actor, reviewer)
    if not isinstance(candidate.source, Source):
        raise ValueError("Confirmation requires source attribution")
    return replace(candidate, confirmed_by=reviewer)


def evaluate(criterion: Criterion, fact: Fact | None) -> Finding:
    def uncertain(reason):
        return Finding(criterion, fact, "uncertain", reason)

    if not isinstance(criterion.source, Source):
        return uncertain("No retrieved eligibility evidence")
    if criterion.kind not in ("min", "max"):
        return uncertain("Unsupported or ambiguous criterion")
    if fact is None or fact.value is None:
        return uncertain("Missing field; no imputation")
    if not isinstance(fact.source, Source):
        return uncertain("Unattributed fact")
    if not isinstance(fact.confirmed_by, str) or not fact.confirmed_by.strip():
        return uncertain("Unconfirmed candidate")
    if fact.conflict:
        return uncertain("Conflicting evidence requires explicit resolution")
    if not criterion.unit or fact.unit != criterion.unit:
        return uncertain("Missing units or unsupported conversion")
    if not _number(fact.value) or not _number(criterion.threshold):
        return uncertain("Finite numeric inputs required")
    passed = (
        fact.value >= criterion.threshold
        if criterion.kind == "min"
        else fact.value <= criterion.threshold
    )
    return Finding(
        criterion, fact, "met" if passed else "not_met",
        "Deterministic comparison of confirmed value and sourced cutoff",
    )


def rank_trials(trials: tuple[Trial, ...]) -> tuple[Trial, ...]:
    trials = tuple(trials)
    identifiers = [trial.identifier for trial in trials]
    if any(not identifier for identifier in identifiers):
        raise ValueError("Trial identifiers are required")
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("Duplicate trial identifier")
    for trial in trials:
        if not isinstance(trial.source, Source):
            raise ValueError("Trial provenance is required")
        if not isinstance(trial.findings, tuple):
            raise ValueError("Findings must be an immutable tuple")
        if not isfinite(trial.similarity):
            raise ValueError("Similarity must be finite")
    return tuple(sorted(
        trials, key=lambda trial: (-trial.similarity, trial.identifier),
    ))


def make_run(
    trials: tuple[Trial, ...], *,
    ingestion: str, input_state: str, retrieval: str,
    synthetic: bool = True,
) -> Run:
    if synthetic is not True:
        raise ValueError("This slice accepts synthetic fixtures only")
    if ingestion not in ("ready", "incomplete"):
        raise ValueError("Invalid ingestion state")
    if input_state not in ("ready", "unreadable"):
        raise ValueError("Invalid input state")
    if retrieval not in ("ready", "failed"):
        raise ValueError("Invalid retrieval state")
    ranked = rank_trials(trials)
    if ingestion == "incomplete":
        outcome = "incomplete_ingestion"
    elif input_state == "unreadable":
        outcome = "unreadable_input"
    elif retrieval == "failed":
        outcome = "failed_retrieval"
    else:
        outcome = "results" if ranked else "empty"
    return Run(ranked, outcome)


def keep(
    run: Run, trial_id: str, *, actor: str, reviewer: str,
) -> Run:
    _clinician(actor, reviewer)
    if run.outcome != "results":
        raise ValueError("Cannot keep from an incomplete or empty run")
    if trial_id not in {trial.identifier for trial in run.trials}:
        raise ValueError("Trial is not in this run")
    return replace(run, selected=trial_id, selected_by=reviewer)


def authorize_patient(run: Run, operation: str) -> str:
    if operation not in ("explanation", "questions"):
        raise ValueError("Unsupported patient operation")
    if (
        run.outcome != "results"
        or not run.selected
        or not run.selected_by
        or run.selected not in {trial.identifier for trial in run.trials}
    ):
        raise PermissionError("A clinician must keep a trial first")
    return run.selected


def review(
    finding: Finding, *, actor: str, reviewer: str, reason: str,
) -> Review:
    _clinician(actor, reviewer)
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("A review reason is required")
    return Review(finding, reviewer, reason)


def expanded_access(
    run: Run, supplied_public_entries: tuple[AccessEntry, ...] | None, *,
    patient_unsatisfied: bool = False,
    clinician_unsatisfied: bool = False,
) -> tuple[AccessSuggestion, ...]:
    if run.outcome not in ("empty", "results"):
        return ()
    if run.outcome != "empty" and not (
        patient_unsatisfied is True and clinician_unsatisfied is True
    ):
        return ()
    if supplied_public_entries is None:
        return ()
    suggestions = []
    for entry in supplied_public_entries:
        if (
            not isinstance(entry, AccessEntry)
            or not entry.identifier
            or not isinstance(entry.source, Source)
        ):
            raise ValueError("A supplied public-list entry needs provenance")
        suggestions.append(AccessSuggestion(entry))
    return tuple(suggestions)


@dataclass(frozen=True)
class SourceSpan:
    start: int
    end: int
    text: str

    def __post_init__(self):
        if (
            type(self.start) is not int
            or type(self.end) is not int
            or not isinstance(self.text, str)
            or self.start < 0
            or self.end <= self.start
            or self.end - self.start != len(self.text)
        ):
            raise ValueError("Invalid source span")


@dataclass(frozen=True)
class IntakeCandidate:
    field: str
    fact: Fact
    span: SourceSpan


def _intake_digits(value):
    return bool(value) and all("0" <= char <= "9" for char in value)


def _intake_decimal(value):
    parts = value.split(".")
    return len(parts) in (1, 2) and all(
        _intake_digits(part) for part in parts
    )


def _intake_statement(line):
    if line.startswith("Age: ") and line.endswith(" years."):
        value = line[len("Age: "):-len(" years.")]
        if _intake_digits(value):
            return "age_years", Decimal(value), "years"
    elif line.startswith("Creatinine: ") and line.endswith(" mg/dL."):
        value = line[len("Creatinine: "):-len(" mg/dL.")]
        if _intake_decimal(value):
            return "creatinine", Decimal(value), "mg/dL"
    elif line.startswith("Medication mention: ") and line.endswith("."):
        value = line[len("Medication mention: "):-1]
        letters = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
        if (
            value
            and value[0] in letters
            and value[-1] in letters
            and all(char in letters + " -" for char in value)
        ):
            return "medication_mention", value, None
    return None


def extract_plain_text(
    text: str, source: Source, *, synthetic: bool,
) -> tuple[IntakeCandidate, ...]:
    if synthetic is not True:
        raise ValueError("This slice accepts synthetic fixtures only")
    if not isinstance(text, str):
        raise TypeError("Plain-text intake requires a string")
    if not isinstance(source, Source):
        raise ValueError("Plain-text intake requires source attribution")
    candidates = []
    offset = 0
    for segment in text.split("\n"):
        line = segment[:-1] if segment.endswith("\r") else segment
        parsed = _intake_statement(line)
        if parsed is not None:
            field, value, unit = parsed
            span = SourceSpan(offset, offset + len(line), line)
            fact = Fact(
                value, unit, "mention", replace(source, span=span.text),
            )
            candidates.append(IntakeCandidate(field, fact, span))
        offset += len(segment) + 1
    conflicting = set()
    for field in ("age_years", "creatinine"):
        values = {
            item.fact.value for item in candidates if item.field == field
        }
        if len(values) > 1:
            conflicting.add(field)
    return tuple(
        replace(item, fact=replace(item.fact, conflict=True))
        if item.field in conflicting else item
        for item in candidates
    )


@dataclass(frozen=True)
class ConflictResolution:
    candidates: tuple[IntakeCandidate, ...]
    chosen: IntakeCandidate
    reviewer: str
    reason: str
    resolved: Fact


def resolve_conflict(
    candidates: tuple[IntakeCandidate, ...], *,
    chosen: IntakeCandidate, actor: str, reviewer: str,
    reason: str, synthetic: bool,
) -> ConflictResolution:
    _clinician(actor, reviewer)
    if synthetic is not True:
        raise ValueError("This slice accepts synthetic fixtures only")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("A resolution reason is required")
    if (
        not isinstance(candidates, tuple)
        or len(candidates) < 2
        or any(not isinstance(item, IntakeCandidate) for item in candidates)
    ):
        raise ValueError("Resolution requires an immutable conflict group")
    field = candidates[0].field
    if field == "age_years":
        unit = "years"
    elif field == "creatinine":
        unit = "mg/dL"
    else:
        raise ValueError("Unsupported conflict field")
    for item in candidates:
        if (
            item.field != field
            or not isinstance(item.fact, Fact)
            or item.fact.conflict is not True
            or not _number(item.fact.value)
            or item.fact.unit != unit
            or not isinstance(item.fact.source, Source)
            or not isinstance(item.span, SourceSpan)
            or item.fact.source.span != item.span.text
        ):
            raise ValueError("Invalid conflicting candidate evidence")
    if len({item.fact.value for item in candidates}) < 2:
        raise ValueError("Resolution requires distinct conflicting values")
    if not any(chosen is item for item in candidates):
        raise ValueError("Choose an existing candidate from this conflict group")
    resolved = replace(
        chosen.fact, confirmed_by=reviewer, conflict=False,
    )
    return ConflictResolution(
        candidates, chosen, reviewer, reason, resolved,
    )
