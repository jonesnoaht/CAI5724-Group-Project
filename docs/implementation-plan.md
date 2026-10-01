# Close to Home implementation plan

Date: 2026-09-30

This is an honest cut of what to build. Unlimited budget is not a reason to keep a task. A task is included only if it serves one community-oncology visit and cannot fake eligibility, invent a chart fact, or answer a patient without a source.

## Goal

At a community oncology visit, turn one patient's chart into a confirmed profile, rank public trials with criterion-level met / not met / uncertain evidence a clinician can override, then explain the clinician-kept trial in plain language and answer the patient's questions from sourced material. A negative search stays an honest empty result. It is not a compassionate-use matcher.

## Locked decisions

- The first intake is an uploaded packet: FHIR or C-CDA, notes, labs, pathology, and genomics. The same normalizer may later accept a live EHR pull. A live EHR pull is not required before matching works.
- Structured readouts stay numbers and codes. Narrative stays source spans. Missing fields are not filled in.
- Matching is two passes. Coded cutoffs use deterministic comparison. Prose criteria use retrieval. Similarity cannot override a failed number.
- The vector store holds eligibility statements, not whole trials and not the raw chart. Use a private Qdrant deployment. Patient queries do not go to ClinicalTrials.gov or to a public embedding API.
- Patient questions use three private stores: the kept trial plus neighboring criteria, the confirmed patient facts, and a medical-definition store. The model uses retrieved text as what it knows. It does not narrate the database.
- The answering setup is an ensemble: a medically capable drafter, plus a checker fine-tuned only on public or synthetic grounded explanations. The checker rejects unsourced claims and "you qualify." Do not fine-tune it on a patient's chart.
- The clinician must keep a trial before patient explanation or patient questions. Voice cannot change intake, flags, or the keep decision.
- The course module tasks already specified are named entity recognition, sentence similarity, and text-to-text generation.

## Include

These are the minimum build for the semester demo and for the eventual product.

- Uploaded-packet intake and a clinician-confirmed profile. Preserve numbers, codes, units, dates, and narrative source spans. Do not fill missing fields.
- Named-entity extraction with provenance. A mention is not a confirmed diagnosis, current medication, or eligibility finding by itself.
- Feature extraction and sentence similarity. Index individual eligibility statements in private Qdrant. Do not embed the raw chart. Do not send patient queries to public services.
- Text ranking after similarity. Keep ranking separate from criterion status.
- Deterministic coded-criterion evaluation. Unsupported conversions or ambiguous criteria are uncertain.
- Tabular classification only as the three-way rule output: met, not met, or uncertain. Not a learned eligibility classifier.
- Tabular regression only as a formula the criterion already states, with sourced inputs and units. No imputation.
- Question answering only after the clinician keeps a trial, from the kept-trial store, the confirmed-facts store, and the medical-definition store.
- Summarization of the confirmed profile and the kept trial. Do not turn a historical mention into a current fact.
- Text generation for explanations, notes, and final answers from approved evidence. Refuse unsupported eligibility assurances.
- The drafter-plus-checker ensemble described above. The checker is a second barrier, not a guarantee of truth.
- Speech recognition and speech output after the keep decision, with a visible transcript, correction, and the same sources as the text answer.
- Clinician review and a keep gate. An override keeps the original finding, its evidence, and the reviewer's reason. Keeping a trial is not proof of eligibility.
- Public-trial ingestion separate from patient processing, with the source version and retrieval date on each result.
- A readable export, then cleanup of run-scoped application state. That cleanup is not forensic erasure.
- Synthetic-only demo and safety tests: missing data, contradictory evidence, failed cutoffs, empty results, misleading source text, and unsupported patient questions.

## Later

Add these only after the core run works, and only with a source-preserving acceptance test.

