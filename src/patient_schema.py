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


# Fields a patient or provider may edit on an owned record.
# The record view is this structure, not a JSON dump of a stored row.
EDITABLE_RECORD_FIELDS = (
    "demographics",
    "diagnosis",
    "stage",
    "biomarkers",
    "medications",
    "labs",
    "units",
    "dates",
    "location",
    "narrative",
)


class RecordFieldError(ValueError):
    """An editable record field was missing, unknown, or the wrong type."""


def empty_record_fields() -> dict:
    """Blank editable record. Nothing is invented."""
    return {
        "demographics": {"age": None, "sex": None},
        "diagnosis": None,
        "stage": None,
        "biomarkers": [],
        "medications": [],
        "labs": [],
        "units": {},
        "dates": {},
        "location": {"city": None, "state": None},
        "narrative": "",
    }


def normalize_record_fields(fields: dict) -> dict:
    """Validate a partial editable-field update. Unknown keys are rejected."""
    if not isinstance(fields, dict) or not fields:
        raise RecordFieldError("fields must name at least one editable field")
    unknown = sorted(set(fields) - set(EDITABLE_RECORD_FIELDS))
    if unknown:
        raise RecordFieldError("unknown fields: " + ", ".join(unknown))
    normalized = {}
    for name in EDITABLE_RECORD_FIELDS:
        if name not in fields:
            continue
        normalized[name] = _NORMALIZERS[name](fields[name])
    return normalized


def _optional_text(value, label: str, limit: int):
    if value is None:
        return None
    if not isinstance(value, str):
        raise RecordFieldError(f"{label} must be text")
    if len(value) > limit:
        raise RecordFieldError(f"{label} is too long")
    return value


def _normalize_demographics(value) -> dict:
    if not isinstance(value, dict):
        raise RecordFieldError("demographics must be an object")
    unknown = sorted(set(value) - {"age", "sex"})
    if unknown:
        raise RecordFieldError("unknown demographics fields: " + ", ".join(unknown))
    age = value.get("age")
    if isinstance(age, bool) or not isinstance(age, (int, type(None))):
        raise RecordFieldError("age must be an integer or null")
    if isinstance(age, int) and not 0 <= age <= 130:
        raise RecordFieldError("age is out of range")
    sex = _optional_text(value.get("sex"), "sex", 40)
    return {"age": age, "sex": sex}


def _normalize_location(value) -> dict:
    if not isinstance(value, dict):
        raise RecordFieldError("location must be an object")
    unknown = sorted(set(value) - {"city", "state"})
    if unknown:
        raise RecordFieldError("unknown location fields: " + ", ".join(unknown))
    return {
        "city": _optional_text(value.get("city"), "city", 80),
        "state": _optional_text(value.get("state"), "state", 40),
    }


def _string_items(value, label: str, *, item_limit: int, count_limit: int) -> list:
    if not isinstance(value, list):
        raise RecordFieldError(f"{label} must be a list")
    if len(value) > count_limit:
        raise RecordFieldError(f"{label} has too many items")
    items = []
    for item in value:
        if not isinstance(item, str):
            raise RecordFieldError(f"{label} items must be text")
        if len(item) > item_limit:
            raise RecordFieldError(f"{label} item is too long")
        items.append(item)
    return items


def _normalize_labs(value) -> list:
    if not isinstance(value, list):
        raise RecordFieldError("labs must be a list")
    if len(value) > 100:
        raise RecordFieldError("labs has too many items")
    labs = []
    for item in value:
        if not isinstance(item, dict):
            raise RecordFieldError("each lab must be an object")
        unknown = sorted(set(item) - {"name", "value", "unit", "date"})
        if unknown:
            raise RecordFieldError("unknown lab fields: " + ", ".join(unknown))
        name = item.get("name")
        if not isinstance(name, str) or not name.strip() or len(name) > 80:
            raise RecordFieldError("lab name must be text")
        raw_value = item.get("value")
        if isinstance(raw_value, bool) or not isinstance(raw_value, (str, int, float)):
            raise RecordFieldError("lab value must be text or a number")
        text = raw_value if isinstance(raw_value, str) else str(raw_value)
        if len(text) > 200:
            raise RecordFieldError("lab value is too long")
        unit = item.get("unit", "")
        if not isinstance(unit, str) or len(unit) > 40:
            raise RecordFieldError("lab unit must be text")
        date = _optional_text(item.get("date"), "lab date", 40)
        labs.append({"name": name, "value": text, "unit": unit, "date": date})
    return labs


def _string_map(value, label: str) -> dict:
    if not isinstance(value, dict):
        raise RecordFieldError(f"{label} must be an object")
    if len(value) > 100:
        raise RecordFieldError(f"{label} has too many entries")
    out = {}
    for key, item in value.items():
        if not isinstance(key, str) or not key or len(key) > 80:
            raise RecordFieldError(f"{label} keys must be text")
        if not isinstance(item, str) or len(item) > 80:
            raise RecordFieldError(f"{label} values must be text")
        out[key] = item
    return out


def _normalize_narrative(value) -> str:
    if not isinstance(value, str):
        raise RecordFieldError("narrative must be text")
    if len(value) > 200_000:
        raise RecordFieldError("narrative is too long")
    return value


_NORMALIZERS = {
    "demographics": _normalize_demographics,
    "diagnosis": lambda value: _optional_text(value, "diagnosis", 500),
    "stage": lambda value: _optional_text(value, "stage", 40),
    "biomarkers": lambda value: _string_items(value, "biomarkers", item_limit=200, count_limit=50),
    "medications": lambda value: _string_items(value, "medications", item_limit=200, count_limit=50),
    "labs": _normalize_labs,
    "units": lambda value: _string_map(value, "units"),
    "dates": lambda value: _string_map(value, "dates"),
    "location": _normalize_location,
    "narrative": _normalize_narrative,
}