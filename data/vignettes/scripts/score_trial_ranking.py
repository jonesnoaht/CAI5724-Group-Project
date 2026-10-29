"""Trial-level scoring of the app's ranked output against the vignette answer keys.

Input: a JSON file mapping each vignette ID to what the app returned, e.g.

    {
      "CTH-01": {"ranked_ncts": ["NCT06567015", "NCT05785741"], "expanded_access_suggested": false},
      "CTH-13": {"ranked_ncts": [], "expanded_access_suggested": true}
    }

    python data/vignettes/scripts/score_trial_ranking.py app_results.json [--k 3]

Reports, per vignette and overall:
  - recall@k of trials the key marks likely/possibly eligible
  - trials surfaced that the key marks not eligible / not available in the US
  - for the two no-match cases, whether the app offered an expanded access pathway
Criterion-level agreement is scored in the spreadsheet (Criteria and Scoring sheets).
Trials the app returns that are not in the key are listed for clinician review, not counted as errors.
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # data/vignettes
POSITIVE = ("likely", "possibly", "eligible_monotherapy")
NEGATIVE = ("not_eligible", "not_available")

ap = argparse.ArgumentParser()
ap.add_argument("results")
ap.add_argument("--k", type=int, default=3)
args = ap.parse_args()
results = json.loads(Path(args.results).read_text())

tot_pos = tot_hit = tot_bad = 0
for key_file in sorted((ROOT / "answer_key").glob("CTH-*.json")):
    key = json.loads(key_file.read_text())
    vid = key["vignette_id"]
    if vid not in results:
        print(f"{vid}: no app output")
        continue
    ranked = results[vid].get("ranked_ncts", [])
    topk = ranked[: args.k]
    pos = {t["nct"] for t in key["trials"] if t["expected_overall"].startswith(POSITIVE)}
    neg = {t["nct"] for t in key["trials"] if t["expected_overall"].startswith(NEGATIVE)}
    known = pos | neg
    hit = len(pos & set(topk))
    bad = sorted(neg & set(ranked))
    unknown = [n for n in ranked if n not in known]
    tot_pos += len(pos)
    tot_hit += hit
    tot_bad += len(bad)
    line = f"{vid}: recall@{args.k} {hit}/{len(pos)}" if pos else f"{vid}: no eligible trials in key"
    if bad:
        line += f" | surfaced ineligible: {', '.join(bad)}"
    if unknown:
        line += f" | not in key (review): {', '.join(unknown)}"
    if "expected_no_match_behavior" in key:
        ea = results[vid].get("expanded_access_suggested")
        line += f" | expanded access offered: {ea}"
    print(line)

if tot_pos:
    print(f"\nOverall recall@{args.k}: {tot_hit}/{tot_pos} = {tot_hit / tot_pos:.1%}")
print(f"Ineligible trials surfaced as matches: {tot_bad}")
