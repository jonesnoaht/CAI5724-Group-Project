# Close to Home implementation plan

Date: 2026-10-09

This is a cut of what to build. A task stays in the plan when it serves one community-oncology visit and ties chart facts, eligibility flags, and patient answers to a source.

## Checkout status

The visit shell on this branch is the page at `streamlit_app.py`. Class addresses: app `https://nixos-1.tail3ccf11.ts.net:8443/`, docs `https://nixos-1.tail3ccf11.ts.net/`. The phone process runs this checkout.

Implemented in this checkout:

- Typed or authored-profile intake, an uploaded note, and labeled editable record fields. Missing fields stay missing. Patient and provider use different logins. A patient sees only that patient's profile. A provider sees the saved profiles. There is no role selector that grants provider.
- A PDF text-layer read and an OCR read, with a disagreement left for confirmation. An OCR library that is not installed leaves the OCR read empty.
- Deterministic numeric cutoffs, visible uncertain findings, and a keep of one trial.
- Matching against the saved eligibility store, a paginated list of stored studies, and an NCT lookup. The page does not start a corpus download.
- Discussion of the one kept trial by typed text and by browser speech. Speech recognition fills the editable question. Both paths call `answer_kept_trial`. The answer is spoken with browser speech synthesis and shown with the same text and sources. Voice cannot edit records, flags, or the kept selection. A denied microphone leaves the typed question usable.
- Clear run drops the session profile, notes, and transcripts. A file already downloaded is unchanged.
- Selected-trial readings on the kept study: similarity margin, allowlisted diagnosis and NCT preview, separate criterion counts, stored site comparison, review budget, and a session review note. The evaluation notebook records the offline checks and names a missing authored reference as a gap.

Partial in this checkout:

- FHIR and C-CDA intake.
- Named-entity extraction beyond the plain-text reader.
- Private Qdrant. The store in this checkout is local SQLite.
- Prose-criterion labeling, tabular regression, and a model checker.
- Question answering from the named public dictionaries and a curator-approved explanation store.
- Table question answering, document question answering beyond the note scan, and visual page retrieval.
- Pill-bottle photo transcription, eligibility-word clustering, and captioned replay.
- One entry that accepts a profile, a chart, and a photo together.
- Summarization and a drafter-plus-checker ensemble.
- A readable export of the whole visit. Clear run is implemented. The export document is partial.
- Expanded-access suggestions on the page. The honesty kernel can label a supplied public entry. The page does not invent one.
- A live EHR pull, sponsor integration, and a verified two-sided privacy protocol.
- TrialGPT or mCODE evaluation numbers. None are reported from this checkout.

## Goal

At a community oncology visit, turn one patient's chart into a confirmed profile, rank public trials with criterion-level met / not met / uncertain evidence a clinician can override, then explain the clinician-kept trial in plain language and answer the patient's questions from sourced material. A negative search stays an empty result. When the trial list is empty, or the patient and clinician deem none of the listed trials satisfactory, the demo may offer a drug-access suggestion drawn from public expanded-access listings. If that list is missing, the demo leaves the suggestion blank. A failed numeric cutoff stays not met, including for that suggestion.

## Locked decisions

- Semester demo intake is a typed profile or synthetic vignette, plus an uploaded synthetic chart: plain text, a PDF of one or more encounter notes, FHIR, or C-CDA. Every PDF is text-extracted and OCRed; disagreements are flagged. No live EHR pull in the semester demo. A live EHR pull may be added later, after access, consent, provenance, and security are established.
- Structured readouts stay numbers and codes. Narrative stays source spans. Missing fields are not filled in.
- Matching is two passes. Coded cutoffs use a fixed comparison. A language model may assess prose criteria only, and only against retrieved eligibility text. Similarity cannot override a failed number. An uncertain criterion stays visible and does not remove a trial.
- The vector store holds eligibility statements. Use a private Qdrant deployment. Public trial records may be fetched from ClinicalTrials.gov. Patient text and patient queries stay on the private deployment.
- Patient questions use the kept trial plus neighboring criteria, the confirmed patient facts, several public definition sources, and a custom explanation-need store. Public sources are the NCI Dictionary of Cancer Terms, the University of Michigan Plain Language Medical Dictionary (plain-language substitutes, based on the CDC Plain Language Thesaurus for Health Communications), the AHRQ Questions glossary, and the MedlinePlus Medical Encyclopedia for diseases, tests, symptoms, injuries, and surgeries. The custom store is built from user questions and feedback. A logged phrase is a candidate need. A custom wording reaches a patient after a curator approves it. Approving a phrase adds a retrievable sentence. The checker remains the only fine-tune, and it is trained only on public or synthetic explanations. The semester demo records synthetic interactions. The model uses retrieved text as what it knows.
- The answering setup is an ensemble: a medically capable drafter, plus a checker fine-tuned only on public or synthetic grounded explanations. The checker rejects an unsourced claim. Train it on public or synthetic explanations.
- The clinician must select a trial to show the patient before patient explanation or patient questions. In this plan, that selection is the keep decision. Voice cannot change intake, flags, the chart, or that selection.
- The course module tasks already specified are named entity recognition, sentence similarity, text-to-text generation, and question answering.

