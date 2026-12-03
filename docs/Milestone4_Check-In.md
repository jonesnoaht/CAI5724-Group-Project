# Project Check-In: Close to Home

Source of the questions: Cameron G. Wilson, `cam.g.wilson@ufl.edu`, subject `CAI5724: Milestone 4 Meeting`, 2026-10-26 7:02 PM ET, UF Outlook Inbox. The word checklist is not in that message. These are the ten Milestone Questions in that message.

This file replaces `docs/Milestone4_Check-In.pdf` for submission. That PDF still says December 2 and names commits and a Streamlit app that are not in this checkout.

The visit shell on branch `cth/visit` is in this worktree. Class app: `https://nixos-1.tail3ccf11.ts.net:8443/`. Class docs: `https://nixos-1.tail3ccf11.ts.net/`. Those addresses are the tailnet routes. This worktree is not the process those routes were serving when this note was revised.

Verified checkout after integration: `https://github.com/jonesnoaht/CAI5724-Group-Project`, branch `main`. The Streamlit app, vignettes, and review UI were copied from `bionic/initial_frontend` and `salvage/ux-flow-review`. Those histories do not share a root with `main`, so they were not merged as one history. `src/close_to_home/core.py` stayed the longer kernel from `main`. Command: `uv run pytest -q`. Result: 137 passed, 14 subtests passed.

## 1. What is your in-class presentation date?

December 9, 2026.

Benjamin Shickel, `shickelb@ufl.edu`, wrote on 2026-11-20 that the presentation has officially been moved to December 9. That message does not state a clock time. The earlier December 2 slot was 5:15–5:30 PM in the previous check-in. That clock time is not carried forward.

## 2. How confident are you that your project will be completed on time?

Low for the full prototype in the October 9 roadmap. Moderate for the honesty kernel that is actually in this repository.

The roadmap's interface-and-demo stage was targeted for November 20, and the final demo and written report were targeted for December 2. Those dates have passed for the full prototype. The presentation move to December 9 adds one week. It does not replace the missing trial snapshot, benchmark evaluation, language-model connection, or public page.

What is done, and tested, is the numeric honesty kernel, plain-text intake, and conflict resolution.

## 3. Overall, where does your AI system stand today? What is working? What isn't?

Working, in this checkout:

- Intake of a synthetic plain-text chart extracts only supported fields. Empty, historical, negated, and instruction lines do not fill a field. A medication mention stays a mention.
- A clinician confirmation returns a new fact and keeps the original. Voice and other non-clinicians cannot confirm.
- Conflicting values keep every span and stay uncertain. A resolution keeps the original evidence and the new fact.
- A failed numeric cutoff stays not met. A missing field stays uncertain. Similarity leaves each finding visible. Patient-facing operations require a keep. An absent expanded-access list produces no suggestion.
- The visit page has patient and provider logins. A patient sees only that patient's saved profile. A provider sees the saved profiles. There is no role selector that grants provider. Authored record details are labeled editable fields.
- Find matching trials reads the saved store. The page lists stored studies in pages and opens an NCT lookup without a corpus download.
- After one trial is kept, a typed question and a spoken question use the same answer path. Browser speech recognition fills the question. Browser speech synthesis speaks the answer and the page shows that text and its sources.
- The package test rejects external I/O and an answer generator. These tests use synthetic fixtures only.

Partial, in this checkout:

- A ClinicalTrials.gov client is in `src/clinicaltrials_client.py`. The visit page does not start a full corpus download. A fresh download was not run for this check-in.
- No TrialGPT or mCODE files, and no reported precision, recall, or F1.
- Prose criteria, the curator explanation store, and the named public dictionaries are partial.
- FHIR, C-CDA, pill-bottle photos, visual page retrieval, and a full visit export are partial.
- The class app address is `https://nixos-1.tail3ccf11.ts.net:8443/`. The class docs address is `https://nixos-1.tail3ccf11.ts.net/`. This worktree is not claimed to be the process behind those routes.

## 4. Describe any major challenges your team has faced.

The first challenge is scope. Milestone 3 named four modules and a public web demo. This repository currently holds the honesty rules for intake and numeric criteria. Treating the kernel as the whole system would overstate what a classmate can run.

The second challenge is provenance. An earlier check-in pointed at a frontend branch and a tailnet name. Those commits are not in this checkout, and that name was already reported as not resolving on the machine that wrote the check-in. Classmate access cannot depend on a link we cannot open.

The third challenge is the honesty rule itself. A failed cutoff must stay not met, and an uncertain result must stay visible. That rule is implemented for numeric criteria. It is not yet implemented for prose eligibility sentences, because those sentences are not labeled by a model in this repository.

## 5. Compare your current progress with the development timeline you proposed in the last milestone.

The comparison is against `docs/Milestone 3 - Development Roadmap.docx`, submitted for the October 9 deadline.

