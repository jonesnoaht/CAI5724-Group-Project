# Reference

## PatientProfile required fields

| Field | Meaning |
| --- | --- |
| `age` | Integer age when the source states it |
| `sex` | `Female` or `Male` when the source states the patient's sex |
| `diagnosis` | Diagnosis text from a stated phrase, or from an authored profile |
| `location_city` | City stated by the source |
| `location_state` | Two-letter state stated by the source |

`missing_required` lists any of these that are still empty.

## Two ways a profile reaches the form

**Select a loaded vignette profile** loads `data/vignettes/gold_profiles/CTH-01.json` through `CTH-15.json`. Those files are authored synthetic profiles. The control does not read the note, and it does not fill a field the file left empty.

**Auto-fill intake form from note** uses the mock keyword reader. It does not call a model. A procedure name, a lab name, an unknown primary, or an incidental word is not a diagnosis. A relative's sex is not the patient's sex.

| Note text | Field |
| --- | --- |
| `67 y/o`, `67-year-old`, `Age: 67 years` | `age` |
| `y/o F`, `67-year-old female`, a `Sex:` line | patient's `sex` |
| `(Glasgow, MT)`, `Lives in Glasgow, MT`, a `City:` / `State:` line | place |
| `lung cancer`, `breast cancer`, `colon cancer`, `prostate cancer` | `cancer_type` and `diagnosis` |
| `ECOG 1` | `performance_status` |
| `EGFR` | biomarker `EGFR mutation` |

Unrecognized text stays blank. The empty form does not prefill age, sex, city, state, diagnosis, or notes.

## Conflict review

`submit_conflict_review` forwards the selected `IntakeCandidate` object to `resolve_conflict`. A retyped number is not a selection. `synthetic` must be the Boolean `True`.

`format_conflict_review_audit_export` writes the last accepted synthetic review as UTF-8 text. It is a session artifact, not a clinical record.

`reset_conflict_review_session` removes only that last accepted review. The original conflicting candidates stay.

## Branches

| Branch | Contents |
| --- | --- |
| `bionic/initial_frontend` | Streamlit app, vignettes, this documentation |
| `main` | Honesty kernel, plain-text intake, `resolve_conflict` |

These histories do not share a git base.
