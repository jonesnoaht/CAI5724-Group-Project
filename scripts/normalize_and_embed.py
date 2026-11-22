"""Stage 1 completion: Normalize cached trial records + pre-compute embeddings.

Reads full ClinicalTrials.gov API v2 records from
data/vignettes/trials_cache/<NCT>.json (populated by fetch_trials.py),
normalizes them into TrialRecord format, saves a dated snapshot to
.trial_snapshot/, and pre-computes sentence-transformer embeddings.

Run once after fetch_trials.py:

    python scripts/normalize_and_embed.py
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np

from src.clinicaltrials_client import TrialRecord
from src.datasets import parse_clinicaltrials_record

CACHE_DIR = Path("data/vignettes/trials_cache")
SNAPSHOT_DIR = Path(".trial_snapshot")


def normalize_cached_record(path: Path) -> TrialRecord | None:
    """Load a cached API v2 study JSON and convert to TrialRecord.

    parse_clinicaltrials_record() returns a flat dict. We map its fields onto
    the TrialRecord dataclass, handling the one name mismatch
    (brief_title -> title).
    """
    raw = json.loads(path.read_text(encoding="utf-8"))
    d = parse_clinicaltrials_record(raw)

    # Map parse_clinicaltrials_record output -> TrialRecord fields
    return TrialRecord(
        nct_id=d.get("nct_id"),
        title=d.get("brief_title") or "",
        condition=d.get("condition") or "",
        brief_summary=d.get("brief_summary") or "",
        eligibility_criteria=d.get("eligibility_criteria") or "",
        phase=d.get("phase"),
        sponsor=d.get("sponsor"),
        locations=d.get("locations") or [],
        contacts=d.get("contacts") or [],
        url=d.get("url") or f"https://clinicaltrials.gov/study/{d.get('nct_id')}",
    )


def main():
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Load all cached trial records
    cache_files = sorted(CACHE_DIR.glob("*.json"))
    if not cache_files:
        print(f"ERROR: No cached records found in {CACHE_DIR}")
        print("Run: python data/vignettes/scripts/fetch_trials.py first")
        return

    print(f"[1/4] Loading {len(cache_files)} cached trial records...")
    records = []
    for f in cache_files:
        rec = normalize_cached_record(f)
        if rec is not None:
            records.append(rec)
    print(f"    Normalized {len(records)} records to TrialRecord format.")

    # 2. Save dated snapshot (compatible with existing load_snapshot())
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    snap_path = SNAPSHOT_DIR / f"snapshot_{timestamp}.json"
    payload = [r.to_dict() for r in records]
    with open(snap_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    print(f"[2/4] Saved dated snapshot to {snap_path} ({len(records)} trials)")

    # 3. Pre-compute embeddings
    print("[3/4] Pre-computing sentence-transformer embeddings...")
    try:
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")

        texts = []
        valid_indices = []
        for i, r in enumerate(records):
            text = (r.eligibility_criteria or "") + " " + (r.brief_summary or "")
            if text.strip():
                texts.append(text)
                valid_indices.append(i)

        print(f"    Encoding {len(texts)} trial texts (eligibility + summary)...")
        embeddings = model.encode(texts, show_progress_bar=True, convert_to_numpy=True)

        emb_path = SNAPSHOT_DIR / "trial_embeddings.npy"
        np.save(emb_path, embeddings)

        index_map = {str(i): records[idx].nct_id for i, idx in enumerate(valid_indices)}
        with open(SNAPSHOT_DIR / "embedding_index.json", "w", encoding="utf-8") as fh:
            json.dump(index_map, fh, indent=2)

        print(f"    Saved embeddings to {emb_path} (shape: {embeddings.shape})")
        print(f"    Saved index map to {SNAPSHOT_DIR / 'embedding_index.json'}")
    except Exception as exc:
        print(f"    WARNING: Could not pre-compute embeddings: {exc}")
        print("    Embeddings will be computed at runtime instead.")

    # 4. Save metadata
    metadata = {
        "retrieval_date": datetime.now(timezone.utc).isoformat(),
        "source": "ClinicalTrials.gov API v2 (cached via fetch_trials.py)",
        "snapshot_file": str(snap_path),
        "total_records": len(records),
        "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
        "embedding_shape": list(embeddings.shape) if "embeddings" in dir() else None,
        "note": "Embeddings are pre-computed for ranking speed. "
                "If you change the embedding model, delete trial_embeddings.npy "
                "and re-run this script.",
    }
    meta_path = SNAPSHOT_DIR / "snapshot_metadata.json"
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(metadata, fh, indent=2)
    print(f"[4/4] Saved metadata to {meta_path}")

    print("\n✅ Stage 1 setup complete.")
    print(f"    Snapshot: {snap_path}")
    print(f"    Metadata: {meta_path}")
    print(f"    Embeddings: {SNAPSHOT_DIR / 'trial_embeddings.npy'}")


if __name__ == "__main__":
    main()