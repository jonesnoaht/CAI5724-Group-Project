"""Load fictional vignettes that are already on disk.

Structured intake is used only for keys that match PatientProfile, plus the
same facts when the vignette stores them under the structured-form names
(city, state, icd10, ecog, labs, regimen). Nothing else is filled in.
When structured_input is null, the mock intake reader is the only source.
"""

from __future__ import annotations

import json
from dataclasses import fields
from pathlib import Path

from .intake import IntakeExtractor
from .patient_schema import PatientProfile, missing_required

_PROFILE_FIELDS = {item.name for item in fields(PatientProfile)}
_STRING_FIELDS = {
    "sex",
    "location_city",
    "location_state",
    "diagnosis",
    "icd_10_cm",
    "cancer_type",
    "stage",
    "disease_status",
    "performance_status",
    "source",
}
_LIST_FIELDS = {"biomarkers", "prior_therapies", "comorbidities", "missing_fields"}
_ALIASES = {
    "city": "location_city",
    "state": "location_state",
    "icd10": "icd_10_cm",
    "icd_10": "icd_10_cm",
}
_SEX = {
    "f": "Female",
    "female": "Female",
    "m": "Male",
    "male": "Male",
    "other": "Other",
    "unknown": "Unknown",
    "prefer not to say": "Prefer not to say",
}


