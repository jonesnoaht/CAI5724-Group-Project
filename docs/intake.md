# Save a profile and ingest a note

Use this when you want a saved profile and a note stored for that profile.

## Before you start

- Sign in. A patient login is already tied to one record. A provider login can open each saved record.

## Open a testing profile

1. Sign in as `patient` or `provider`.
2. Read the labeled fields for `CTH-01`. A provider can also open `CTH-02`.

Expected result: the fields are the copy of that authored template stored for the account. A field the template left empty stays empty. If the template stored `search_radius_miles` between 10 and 3000, Matching starts from that number.

## Edit the saved fields

1. Change a labeled field.
2. Save.

Expected result: the patient store keeps the new value. The gold JSON file on disk stays the template.

## Ingest a note or a test result

1. Open the **Records** tab for the signed-in profile.
2. Upload a `.pdf`, `.txt`, `.docx`, or `.md` file.

Expected result: the file is stored for this profile, with its original name. A PDF also shows **PDF text layer and OCR**. Signing out and signing in again shows the same upload.

The uploader accepts those four extensions. Save a FHIR or C-CDA packet as plain text before upload.
