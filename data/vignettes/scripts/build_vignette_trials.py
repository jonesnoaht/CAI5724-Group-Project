"""Builds data/vignettes/vignette_trials.json for the app's "Load the vignette trials" button.

It parses the full ClinicalTrials.gov records in trials_cache/ (one per answer-key trial)
with the app's own parser, so each trial carries its eligibility text and every site with
its coordinates. The output is kept in the repo; trials_cache/ is not.

Run from the repo root, after fetch_trials.py refreshes trials_cache/:
    python data/vignettes/scripts/build_vignette_trials.py
"""
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
VIGNETTES = ROOT / "data" / "vignettes"
CACHE = VIGNETTES / "trials_cache"
OUT = VIGNETTES / "vignette_trials.json"
sys.path.insert(0, str(ROOT))

from src.clinicaltrials_client import ClinicalTrialsClient  # noqa: E402


def main() -> None:
    snapshot = json.loads((VIGNETTES / "trials_snapshot.json").read_text())
    ncts = [t["nct"] for t in snapshot["trials"]]
    missing = [n for n in ncts if not (CACHE / f"{n}.json").exists()]
    if missing:
        sys.exit(f"Missing cached records for {', '.join(missing)}. "
                 "Run python data/vignettes/scripts/fetch_trials.py first.")

    trials, dates = [], []
    for nct in ncts:
        path = CACHE / f"{nct}.json"
        record = ClinicalTrialsClient._parse_study(json.loads(path.read_text()))
        trials.append(record.to_dict())
        dates.append(datetime.fromtimestamp(path.stat().st_mtime).date().isoformat())  # local date, as in README

    sites = sum(len(t["locations"]) for t in trials)
    with_coords = sum(1 for t in trials for loc in t["locations"] if loc.get("lat") is not None)
    payload = {
        "about": "Answer-key trials for the synthetic vignettes, parsed from ClinicalTrials.gov API v2 "
                 "records by data/vignettes/scripts/build_vignette_trials.py. Site lists and statuses "
                 "change; refresh with fetch_trials.py and rebuild before each evaluation.",
        "answer_key_snapshot_date": snapshot.get("snapshot_date"),
        "records_retrieved": sorted(set(dates)),
        "trial_count": len(trials),
        "site_count": sites,
        "sites_with_coordinates": with_coords,
        "trials": trials,
    }
    OUT.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n")
    print(f"Wrote {OUT.relative_to(ROOT)}: {len(trials)} trials, {sites} sites ({with_coords} with coordinates)")


if __name__ == "__main__":
    main()
