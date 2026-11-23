"""Map tested plain-text mentions onto an existing profile.

Only a single non-conflicting age mention may fill an empty age.
A conflicting age mention clears age. The parser does not supply sex,
place, diagnosis, biomarkers, or prior therapies, so those stay untouched.
A medication mention is not a prior therapy.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

from .close_to_home.core import Source, extract_plain_text

from .patient_schema import PatientProfile

_SOURCE = Source(
    "session-note",
    "v1",
    "2026-11-22",
    "2026-11-22",
    "Synthetic session note",
)


def conflict_groups_from_text(text: str) -> tuple[tuple, ...]:
    """Return conflicting mention groups from a synthetic note. Empty if none."""
    if not isinstance(text, str) or not text.strip():
        return ()
    items = extract_plain_text(text, _SOURCE, synthetic=True)
    groups = []
    for field in ("age_years", "creatinine"):
        group = tuple(
            item for item in items if item.field == field and item.fact.conflict
        )
        if len(group) >= 2:
            groups.append(group)
    return tuple(groups)


def apply_plain_text_mentions(profile: PatientProfile, text: str) -> PatientProfile:
    """Return a copy with parser mentions applied. Never invent absent facts."""
    if not isinstance(text, str) or not text.strip():
        return profile
    items = extract_plain_text(text, _SOURCE, synthetic=True)
    ages = [item for item in items if item.field == "age_years"]
    creatinines = [item for item in items if item.field == "creatinine"]
    age = profile.age
    if ages and (len({item.fact.value for item in ages}) > 1 or any(item.fact.conflict for item in ages)):
        age = None
    elif len(ages) == 1 and age in (None, ""):
        value = ages[0].fact.value
        if isinstance(value, Decimal) and value == int(value) and 0 <= int(value) <= 120:
            age = int(value)
    labs = dict(profile.key_labs or {})
    if (
        len(creatinines) == 1
        and not creatinines[0].fact.conflict
        and "creatinine_mg_dL" not in labs
    ):
        labs["creatinine_mg_dL"] = str(creatinines[0].fact.value)
    return replace(profile, age=age, key_labs=labs)
