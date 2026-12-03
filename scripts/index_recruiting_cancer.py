"""Harvest the recruiting-cancer query into the local store.

This script is not the matching path, and it does not embed. The saved scope
is recruiting studies whose condition query is cancer. This is not every
ClinicalTrials.gov study. Do not start a download unless
CLOSE_TO_HOME_INDEX_CORPUS=1 is set. Each invocation is bounded by --max-pages.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Harvest the recruiting-cancer query into a local SQLite store. "
            "This is not every ClinicalTrials.gov study. "
            "Harvest does not embed. "
            "Store selection: --store. "
            "Resume: --resume continues from the saved next-page token checkpoint. "
            "Bounded page limit: --max-pages (default 1) stops this invocation "
            "without marking the harvest complete. "
            "Status: --status prints harvest state and does not download."
        )
    )
    parser.add_argument(
        "--store",
        help="Select the SQLite eligibility store to read or write.",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume the saved harvest run from the next-page checkpoint. Does not start a different query.",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=1,
        help="Bounded page limit for this invocation. Default 1. This does not download an unbounded corpus.",
    )
    parser.add_argument(
        "--page-size",
        type=int,
        default=100,
        help="Studies requested per page. Bounded to 1..1000.",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Print harvest status and exit. Does not download.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    from src.eligibility_store import RECRUITING_CANCER_SCOPE, harvest_status, run_harvest

    if args.status:
        print(json.dumps(harvest_status(args.store), indent=2, default=str))
        return 0
    if os.environ.get("CLOSE_TO_HOME_INDEX_CORPUS") != "1":
        print("CORPUS_INDEX_REFUSED set CLOSE_TO_HOME_INDEX_CORPUS=1 to download", flush=True)
        return 2
    if args.max_pages < 1:
        print("max-pages must be at least 1", flush=True)
        return 2
    if not 1 <= args.page_size <= 1000:
        print("page-size must be between 1 and 1000", flush=True)
        return 2

    from src.clinicaltrials_client import ClinicalTrialsClient
    from src.navigator_client import install_pinned_dns

    install_pinned_dns()
    client = ClinicalTrialsClient(mock=False)
    scope = dict(RECRUITING_CANCER_SCOPE)
    scope["pageSize"] = args.page_size

    def fetch(token):
        return client.fetch_studies_page(scope, token)

    try:
        status = run_harvest(
            fetch,
            index_path=args.store,
            max_pages=args.max_pages,
            resume=args.resume,
        )
    except RuntimeError as exc:
        print(str(exc), flush=True)
        return 2
    print(json.dumps(status, indent=2, default=str), flush=True)
    if status.get("state") == "complete":
        print("HARVEST_COMPLETE", status.get("scope_label"), flush=True)
        return 0
    print("HARVEST_PAUSED", status.get("state"), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
