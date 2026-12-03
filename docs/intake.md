# Save a profile and ingest a note

Use this when you want a saved profile and a note stored for that profile.

## Before you start

- Open **Patient workspace**.
- A new profile uses the intake form. An authored profile uses **Select an existing profile**.

## Create a profile

1. Choose **Create a new profile**.
2. Enter age, sex, diagnosis, city, and state. A blank box stays blank.
3. Choose **Review profile**.
4. Choose **Save profile**.

Expected result: the workspace shows the saved profile. Matching waits until age, sex, diagnosis, city, and state are all present.

## Load an authored profile

1. Choose **Select an existing profile**.
2. Pick one label from `CTH-01` through `CTH-15`.
3. Choose **Use this profile**.

Expected result: the form shows the values stored in that file. A field the file left empty stays empty. If the file stored `search_radius_miles` between 10 and 3000, Matching starts from that number.

## Ingest a note

1. Save or load a profile first.
2. Open the **Records** tab.
3. For a profile with no authored file, upload a `.pdf`, `.txt`, `.docx`, or `.md` note.
4. For an authored profile, choose **View this profile's source record**.

Expected result: the note text is stored for this profile. The saved profile fields stay as they were when you saved or loaded them. A PDF also shows **PDF text layer and OCR**.

The uploader accepts those four extensions. Save a FHIR or C-CDA packet as plain text before upload.
