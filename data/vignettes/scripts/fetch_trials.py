"""Refresh the trial records behind the vignette answer keys.

Pulls each NCT ID in data/vignettes/trials_snapshot.json from the public ClinicalTrials.gov
API v2, saves the full record to data/vignettes/trials_cache/<NCT>.json, and reports any
change in overall status or number of recruiting US sites since the snapshot.
Run this before an evaluation: trials close, sites change, criteria get amended.

    python data/vignettes/scripts/fetch_trials.py
"""
import json
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # data/vignettes
SNAP = json.loads((ROOT / "trials_snapshot.json").read_text())
CACHE = ROOT / "trials_cache"
CACHE.mkdir(parents=True, exist_ok=True)
API = "https://clinicaltrials.gov/api/v2/studies/{}"


def fetch(nct):
    req = urllib.request.Request(API.format(nct), headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


changes = []
for t in SNAP["trials"]:
    nct = t["nct"]
    try:
        study = fetch(nct)
    except Exception as e:  # network or API error
        print(f"{nct}: fetch failed ({e})")
        continue
    (CACHE / f"{nct}.json").write_text(json.dumps(study, indent=2))
    p = study["protocolSection"]
    status = p["statusModule"]["overallStatus"]
    us = [l for l in p.get("contactsLocationsModule", {}).get("locations", []) if l.get("country") == "United States"]
    us_rec = sum(1 for l in us if l.get("status") in (None, "RECRUITING"))
    if status != "RECRUITING" or us_rec != t["us_sites_recruiting"]:
        changes.append(f"{nct}: status {status}; US recruiting sites {t['us_sites_recruiting']} -> {us_rec}")
    time.sleep(0.3)

print(f"Snapshot date: {SNAP['snapshot_date']}. Fetched {len(SNAP['trials'])} records into {CACHE}.")
print("\n".join(changes) if changes else "No status or site-count changes since the snapshot.")
if changes:
    print("Re-check the affected answer keys before using them as ground truth.")
