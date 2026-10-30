#!/usr/bin/env bash
# Test a feature branch, then fast-forward main and push.
# Refuses a failing suite, a dirty main checkout, and an unrelated history.
# GitHub branch protection is unavailable on this private repository, so this
# script is the gate that keeps a red branch off main.
set -euo pipefail

if [[ $# -ne 1 || -z ${1:-} ]]; then
  echo "usage: scripts/merge-to-main.sh <branch>" >&2
  exit 2
fi

BRANCH=$1
REPO=$(git rev-parse --show-toplevel)
LAND=${CLOSE_TO_HOME_MAIN_CHECKOUT:-$REPO}
WT=$(mktemp -d /home/noahtjones/.hermes/worktrees/merge-gate-XXXXXX)

cleanup() {
  git -C "$REPO" worktree remove --force "$WT" >/dev/null 2>&1 || true
  rm -rf "$WT"
}
trap cleanup EXIT

git -C "$REPO" fetch origin
git -C "$REPO" rev-parse --verify "$BRANCH" >/dev/null
if ! git -C "$REPO" merge-base "$BRANCH" main >/dev/null 2>&1; then
  echo "refuse: $BRANCH does not share history with main" >&2
  exit 2
fi
if [[ $(git -C "$REPO" rev-list --count "$BRANCH"..main) -ne 0 ]]; then
  echo "refuse: $BRANCH is behind main; rebase onto main and test again" >&2
  exit 2
fi
if [[ -n $(git -C "$LAND" status --porcelain=v1) ]]; then
  echo "refuse: landing checkout is dirty: $LAND" >&2
  git -C "$LAND" status --porcelain=v1 >&2
  exit 2
fi

git -C "$REPO" worktree add --detach "$WT" "$BRANCH"
cd "$WT"
uv sync --locked
uv run --locked pytest -q

git -C "$LAND" merge --ff-only "$BRANCH"
git -C "$LAND" push origin main
echo "landed $(git -C "$LAND" rev-parse HEAD) on origin/main"