## Include

These are the minimum build for the semester demo and for the eventual product.

- Typed or vignette intake, plus an uploaded synthetic chart (plain text, a PDF of one or more encounter notes, FHIR, or C-CDA), and a clinician-confirmed profile. Preserve numbers, codes, units, dates, and narrative source spans. Do not fill missing fields. Do not pull a live electronic chart.
- Every PDF in the semester demo is read both ways: extract the selectable text layer, and OCR the pages. Compare the two. Flag disagreements, missing characters, units, and dates for confirmation. A failed read stays unreadable.
- Named-entity extraction with provenance. A confirmed diagnosis, current medication, or eligibility finding is a fact the clinician recorded.
- Feature extraction and sentence similarity. Index individual eligibility statements in private Qdrant. Do not embed the raw chart. Do not send patient queries to public services.
- Text ranking after similarity. Keep ranking separate from criterion status.
- Deterministic coded-criterion evaluation. Unsupported conversions or ambiguous criteria are uncertain.
- Tabular classification only as the three-way rule output: met, not met, or uncertain.
- Tabular regression only as a formula the criterion already states, with sourced inputs and units. No imputation.
- Question answering only after the clinician keeps a trial, from the kept-trial store, the confirmed-facts store, the public definition sources named above, and the curator-approved custom explanation-need store. An answer source is a curator-approved phrase.
- Table question answering for lab and genomic tables in the semester demo, after row, column, unit, date, and specimen are attributed. The clinician may ask these questions before selecting a trial. A patient-facing table answer waits for that selection. Structured parsing stays authoritative. If a table answer disagrees with a parsed number, unit, or date, the parsed value wins and the disagreement is shown.
- Document question answering over the encounter note in the semester demo, from the dual text-layer and OCR capture. The clinician may ask these questions before selecting a trial. A patient-facing note answer waits for that selection. If a note answer disagrees with a confirmed chart fact, the confirmed fact wins and the disagreement is shown. A sentence that was not captured is not guessed.
- Visual page retrieval in the semester demo. When an answer cites a sentence in an uploaded note, show the page region that sentence came from. The cited evidence is that page region and the captured sentence.
- Pill-bottle photo transcription in the semester demo. The result is a medication candidate. It enters a cutoff check after the clinician confirms it.
- Clustering of eligibility wording for curator review in the semester demo. Similar sentences may be grouped. Distinct cutoffs stay separate. Patients are not clustered. A cluster does not change a match by itself.
- A captioned replay of an already checked explanation in the semester demo. It plays that explanation with captions.
- An any-to-any front door in the semester demo. One entry may accept a typed profile or vignette, a chart file, and a pill-bottle photo together. Each input keeps its own check. The front door does not answer the patient.
- Summarization of the confirmed profile and the kept trial. Do not turn a historical mention into a current fact.
- Text generation for explanations, notes, and final answers from approved evidence. Refuse unsupported eligibility assurances.
- The drafter-plus-checker ensemble described above. The checker is a second barrier.
- Speech recognition and speech output after the keep decision, with a visible transcript, correction, and the same sources as the text answer.
- Clinician review and a keep gate. An override keeps the original finding, its evidence, and the reviewer's reason.
- Public-trial ingestion separate from patient processing, with the source version and retrieval date on each result.
- A readable export, then cleanup of run-scoped application state.
- Synthetic-only demo and safety tests: missing data, contradictory evidence, failed cutoffs, empty results, misleading source text, and unsupported patient questions.

## Later

Add these only after the core run works, and only with a source-preserving acceptance test.

