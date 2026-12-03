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
