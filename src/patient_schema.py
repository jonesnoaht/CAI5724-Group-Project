"""Structured patient-profile schema.

This schema defines what the intake module must extract from a clinician's
free-text notes or form input. Missing fields are flagged, never invented.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional, List


@dataclass
class PatientProfile:
    """A single patient's structured clinical profile.

    All fields are Optional because the intake module must flag missing
    information rather than hallucinate values.
    """

    # Demographics
    age: Optional[int] = None
    sex: Optional[str] = None  # "Male", "Female", "Other", "Unknown"
    location_city: Optional[str] = None
    location_state: Optional[str] = None
    search_radius_miles: Optional[int] = 100

    # Oncology diagnosis
    diagnosis: Optional[str] = None          # free-text, e.g. "non-small cell lung cancer"
    icd_10_cm: Optional[str] = None          # e.g. "C34.90"
    cancer_type: Optional[str] = None        # e.g. "lung", "breast", "colorectal"
    stage: Optional[str] = None              # e.g. "IV", "IIIA"
    disease_status: Optional[str] = None     # e.g. "recurrent", "metastatic", "newly diagnosed"

    # Biomarkers / genomics
    biomarkers: List[str] = field(default_factory=list)  # e.g. ["EGFR mutation", "PD-L1 positive"]

    # Clinical status
    performance_status: Optional[str] = None  # ECOG 0-4
    prior_therapies: List[str] = field(default_factory=list)  # e.g. ["pembrolizumab", "carboplatin"]
    comorbidities: List[str] = field(default_factory=list)
    key_labs: dict = field(default_factory=dict)  # e.g. {"hemoglobin": "9.2 g/dL"}

    # Tracking
    missing_fields: List[str] = field(default_factory=list)
    source: Optional[str] = None  # "form", "free_text", "uploaded_chart"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def empty(cls) -> "PatientProfile":
        return cls()


# Required fields for a minimally useful trial search.
# If any of these are missing, the intake module asks the clinician follow-ups.
REQUIRED_FIELDS = [
    "age",
    "sex",
    "diagnosis",
    "location_city",
    "location_state",
]


def missing_required(profile: PatientProfile) -> List[str]:
    """Return the list of required fields that are still missing."""
    missing = []
    for f in REQUIRED_FIELDS:
        if getattr(profile, f) in (None, "", []):
            missing.append(f)
    return missing