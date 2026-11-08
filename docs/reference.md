# Reference

## PatientProfile required fields

| Field | Meaning |
| --- | --- |
| `age` | Integer age stated in the note |
| `sex` | `Female` or `Male` when the note says so |
| `diagnosis` | Cancer type the reader recognized |
| `location_city` | City stated in the note |
| `location_state` | Two-letter state stated in the note |

`missing_required` lists any of these that are still empty.

## Mock reader patterns

| Note text | Field |
| --- | --- |
| `67 y/o`, `55 year old` | `age` |
| `y/o F`, `female`, `male` | `sex` |
| `(Glasgow, MT)` or a `City:` / `State:` line | place |
| `lung`, `breast`, `colon`, `prostate` | `cancer_type` and `diagnosis` |
| `ECOG 1`, `ECOG performance score of 0` | `performance_status` |
| `EGFR` | biomarker `EGFR mutation` |

Unrecognized text stays blank.

## Conflict review

`submit_conflict_review` forwards the selected `IntakeCandidate` object to `resolve_conflict`. A retyped number is not a selection. `synthetic` must be the Boolean `True`.

## Branches

| Branch | Contents |
| --- | --- |
| `bionic/initial_frontend` | Streamlit app, vignettes, this documentation |
| `main` | Honesty kernel, plain-text intake, `resolve_conflict` |

These histories do not share a git base.
