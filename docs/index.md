# Close to Home

Close to Home is a course prescreening aid for a community oncology visit. A clinician saves a profile, ingests a note for that profile, scans the note for conflicting statements, and searches recruiting studies from the Matching page.

The running app is the checkout at `/home/noahtjones/CAI5724-Group-Project`. The page radio is **Patient workspace**, **Matching**, and **About & Safety**.

## Start here

- [Open the running app](quickstart.md)
- [Walk the current visit](provider-walkthrough.md)
- [Save a profile and ingest a note](intake.md)
- [Scan a note for conflicts](honesty.md)
- [Field reference](reference.md)

## What the visit does

**Patient workspace** starts with **Profile start**. **Create a new profile** opens an intake form for age, sex, diagnosis, city, and state. **Select an existing profile** loads one of 15 authored files, `CTH-01` through `CTH-15`.

After a profile is saved, the workspace shows that profile and two tabs: **Records** and **Conflict review**. Matching is its own page. **Find matching trials** searches the local eligibility-statement store when that store has statements, and uses ClinicalTrials.gov when the store is empty.

**Discuss selected trials** stays on the Matching page. It opens after one trial is kept.
