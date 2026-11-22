"""Geography helpers: state codes, patient city coordinates, nearest trial site.

Trial site coordinates come from ClinicalTrials.gov (each location's geoPoint,
kept by clinicaltrials_client). Patient coordinates come from CITY_COORDS below,
because the app has no geocoder; add a city here to support a new patient town.
Distances are straight-line (great-circle) miles, not driving distance.
"""

from __future__ import annotations

import math
from typing import Optional

US_STATE_CODES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "district of columbia": "DC",
    "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID", "illinois": "IL",
    "indiana": "IN", "iowa": "IA", "kansas": "KS", "kentucky": "KY", "louisiana": "LA",
    "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
    "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
    "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR",
    "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC", "south dakota": "SD",
    "tennessee": "TN", "texas": "TX", "utah": "UT", "vermont": "VT", "virginia": "VA",
    "washington": "WA", "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
    "puerto rico": "PR",
}
_VALID_CODES = set(US_STATE_CODES.values())


def normalize_state(state: Optional[str]) -> Optional[str]:
    """'Mississippi', 'mississippi', 'MS', 'ms' -> 'MS'. Unknown text is returned unchanged."""
    if state is None:
        return None
    s = str(state).strip().rstrip(".")
    if not s:
        return None
    if s.upper() in _VALID_CODES:
        return s.upper()
    return US_STATE_CODES.get(s.lower(), s)


# Patient towns (city, state code) -> (lat, lon). City-center coordinates.
CITY_COORDS = {
    # Florida and Southeast demo cities
    ("Gainesville", "FL"): (29.6516, -82.3248),
    ("Jacksonville", "FL"): (30.3322, -81.6557),
    ("Orlando", "FL"): (28.5383, -81.3792),
    ("Miami", "FL"): (25.7617, -80.1918),
    ("Tampa", "FL"): (27.9506, -82.4572),
    ("Tallahassee", "FL"): (30.4383, -84.2807),
    ("Fort Lauderdale", "FL"): (26.1224, -80.1373),
    ("West Palm Beach", "FL"): (26.6823, -80.0544),
    ("Atlanta", "GA"): (33.7490, -84.3880),
    ("Birmingham", "AL"): (33.5207, -86.8025),
    ("New Orleans", "LA"): (29.9511, -90.0715),
    # Synthetic vignette patients (CTH-01 to CTH-15)
    ("Glasgow", "MT"): (48.1969, -106.6367),
    ("Albuquerque", "NM"): (35.0844, -106.6504),
    ("Greenwood", "MS"): (33.5162, -90.1795),
    ("Bronx", "NY"): (40.8448, -73.8648),
    ("Fresno", "CA"): (36.7378, -119.7871),
    ("Hazard", "KY"): (37.2495, -83.1932),
    ("Spencer", "IA"): (43.1414, -95.1444),
    ("Bangor", "ME"): (44.8016, -68.7712),
    ("Houston", "TX"): (29.7604, -95.3698),
    ("Boise", "ID"): (43.6150, -116.2023),
    ("Fargo", "ND"): (46.8772, -96.7898),
    ("Charleston", "WV"): (38.3498, -81.6326),
    ("Bethel", "AK"): (60.7922, -161.7558),
    ("Lake Charles", "LA"): (30.2266, -93.2174),
    ("Flagstaff", "AZ"): (35.1983, -111.6513),
}
_CITY_INDEX = {(c.lower(), s): v for (c, s), v in CITY_COORDS.items()}

# A site counts only if it is enrolling now: status RECRUITING, or no status
# listed (matching how the vignette answer keys were built). Not-yet-recruiting
# and invitation-only sites are skipped, as are "Data Collection Only" sites.
OPEN_SITE_STATUSES = {None, "", "RECRUITING"}
US_COUNTRY_NAMES = {"united states", "us", "usa", "united states of america"}


def city_coords(city: Optional[str], state: Optional[str]) -> Optional[tuple[float, float]]:
    """Coordinates for a (city, state) pair, or None if the town isn't in the table."""
    if not city or not state:
        return None
    return _CITY_INDEX.get((str(city).strip().lower(), normalize_state(state)))


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 3958.8
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def site_coords(loc: dict) -> Optional[tuple[float, float]]:
    """A trial site's coordinates: its ClinicalTrials.gov geoPoint, else the city table."""
    lat, lon = loc.get("lat"), loc.get("lon")
    if lat is not None and lon is not None:
        return float(lat), float(lon)
    return city_coords(loc.get("city"), loc.get("state"))


def is_open_us_site(loc: dict) -> bool:
    country = (loc.get("country") or "").strip().lower()
    status = loc.get("status")
    status = status.upper() if isinstance(status, str) else status
    data_only = "data collection only" in (loc.get("facility") or "").lower()
    return country in US_COUNTRY_NAMES and status in OPEN_SITE_STATUSES and not data_only


def nearest_site(locations: list, plat: float, plon: float) -> tuple[Optional[float], Optional[dict], Optional[tuple]]:
    """Nearest open U.S. site: (miles, location dict, (lat, lon)), or (None, None, None)."""
    best = (None, None, None)
    for loc in locations or []:
        if not is_open_us_site(loc):
            continue
        coords = site_coords(loc)
        if coords is None:
            continue
        d = haversine_miles(plat, plon, *coords)
        if best[0] is None or d < best[0]:
            best = (d, loc, coords)
    return best
