"""Intake Extraction module.

Turns a clinician's free-text notes or form input into a structured
PatientProfile. Missing fields are flagged, never invented. When a critical
field is absent, the agent can ask targeted follow-up questions.

AI task: Named Entity Recognition (via LLM context engineering / prompting).
"""

from __future__ import annotations

import json
import os
from typing import Optional

from .patient_schema import PatientProfile, missing_required, REQUIRED_FIELDS

# ---------------------------------------------------------------------------
# Prompt template
# ---------------------------------------------------------------------------
INTAKE_SYSTEM_PROMPT = """You are a careful clinical intake assistant. Your job is to read a
clinician's notes about an oncology patient and extract a structured patient
profile. You must NOT invent values. If a field is not mentioned, leave it blank
and add it to the missing_fields list.

Extract these fields:
- age (integer or null)
- sex ("Male", "Female", "Other", or "Unknown")
- location_city (string or null)
- location_state (string or null)
- diagnosis (free text, e.g. "non-small cell lung cancer")
- icd_10_cm (e.g. "C34.90")
- cancer_type (e.g. "lung", "breast", "colorectal")
- stage (e.g. "IV", "IIIA")
- disease_status (e.g. "recurrent", "metastatic", "newly diagnosed")
- biomarkers (list of strings, e.g. ["EGFR mutation", "PD-L1 positive"])
- performance_status (ECOG 0-4, string)
- prior_therapies (list of strings)
- comorbidities (list of strings)
- key_labs (dict of test name -> value)

Return ONLY a JSON object with these keys:
age, sex, location_city, location_state, diagnosis, icd_10_cm, cancer_type,
stage, disease_status, biomarkers, performance_status, prior_therapies,
comorbidities, key_labs, missing_fields

missing_fields should list any of the above that were NOT present in the input.
Be conservative: if you are unsure, leave it blank and add to missing_fields.
"""

INTAKE_USER_TEMPLATE = """Clinician notes / form input:
{notes}

Search radius (miles): {radius}

Please extract the structured patient profile as JSON."""


class IntakeExtractor:
    """Extracts a PatientProfile from free-text clinician input."""

    def __init__(self, provider: str = "mock", model: str = "gpt-4o-mini"):
        self.provider = provider
        self.model = model
        self.api_key = os.environ.get("CLOSE_TO_HOME_LLM_KEY")

    def extract(self, notes: str, radius_miles: int = 100) -> PatientProfile:
        """Run extraction. Returns a PatientProfile with missing_fields populated."""
        if self.provider == "mock":
            return self._mock_extract(notes, radius_miles)

        if self.provider in ("openai", "anthropic"):
            try:
                return self._llm_extract(notes, radius_miles)
            except Exception as exc:  # noqa: BLE001
                print(f"[WARNING] LLM extraction failed ({exc}); using mock fallback.")
                return self._mock_extract(notes, radius_miles)

        # Unknown provider → fall back to mock
        print(f"[WARNING] Unknown provider '{self.provider}'; using mock fallback.")
        return self._mock_extract(notes, radius_miles)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _llm_extract(self, notes: str, radius_miles: int) -> PatientProfile:
        """Call the LLM provider and parse the JSON response."""
        if self.provider == "openai":
            from openai import OpenAI
            client = OpenAI(api_key=self.api_key)
            response = client.chat.completions.create(
                model=self.model,
                temperature=0.2,
                messages=[
                    {"role": "system", "content": INTAKE_SYSTEM_PROMPT},
                    {"role": "user", "content": INTAKE_USER_TEMPLATE.format(
                        notes=notes, radius=radius_miles)},
                ],
                response_format={"type": "json_object"},
            )
            content = response.choices[0].message.content
        elif self.provider == "anthropic":
            from anthropic import Anthropic
            client = Anthropic(api_key=self.api_key)
            response = client.messages.create(
                model=self.model,
                temperature=0.2,
                max_tokens=1000,
                system=INTAKE_SYSTEM_PROMPT,
                messages=[
                    {"role": "user", "content": INTAKE_USER_TEMPLATE.format(
                        notes=notes, radius=radius_miles)},
                ],
            )
            content = response.content[0].text
        else:
            raise ValueError(f"Unsupported provider: {self.provider}")

        return self._parse_json(content, radius_miles)

    def _parse_json(self, content: str, radius_miles: int) -> PatientProfile:
        """Strip markdown fences and parse the LLM JSON response."""
        cleaned = content.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("```", 2)[1]
            if cleaned.startswith("json"):
                cleaned = cleaned[4:]
        data = json.loads(cleaned)
        profile = PatientProfile(
            age=data.get("age"),
            sex=data.get("sex"),
            location_city=data.get("location_city"),
            location_state=data.get("location_state"),
            search_radius_miles=radius_miles,
            diagnosis=data.get("diagnosis"),
            icd_10_cm=data.get("icd_10_cm"),
            cancer_type=data.get("cancer_type"),
            stage=data.get("stage"),
            disease_status=data.get("disease_status"),
            biomarkers=data.get("biomarkers", []),
            performance_status=data.get("performance_status"),
            prior_therapies=data.get("prior_therapies", []),
            comorbidities=data.get("comorbidities", []),
            key_labs=data.get("key_labs", {}),
            missing_fields=data.get("missing_fields", []),
            source="llm",
        )
        return profile

    def _mock_extract(self, notes: str, radius_miles: int) -> PatientProfile:
        """Offline mock: keyword-based extraction so the pipeline can run
        without any API keys. Good enough to develop the UI and ranking."""
        text = notes.lower()
        profile = PatientProfile(
            search_radius_miles=radius_miles,
            source="mock",
        )

        # Very naive keyword heuristics — clearly labeled as a placeholder.
        if "lung" in text:
            profile.cancer_type = "lung"
            profile.diagnosis = "non-small cell lung cancer"
        if "breast" in text:
            profile.cancer_type = "breast"
            profile.diagnosis = "breast cancer"
        if "colorectal" in text or "colon" in text:
            profile.cancer_type = "colorectal"
            profile.diagnosis = "colorectal cancer"
        if "egfr" in text:
            profile.biomarkers.append("EGFR mutation")
        if "msi-h" in text or "dmmr" in text:
            profile.biomarkers.append("MSI-H / dMMR")
        if "egog 0" in text or "ecog 0" in text:
            profile.performance_status = "0"
        if "egog 1" in text or "ecog 1" in text:
            profile.performance_status = "1"
        if "gainesville" in text:
            profile.location_city = "Gainesville"
            profile.location_state = "FL"
        if "jacksonville" in text:
            profile.location_city = "Jacksonville"
            profile.location_state = "FL"

        # Flag missing required fields
        profile.missing_fields = missing_required(profile)
        return profile

    def follow_up_questions(self, profile: PatientProfile) -> list[str]:
        """Generate clinician-facing follow-up questions for missing required fields."""
        missing = missing_required(profile)
        questions = {
            "age": "What is the patient's age?",
            "sex": "What is the patient's sex?",
            "diagnosis": "What is the patient's cancer diagnosis?",
            "location_city": "What city is the patient in?",
            "location_state": "What state is the patient in?",
        }
        return [questions.get(f, f"Please provide {f}.") for f in missing]