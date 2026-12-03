"""Embed stored studies that have no current statement vectors.

This does not download ClinicalTrials.gov and does not start a harvest.
Stops when Navigator reports a spent budget. Does not call the catalog complete.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Embed stored recruiting-cancer studies that have no current statement vectors. "
            "This does not download ClinicalTrials.gov and does not start a whole-corpus download. "
            "Store selection: --store. "
            "Resume: --resume continues the remaining unembedded studies. "
            "Bounded batch limit: --max-batches (default 1) and --batch-size. "
            "Status: --status prints embed progress and does not embed or download."
        )
    )
    parser.add_argument("--store", help="Select the SQLite eligibility store.")
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume embedding studies that are stored but not yet embedded.",
    )
    parser.add_argument(
        "--max-batches",
        type=int,
        default=1,
        help="Bounded batch limit for this invocation. Default 1.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=25,
        help="Studies per batch. Combined with --max-batches, this bounds the invocation.",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Print embed status and exit. Does not download.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    from src.eligibility_store import corpus_status, studies_missing_embeddings

    path = args.store
    missing = studies_missing_embeddings(path)
    if args.status:
        status = corpus_status(path)
        status["missing"] = len(missing)
        status["store"] = str(path or "")
        print(json.dumps(status, indent=2, default=str))
        return 0
    if args.max_batches < 1 or args.batch_size < 1:
        print("batch limits must be at least 1", flush=True)
        return 2

    from src.eligibility_store import index_trials, load_corpus_trial
    from src.navigator_client import install_pinned_dns

    install_pinned_dns()
    limit = args.max_batches * args.batch_size
    print(f"missing={len(missing)} bounded={limit}", flush=True)
    done = 0
    for nct_id in missing[:limit]:
        trial = load_corpus_trial(nct_id, path)
        if trial is None:
            continue
        try:
            index_trials([trial], index_path=path)
        except (OSError, RuntimeError) as exc:
            message = str(exc)
            print(f"trial_embed_failed {nct_id} {message}", flush=True)
            if "budget_exceeded" in message or "Budget has been exceeded" in message:
                print("EMBED_STOPPED budget", corpus_status(path), flush=True)
                return 3
            continue
        done += 1
        if done % 25 == 0:
            print(f"embedded_this_run={done}", corpus_status(path), flush=True)
    print("EMBED_PASS", corpus_status(path), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
