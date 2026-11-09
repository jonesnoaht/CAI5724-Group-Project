"""Intake Extraction module.

Turns a clinician's free-text notes or form input into a structured
PatientProfile. Missing fields are flagged, never invented. When a critical
field is absent, the agent can ask targeted follow-up questions.

AI task: Named Entity Recognition (via LLM context engineering / prompting).
"""

from __future__ import annotations

import json
import os
import re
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

        age = re.search(
            r"\b(\d{1,3})(?:\s*-\s*|\s*)(?:y/o|yo|year-old|years old|year old)\b",
            text,
        )
        if not age:
            age = re.search(r"\bage:\s*(\d{1,3})\s+years?\b", text)
        if age:
            profile.age = int(age.group(1))
        sex = re.search(r"\by/o\s*([mf])\b", text)
        if sex:
            profile.sex = "Female" if sex.group(1) == "f" else "Male"
        else:
            # A relative's sex, or the bare word, is not the patient's sex.
            stated_sex = re.search(
                r"(?:^|\n)\s*sex:\s*(male|female)\b"
                r"|\b\d{1,3}(?:\s*-\s*|\s+)(?:year-old|years old|year old)\s+(male|female)\b",
                text,
            )
            if stated_sex:
                token = stated_sex.group(1) or stated_sex.group(2)
                profile.sex = "Female" if token == "female" else "Male"
        place = re.search(r"\(([A-Za-z .]+),\s*([A-Z]{2})\)", notes)
        if not place:
            place = re.search(
                r"\b(?:lives in|city:)\s*([A-Za-z .]+?)(?:,\s*|\s+)([A-Z]{2})\b",
                notes,
                flags=re.IGNORECASE,
            )
        if place:
            profile.location_city = place.group(1).strip()
            profile.location_state = place.group(2)
        city_line = re.search(r"^City:\s*(.+)$", notes, flags=re.MULTILINE)
        state_line = re.search(r"^State:\s*([A-Z]{2})\s*$", notes, flags=re.MULTILINE)
        if city_line:
            profile.location_city = city_line.group(1).strip()
        if state_line:
            profile.location_state = state_line.group(1)
        # Stated diagnosis phrases only. A procedure, a lab name, an unknown
        # primary, or an incidental organ word is not a cancer type.
        lung = re.search(
            r"\b(non-small cell lung cancer|small cell lung cancer|"
            r"lung adenocarcinoma|lung cancer|nsclc)\b",
            text,
        )
        if lung:
            profile.cancer_type = "lung"
            profile.diagnosis = lung.group(1)
        if re.search(r"\b(?:breast cancer|breast carcinoma|breast biopsy)\b", text):
            profile.cancer_type = "breast"
            profile.diagnosis = "breast cancer"
        if re.search(r"\b(?:colorectal(?:\s+cancer)?|colon cancer|rectal cancer)\b", text):
            profile.cancer_type = "colorectal"
            profile.diagnosis = "colorectal cancer"
        if re.search(r"\bprostate(?:\s+cancer|\s+neoplasm|\s+adenocarcinoma)\b", text):
            profile.cancer_type = "prostate"
            profile.diagnosis = "prostate neoplasm"
        if "egfr" in text:
            profile.biomarkers.append("EGFR mutation")
        if "her2 negative" in text:
            profile.biomarkers.append("HER2 negative")
        if "msi-h" in text or "dmmr" in text:
            profile.biomarkers.append("MSI-H / dMMR")
        ecog = re.search(r"\becog(?:\s+performance\s+score)?(?:\s+of)?\s*([0-4])\b", text)
        if ecog:
            profile.performance_status = ecog.group(1)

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