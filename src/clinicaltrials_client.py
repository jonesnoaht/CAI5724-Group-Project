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

import requests

DEFAULT_API_BASE = "https://clinicaltrials.gov/api/v2/studies"

# Default query: recruiting U.S. oncology trials
DEFAULT_PARAMS = {
    "query.term": "cancer",
    "filter.overallStatus": "RECRUITING",
    "filter.locationCountry": "US",
    "pageSize": 100,
    "format": "json",
}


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
    locations: list = None  # list of {city, state, country}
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
    ) -> list[TrialRecord]:
        """Fetch recruiting oncology trials. Returns a list of TrialRecord."""
        if self.mock:
            return self._mock_trials()

        params = {
            "query.term": condition,
            "filter.overallStatus": "RECRUITING",
            "filter.locationCountry": "US",
            "pageSize": page_size,
            "format": "json",
        }

        try:
            resp = requests.get(self.api_base, params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:  # network or parse failure → fall back to mock
            print(f"[WARNING] Live API failed ({exc}); using mock trials.")
            return self._mock_trials()

        studies = data.get("studies", [])
        records = [self._parse_study(s) for s in studies]
        records = [r for r in records if r is not None]

        if save_snapshot:
            self._save_snapshot(records)

        return records

    def load_snapshot(self, filename: Optional[str] = None) -> list[TrialRecord]:
        """Load the most recent dated snapshot from disk."""
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        files = sorted(self.snapshot_dir.glob("snapshot_*.json"))
        if not files:
            return []
        target = self.snapshot_dir / filename if filename else files[-1]
        with open(target, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        return [TrialRecord(**r) for r in raw]

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _parse_study(self, study: dict) -> Optional[TrialRecord]:
        proto = study.get("protocolSection", {})
        id_mod = proto.get("identificationModule", {})
        status_mod = proto.get("statusModule", {})
        desc_mod = proto.get("descriptionModule", {})
        elig_mod = proto.get("eligibilityModule", {})
        sponsor_mod = proto.get("sponsorCollaboratorsModule", {})
        locations_mod = proto.get("locationsModule", {})
        contacts_mod = proto.get("contactsLocationsModule", {})

        nct_id = id_mod.get("nctId")
        if not nct_id:
            return None

        # Locations
        locations = []
        for loc in locations_mod.get("locations", []):
            locations.append({
                "city": loc.get("city"),
                "state": loc.get("state"),
                "country": loc.get("country"),
            })

        # Contacts
        contacts = []
        for c in contacts_mod.get("contacts", []):
            contacts.append({
                "name": c.get("name"),
                "phone": c.get("phone"),
                "email": c.get("email"),
            })

        return TrialRecord(
            nct_id=nct_id,
            title=id_mod.get("briefTitle", ""),
            condition=status_mod.get("conditions", [""])[0] if status_mod.get("conditions") else "",
            brief_summary=desc_mod.get("briefSummary", ""),
            eligibility_criteria=elig_mod.get("eligibilityCriteria", ""),
            phase=status_mod.get("phase"),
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