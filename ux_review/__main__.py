"""Run the Close to Home user-flow review.

    python -m ux_review
    python -m ux_review --fail-on block
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from ux_review.review import review_tree, to_json, write_reports


def _sha(root: Path) -> str:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return completed.stdout.strip() or "unknown"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Review the Close to Home user flow.")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--fail-on", choices=("block", "none"), default="block")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    review = review_tree(root)
    payload = to_json(review)
    payload["git_sha"] = _sha(root)
    json_path, md_path = write_reports(review, root / "ux_review" / "reports")
    # write_reports serializes the review without git_sha; rewrite JSON with it.
    json_path.write_text(
        __import__("json").dumps(payload, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"git {payload['git_sha']}")
    print(f"gate {'fail' if review.gate_failed else 'pass'}  blocks={payload['block_count']}  findings={payload['finding_count']}")
    print(f"report {md_path}")
    for step in review.steps:
        print(f"  {step['status']:5}  {step['title']}")
    if args.fail_on == "block" and review.gate_failed:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
