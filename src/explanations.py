"""Plain-Language Explanation module.

Generates two role-specific explanations for each clinician-selected trial:

1. Clinician version: why the trial ranked where it did, plus uncertain
   criteria that need verification.
2. Patient version: fixed outline (purpose, treatment, randomization,
   visit/travel burden, risks/benefits, costs, how to leave) written at a
   middle-school reading level (Flesch-Kincaid grade ≤ 8). Includes an
   automatic rewrite loop if the first draft is too complex.

AI task: Text-to-Text Generation (context engineering / prompting).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from .llm_settings import llm_settings

try:
    import textstat
except ImportError:  # pragma: no cover
    textstat = None


@dataclass
class Explanation:
    clinician_version: str
    patient_version: str
    flesch_kincaid_grade: float
    readability_pass: bool
    trial_nct_id: str


class ExplanationGenerator:
    """Builds clinician and patient-facing explanations for a matched trial."""

    CLINICIAN_TEMPLATE = """You are an oncology clinical educator. Write a brief clinician-facing rationale
for why this trial was ranked for the patient.

Patient profile: {profile_summary}
Trial: {trial_title} ({nct_id})
Condition: {condition}
Matched criteria (met): {met_criteria}
Uncertain / unverified criteria: {uncertain_criteria}
Not met criteria: {not_met_criteria}

Write 3-5 sentences. Be specific about which criteria matched and which need
clinician verification. Do not overstate certainty. Do not promise benefit."""

    PATIENT_TEMPLATE = """You are a patient educator. Explain this clinical trial in plain language
for a patient with no medical background. Target a 6th-8th grade reading level.

Use this fixed outline:
1. Purpose of the study (what is it trying to find out?)
2. Treatment being tested (what drug or procedure? Is it standard or experimental?)
3. Randomization (will the patient be assigned to a group by chance?)
4. Visit and travel burden (how many visits, how far to travel?)
5. Possible risks and benefits
6. Costs (is the treatment covered? Are there patient costs?)
7. How to leave the study (can the patient withdraw at any time?)

Patient context: {patient_context}
Trial: {trial_title} ({nct_id})
Condition: {condition}
Eligibility summary: {eligibility_summary}

Write short sentences. Define any medical terms the first time you use them.
Be honest about uncertainty. Do not promise benefit. Do not guarantee enrollment.
End with: 'Talk with your care team to learn more.'"""

    def __init__(self, llm_provider: str = "mock", max_grade: int = 8, model: Optional[str] = None):
        self.llm_provider = llm_provider
        self.max_grade = max_grade
        # Key and base URL: env vars, then .streamlit/secrets.toml (see llm_settings.py)
        settings = llm_settings(model)
        self._model = settings["model"]
        self._api_key = settings["api_key"]
        self._base_url = settings["base_url"]

    def generate(
        self,
        profile_summary: str,
        trial,
        met_criteria: list[str],
        uncertain_criteria: list[str],
        not_met_criteria: list[str],
    ) -> Explanation:
        """Return both versions plus readability metrics."""
        nct_id = trial.nct_id
        title = trial.title
        condition = trial.condition

        # ---- Clinician version ----
        clinician = self._render(
            self.CLINICIAN_TEMPLATE,
            profile_summary=profile_summary,
            trial_title=title,
            nct_id=nct_id,
            condition=condition,
            met_criteria="; ".join(met_criteria) if met_criteria else "None flagged",
            uncertain_criteria="; ".join(uncertain_criteria) if uncertain_criteria else "None",
            not_met_criteria="; ".join(not_met_criteria) if not_met_criteria else "None",
        )

        # ---- Patient version (with readability rewrite loop) ----
        patient = self._render(
            self.PATIENT_TEMPLATE,
            patient_context=profile_summary,
            trial_title=title,
            nct_id=nct_id,
            condition=condition,
            eligibility_summary="; ".join(met_criteria) if met_criteria else "See clinician notes.",
        )

        grade = self._flesch_kincaid(patient)
        attempts = 0
        while grade > self.max_grade and attempts < 3:
            patient = self._rewrite_simpler(patient)
            grade = self._flesch_kincaid(patient)
            attempts += 1

        return Explanation(
            clinician_version=clinician,
            patient_version=patient,
            flesch_kincaid_grade=grade,
            readability_pass=grade <= self.max_grade,
            trial_nct_id=nct_id,
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _render(self, template: str, **kwargs) -> str:
        if self.llm_provider == "mock":
            # Mock: fill the template directly so the UI can be built offline.
            return template.format(**kwargs)

        # Real LLM path: generate the explanation via model.
        try:
            from openai import OpenAI

            client = OpenAI(api_key=self._api_key, base_url=self._base_url)
            resp = client.chat.completions.create(
                model=self._model,
                temperature=0.2,
                max_tokens=1200,
                messages=[
                    {"role": "system", "content": "You are a patient- and clinician-facing oncology explanation generator. Write concise, accurate, non-overpromising text."},
                    {"role": "user", "content": template.format(**kwargs)},
                ],
            )
            return resp.choices[0].message.content.strip()
        except Exception as exc:  # noqa: BLE001
            print(f"[WARNING] LLM explanation failed ({exc}); showing the template text instead.")
            return template.format(**kwargs)

    def _rewrite_simpler(self, text: str) -> str:
        """Mock simplification: split long sentences, swap hard words."""
        replacements = {
            "administer": "give",
            "medication": "medicine",
            "approximately": "about",
            "participant": "person in the study",
            "investigational": "experimental (not yet approved)",
            "randomization": "chance assignment",
            "discontinue": "stop",
            "adverse": "bad",
            "monitor": "watch closely",
            "eligible": "able to join",
            "intervention": "treatment being studied",
            "protocol": "study plan",
        }
        result = text
        for hard, easy in replacements.items():
            result = result.replace(hard, easy)
        # Split sentences longer than 20 words at commas
        sentences = re.split(r"(?<=[.!?])\s+", result)
        simplified = []
        for s in sentences:
            if len(s.split()) > 20 and "," in s:
                parts = s.split(",")
                simplified.append(parts[0].strip() + ".")
                simplified.append(", ".join(parts[1:]).strip())
            else:
                simplified.append(s)
        return " ".join(simplified)

    def _flesch_kincaid(self, text: str) -> float:
        if textstat:
            return float(textstat.flesch_kincaid_grade(text))
        # Fallback rough estimate: average sentence length × 0.39 + syllables proxy × 11.8 − 15.59
        words = text.split()
        sentences = max(1, len(re.split(r"[.!?]+", text)) - 1)
        avg_wps = len(words) / sentences
        # crude syllable proxy: count vowel groups
        syllables = sum(len(re.findall(r"[aeiouyAEIOUY]+", w)) for w in words)
        avg_syll = syllables / max(1, len(words))
        return 0.39 * avg_wps + 11.8 * avg_syll - 15.59