"""Embed recruiting studies that are stored but have no current statement vectors.

Stops when Navigator reports a spent budget. Does not call the catalog complete.
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.eligibility_store import (
    INDEX_PATH,
    SPLITTER_VERSION,
    corpus_status,
    index_trials,
    load_corpus_trial,
    scope_stored_trials,
)
from src.geo import city_coords
from src.loaded_profiles import list_gold_profile_choices, profile_from_gold_file
from src.navigator_client import install_pinned_dns


def missing_ids() -> list[str]:
    with sqlite3.connect(INDEX_PATH) as conn:
        rows = conn.execute(
            """
            SELECT c.nct_id
            FROM corpus_trials c
            WHERE NOT EXISTS (
                SELECT 1 FROM trial_split_version v
                WHERE v.nct_id = c.nct_id AND v.splitter_version = ?
            )
            ORDER BY c.nct_id
            """,
            (SPLITTER_VERSION,),
        ).fetchall()
    return [row[0] for row in rows]


def priority_ids(missing: set[str]) -> list[str]:
    """Course profiles first: a title or condition that names the saved diagnosis."""
    if not missing:
        return []
    with sqlite3.connect(INDEX_PATH) as conn:
        rows = conn.execute(
            """
            SELECT nct_id FROM corpus_trials
            WHERE nct_id IN ({})
              AND (
                lower(condition) LIKE '%non-small cell%'
                OR lower(condition) LIKE '%nsclc%'
                OR lower(title) LIKE '%non-small cell%'
                OR lower(title) LIKE '%nsclc%'
                OR lower(condition) LIKE '%lung adenocarcinoma%'
                OR lower(title) LIKE '%lung adenocarcinoma%'
              )
            """.format(",".join("?" for _ in missing)),
            tuple(missing),
        ).fetchall()
    return [row[0] for row in rows]


def main() -> int:
    install_pinned_dns()
    missing = missing_ids()
    first = priority_ids(set(missing))
    rest = [nct_id for nct_id in missing if nct_id not in set(first)]
    order = first + rest
    print(f"missing={len(missing)} priority={len(first)}", flush=True)
    done = 0
    for nct_id in order:
        trial = load_corpus_trial(nct_id)
        if trial is None:
            continue
        try:
            index_trials([trial])
        except (OSError, RuntimeError) as exc:
            message = str(exc)
            print(f"trial_embed_failed {nct_id} {message}", flush=True)
            if "budget_exceeded" in message:
                print("EMBED_STOPPED budget", corpus_status(), flush=True)
                return 3
            continue
        done += 1
        if done % 25 == 0:
            print(f"embedded_this_run={done}", corpus_status(), flush=True)
    print("EMBED_PASS", corpus_status(), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