| Stage | Target | Status on 2026-11-22 |
| --- | --- | --- |
| Data and Pipeline Setup | October 16 | GitHub exists. The dated recruiting-trial snapshot, parsed criteria, embeddings, TrialGPT download, and adjudicated vignette set are not in the repository. |
| Core Matching MVP | October 30 | The numeric cutoff kernel and plain-text intake exist and their tests passed. There is no notebook that takes a vignette and returns ranked trials from a ClinicalTrials.gov snapshot. |
| Patient Education and Q&A Modules | November 13 | Not built in this checkout. No readability result and no question-bank score. |
| Interface and Interactive Demo | November 20 | Not built in this checkout. No public URL. |
| Finalize Demo and Written Report | December 2 | Not done. The presentation date is now December 9. The final report is not in this repository. |

## 6. Describe any changes to your Development Roadmap from the previous milestone.

The problem is unchanged: recruiting U.S. oncology trials, a confirmed profile, criterion-level met / not met / uncertain evidence, and a non-trial drug-access suggestion only from public expanded-access listings when no listed trial is satisfactory.

The sequence changes in one place. Evaluation against TrialGPT or a live trial snapshot does not start until the honesty gate is in front of it. A failed numeric cutoff cannot be marked met to produce a match or a drug-access suggestion. That gate is the code now on `main`. It was not a separate stage in the October 9 table.

The December 2 final-demo date moves to December 9 because the instructor moved the presentation. The November 20 public-demo target was missed. It is not silently marked done.

Speech recognition and speech output on the kept trial are in the visit shell. They use the browser. A checked medical speech model is partial.

The expanded-access suggestion on the page is partial. The honesty kernel can label a supplied public entry. The page does not invent one.

## 7. List each dataset you are using, including links to any public datasets.

Intended public datasets, from Milestone 3. None of these files are in the repository. No member of the team is claimed to have completed a registration or download in this check-in.

| Dataset | Link | Intended use | In the repo now |
| --- | --- | --- | --- |
| ClinicalTrials.gov API | https://clinicaltrials.gov/data-api/api | Recruiting U.S. oncology trial records, locations, contacts, NCT identifiers, and expanded-access listings | No |
| mCODE test data | https://github.com/HL7/fhir-mCODE-ig | Synthetic oncology patient records for profile and ranking tests | No |
| TrialGPT matching benchmark | https://github.com/ncbi-nlp/TrialGPT | Ranking and criterion-level evaluation | No |
| NCI Dictionary of Cancer Terms | https://www.cancer.gov/publications/dictionaries/cancer-terms | Patient-facing wording. Not a training set | No |

What the passing tests use: synthetic sentences and numbers written in the test files.

## 8. List the major steps remaining to complete your project.

1. Save a dated snapshot of recruiting U.S. oncology trials from ClinicalTrials.gov, including expanded-access listings, and record the retrieval date on each record.
2. Download the TrialGPT benchmark and the mCODE test records into a location the tests can read. Do not commit patient-like text that is not synthetic.
3. Write and clinically adjudicate two or three synthetic vignettes. Do not fill a missing field.
4. Connect ranking to that snapshot. Numeric cutoffs stay on the kernel. Prose criteria, if labeled, stay uncertain when evidence is missing. Similarity does not hide a failed cutoff.
5. Run the evaluation and report precision, recall, and F1 only from that run. Do not reuse a number from a paper.
6. Add the explanation and question-answering path only after a clinician keep, with citations and a refusal when the source is missing.
7. Build the interactive demo described in item 9.
8. Run the honesty cases on that demo: missing field, conflicting value, failed cutoff, empty list, and missing expanded-access list.
9. Prepare the December 9 presentation and the written report.

## 9. Describe your plan for the in-class interactive demo.

Platform: Streamlit, in this repository as `streamlit_app.py`. Classmates on the tailnet open `https://nixos-1.tail3ccf11.ts.net:8443/`. The docs site is `https://nixos-1.tail3ccf11.ts.net/`. A local start is `uv run streamlit run streamlit_app.py` after installing the requirements. HiPerGator is not the access path.

How students will access the honesty tests: clone the repository and run `uv run pytest -q`. The visit page keeps a failed numeric cutoff as not met. Patient and provider logins are different. Discussion of the one kept trial accepts typed text and browser speech on the same answer path.

The planned class page accepts a typed synthetic profile or an authored profile, shows criterion flags, requires a keep before a patient question, and leaves a drug-access suggestion blank when the expanded-access list is missing. Uploaded charts stay on the demo machine. FHIR, C-CDA, pill-bottle photos, and a full visit export are partial.

## 10. List any remaining uncertainties, questions, or unresolved challenges.

- Whether a prose eligibility sentence can be labeled without turning a missing passage into "not met" or a similarity score into "met."
- Whether the TrialGPT benchmark and a ClinicalTrials.gov snapshot can be downloaded and evaluated before December 9.
- Which public page classmates can open without installing the repository. The class addresses are `https://nixos-1.tail3ccf11.ts.net:8443/` for the app and `https://nixos-1.tail3ccf11.ts.net/` for these docs. Whether the live process is this worktree was not rechecked for this revision.
- How the group will split the remaining download, evaluation, and demo work. This file does not assign a person to a step.
- The previous check-in PDF must not be resubmitted. Its date, commits, and Streamlit claims do not match this checkout.
