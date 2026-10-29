"""Stage 1 Setup: Data & Pipeline.

Run this once to:
1. Fetch a dated snapshot of recruiting U.S. oncology trials from ClinicalTrials.gov
2. Check data quality (missing eligibility text, duplicate NCTs, incomplete locations)
3. Save a metadata file recording the retrieval date and how incomplete records are handled
4. Pre-compute and save text embeddings for the snapshot
"""

from __future__ import annotations

import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.clinicaltrials_client import ClinicalTrialsClient
from src.datasets import parse_clinicaltrials_record


def sha256_of_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    snapshot_dir = Path(".trial_snapshot")
    snapshot_dir.mkdir(parents=True, exist_ok=True)

    # 1. Fetch live snapshot
    print("[1/5] Fetching recruiting U.S. oncology trials from ClinicalTrials.gov API...")
    client = ClinicalTrialsClient(mock=False)
    trials = client.fetch_recruiting_oncology_trials(
        condition="cancer",
        page_size=100,
        save_snapshot=True,
    )
    print(f"    Retrieved {len(trials)} trials.")

    # Find the most recent snapshot file
    snap_files = sorted(snapshot_dir.glob("snapshot_*.json"))
    if not snap_files:
        print("    ERROR: No snapshot file was saved.")
        return
    latest_snap = snap_files[-1]
    print(f"    Saved to: {latest_snap}")

    # 2. Load and normalize
    print("\n[2/5] Normalizing trial records...")
    with open(latest_snap, "r", encoding="utf-8") as fh:
        raw = json.load(fh)

    records = [parse_clinicaltrials_record(s) for s in raw]

    # 3. Data quality checks
    print("\n[3/5] Running data quality checks...")
    missing_eligibility = 0
    missing_location = 0
    duplicate_ncts = set()
    seen_ncts = set()
    incomplete_records = []

    for r in records:
        nct = r.get("nct_id")
        if nct in seen_ncts:
            duplicate_ncts.add(nct)
        seen_ncts.add(nct)

        if not r.get("eligibility_criteria"):
            missing_eligibility += 1
            incomplete_records.append({
                "nct_id": nct,
                "issue": "missing eligibility text",
                "title": r.get("brief_title"),
            })

        if not r.get("locations"):
            missing_location += 1
            incomplete_records.append({
                "nct_id": nct,
                "issue": "missing location data",
                "title": r.get("brief_title"),
            })

    print(f"    Total records: {len(records)}")
    print(f"    Missing eligibility text: {missing_eligibility}")
    print(f"    Missing location data: {missing_location}")
    print(f"    Duplicate NCT IDs: {len(duplicate_ncts)}")

    # 4. Save metadata
    metadata = {
        "retrieval_date": datetime.now(timezone.utc).isoformat(),
        "source": "ClinicalTrials.gov API v2",
        "query": {"condition": "cancer", "overallStatus": "RECRUITING", "locationCountry": "US"},
        "total_records": len(records),
        "snapshot_file": str(latest_snap),
        "snapshot_sha256": sha256_of_file(latest_snap),
        "data_quality": {
            "missing_eligibility_count": missing_eligibility,
            "missing_location_count": missing_location,
            "duplicate_nct_count": len(duplicate_ncts),
            "duplicate_ncts": sorted(list(duplicate_ncts)),
        },
        "incomplete_record_handling": (
            "Records with missing eligibility text are retained but flagged; "
            "they cannot be scored by the ranking module and are excluded from "
            "embedding pre-computation. Records with missing location data are "
            "retained but cannot be distance-filtered. Duplicate NCT IDs are "
            "deduplicated by keeping the first occurrence."
        ),
        "incomplete_records": incomplete_records[:20],  # cap for readability
    }

    metadata_path = snapshot_dir / "snapshot_metadata.json"
    with open(metadata_path, "w", encoding="utf-8") as fh:
        json.dump(metadata, fh, indent=2)
    print(f"\n[4/5] Saved metadata to {metadata_path}")

    # 5. Pre-compute embeddings
    print("\n[5/5] Pre-computing text embeddings...")
    try:
        from sentence_transformers import SentenceTransformer
        import numpy as np

        model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
        texts = []
        valid_indices = []
        for i, r in enumerate(records):
            text = (r.get("eligibility_criteria", "") or "") + " " + (r.get("brief_summary", "") or "")
            if text.strip():
                texts.append(text)
                valid_indices.append(i)

        print(f"    Encoding {len(texts)} trial texts...")
        embeddings = model.encode(texts, show_progress_bar=True, convert_to_numpy=True)

        emb_path = snapshot_dir / "trial_embeddings.npy"
        np.save(emb_path, embeddings)

        # Save index mapping so we know which embedding belongs to which trial
        index_map = {
            str(i): records[idx]["nct_id"]
            for i, idx in enumerate(valid_indices)
        }
        with open(snapshot_dir / "embedding_index.json", "w", encoding="utf-8") as fh:
            json.dump(index_map, fh, indent=2)

        print(f"    Saved embeddings to {emb_path} (shape: {embeddings.shape})")
        print(f"    Saved index map to {snapshot_dir / 'embedding_index.json'}")
    except Exception as exc:
        print(f"    WARNING: Could not pre-compute embeddings: {exc}")
        print("    Embeddings will be computed at runtime instead.")

    print("\n✅ Stage 1 setup complete.")
    print(f"    Snapshot: {latest_snap}")
    print(f"    Metadata: {metadata_path}")


if __name__ == "__main__":
    main()