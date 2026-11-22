# Close to Home

Close to Home is a synthetic prescreening aid. A clinician can upload a fictional note, review a structured profile, and look at public trial criteria. It does not decide eligibility, and it is not a clinical device.

The running demo and these pages live on `bionic/initial_frontend`. The honesty kernel and conflict-resolution function live on `main`. Those histories do not share a git base.

## Start here

- [Run the demo](quickstart.md)
- [Review the Provider Dashboard](provider-walkthrough.md)
- [Test intake with synthetic files](intake.md)
- [Honesty rules](honesty.md)
- [Field reference](reference.md)

## What is verified

**Select a loaded vignette profile** loads one of 15 authored synthetic profiles. That selection is the stored profile, not a reading of the note.

An untouched intake form leaves age, sex, city, state, diagnosis, and notes empty. Auto-fill is a keyword reader. It can miss a stated fact, and a filled field is not proof that the note stated that fact.

The conflict-review panel uses a fixed synthetic age pair. It does not read the uploaded note. A recorded review, its text download, and a session reset are not an eligibility determination.
