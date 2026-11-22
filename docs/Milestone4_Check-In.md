# Project Check-In: Close to Home

Source of the questions: Cameron G. Wilson, `cam.g.wilson@ufl.edu`, subject `CAI5724: Milestone 4 Meeting`, 2026-10-26 7:02 PM ET, UF Outlook Inbox. The word checklist is not in that message. These are the ten Milestone Questions in that message.

This file replaces `docs/Milestone4_Check-In.pdf` for submission. That PDF still says December 2 and names commits and a Streamlit app that are not in this checkout.

Verified checkout after integration: `https://github.com/jonesnoaht/CAI5724-Group-Project`, branch `main`. The Streamlit app, vignettes, and review UI were copied from `bionic/initial_frontend` and `salvage/ux-flow-review`. Those histories do not share a root with `main`, so they were not merged as one history. `src/close_to_home/core.py` stayed the longer kernel from `main`. Command: `uv run pytest -q`. Result: 137 passed, 14 subtests passed.

## 1. What is your in-class presentation date?

December 9, 2026.

Benjamin Shickel, `shickelb@ufl.edu`, wrote on 2026-11-20 that the presentation has officially been moved to December 9. That message does not state a clock time. The earlier December 2 slot was 5:15–5:30 PM in the previous check-in. That clock time is not carried forward.

## 2. How confident are you that your project will be completed on time?

Low for the full prototype in the October 9 roadmap. Moderate for the honesty kernel that is actually in this repository.

The roadmap's interface-and-demo stage was targeted for November 20, and the final demo and written report were targeted for December 2. Those dates have passed for the full prototype. The presentation move to December 9 adds one week. It does not replace the missing trial snapshot, benchmark evaluation, language-model connection, or public page.

What is done, and tested, is the numeric honesty kernel, plain-text intake, and conflict resolution. That is not the four-module interactive demo described in Milestone 3.

## 3. Overall, where does your AI system stand today? What is working? What isn't?

Working, in this checkout only:

- Intake of a synthetic plain-text chart extracts only supported fields. Empty, historical, negated, and instruction lines do not fill a field. A medication mention stays a mention.
- A clinician confirmation returns a new fact and keeps the original. Voice and other non-clinicians cannot confirm.
- Conflicting values keep every span and stay uncertain. A resolution keeps the original evidence and the new fact.
- A failed numeric cutoff stays not met. A missing field is uncertain and is not imputed. Similarity does not hide a finding. A keep action is not eligibility. Patient-facing operations require a keep. An absent expanded-access list produces no suggestion. A suggestion that is present is labeled "Not a trial; not an approval."
- The package test rejects external I/O and an answer generator. These tests use synthetic fixtures only.
- `uv run pytest -q` on 2026-11-22: 52 passed.

Not working, and not present in this checkout:

- A ClinicalTrials.gov client is in `src/clinicaltrials_client.py`. A fresh download was not run for this check-in. The vignette snapshot already in `data/vignettes/` is the local trial file.
- No TrialGPT or mCODE files.
- No language-model call for prose criteria, explanations, or question answering.
- The Streamlit app is now in this checkout (`streamlit_app.py`), with provider and patient pages. It is not deployed. No public URL was verified from this machine.
- Trial vignettes and a local trials snapshot file are in `data/vignettes/`. A fresh ClinicalTrials.gov download was not run for this check-in.
- The honesty kernel remains the numeric gate. Frontend age checks go through `src/honesty_bridge.py`.
- No end-to-end evaluation and no reported precision, recall, or F1.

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

Speech, the patient screen, and the expanded-access suggestion remain in the plan. They are not implemented in this checkout.

## 7. List each dataset you are using, including links to any public datasets.

Intended public datasets, from Milestone 3. None of these files are in the repository. No member of the team is claimed to have completed a registration or download in this check-in.

| Dataset | Link | Intended use | In the repo now |
| --- | --- | --- | --- |
| ClinicalTrials.gov API | https://clinicaltrials.gov/data-api/api | Recruiting U.S. oncology trial records, locations, contacts, NCT identifiers, and expanded-access listings | No |
| mCODE test data | https://github.com/HL7/fhir-mCODE-ig | Synthetic oncology patient records for profile and ranking tests | No |
| TrialGPT matching benchmark | https://github.com/ncbi-nlp/TrialGPT | Ranking and criterion-level evaluation | No |
| NCI Dictionary of Cancer Terms | https://www.cancer.gov/publications/dictionaries/cancer-terms | Patient-facing wording. Not a training set | No |

What the passing tests use: synthetic sentences and numbers written in the test files. Those are not a substitute for the four public datasets.

## 8. List the major steps remaining to complete your project.

1. Save a dated snapshot of recruiting U.S. oncology trials from ClinicalTrials.gov, including expanded-access listings, and record the retrieval date on each record.
2. Download the TrialGPT benchmark and the mCODE test records into a location the tests can read. Do not commit patient-like text that is not synthetic.
3. Write and clinically adjudicate two or three synthetic vignettes. Do not fill a missing field.
4. Connect ranking to that snapshot. Numeric cutoffs stay on the kernel. Prose criteria, if labeled, stay uncertain when evidence is missing. Similarity does not hide a failed cutoff.
5. Run the evaluation and report precision, recall, and F1 only from that run. Do not reuse a number from a paper.
6. Add the explanation and question-answering path only after a clinician keep, with citations and a refusal when the source is missing.
7. Build the interactive demo described in item 9.
8. Run the honesty cases on that demo: missing field, conflicting value, failed cutoff, empty list, and missing expanded-access list.
9. Prepare the December 9 presentation and the written report. State what was not tested.

## 9. Describe your plan for the in-class interactive demo.

Platform: Streamlit, now in this repository as `streamlit_app.py`. Where it will run for class: each student's own machine, with `uv run streamlit run streamlit_app.py` after installing the requirements. A public hosted page is still not deployed. HiPerGator is not the access path. The tailnet name in the previous check-in is not used.

How students will access the honesty tests today: clone the repository and run `uv run pytest -q`. That command passed here with 137 tests. The Streamlit page is the interactive demo. It must keep a failed numeric cutoff as not met and must not treat a keep as eligibility.

The planned class page, once built, will accept a typed synthetic profile or vignette, show criterion flags, require a clinician keep before a patient explanation, and refuse a drug-access suggestion when the expanded-access list is missing. Uploaded charts stay on the demo machine. The page will say that a keep is not eligibility and that a drug-access suggestion is not a trial and not an approval.

## 10. List any remaining uncertainties, questions, or unresolved challenges.

- Whether a prose eligibility sentence can be labeled without turning a missing passage into "not met" or a similarity score into "met."
- Whether the TrialGPT benchmark and a ClinicalTrials.gov snapshot can be downloaded and evaluated before December 9.
- Which public page, if any, classmates can open without installing the repository. No URL works from this check-in.
- How the group will split the remaining download, evaluation, and demo work. This file does not assign a person to a step.
- The previous check-in PDF must not be resubmitted. Its date, commits, and Streamlit claims do not match this checkout.
