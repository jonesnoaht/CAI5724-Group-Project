# Close to Home — Synthetic Patient Vignettes

Fifteen fictional oncology patients (CTH-01 to CTH-15) for testing the prototype, plus the original `example_vignette.json`. Each vignette has three parts:

1. **Input** — `CTH-XX.json`. Same top-level keys as `example_vignette.json` (`vignette_id`, `patient_notes`, `expected_match`, `expected_not_match`, `notes`), plus `input_format`, `structured_input`, and a pointer to the answer key. Formats are mixed on purpose:
   - Clinician narrative in `patient_notes` (CTH-01, 05, 07, 09, 11, 13) — tests intake extraction
   - Structured intake form in `structured_input` (CTH-02, 04, 08, 12, 15)
   - First-person patient description in `patient_notes` (CTH-03, 06, 10, 14) — tests the patient-facing and voice paths
2. **Gold profile** — `gold_profiles/CTH-XX.json`. `patient_profile` uses the field names in `src/patient_schema.PatientProfile` (loads with `PatientProfile(**...)`) so intake output can be compared field by field; `full_profile` keeps every detail. Missing information is listed in `missing_fields`, never filled in.
3. **Answer key** — `answer_key/CTH-XX.json`. 2–4 real recruiting trials per patient, each with criterion-level labels (met / not_met / uncertain), the expected overall verdict and rank, the nearest recruiting US site, and whether it falls inside the patient's travel radius.

`Close_to_Home_Vignettes.xlsx` summarizes everything and doubles as the scoring sheet: enter the app's status for each criterion in the yellow column on the **Criteria** tab and the **Scoring** tab computes accuracy, false exclusions, and uncertainty recall.

## Coverage

| ID | Situation | Location | Format | Main thing it tests |
|---|---|---|---|---|
| CTH-01 | EGFR NSCLC, C797S after osimertinib | Glasgow, MT | Narrative | Resistance-mutation matching; PPI washout |
| CTH-02 | KRAS G12C NSCLC after sotorasib | Albuquerque, NM | Structured | Cohort-level eligibility; first-line keyword trap |
| CTH-03 | HR+ breast, ESR1 Y537S | Greenwood, MS | Patient voice | Lay-language extraction; VTE exception clause |
| CTH-04 | Recurrent TNBC, PD-L1 CPS 4 | Bronx, NY | Structured | Urban contrast (sites 10–12 mi away) |
| CTH-05 | MSS colorectal, 3rd line | Fresno, CA | Narrative | CrCl 55 vs ≥60 cutoff; proteinuria follow-up |
| CTH-06 | New metastatic pancreatic, KRAS G12D | Hazard, KY | Patient voice | 6-week enrollment window; travel limit |
| CTH-07 | mCRPC after Lu-PSMA | Spencer, IA | Narrative | Rural patient with two matches in radius |
| CTH-08 | Myeloma after teclistamab | Bangor, ME | Structured | Alternative measurable-disease definitions |
| CTH-09 | DLBCL, residual disease day +30 post CAR-T | Houston, TX | Narrative | Date arithmetic for washouts |
| CTH-10 | Platinum-resistant ovarian | Boise, ID | Patient voice | Untested required biomarker (cyclin E1) |
| CTH-11 | Recurrent glioblastoma, sparse records | Fargo, ND | Narrative | Missing-data stress test |
| CTH-12 | BRAF melanoma, brain mets | Charleston, WV | Structured | Values exactly at thresholds |
| CTH-13 | HCC, Child-Pugh B8, post atezo/bev | Bethel, AK | Narrative | **No match → expanded access** |
| CTH-14 | Oropharyngeal SCC, HPV unknown | Lake Charles, LA | Patient voice | Missing biomarkers testable at screening |
| CTH-15 | FGFR2 cholangiocarcinoma, ECOG 2 | Flagstaff, AZ | Structured | **No match → expanded access**; rollover-only EA trap |

Totals: 15 vignettes, 33 patient–trial pairs, 284 labeled criteria. In CTH-13 and CTH-15, `expected_match` is empty on purpose; the answer key's `expected_no_match_behavior` describes what the app should do instead.

## Important caveats

- **All patients are fictional.** Pseudonyms only. No real patient data was used.
- **Trial snapshot date: 2026-10-28.** Statuses, sites, and criteria change. Run `fetch_trials.py` before each evaluation; it caches full records in `trials_cache/` (git-ignored) and flags anything that changed.
- **Labels are drafts until a clinician confirms them.** They were written from public ClinicalTrials.gov criteria, which often say "other protocol-defined criteria may apply." Record adjudication in the spreadsheet's Clinician-confirmed and Reviewer columns.
- **Labels reflect only what the input says.** If the input is silent about a lab or test, the correct answer is *uncertain*.
- **The keys are not exhaustive.** A trial the app finds that isn't in the key should be reviewed, not counted wrong.
- **Distances are straight-line miles** to the nearest US site listed as recruiting; driving distance is longer.

## Scripts (run from the repo root)

```bash
python data/vignettes/build/build.py                                    # regenerate everything from build/*.py
python data/vignettes/scripts/fetch_trials.py                           # refresh trial records, report changes
python data/vignettes/scripts/build_vignette_trials.py                  # rebuild vignette_trials.json (the app's "Load the vignette trials")
python data/vignettes/scripts/score_trial_ranking.py app_results.json   # recall@k, ineligible trials surfaced
```

`score_trial_ranking.py` expects `{"CTH-01": {"ranked_ncts": [...], "expanded_access_suggested": false}, ...}`. To change a vignette, edit `build/vignette_data_part*.py` and rerun `build.py` rather than hand-editing the generated JSON.

## Scoring Intake Extraction (`intake_scoring.json`)

The gold profiles hold each patient's full clinical picture, including values the input never states (for example ECOG in the patient-voice notes, or an ICD-10 code where the note gives only the diagnosis). Intake Extraction should record only what the input states, so `intake_scoring.json` sits on top of the gold profiles for intake scoring:

- `not_stated`: fields the input does not state. Leaving them blank is correct; filling them is scored as *added unstated*.
- `expected`: replaces a gold value for intake scoring only (for example, conditions the input states but the gold profile left out).
- `also_accept`: other acceptable answers for a field.

It was reviewed against each input text on 2026-11-20, and `build.py` does not overwrite it. Score a live run with `python scripts/live_intake_check.py --model NAME --all`, or re-score a saved run with `--rescore live_runs/<folder>`.

## Data provenance (for the Final Report)

Synthetic vignettes authored for this project with AI assistance (Claude) on 2026-10-28; trial records from the public ClinicalTrials.gov API v2 (U.S. National Library of Medicine), retrieved the same day. No PHI, no EHR data, no proprietary data.