def list_gold_profile_choices(root) -> list[tuple[str, Path]]:
    """Return (label, path) for each authored synthetic profile already on disk."""
    directory = _gold_dir(Path(root))
    choices: list[tuple[str, Path]] = []
    for path in sorted(directory.glob("CTH-*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("synthetic") is not True:
            continue
        vignette_id = str(data.get("vignette_id") or path.stem)
        if not vignette_id.startswith("CTH-"):
            continue
        diagnosis = ""
        profile = data.get("patient_profile")
        if isinstance(profile, dict) and isinstance(profile.get("diagnosis"), str):
            diagnosis = profile["diagnosis"]
        label = vignette_id if not diagnosis else f"{vignette_id} · {diagnosis}"
        choices.append((label, path))
    return choices


def profile_from_gold_file(path) -> PatientProfile:
    """Load one authored synthetic profile. Do not read the note or fill gaps."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("synthetic") is not True:
        raise ValueError("Only synthetic authored profiles can be selected")
    stored = data.get("patient_profile")
    if not isinstance(stored, dict):
        raise ValueError("The authored profile is missing")
    profile = PatientProfile(
        age=_as_int(stored.get("age")),
        sex=_canonical_sex(stored.get("sex")),
        location_city=_as_text(stored.get("location_city")),
        location_state=_as_text(stored.get("location_state")),
        search_radius_miles=_as_int(stored.get("search_radius_miles")),
        diagnosis=_as_text(stored.get("diagnosis")),
        icd_10_cm=_as_text(stored.get("icd_10_cm")),
        cancer_type=_as_text(stored.get("cancer_type")),
        stage=_as_text(stored.get("stage")),
        disease_status=_as_text(stored.get("disease_status")),
        biomarkers=_string_list(stored.get("biomarkers")) or [],
        performance_status=_as_text(stored.get("performance_status")),
        prior_therapies=_string_list(stored.get("prior_therapies")) or [],
        comorbidities=_string_list(stored.get("comorbidities")) or [],
        key_labs=_string_dict(stored.get("key_labs") or {}),
        missing_fields=list(stored.get("missing_fields") or []),
        source="authored_vignette",
    )
    return profile


def source_record_for_gold_file(path) -> dict:
    """Return the stored note and authored record for a synthetic profile.

    This is a view of files already on disk. It does not build a PatientProfile
    and it does not fill missing intake fields.
    """
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("synthetic") is not True:
        raise ValueError("Only synthetic authored profiles have a stored record")
    vignette_id = str(data.get("vignette_id") or path.stem)
    note_path = path.parent.parent / f"{vignette_id}.json"
    notes = ""
    input_format = ""
    if note_path.is_file():
        note = json.loads(note_path.read_text(encoding="utf-8"))
        raw_notes = note.get("patient_notes") or ""
        notes = raw_notes if isinstance(raw_notes, str) else ""
        input_format = str(note.get("input_format") or "")
    full = data.get("full_profile")
    if not isinstance(full, dict):
        full = {}
    return {
        "vignette_id": vignette_id,
        "synthetic": True,
        "input_format": input_format,
        "patient_notes": notes,
        "full_profile": full,
    }


_UNIT_SUFFIXES = (
    ("_10e9_L", "10^9/L"),
    ("_mg_dL", "mg/dL"),
    ("_g_dL", "g/dL"),
    ("_mL_min", "mL/min"),
    ("_U_L", "U/L"),
    ("_pct", "%"),
    ("_ms", "ms"),
)


def editable_record_from_gold_file(path) -> dict:
    """Map one authored synthetic profile onto editable record fields.

    The JSON file is a template. This only reads it. It does not invent
    missing facts and it does not make the vignette id a login.
    """
    path = Path(path)
    profile = profile_from_gold_file(path)
    record = source_record_for_gold_file(path)
    full = record["full_profile"]
    labs, units, lab_date = _stated_labs(full, profile)
    dates = {}
    if lab_date:
        dates["labs"] = lab_date
    diagnosis = full.get("diagnosis")
    if isinstance(diagnosis, dict):
        stated = _as_text(diagnosis.get("date_dx"))
        if stated:
            dates["diagnosis"] = stated
    medications = full.get("medications")
    if not isinstance(medications, list):
        medications = []
    return {
        "demographics": {"age": profile.age, "sex": profile.sex},
        "diagnosis": profile.diagnosis,
        "stage": profile.stage,
        "biomarkers": list(profile.biomarkers or []),
        "medications": [item.strip() for item in medications if isinstance(item, str) and item.strip()],
        "labs": labs,
        "units": units,
        "dates": dates,
        "location": {"city": profile.location_city, "state": profile.location_state},
        "narrative": record["patient_notes"] or "",
    }


def _stated_labs(full: dict, profile: PatientProfile):
    source = full.get("labs") if isinstance(full.get("labs"), dict) else None
    lab_date = None
    if source is None:
        source = profile.key_labs or {}
    else:
        lab_date = _as_text(source.get("date"))
    labs = []
    units = {}
    for key, value in source.items():
        if key == "date" or value is None or isinstance(value, (dict, list, bool)):
            continue
        if not isinstance(value, (str, int, float)):
            continue
        text = value.strip() if isinstance(value, str) else str(value)
        if not text:
            continue
        name, unit = _split_lab_key(str(key))
        labs.append({"name": name, "value": text, "unit": unit, "date": lab_date})
        if unit:
            units[name] = unit
    return labs, units, lab_date


def _split_lab_key(key: str) -> tuple[str, str]:
    for suffix, unit in _UNIT_SUFFIXES:
        if key.endswith(suffix) and len(key) > len(suffix):
            return key[: -len(suffix)], unit
    return key, ""


def list_vignette_choices(root) -> list[tuple[str, Path]]:
    """Return (label, path) for each CTH vignette directly under the vignette dir."""
    directory = _vignette_dir(Path(root))
    choices: list[tuple[str, Path]] = []
    for path in sorted(directory.glob("CTH-*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        vignette_id = str(data.get("vignette_id") or path.stem)
        if not vignette_id.startswith("CTH-"):
            continue
        kind = str(data.get("input_format") or "vignette").replace("_", " ")
        choices.append((f"{vignette_id} · {kind}", path))
    return choices


def profile_from_vignette_file(path) -> PatientProfile:
    """Build a profile from one vignette file without inventing missing fields."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    structured = data.get("structured_input")
    if structured is None:
        notes = data.get("patient_notes") or ""
        return IntakeExtractor(provider="mock").extract(notes)
    if not isinstance(structured, dict):
        return _empty_structured_profile()
    return _profile_from_structured(structured)


def form_values_from_profile(profile: PatientProfile) -> dict:
    """Map a profile onto the keys the intake form already reads."""
    return {
        "age": profile.age,
        "sex": profile.sex,
        "city": profile.location_city,
        "state": profile.location_state,
        "radius": profile.search_radius_miles,
        "diagnosis": profile.diagnosis or "",
        "icd_10_cm": profile.icd_10_cm or "",
        "cancer_type": profile.cancer_type or "",
        "stage": profile.stage or "",
        "disease_status": profile.disease_status or "",
        "performance_status": profile.performance_status or "",
        "biomarkers": ", ".join(profile.biomarkers or []),
        "prior_therapies": ", ".join(profile.prior_therapies or []),
        "comorbidities": ", ".join(profile.comorbidities or []),
    }


def _gold_dir(root: Path) -> Path:
    if root.name == "gold_profiles":
        return root
    nested = root / "data" / "vignettes" / "gold_profiles"
    if nested.is_dir():
        return nested
    return root / "gold_profiles"


def _vignette_dir(root: Path) -> Path:
    if any(root.glob("CTH-*.json")):
        return root
    nested = root / "data" / "vignettes"
    if nested.is_dir():
        return nested
    return root


def _empty_structured_profile() -> PatientProfile:
    profile = PatientProfile(search_radius_miles=None, source="structured_input")
    profile.missing_fields = missing_required(profile)
    return profile


def _profile_from_structured(structured: dict) -> PatientProfile:
    exact: dict = {}
    aliases: dict = {}
    _collect(structured, exact, aliases)

    values: dict = {}
    for name in _PROFILE_FIELDS:
        if name in exact:
            values[name] = exact[name]
        elif name in aliases:
            values[name] = aliases[name]

    diagnosis = values.get("diagnosis")
    if isinstance(diagnosis, dict):
        stated = diagnosis.get("cancer_type")
        if isinstance(stated, str) and stated.strip():
            values["diagnosis"] = stated.strip()
        else:
            values.pop("diagnosis", None)
    elif not isinstance(diagnosis, str):
        values.pop("diagnosis", None)

    performance = values.get("performance_status")
    if isinstance(performance, dict):
        ecog = performance.get("ecog")
        if ecog is None or ecog == "":
            values.pop("performance_status", None)
        else:
            values["performance_status"] = str(ecog)
    elif performance is not None and not isinstance(performance, str):
        values.pop("performance_status", None)

    biomarkers = _string_list(values.get("biomarkers"))
    if biomarkers is None and isinstance(exact.get("biomarkers"), dict):
        biomarkers = _biomarker_lines(exact["biomarkers"])
    prior = _string_list(values.get("prior_therapies"))
    comorbidities = _string_list(values.get("comorbidities"))
    labs = values.get("key_labs")
    if not isinstance(labs, dict):
        labs = {}

    profile = PatientProfile(
        age=_as_int(values.get("age")),
        sex=_canonical_sex(values.get("sex")),
        location_city=_as_text(values.get("location_city")),
        location_state=_as_text(values.get("location_state")),
        search_radius_miles=_as_int(values.get("search_radius_miles")),
        diagnosis=_as_text(values.get("diagnosis")),
        icd_10_cm=_as_text(values.get("icd_10_cm")),
        cancer_type=_as_text(values.get("cancer_type")),
        stage=_as_text(values.get("stage")),
        disease_status=_as_text(values.get("disease_status")),
        biomarkers=biomarkers or [],
        performance_status=_as_text(values.get("performance_status")),
        prior_therapies=prior or [],
        comorbidities=comorbidities or [],
        key_labs=_string_dict(labs),
        source=_as_text(values.get("source")) or "structured_input",
    )
    profile.missing_fields = missing_required(profile)
    return profile


def _collect(obj, exact: dict, aliases: dict) -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key in _PROFILE_FIELDS and key not in exact:
                exact[key] = value
            elif key in _ALIASES:
                target = _ALIASES[key]
                if target not in exact and target not in aliases:
                    aliases[target] = value
            elif key == "labs" and isinstance(value, dict) and "key_labs" not in exact:
                aliases.setdefault("key_labs", value)
        for value in obj.values():
            if isinstance(value, dict):
                _collect(value, exact, aliases)
        return
    if isinstance(obj, list):
        for item in obj:
            if isinstance(item, dict):
                _collect(item, exact, aliases)


def _as_int(value):
    if isinstance(value, bool) or value is None or value == "":
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def _as_text(value):
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None


def _canonical_sex(value):
    text = _as_text(value)
    if text is None:
        return None
    return _SEX.get(text.lower(), text)


def _string_list(value):
    if not isinstance(value, list):
        return None
    if all(isinstance(item, str) for item in value):
        return [item.strip() for item in value if item.strip()]
    lines = []
    for item in value:
        if not isinstance(item, dict):
            return None
        regimen = item.get("regimen")
        if isinstance(regimen, str) and regimen.strip():
            lines.append(regimen.strip())
    return lines


def _biomarker_lines(value: dict) -> list[str]:
    lines = []
    for key, item in value.items():
        if item is None or item == "":
            continue
        lines.append(f"{key}: {item}")
    return lines


def _string_dict(value: dict) -> dict:
    out = {}
    for key, item in value.items():
        if item is None or item == "":
            continue
        out[str(key)] = item if isinstance(item, str) else str(item)
    return out
