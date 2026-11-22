"""Evaluation script for the Close to Home project.

Evaluates the Intake Extraction and Trial Ranking modules against the
TrialGPT matching benchmark (183 synthetic oncology patient cases with
75,000+ expert eligibility labels).

Usage:
    python notebooks/evaluate_trialgpt.py \
        --cases data/trialgpt_cases.json \
        --trials .trial_snapshot/snapshot_latest.json \
        --output results/evaluation_metrics.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.datasets import load_trialgpt_cases, load_trial_snapshot
from src.intake import IntakeExtractor
from src.ranking import TrialRanker
from src.clinicaltrials_client import ClinicalTrialsClient


def extract_patient_profile(case: dict, extractor: IntakeExtractor) -> tuple:
    """Run intake extraction on a TrialGPT case and return the profile."""
    patient_text = case.get("patient_text", case.get("notes", ""))
    profile = extractor.extract(patient_text, radius_miles=100)
    return profile


def rank_trials(profile, trials, ranker: TrialRanker, top_k: int = 10):
    """Run trial ranking and return the ranked results."""
    return ranker.rank(profile, trials, top_k=top_k)


def compute_criterion_accuracy(ranked: list, case: dict) -> dict:
    """Compare ranked trial criteria against expert labels from the case.

    Returns precision, recall, and F1 for criterion-level classification.
    """
    expert_labels = case.get("expert_labels", {})  # {criterion_text: "eligible"/"excluded"/"not_relevant"}
    
    if not expert_labels:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0, "n_compared": 0}

    matched = 0
    total_expert = len(expert_labels)
    total_predicted = 0
    correct = 0

    for rt in ranked:
        for cf in rt.criteria:
            total_predicted += 1
            # Find matching expert criterion
            crit_text = cf.criterion_text.lower()
            for expert_text, expert_label in expert_labels.items():
                if expert_text.lower() in crit_text or crit_text in expert_text.lower():
                    total_expert = max(total_expert, 1)  # ensure at least 1
                    predicted = "eligible" if cf.status == "met" else "excluded"
                    if predicted == expert_label:
                        correct += 1
                    matched += 1
                    break

    precision = correct / total_predicted if total_predicted > 0 else 0.0
    recall = correct / total_expert if total_expert > 0 else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

    return {
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "n_compared": matched,
    }


def evaluate(cases_path: str, trials_path: str, output_path: str = None):
    """Run full evaluation against TrialGPT benchmark."""
    print("Loading TrialGPT cases...")
    cases = load_trialgpt_cases(cases_path)
    print(f"Loaded {len(cases)} cases.")

    print("Loading trial snapshot...")
    client = ClinicalTrialsClient(mock=True)
    trials = client.fetch_recruiting_oncology_trials(save_snapshot=False)
    # If we have a saved snapshot, use it instead
    try:
        from src.datasets import load_trial_snapshot
        trials = load_trial_snapshot(trials_path)
        # Convert back to TrialRecord objects
        from src.clinicaltrials_client import TrialRecord
        trials = [TrialRecord(**t) for t in trials]
    except Exception as e:
        print(f"Using mock trials ({len(trials)} trials): {e}")

    print(f"Loaded {len(trials)} trials.")

    extractor = IntakeExtractor(provider="mock")
    ranker = TrialRanker(llm_provider="mock")

    results = []
    for i, case in enumerate(cases):
        print(f"Processing case {i+1}/{len(cases)}: {case.get('case_id', case.get('nct_id', 'unknown'))}")
        
        profile = extract_patient_profile(case, extractor)
        ranked = rank_trials(profile, trials, ranker, top_k=5)
        metrics = compute_criterion_accuracy(ranked, case)

        results.append({
            "case_id": case.get("case_id", case.get("nct_id", f"case_{i}")),
            "n_trials_ranked": len(ranked),
            "top_trial_nct": ranked[0].trial.nct_id if ranked else None,
            "top_trial_score": round(ranked[0].score, 3) if ranked else 0.0,
            "criterion_metrics": metrics,
        })

    # Aggregate metrics
    precisions = [r["criterion_metrics"]["precision"] for r in results if r["criterion_metrics"]["n_compared"] > 0]
    recalls = [r["criterion_metrics"]["recall"] for r in results if r["criterion_metrics"]["n_compared"] > 0]
    f1s = [r["criterion_metrics"]["f1"] for r in results if r["criterion_metrics"]["n_compared"] > 0]

    summary = {
        "n_cases": len(results),
        "n_with_expert_labels": len(precisions),
        "mean_precision": round(sum(precisions) / len(precisions), 3) if precisions else 0.0,
        "mean_recall": round(sum(recalls) / len(recalls), 3) if recalls else 0.0,
        "mean_f1": round(sum(f1s) / len(f1s), 3) if f1s else 0.0,
        "results": results,
    }

    print("\n=== Evaluation Summary ===")
    print(f"Cases evaluated: {summary['n_cases']}")
    print(f"Cases with expert labels: {summary['n_with_expert_labels']}")
    print(f"Mean precision: {summary['mean_precision']}")
    print(f"Mean recall: {summary['mean_recall']}")
    print(f"Mean F1: {summary['mean_f1']}")

    if output_path:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as fh:
            json.dump(summary, fh, indent=2)
        print(f"\nResults saved to {output_path}")

    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate Close to Home against TrialGPT benchmark")
    parser.add_argument("--cases", required=True, help="Path to TrialGPT cases JSON")
    parser.add_argument("--trials", required=True, help="Path to trial snapshot JSON")
    parser.add_argument("--output", default="results/evaluation_metrics.json", help="Output path for metrics")
    args = parser.parse_args()

    evaluate(args.cases, args.trials, args.output)