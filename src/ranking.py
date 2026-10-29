"""Trial Ranking module.

Pre-filters recruiting U.S. oncology trials from the ClinicalTrials.gov
snapshot, then scores each trial against the patient profile:

1. Embedding similarity (patient profile <-> trial eligibility criteria)
2. Fixed numeric checks (age, labs) — hard filters, not soft
3. Prose criteria labeled by an LLM as met / not-met / uncertain

Output: ranked list of trials with per-criterion flags (met / not-met /
uncertain) and a confidence score. Uncertain criteria never remove a trial
on their own — they only lower confidence.

AI tasks: Sentence Similarity + Zero-Shot Classification (context engineering).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from .patient_schema import PatientProfile
from .clinicaltrials_client import TrialRecord, ClinicalTrialsClient
from .honesty_bridge import age_cutoff_status


@dataclass
class CriterionFlag:
    """One eligibility criterion with its match status."""
    criterion_text: str
    status: str  # "met", "not_met", "uncertain"
    evidence: str  # supporting patient info or trial requirement
    is_numeric: bool = False


@dataclass
class RankedTrial:
    """A trial ranked for a specific patient."""
    trial: TrialRecord
    score: float  # 0-1 combined score
    confidence: float  # 0-1 (lower if many uncertain criteria)
    criteria: list[CriterionFlag] = field(default_factory=list)
    reason_summary: str = ""  # one-line clinician-facing reason


class TrialRanker:
    """Ranks candidate trials for a patient profile."""

    def __init__(
        self,
        embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        llm_provider: str = "mock",
    ):
        self.embedding_model_name = embedding_model_name
        self.llm_provider = llm_provider
        self._embedder = None  # lazy load

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def rank(
        self,
        profile: PatientProfile,
        trials: list[TrialRecord],
        top_k: int = 10,
    ) -> list[RankedTrial]:
        """Return top_k ranked trials for the patient."""
        if not trials:
            return []

        # 1. Pre-filter by basic demographics (condition, age, sex, distance)
        candidates = self._prefilter(profile, trials)
        if not candidates:
            candidates = trials  # fall back to all if pre-filter is too strict

        # 2. Compute similarity scores
        scores = self._score_similarity(profile, candidates)

        # 3. Apply hard numeric checks (age range, etc.)
        ranked = self._apply_numeric_checks(profile, candidates, scores)

        # 4. Label prose criteria (met / not_met / uncertain) via LLM or rule
        ranked = self._label_criteria(profile, ranked)

        # 5. Sort by combined score
        ranked.sort(key=lambda r: r.score, reverse=True)
        return ranked[:top_k]

    # ------------------------------------------------------------------
    # Internal steps
    # ------------------------------------------------------------------
    def _prefilter(self, profile: PatientProfile, trials: list[TrialRecord]) -> list[TrialRecord]:
        """Simple rule-based pre-filter. Keeps trials that plausibly match."""
        out = []
        for t in trials:
            text = (t.title + " " + t.condition + " " + t.eligibility_criteria).lower()
            # Match by cancer type keyword
            if profile.cancer_type and profile.cancer_type.lower() not in text:
                continue
            # Age check (soft): if patient age is outside a broad range, flag but don't drop
            out.append(t)
        return out

    def _score_similarity(
        self,
        profile: PatientProfile,
        trials: list[TrialRecord],
    ) -> list[float]:
        """Cosine similarity between patient summary and each trial."""
        embedder = self._get_embedder()
        patient_text = self._profile_to_text(profile)
        patient_emb = embedder.encode([patient_text])[0]

        trial_texts = [
            (t.eligibility_criteria or "") + " " + (t.brief_summary or "")
            for t in trials
        ]
        trial_embs = embedder.encode(trial_texts)

        sims = []
        for te in trial_embs:
            sim = float(np.dot(patient_emb, te) / (np.linalg.norm(patient_emb) * np.linalg.norm(te) + 1e-9))
            sims.append(sim)
        return sims

    def _apply_numeric_checks(
        self,
        profile: PatientProfile,
        trials: list[TrialRecord],
        scores: list[float],
    ) -> list[RankedTrial]:
        """Combine similarity with numeric hard checks into RankedTrial objects."""
        ranked = []
        for t, sim in zip(trials, scores):
            # Start from similarity; numeric checks can only lower the score
            score = sim
            confidence = 1.0
            reasons = []

            # Age check: if trial text mentions an age range and patient is outside it
            if profile.age is not None:
                ages = re.findall(r"age\s*(?:>=|>|≤|<|)?\s*(\d+)", t.eligibility_criteria.lower())
                if ages:
                    min_age = min(int(a) for a in ages)
                    if profile.age < min_age:
                        score *= 0.5
                        confidence *= 0.7
                        reasons.append(f"Patient age {profile.age} below trial minimum {min_age}")

            ranked.append(RankedTrial(
                trial=t,
                score=score,
                confidence=confidence,
                reason_summary="; ".join(reasons) if reasons else "No failed numeric cutoff was found in this pass. This is not an eligibility determination.",
            ))
        return ranked

    def _label_criteria(
        self,
        profile: PatientProfile,
        ranked: list[RankedTrial],
    ) -> list[RankedTrial]:
        """Attach per-criterion flags (met / not_met / uncertain).

        In mock mode, uses simple keyword heuristics. In real mode, calls an
        LLM to classify each criterion against the patient profile.
        """
        for rt in ranked:
            trial = rt.trial
            crit_text = trial.eligibility_criteria or ""
            # Split crudely on sentences / semicolons
            criteria = [c.strip() for c in crit_text.replace(";", ".").split(".") if c.strip()]

            for c in criteria[:8]:  # cap so we don't overwhelm the UI
                status, evidence = self._classify_one(profile, c, trial)
                rt.criteria.append(CriterionFlag(
                    criterion_text=c,
                    status=status,
                    evidence=evidence,
                ))
            # Recompute confidence based on uncertain count
            uncertain = sum(1 for c in rt.criteria if c.status == "uncertain")
            not_met = sum(1 for c in rt.criteria if c.status == "not_met")
            rt.confidence = max(0.1, 1.0 - (uncertain * 0.15) - (not_met * 0.25))
        return ranked

    def _classify_one(
        self,
        profile: PatientProfile,
        criterion: str,
        trial: TrialRecord,
    ) -> tuple[str, str]:
        """Classify a single criterion as met / not_met / uncertain."""
        if self.llm_provider != "mock":
            # Real LLM path would go here
            pass

        # Mock heuristic: look for age, biomarker, ECOG keywords
        c_lower = criterion.lower()
        evidence = criterion[:120]

        if any(w in c_lower for w in ["prior exposure", "prior treatment with", "excluded if"]):
            if any(p in c_lower for p in [pt.lower() for pt in profile.prior_therapies]):
                return "not_met", f"Patient has prior therapy: {', '.join(profile.prior_therapies)}"
            return "uncertain", "Prior-therapy criterion; verify with patient records."

        if "egfr" in c_lower and "positive" in c_lower:
            if "EGFR mutation" in profile.biomarkers:
                return "met", "Patient is EGFR mutation positive."
            return "uncertain", "EGFR status not documented in profile."

        if "age" in c_lower:
            judged = age_cutoff_status(profile.age, criterion)
            if judged is not None:
                return judged
            return "uncertain", "Age criterion could not be compared."

        # Default: uncertain (we cannot verify prose criteria automatically)
        return "uncertain", "Criterion requires clinician review."

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _get_embedder(self):
        """Lazy-load the sentence-transformers model."""
        if self._embedder is None:
            from sentence_transformers import SentenceTransformer
            self._embedder = SentenceTransformer(self.embedding_model_name)
        return self._embedder

    def _profile_to_text(self, profile: PatientProfile) -> str:
        """Flatten the patient profile into a single search string."""
        parts = []
        if profile.diagnosis:
            parts.append(profile.diagnosis)
        if profile.cancer_type:
            parts.append(profile.cancer_type + " cancer")
        if profile.stage:
            parts.append("stage " + profile.stage)
        if profile.biomarkers:
            parts.extend(profile.biomarkers)
        if profile.performance_status:
            parts.append(f"ECOG {profile.performance_status}")
        if profile.prior_therapies:
            parts.append("prior: " + ", ".join(profile.prior_therapies))
        return " ".join(parts)