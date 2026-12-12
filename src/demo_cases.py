"""Read the fixed synthetic teaching set. No patient DB, API client or uploads."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from .trial_facts import trial_fact

_DATA = Path(__file__).resolve().parents[1] / "data" / "vignettes"
CASE_IDS = tuple(f"CTH-{number:02}" for number in range(1, 16))


def load_cases():
    """Only paths on the allowlist can be read, regardless of browser input."""
    registry = json.loads((_DATA / "vignette_trials.json").read_text(encoding="utf-8"))
    trials = {row["nct_id"]: row for row in registry["trials"]}
    cases = {}
    for case_id in CASE_IDS:
        filename = case_id + ".json"
        gold = json.loads((_DATA / "gold_profiles" / filename).read_text(encoding="utf-8"))
        key = json.loads((_DATA / "answer_key" / filename).read_text(encoding="utf-8"))
        if gold.get("synthetic") is not True or gold["vignette_id"] != case_id or key["vignette_id"] != case_id:
            raise ValueError("Expected an identified, synthetic demo case.")
        if key["snapshot_date"] != registry["answer_key_snapshot_date"]:
            raise ValueError("Registry and example dates differ.")
        profile = gold["patient_profile"]
        cases[case_id] = {
            "id": case_id, "name": key["pseudonym"].split(" (")[0],
            "age": profile["age"], "diagnosis": profile["diagnosis"],
            "city": profile["location_city"], "state": profile["location_state"],
            "radius": key["search_radius_miles"], "date": key["snapshot_date"],
            "examples": {
                item["nct"]: {"key": item, "trial": trials[item["nct"]]}
                for item in sorted(key["trials"], key=lambda t: t["expected_rank"] or 999)
            },
        }
    return cases


def criterion_counts(item):
    counts = Counter(criterion["status"] for criterion in item["criteria"])
    return " · ".join(f"{counts[key]} {key.replace('_', ' ')}" for key in ("met", "not_met", "uncertain"))


def demo_answer(case, trial_id, question, via):
    """The public path can only read a fact or a fixed answer from this case."""
    example = case["examples"][trial_id]
    fact = trial_fact(question, example["trial"], case["city"], case["state"])
    text = " ".join(question.lower().split()).strip(" .?!")
    if text in {"how many criteria were checked", "what are the criterion counts"}:
        item = example["key"]
        answer = f"The example covers {len(item['criteria'])} criteria. {criterion_counts(item)}."
        sources = [f"{case['id']} · {trial_id} · Synthetic answer key"]
    elif fact and fact.answer:
        answer, sources = fact.answer, [fact.source]
    elif fact:
        answer = "The saved record does not have enough information to answer that question."
        sources = [fact.source]
    else:
        answer = ("This demo can answer questions about the phase, sponsor, study ID, "
                  "title, nearest site, or number of criteria checked.")
        sources = []
    return {"answer": answer, "sources": sources, "trial_id": trial_id, "via": via}
