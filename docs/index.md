# Close to Home

Close to Home is a course prescreening aid for a community oncology visit. You sign in as a patient or as a provider, open a saved profile, ingest a note, scan the note for conflicting statements, and search recruiting studies from the Matching page.

The running app is the checkout at `/home/noahtjones/CAI5724-Group-Project`. The page radio is **Patient workspace**, **Matching**, and **About & Safety**.

## Start here

- [Open the running app](quickstart.md)
- [User manual](user-manual.md)
- [Walk the current visit](provider-walkthrough.md)
- [Save a profile and ingest a note](intake.md)
- [Scan a note for conflicts](honesty.md)
- [Field reference](reference.md)

## What the visit does

Sign in comes first. A patient login opens only that patient's saved profile. A provider login lists every saved profile. There is no role selector.

**Patient workspace** shows the signed-in profile as labeled fields, then the tabs **Records** and **Conflict review**. Matching is its own page. **Find matching trials** reads the local eligibility-statement store. The store currently holds the recruiting-cancer download, 18,907 studies.

**Discuss selected trials** stays on the Matching page. It opens after one trial is kept. A typed question and a spoken question use the same Navigator answer path.

The kept trial also shows the decision trace, the evidence key, and the selected-trial readings. The written account of those readings is [Visit readings report](visit-readings-report.md).