- Table question answering for lab and genomic tables, after row, column, unit, date, and specimen attribution are validated. Structured parsing stays authoritative.
- Document question answering for scanned PDFs, after OCR can expose ambiguous characters, units, and dates for confirmation.
- Visual document retrieval to find a page in a long scan. The cited evidence is the page region, not visual relevance.
- Page-layout segmentation, page-type classification, table and checkbox detection, and page straightening, only if measured extraction failures justify them. Never use these to derive tumor findings. Automatic face detection is not sufficient de-identification.
- Clustering of criteria wording for curator review. Do not merge distinct cutoffs. Do not cluster patients.
- Pill-bottle photo transcription into an unconfirmed medication candidate. It is not proof the patient takes that drug.
- A captioned replay of an already checked explanation. Not a new generative clinical channel.
- Fill-mask only as an offline honesty probe. Abbreviation expansion uses a sourced glossary and keeps ambiguous alternatives.
- An any-to-any front door only after the modules work. It must not answer the patient.
- A live EHR pull, after uploaded-packet matching works and access, consent, provenance, and security are established.
- Real sponsor integration and stronger two-sided privacy, after the threat model and authorized disclosures are defined and tested.

If the demonstration packet is scan-only, scan handling is a prerequisite, not a later extra. Unsupported documents are rejected or flagged unreadable. They are not silently ignored.

## Reject

Do not build these for this goal.

- Refill-versus-billing message classification.
- Wound-photo labels, skin-lesion classification, cell counting, and image-to-text radiology that creates findings from an image.
- Readmission prediction, length-of-stay regression, creatinine forecasting, and multimodal complication scores.
- Text-to-image visit drawings. Render sourced schedule fields with an ordinary diagram.
- A 3D body map.
- Depth estimation. If a criterion names depth, retrieve a documented measurement. Do not estimate one.
- Reinforcement learning for wording or display. It must not reward enrollment or persuasion.
- Fill-mask guessing of missing facts or abbreviations.
- Learned eligibility classification, predictive formula substitution, or imputation.
- Any-to-any as the answerer.
- Compassionate-use matching after a negative search.

## Voice

Include a fenced subset. The edited architecture says patients interact by voice to reduce cognitive demand for people who have trouble reading, typing, or using a computer.

The minimum includes spoken questions and spoken checked answers. Voice starts after the clinician keeps a trial. It cannot modify intake, flags, or the keep decision. It asks for clarification rather than guessing a name or a number. Sources remain available in the readable document.

## Two-sided matching

Include a fenced subset. Defer unproven privacy claims.

The edited architecture asks for matching that uses secure data from both sides without naming a protocol. The semester demonstration is a trusted local service with synthetic patient data and synthetic sponsor fixtures, explicit role permissions, and documented disclosures. If a sponsor fixture disagrees with the public record, show the discrepancy. Do not present the fixture as verified trial evidence.

This is not proof of mutually private production matching. A single laptop can host a protocol simulation. It cannot, by itself, prove independent-party secrecy. Do not select a cryptographic product just to fill a diagram. Before any real patient deployment, define what the patient, sponsor, clinician, and service operator may learn, then verify the architecture against that requirement.

## One run

1. Upload a synthetic packet.
2. Validate supported content.
3. Normalize numbers, codes, and source spans.
4. Expose missing and conflicting data.
5. The clinician confirms the profile.
6. Evaluate coded criteria deterministically and retrieve evidence for prose criteria.
7. Show ranked trials with criterion-level met / not met / uncertain evidence. Lack of retrieved evidence is uncertain, not not met. A failed criterion and an unresolved criterion must both stay visible. Neither disappears inside an overall score.
8. The clinician reviews, records any override, and keeps one trial. If no trial is kept, do not open trial-specific patient explanation or questions.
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
- The demo is described as proof of security or clinical performance it has not tested.

## Out of this repository's first push

No application code, no model weights, no patient records, and no Canvas submission. The incomplete course sentence that ends "patients are more." is left unfinished on purpose.
