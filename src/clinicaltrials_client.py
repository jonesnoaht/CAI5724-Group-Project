"""Client for the ClinicalTrials.gov API (v2).

Fetchs recruiting U.S. oncology trials and saves a dated snapshot so the
demo never depends on a live API call during the presentation.

All functions work in "mock" mode when no network is available, returning a
small synthetic trial list so the rest of the pipeline can be developed
locally.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

DEFAULT_API_BASE = "https://clinicaltrials.gov/api/v2/studies"
VIGNETTE_TRIALS_FILE = Path(__file__).resolve().parents[1] / "data" / "vignettes" / "vignette_trials.json"


class ExpiredPageToken(RuntimeError):
    """The saved page token cannot be continued. Start the same query over."""

    expired_page_token = True

    def __init__(self, token: str | None, body: str):
        self.token = token
        self.body = body
        super().__init__(body or "expired page token")


@dataclass
class StudiesPage:
    records: list
    next_page_token: str | None
    total_count: int | None


def is_expired_page_token(status_code: int, body: str) -> bool:
    """True only for ClinicalTrials.gov cursor failures, not every HTTP 400."""
    if status_code != 400:
        return False
    lowered = (body or "").lower()
    if "start over from the first page" in lowered or "data have probably changed" in lowered:
        return True
    return "pagetoken" in lowered and any(word in lowered for word in ("incorrect", "invalid", "expired"))


def _http_get(url: str, params: dict, timeout: int, session=None):
    if session is not None:
        return session.get(url, params=params, timeout=timeout)
    import requests

    return requests.get(url, params=params, timeout=timeout)

def recruiting_query(
    condition: str,
    lat: float | None,
    lon: float | None,
    radius_miles: int,
    page_size: int = 20,
) -> dict:
    """Parameters for a live recruiting search. This does not build a mock list."""
    params = {
        "query.cond": condition,
        "filter.overallStatus": "RECRUITING",
        "pageSize": page_size,
        "format": "json",
    }
    if lat is not None and lon is not None:
        params["filter.geo"] = f"distance({lat},{lon},{int(radius_miles)}mi)"
    return params


@dataclass
class TrialRecord:
    """A single parsed trial record."""
    nct_id: str
    title: str
    condition: str
    brief_summary: str
    eligibility_criteria: str  # raw inclusion + exclusion text
    phase: Optional[str] = None
    sponsor: Optional[str] = None
    locations: list = None  # list of {facility, city, state, country, status, lat, lon}
    contacts: list = None   # list of {name, phone, email}
    distance_miles: Optional[float] = None
    url: Optional[str] = None

    def to_dict(self) -> dict:
        d = asdict(self)
        return d


class ClinicalTrialsClient:
    """Thin wrapper around ClinicalTrials.gov API v2."""

    def __init__(
        self,
        api_base: str = DEFAULT_API_BASE,
        snapshot_dir: str = ".trial_snapshot",
        mock: bool = False,
    ):
        self.api_base = api_base
        self.snapshot_dir = Path(snapshot_dir)
        self.mock = mock
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def fetch_recruiting_oncology_trials(
        self,
        condition: str = "cancer",
        page_size: int = 100,
        save_snapshot: bool = True,
        session=None,
    ) -> list[TrialRecord]:
        """Fetch one page of recruiting oncology trials. Does not follow page tokens."""
        if self.mock:
            return self._mock_trials()

        params = {
            "query.cond": condition,
            "filter.overallStatus": "RECRUITING",
            "pageSize": page_size,
            "format": "json",
        }

        resp = _http_get(self.api_base, params, 30, session)
        resp.raise_for_status()
        data = resp.json()

        studies = data.get("studies", [])
        records = [self._parse_study(s) for s in studies]
        records = [r for r in records if r is not None]

        if save_snapshot:
            self._save_snapshot(records)

        return records

    def load_snapshot(self, filename: Optional[str] = None) -> list[TrialRecord]:
        """Load the most recent dated snapshot from disk."""
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        # Dated snapshots only (snapshot_YYYYMMDD_HHMMSS.json); skips snapshot_metadata.json
        files = sorted(self.snapshot_dir.glob("snapshot_[0-9]*.json"))
        if not files:
            return []
        target = self.snapshot_dir / filename if filename else files[-1]
        with open(target, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        return [TrialRecord(**r) for r in raw]

    @staticmethod
    def load_vignette_trials(path: Optional[str] = None) -> list[TrialRecord]:
        """Load the answer-key trials for the synthetic vignettes, with every site's
        coordinates, from data/vignettes/vignette_trials.json (kept in the repo, so it
        works without an API call or a local snapshot)."""
        target = Path(path) if path else VIGNETTE_TRIALS_FILE
        if not target.exists():
            raise FileNotFoundError(
                f"{target} is missing. Build it with: python data/vignettes/scripts/build_vignette_trials.py"
            )
        with open(target, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        return [TrialRecord(**r) for r in raw["trials"]]

    def search_recruiting(
        self,
        condition: str,
        lat: float | None = None,
        lon: float | None = None,
        radius_miles: int = 100,
        page_size: int = 20,
        session=None,
    ) -> list[TrialRecord]:
        """Query one page. A network or parse failure is raised, not replaced with mock trials."""
        if self.mock:
            raise RuntimeError("Live search was asked to use the synthetic offline list.")
        query = (condition or "").strip()
        if not query:
            raise ValueError("A diagnosis is required before a live trial search.")
        params = recruiting_query(query, lat, lon, radius_miles, page_size)
        resp = _http_get(self.api_base, params, 30, session)
        resp.raise_for_status()
        studies = resp.json().get("studies", [])
        return [record for record in (self._parse_study(study) for study in studies) if record is not None]

    def fetch_studies_page(self, params: dict, page_token: str | None = None, *, session=None, timeout: int = 60):
        """Fetch one studies page. Does not follow nextPageToken."""
        query = dict(params)
        query.setdefault("format", "json")
        query["countTotal"] = query.get("countTotal", "true")
        if page_token:
            query["pageToken"] = page_token
        else:
            query.pop("pageToken", None)
        resp = _http_get(self.api_base, query, timeout, session)
        body = getattr(resp, "text", "") or ""
        status_code = getattr(resp, "status_code", 200)
        if is_expired_page_token(status_code, body):
            raise ExpiredPageToken(page_token, body)
        resp.raise_for_status()
        payload = resp.json()
        records = [
            record
            for record in (self._parse_study(study) for study in payload.get("studies", []))
            if record is not None
        ]
        token = payload.get("nextPageToken") or None
        return StudiesPage(records=records, next_page_token=token, total_count=payload.get("totalCount"))

    def iter_recruiting_pages(
        self,
        condition: str = "cancer",
        page_size: int = 100,
    ):
        """Yield (total_count, records) for every page of recruiting studies.

        Application code must not call this. A whole-corpus download requires
        CLOSE_TO_HOME_INDEX_CORPUS=1 and still should go through the bounded
        harvest script, which checkpoints each page.
        """
        if os.environ.get("CLOSE_TO_HOME_INDEX_CORPUS") != "1":
            raise RuntimeError(
                "Application requests must not start a whole-corpus download. "
                "Set CLOSE_TO_HOME_INDEX_CORPUS=1 only for the bounded harvest script."
            )
        if self.mock:
            raise RuntimeError("A full corpus download cannot use the synthetic offline list.")
        token = None
        seen = set()
        while True:
            page = self.fetch_studies_page(
                {
                    "query.cond": condition,
                    "filter.overallStatus": "RECRUITING",
                    "pageSize": page_size,
                    "countTotal": "true",
                    "format": "json",
                },
                token,
            )
            records = [record for record in page.records if record.nct_id not in seen]
            for record in records:
                seen.add(record.nct_id)
            yield page.total_count, records
            token = page.next_page_token
            if not token:
                break

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _parse_study(study: dict) -> Optional[TrialRecord]:
        proto = study.get("protocolSection", {})
        id_mod = proto.get("identificationModule", {})
        status_mod = proto.get("statusModule", {})
        desc_mod = proto.get("descriptionModule", {})
        elig_mod = proto.get("eligibilityModule", {})
        sponsor_mod = proto.get("sponsorCollaboratorsModule", {})
        conditions_mod = proto.get("conditionsModule", {})
        design_mod = proto.get("designModule", {})
        # API v2 keeps both sites and contacts in contactsLocationsModule
        contacts_mod = proto.get("contactsLocationsModule", {})

        nct_id = id_mod.get("nctId")
        if not nct_id:
            return None

        # Locations, with the site's geoPoint so distances can be computed
        locations = []
        for loc in contacts_mod.get("locations", []):
            geo = loc.get("geoPoint") or {}
            locations.append({
                "facility": loc.get("facility"),
                "city": loc.get("city"),
                "state": loc.get("state"),
                "country": loc.get("country"),
                "status": loc.get("status"),
                "lat": geo.get("lat"),
                "lon": geo.get("lon"),
            })

        # Central (study-level) contacts
        contacts = []
        for c in contacts_mod.get("centralContacts", []):
            contacts.append({
                "name": c.get("name"),
                "phone": c.get("phone"),
                "email": c.get("email"),
            })

        return TrialRecord(
            nct_id=nct_id,
            title=id_mod.get("briefTitle", ""),
            condition="; ".join(conditions_mod.get("conditions", [])),
            brief_summary=desc_mod.get("briefSummary", ""),
            eligibility_criteria=elig_mod.get("eligibilityCriteria", ""),
            phase=", ".join(design_mod.get("phases", [])) or None,
            sponsor=sponsor_mod.get("leadSponsor", {}).get("name"),
            locations=locations,
            contacts=contacts,
            url=f"https://clinicaltrials.gov/study/{nct_id}",
        )

    def _save_snapshot(self, records: list[TrialRecord]) -> None:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        path = self.snapshot_dir / f"snapshot_{timestamp}.json"
        payload = [r.to_dict() for r in records]
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)
        print(f"[INFO] Saved trial snapshot to {path} ({len(records)} trials)")

    def _mock_trials(self) -> list[TrialRecord]:
        """Small synthetic trial list for offline development."""
        return [
            TrialRecord(
                nct_id="NCT00000001",
                title="Phase II Study of Drug A in Non-Small Cell Lung Cancer",
                condition="Non-Small Cell Lung Cancer",
                brief_summary="A study of investigational Drug A in patients with advanced NSCLC.",
                eligibility_criteria="Inclusion: Age >= 18. Histologically confirmed NSCLC. ECOG 0-1. "
                                   "Exclusion: Prior exposure to Drug A. Active brain metastases.",
                phase="Phase 2",
                sponsor="Example Sponsor",
                locations=[{"city": "Gainesville", "state": "FL", "country": "US"}],
                contacts=[{"name": "Study Coordinator", "phone": "352-555-0100", "email": "coord@example.com"}],
                url="https://clinicaltrials.gov/study/NCT00000001",
            ),
            TrialRecord(
                nct_id="NCT00000002",
                title="Immunotherapy Combo in Metastatic Colorectal Cancer",
                condition="Metastatic Colorectal Cancer",
                brief_summary="Combination immunotherapy for patients with metastatic colorectal cancer.",
                eligibility_criteria="Inclusion: Age 18-75. Confirmed colorectal adenocarcinoma. "
                                   "MSI-H or dMMR. ECOG 0-2. Exclusion: Autoimmune disease requiring steroids.",
                phase="Phase 3",
                sponsor="Example Sponsor",
                locations=[{"city": "Jacksonville", "state": "FL", "country": "US"}],
                contacts=[{"name": "Study Coordinator", "phone": "904-555-0100", "email": "coord@example.com"}],
                url="https://clinicaltrials.gov/study/NCT00000002",
            ),
            TrialRecord(
                nct_id="NCT00000003",
                title="Targeted Therapy for EGFR-Positive Lung Cancer",
                condition="Non-Small Cell Lung Cancer",
                brief_summary="EGFR inhibitor in patients with EGFR-mutated NSCLC.",
                eligibility_criteria="Inclusion: Age >= 18. EGFR mutation positive. ECOG 0-1. "
                                   "Exclusion: Prior EGFR inhibitor therapy.",
                phase="Phase 2",
                sponsor="Example Sponsor",
                locations=[{"city": "Orlando", "state": "FL", "country": "US"}],
                contacts=[{"name": "Study Coordinator", "phone": "407-555-0100", "email": "coord@example.com"}],
                url="https://clinicaltrials.gov/study/NCT00000003",
            ),
        ]


# ------------------------------------------------------------------
# Convenience function for quick CLI testing
# ------------------------------------------------------------------
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Fetch oncology trials from ClinicalTrials.gov")
    parser.add_argument("--fetch-sample", action="store_true", help="Fetch a sample (mock) snapshot")
    parser.add_argument("--mock", action="store_true", help="Force mock mode")
    args = parser.parse_args()

    client = ClinicalTrialsClient(mock=args.mock)
    trials = client.fetch_recruiting_oncology_trials(save_snapshot=True)
    print(f"\nRetrieved {len(trials)} trials:")
    for t in trials[:5]:
        print(f"  {t.nct_id} | {t.title[:60]} | {t.locations[0]['city'] if t.locations else '?'}")