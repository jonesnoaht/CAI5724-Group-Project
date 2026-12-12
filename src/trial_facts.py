"""Exact, read-only answers from a single registry snapshot. No network calls."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .geo import city_coords, nearest_site


@dataclass(frozen=True)
class TrialFact:
    answer: str
    source: str


# Only complete, single-intent questions are eligible for a local answer.
# A compound question must not silently lose its second part.
_TRIAL = r"(?:(?:this|the) (?:clinical )?(?:trial|study))"
_INTENTS = {
    "phase": rf"phase|what phase is (?:it|{_TRIAL})(?: in)?|what is the phase(?: of {_TRIAL})?",
    "sponsor": rf"sponsor|who (?:sponsors|is sponsoring) (?:it|{_TRIAL})|who is the sponsor(?: of {_TRIAL})?",
    "id": rf"(?:what is )?(?:(?:the|this) )?(?:trial|study|nct|nct trial) (?:id|identifier|number|identification number)(?: (?:of|for) {_TRIAL})?",
    "title": rf"title|what is (?:the (?:trial |study )?(?:title|name)(?: of {_TRIAL})?|{_TRIAL} called)",
    "site": r"(?:(?:how far away|how far|where|what) is )?(?:(?:the|my) )?(?:closest|nearest) (?:(?:trial|study|recruiting) )?site(?: to me)?",
}


def trial_fact(question: str, trial: dict, city=None, state=None) -> TrialFact | None:
    """Return None for free-form questions. Missing fields never produce a guess."""
    text = question.casefold().replace("’", "'").replace("what's", "what is").replace("who's", "who is")
    text = " ".join(text.split()).strip(" .?!").replace("n c t", "nct")
    field = next((key for key, pattern in _INTENTS.items() if re.fullmatch(pattern, text)), None)
    if not field:
        return None
    nct = trial["nct_id"]
    if field == "id":
        return TrialFact(f"The study ID is {nct}.", f"{nct} · ClinicalTrials.gov identifier")
    if field == "site":
        coords = city_coords(city, state)
        if coords:
            miles, site, _ = nearest_site(trial.get("locations") or [], *coords)
            if site:
                name = ", ".join(site[k] for k in ("facility", "city", "state") if site.get(k))
                if name:
                    return TrialFact(
                        f"The nearest listed U.S. site is {name}, about {miles:.0f} miles "
                        f"in a straight line from {city}, {state}. Confirm availability with the site.",
                        f"{nct} · Site locations and city-center distance from {city}, {state}",
                    )
        return TrialFact("", f"{nct} · Nearest site unavailable for this location")
    value = str(trial.get(field) or "").strip()
    source = f"{nct} · {field.title()} · {value or 'Not listed'}"
    if not value:
        return TrialFact("", source)
    if field == "phase":
        value = re.sub(r"\bPHASE(\d)", r"Phase \1", value)
        phases = value.replace(", ", " and ")
        return TrialFact(f"The study lists {phases}.", source)
    if field == "title":
        return TrialFact(value, source)
    return TrialFact(f"The listed sponsor is {value}.", source)
