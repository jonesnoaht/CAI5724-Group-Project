"""Download every recruiting cancer study and add it to the local statement index.

This script is not the matching path. Matching keeps a diagnosis and an open
U.S. site inside the radius before it ranks statements. Do not start this
download unless CLOSE_TO_HOME_INDEX_CORPUS=1 is set.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.clinicaltrials_client import ClinicalTrialsClient
from src.eligibility_store import corpus_status, index_trials, indexed_nct_ids, save_corpus_trials
from src.navigator_client import install_pinned_dns


def main() -> int:
    if os.environ.get("CLOSE_TO_HOME_INDEX_CORPUS") != "1":
        print("CORPUS_INDEX_REFUSED set CLOSE_TO_HOME_INDEX_CORPUS=1 to download", flush=True)
        return 2
    install_pinned_dns()
    client = ClinicalTrialsClient(mock=False)
    already = indexed_nct_ids()
    stored = 0
    for total, page in client.iter_recruiting_pages("cancer", page_size=100):
        save_corpus_trials(page, total)
        fresh = [trial for trial in page if trial.nct_id not in already]
        for trial in fresh:
            try:
                index_trials([trial])
                already.add(trial.nct_id)
            except (OSError, RuntimeError) as exc:
                message = str(exc)
                print(f"trial_embed_failed {trial.nct_id} {message}", flush=True)
                if "budget_exceeded" in message or "Budget has been exceeded" in message:
                    print("EMBED_STOPPED budget", corpus_status(), flush=True)
                    return 3
        stored += len(page)
        status = corpus_status()
        print(
            f"page_records={len(page)} stored_this_run={stored} "
            f"corpus_trials={status['trials']} statements={status['statements']} "
            f"embedded_trials={status.get('embedded_trials')} "
            f"expected={status['expected_total']}",
            flush=True,
        )
    status = corpus_status()
    embedded = int(status.get("embedded_trials") or 0)
    if status["trials"] and embedded < status["trials"]:
        print("CORPUS_RECORDS_COMPLETE embeddings_incomplete", status, flush=True)
        return 4
    print("CORPUS_COMPLETE", status, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
