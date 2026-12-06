# Reference

## Page radio

| Label | What it shows |
| --- | --- |
| **Patient workspace** | Signed-in profile, labeled fields, **Records**, **Conflict review** |
| **Matching** | Search radius, **Find matching trials**, one kept study, **Discuss selected trials** |
| **About & Safety** | Course description, the four modules, and the team list |

## Matching inputs

| Field | Control | Required to match |
| --- | --- | --- |
| Age | text | yes |
| Sex | `Female`, `Male`, `Other`, `Prefer not to say`, or a value already stored | yes |
| Diagnosis | text | yes |
| City | text | yes |
| State | text | yes |

`missing_required` lists any of these that are still empty. Search radius is a control on **Matching**. It is a search setting.

## Search radius

| Item | Value |
| --- | --- |
| Control | **Search radius (miles)** |
| Default | 100 |
| Range | 10 to 3000, step 10 |
| Authored seed | `search_radius_miles` from the loaded file when that integer is inside the range |

## Find matching trials

When the local store has eligibility statements, **Find matching trials** keeps studies whose title or condition lists the saved diagnosis and that have an open U.S. site inside the radius. Similarity orders that set. The store is a local SQLite file.

When the store has no statements, the same button calls ClinicalTrials.gov with the diagnosis, recruiting status, and a geo filter, then indexes the statements from that page.

A pan-tumor label such as Solid Tumors is a different diagnosis from the saved one. Non-small cell text matches a non-small cell or lung adenocarcinoma profile. Small cell text stays with small-cell titles.

## One kept study

The keep button on a card replaces the selection with that one study. **Discuss selected trials** and **Start Listening** use that study. **Get answer** sends the question to the configured provider for that study only.

## Selected-trial readings

These sit under the decision trace and the evidence key for the one kept study.

| Reading | What it shows |
| --- | --- |
| Similarity margin | Selected similarity minus the next displayed card, in similarity units. Unavailable when no following card exists. |
| Allowlisted preview | Diagnosis already used in matching, and the saved NCT id. The allowlist is those two fields. |
| Criterion counts | Separate `met`, `not_met`, and `uncertain` counts, plus any unexpected status name. |
| Site comparison | Unrounded miles and the radius from this search, when that search stored them. |
| Review budget | Uncertain flags minus the nonnegative **Provider review budget**. Flags stay visible. |
| Session review note | Criterion identity and intended follow-up for this profile and trial, kept in the session. |
| Criterion badge | Status plus the first 60 characters, with the complete saved wording in the expansion. |

**Search readings** uses the same search summary. The distance distribution is one nearest open U.S. site per in-scope study. The fingerprint is the SHA-256 already bound to that run. A later file is not hashed and then labeled as the file that produced an earlier result.

## Evaluation notebook

`notebooks/evaluation.ipynb` keeps the earlier steps and adds one section for each offline check in `src/eval_checks/`. A check with a missing authored reference returns `gap`. A zero denominator returns `undefined`. Concepts 21 and 31 compare supplied vectors with cosine arithmetic. The notebook cells that would embed the store stay present and unexecuted.

## Sidebar

| Control | Effect |
| --- | --- |
| **Clear run** | Drops the session profile, notes, and transcripts. A downloaded file stays on disk. |
| **Use synthetic offline trials** | The next **Load / refresh trial snapshot** uses the offline list. |
| **Load / refresh trial snapshot** | Loads recruiting oncology trials into the session. |
| **Load the vignette trials** | Loads the saved vignette trial file. |

## Conflict status strings

| Status | When |
| --- | --- |
| No record imported | No note is stored for this profile |
| Review pending | A note is stored and has not been scanned |
| No detected conflicts | The scan found no disagreeing age or creatinine mentions |
| Conflicts detected | The scan found at least one disagreeing group |
