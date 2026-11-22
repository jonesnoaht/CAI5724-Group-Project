#!/usr/bin/env python3
"""Live Intake Extraction check for Close to Home.

Run it yourself in macOS Terminal from the project folder (not through a coding agent):

    cd ~/Coding/CAI5724_Close-to-Home_Project
    source .venv/bin/activate
    python scripts/live_intake_check.py                       # preflight + list the models your key can use
    python scripts/live_intake_check.py --model NAME          # one-vignette smoke test (CTH-01)
    python scripts/live_intake_check.py --model NAME --all    # all 15 vignettes, scored against gold profiles
    python scripts/live_intake_check.py --rescore live_runs/intake-YYYYMMDD-HHMMSS
                                                              # re-score a saved run; no model call

Why this script instead of IntakeExtractor.extract():
  extract() catches every error and quietly returns the mock reader's output, so a
  "successful" run can be 100% mock. This script calls the real model path directly,
  never falls back, and checks that every saved profile says source == "llm".

Scoring uses gold_profiles/ plus data/vignettes/intake_scoring.json, which records
what each input text actually states. Categories:
  matched         same value as the answer key (wording differences are normalized)
  wrong           both filled, different values
  missed          the text states it, the model left it blank
  correct_blank   the text does not state it and the model left it blank
  added_unstated  the text does not state it but the model filled it in anyway
  invented        the answer key has nothing for this field but the model filled it

Key and base URL are read from the environment first (CLOSE_TO_HOME_LLM_KEY,
CLOSE_TO_HOME_LLM_BASE_URL), then from .streamlit/secrets.toml. The key is never printed.
Results go to live_runs/ (local only; don't commit that folder).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

VIGNETTES = ROOT / "data" / "vignettes"
SCALAR_FIELDS = ["age", "sex", "location_city", "location_state", "cancer_type",
                 "stage", "performance_status", "icd_10_cm"]
LIST_FIELDS = ["biomarkers", "prior_therapies", "comorbidities"]
CATEGORIES = ["matched", "wrong", "missed", "correct_blank", "added_unstated", "invented"]

CANCER_TYPE_SYNONYMS = {
    "pancreas": "pancreatic", "pancreatic cancer": "pancreatic", "pancreatic adenocarcinoma": "pancreatic",
    "ovary": "ovarian", "ovarian cancer": "ovarian",
    "cholangiocarcinoma": "biliary", "intrahepatic cholangiocarcinoma": "biliary", "bile duct": "biliary",
    "biliary tract": "biliary", "gallbladder": "biliary",
    "hepatocellular": "liver", "hepatocellular carcinoma": "liver", "hcc": "liver",
    "glioblastoma": "brain", "gbm": "brain", "glioma": "brain", "brain tumor": "brain",
    "myeloma": "multiple myeloma",
    "dlbcl": "lymphoma", "diffuse large b-cell lymphoma": "lymphoma", "non-hodgkin lymphoma": "lymphoma",
    "nsclc": "lung", "non-small cell lung cancer": "lung", "lung cancer": "lung",
    "colon": "colorectal", "rectal": "colorectal", "colon cancer": "colorectal", "colorectal cancer": "colorectal",
    "breast cancer": "breast", "prostate cancer": "prostate",
    "head and neck cancer": "head and neck", "hnscc": "head and neck", "oropharyngeal": "head and neck",
}
ROMAN = {"1": "i", "2": "ii", "3": "iii", "4": "iv"}


def fail(msg: str, fix: str | None = None) -> None:
    print(f"\n  FAIL  {msg}")
    if fix:
        print(f"  FIX   {fix}")
    sys.exit(1)


def ok(msg: str) -> None:
    print(f"  ok    {msg}")


# ---------------------------------------------------------------------------
# Settings and preflight (live runs only)
# ---------------------------------------------------------------------------
def load_settings() -> tuple[str | None, str | None, str]:
    key = os.environ.get("CLOSE_TO_HOME_LLM_KEY")
    url = os.environ.get("CLOSE_TO_HOME_LLM_BASE_URL")
    where = "environment variables"
    secrets = ROOT / ".streamlit" / "secrets.toml"
    if (not key or not url) and secrets.exists():
        import tomllib
        try:
            data = tomllib.loads(secrets.read_text())
        except tomllib.TOMLDecodeError as exc:
            fail(f".streamlit/secrets.toml is not valid TOML ({exc})",
                 'each line must look like  NAME = "value"  with straight double quotes around the value')
        key = key or data.get("CLOSE_TO_HOME_LLM_KEY")
        url = url or data.get("CLOSE_TO_HOME_LLM_BASE_URL")
        where = ".streamlit/secrets.toml"
    return key, url, where


def preflight(model: str | None):
    print("Preflight")
    print(f"  python {sys.version.split()[0]} at {sys.executable}")
    if sys.prefix == sys.base_prefix:
        fail("not running inside a virtual environment",
             "run `source .venv/bin/activate` in this folder first")
    ok("virtual environment is active")

    try:
        import openai  # noqa: F401
        from openai import OpenAI
    except ImportError:
        fail("the `openai` package is not installed in this venv",
             "run `pip install -r requirements.txt`")
    ok(f"openai package {openai.__version__}")

    key, url, where = load_settings()
    if not key:
        fail("no API key found", "set CLOSE_TO_HOME_LLM_KEY in .streamlit/secrets.toml or the environment")
    if not url:
        fail("no base URL found", "set CLOSE_TO_HOME_LLM_BASE_URL in .streamlit/secrets.toml or the environment")
    ok(f"key ({len(key)} chars) and base URL read from {where}")
    ok(f"base URL: {url}")

    client = OpenAI(api_key=key, base_url=url, timeout=60, max_retries=1)
    try:
        ids = sorted(m.id for m in client.models.list())
    except Exception as exc:  # noqa: BLE001
        fail(f"could not list models at {url}: {type(exc).__name__}: {exc}",
             "check the URL ends in /v1, that the key is valid, and that you're online (VPN if UF requires it)")
    ok(f"server answered; {len(ids)} models available to this key")

    if not model:
        print("\nModels you can pass with --model:")
        for i in ids:
            print(f"  {i}")
        print("\nPreflight passed. Re-run with --model NAME to call the model.")
        sys.exit(0)
    if model not in ids:
        fail(f"model '{model}' is not on this server",
             "pick an exact name from the list printed when you run without --model")
    ok(f"model '{model}' is available")
    return key, url


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------
def load_scoring() -> dict:
    path = VIGNETTES / "intake_scoring.json"
    return json.loads(path.read_text())["vignettes"] if path.exists() else {}


def expected_profile(vid: str, rules: dict) -> dict:
    gold = json.loads((VIGNETTES / "gold_profiles" / f"{vid}.json").read_text())["patient_profile"]
    gold.update(rules.get("expected", {}))
    return gold


def norm(field: str, value):
    if value in (None, "", [], {}):
        return None
    s = str(value).strip().lower()
    if field == "location_state":
        from src.geo import normalize_state
        return normalize_state(s).lower()
    if field == "stage":
        s = re.sub(r"\(.*?\)", " ", s)
        s = re.sub(r"\b(stage|at diagnosis|at dx|de novo|iss)\b", " ", s)
        s = " ".join(s.split())
        m = re.fullmatch(r"([1-4])([a-d]?)", s)
        if m:
            s = ROMAN[m.group(1)] + m.group(2)
    if field == "performance_status":
        digits = [c for c in s if c.isdigit()]
        s = digits[0] if digits else s
    if field == "cancer_type":
        s = CANCER_TYPE_SYNONYMS.get(s, s)
    if field == "icd_10_cm":
        s = s.upper().replace(" ", "").lower()
    return s or None


def score(pred: dict, vid: str, scoring: dict) -> dict:
    rules = scoring.get(vid, {})
    gold = expected_profile(vid, rules)
    not_stated = set(rules.get("not_stated", []))
    accept = rules.get("also_accept", {})
    out = {k: [] for k in CATEGORIES}
    for f in SCALAR_FIELDS + LIST_FIELDS:
        p_raw = pred.get(f)
        p = norm(f, p_raw) if f in SCALAR_FIELDS else (p_raw or None)
        if f in not_stated:
            if p is None:
                out["correct_blank"].append(f)
            else:
                out["added_unstated"].append(f"{f}: model {p_raw!r}, text never states it")
            continue
        g_raw = gold.get(f)
        g = norm(f, g_raw) if f in SCALAR_FIELDS else (g_raw or None)
        ok_alts = {norm(f, a) for a in accept.get(f, [])} if f in SCALAR_FIELDS else set()
        if f in SCALAR_FIELDS and p is not None and p in ok_alts:
            out["matched"].append(f)
        elif g is None and p is None:
            if f in rules.get("expected", {}):
                out["correct_blank"].append(f)
        elif g is None:
            out["invented"].append(f"{f}: model {p_raw!r}, answer key empty")
        elif p is None:
            out["missed"].append(f)
        elif f in LIST_FIELDS or p == g:
            out["matched"].append(f)        # lists: present on both sides; content checked by hand
        else:
            out["wrong"].append(f"{f}: got {p_raw!r}, key {g_raw!r}")
    return out


def print_score_line(vid: str, s: dict, extra: str = "") -> None:
    counts = ", ".join(f"{k.replace('_', ' ')} {len(s[k])}" for k in CATEGORIES)
    print(f"  {vid}  {extra}{counts}")
    for k in ("wrong", "missed", "added_unstated", "invented"):
        for item in s[k]:
            print(f"          {k.replace('_', ' ')}: {item}")


def print_totals(totals: dict, errors: int = 0) -> None:
    print("\nTotals: " + ", ".join(f"{k.replace('_', ' ')} {totals[k]}" for k in CATEGORIES) + f", errors {errors}")
    scored = totals["matched"] + totals["wrong"] + totals["missed"] + totals["correct_blank"] \
        + totals["added_unstated"] + totals["invented"]
    right = totals["matched"] + totals["correct_blank"]
    if scored:
        print(f"Correct (matched + correct blanks): {right} of {scored} field checks ({100 * right / scored:.0f}%)")


# ---------------------------------------------------------------------------
# Live run and rescore
# ---------------------------------------------------------------------------
def vignette_text(v: dict) -> str:
    if v.get("patient_notes"):
        return v["patient_notes"]
    return json.dumps(v.get("structured_input") or {}, indent=2)


def run(model: str, key: str, url: str, run_all: bool) -> None:
    from src.intake import IntakeExtractor

    scoring = load_scoring()
    ids = [f"CTH-{i:02d}" for i in range(1, 16)] if run_all else ["CTH-01"]
    ex = IntakeExtractor(provider="openai", model=model)
    ex.api_key, ex.base_url = key, url

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = ROOT / "live_runs" / f"intake-{stamp}"
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"\nRunning {len(ids)} vignette(s) against {model}")
    errors, totals, guard_count = 0, {k: 0 for k in CATEGORIES}, 0
    for vid in ids:
        v = json.loads((VIGNETTES / f"{vid}.json").read_text())
        radius = expected_profile(vid, {}).get("search_radius_miles") or 100
        t0 = time.time()
        try:
            profile = ex._llm_extract(vignette_text(v), radius)   # real model path, no mock fallback
        except Exception as exc:  # noqa: BLE001
            errors += 1
            hint = ""
            if "response_format" in str(exc):
                hint = "  (this model rejects response_format=json_object; try another model)"
            print(f"  {vid}  ERROR  {type(exc).__name__}: {str(exc)[:200]}{hint}")
            (out_dir / f"{vid}.error.txt").write_text(f"{type(exc).__name__}: {exc}\n")
            if not run_all:
                fail("smoke test did not get a usable answer from the model")
            continue
        pred = profile.to_dict()
        if pred.get("source") != "llm":
            fail(f"{vid} came back with source={pred.get('source')!r}; that is not a live model answer")
        guards = list(getattr(ex, "last_guard_notes", []))
        guard_count += len(guards)
        s = score(pred, vid, scoring)
        for k in totals:
            totals[k] += len(s[k])
        secs = round(time.time() - t0, 1)
        (out_dir / f"{vid}.json").write_text(json.dumps({"model": model, "base_url": url, "seconds": secs,
                                                         "profile": pred, "guards": guards, "score": s}, indent=2))
        print_score_line(vid, s, f"live {secs:4.1f}s  ")
        for g in guards:
            print(f"          safeguard: {g}")
        if run_all:
            time.sleep(1)   # stay under the server's rate limit

    print_totals(totals, errors)
    if guard_count:
        print(f"Safeguards changed {guard_count} value(s) the model filled in without support in the text (listed above).")
    print(f"Saved to {out_dir.relative_to(ROOT)}/")
    if errors:
        sys.exit(1)
    print("Clean live run: every profile came from the model (source = llm).")


def rescore(folder: str) -> None:
    run_dir = (ROOT / folder) if not Path(folder).is_absolute() else Path(folder)
    files = sorted(run_dir.glob("CTH-*.json"))
    if not files:
        fail(f"no CTH-*.json results in {run_dir}")
    scoring = load_scoring()
    totals = {k: 0 for k in CATEGORIES}
    per = {}
    model = None
    print(f"Re-scoring {len(files)} saved results in {run_dir.name}/ with the current answer key (no model call)")
    for f in files:
        r = json.loads(f.read_text())
        model = r.get("model", model)
        vid = f.stem
        s = score(r["profile"], vid, scoring)
        per[vid] = s
        for k in totals:
            totals[k] += len(s[k])
        print_score_line(vid, s)
    print(f"\nModel in that run: {model}")
    print_totals(totals)
    out = run_dir / f"rescore-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    out.write_text(json.dumps({"model": model, "totals": totals, "per_vignette": per}, indent=2))
    print(f"Saved to {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", help="exact model name on your server (run without it to see the list)")
    ap.add_argument("--all", action="store_true", help="run all 15 vignettes instead of CTH-01 only")
    ap.add_argument("--rescore", metavar="FOLDER", help="re-score a saved run folder without calling the model")
    args = ap.parse_args()
    os.chdir(ROOT)
    if args.rescore:
        rescore(args.rescore)
        return
    key, url = preflight(args.model)
    run(args.model, key, url, args.all)


if __name__ == "__main__":
    main()
