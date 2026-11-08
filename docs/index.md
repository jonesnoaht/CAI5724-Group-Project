# Close to Home

Close to Home is a synthetic prescreening aid. A clinician can upload a fictional note, review a structured profile, and look at public trial criteria. It does not decide eligibility, and it is not a clinical device.

The running demo and these pages live on `bionic/initial_frontend`. The honesty kernel and conflict-resolution function live on `main`. Those histories do not share a git base.

## Start here

- [Run the demo](quickstart.md)
- [Test intake with synthetic files](intake.md)
- [Honesty rules](honesty.md)
- [Field reference](reference.md)

## What is verified

The mock intake reader fills age, sex, city, state, cancer type, and ECOG only when the note states them. A note that omits a required field leaves that field empty. The check is `tests/test_intake_samples.py`: 4 passed.

The conflict-review panel is on the Provider Dashboard. It uses a fixed synthetic age pair. It does not read the uploaded note, and it does not mark a trial eligible.