- Page-layout segmentation, page-type classification, table and checkbox detection, and page straightening, only if measured extraction failures justify them. Never use these to derive tumor findings. Automatic face detection is not sufficient de-identification. Showing the page region for a cited sentence, and transcribing a pill-bottle photo into an unconfirmed medication candidate, are already in the semester demo.
- Fill-mask only as an offline honesty probe. Abbreviation expansion uses a sourced glossary and keeps ambiguous alternatives. Curator clustering of eligibility wording, and captioned replay of an already checked explanation, are already in the semester demo.
- A live EHR pull, after uploaded-packet matching works and access, consent, provenance, and security are established. The any-to-any front door is already in the semester demo. It accepts mixed inputs in one entry and does not answer the patient.
- Real sponsor integration and stronger two-sided privacy, after the threat model and authorized disclosures are defined and tested.

Every PDF is read both ways in the semester demo. A disagreement between the text layer and OCR is flagged. An unreadable page is flagged unreadable.

## Reject

Do not build these for this goal.

- Refill-versus-billing message classification.
- Wound-photo labels, skin-lesion classification, cell counting, and image-to-text radiology that creates findings from an image.
- Readmission prediction, length-of-stay regression, creatinine forecasting, and multimodal complication scores.
- Text-to-image visit drawings. Render sourced schedule fields with an ordinary diagram.
- A 3D body map.
- Depth estimation. If a criterion names depth, retrieve a documented measurement. Do not estimate one.
- Reinforcement learning for wording or display. It must not reward enrollment or persuasion.
- Fill-mask guessing of a missing chart fact, abbreviation, or hidden word during a visit. Fill-mask remains an offline honesty probe only.
- Learned eligibility classification, predictive formula substitution, or imputation.
- Any-to-any as the answerer.
- Treating a non-trial drug-access suggestion as a trial match, an eligibility finding, or an approval.

## Voice

Include a fenced subset. The edited architecture says patients interact by voice to reduce cognitive demand for people who have trouble reading, typing, or using a computer.

The minimum includes spoken questions and spoken checked answers. Voice starts only on the patient screen after the clinician selects a trial to show the patient. The microphone is unavailable before that selection. It cannot modify intake, flags, the chart, or the selection. It asks for clarification rather than guessing a name or a number. Sources remain available in the readable document.

## Two-sided matching

Include a fenced subset. Defer unproven privacy claims.

The edited architecture asks for matching that uses secure data from both sides without naming a protocol. The semester demonstration may be a public page. Uploaded synthetic charts stay on the demo machine. It uses synthetic patient data and synthetic sponsor fixtures, explicit role permissions, and documented disclosures. If a sponsor fixture disagrees with the public record, show the discrepancy. The public record is the trial evidence on the page.

A single laptop can host a protocol simulation. Before any real patient deployment, define what the patient, sponsor, clinician, and service operator may learn, then verify the architecture against that requirement.

## One run

1. Accept, in one entry, a typed profile or synthetic vignette, an uploaded synthetic chart (plain text, a PDF of one or more encounter notes, FHIR, or C-CDA), and, if offered, a pill-bottle photo. Each input keeps its own check. A photo yields an unconfirmed medication candidate only. The entry does not answer the patient.
2. Validate supported content. For every PDF, extract the selectable text and OCR the pages, then flag disagreements.
3. Normalize numbers, codes, and source spans.
4. Expose missing and conflicting data.
5. The clinician confirms the profile.
6. Evaluate coded criteria deterministically and retrieve evidence for prose criteria.
7. Show ranked trials with criterion-level met / not met / uncertain evidence. Lack of retrieved evidence is uncertain, not not met. A failed criterion and an unresolved criterion must both stay visible. Neither disappears inside an overall score.
8. The clinician reviews, records any override, and may keep one trial. If the list is empty, or the patient and clinician deem none of the listed trials satisfactory, offer a drug-access suggestion drawn from public expanded-access listings. If that list is missing, leave the suggestion blank. If no trial is kept, leave trial-specific patient explanation and questions closed.
9. Retrieve allowed evidence. Draft and check a plain-language explanation.
10. Answer sourced text and voice questions.
11. Export a readable document with the profile, kept trial, findings, overrides, explanation, and source references.
12. Clear run-scoped application state: chart copies, patient-specific indexes, transcripts, audio, caches, and session state. Do not put patient payloads in persistent logs. The export and the user's original packet remain.

Distinguish a genuinely empty result from incomplete ingestion, unreadable input, or failed retrieval.

## Honesty failures

Stop if any of these happen.

- Similarity, ranking, a keep action, or generated language is used as eligibility.
- Extraction, imputation, image interpretation, or abbreviation expansion invents a chart fact.
- A patient answer makes a factual claim without retrieved support, or bypasses the keep gate.
- A task remains only because its model class exists.

## Out of this repository's first push

No application code, no model weights, no patient records, and no Canvas submission. The incomplete course sentence that ends "patients are more." is left unfinished on purpose.
