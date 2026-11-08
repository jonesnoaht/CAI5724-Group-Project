# Test intake

Use this when you want to confirm that a fictional note becomes a profile without invented fields.

## Before you start

- Stay on the Provider Dashboard.
- Use a `.txt`, `.pdf`, or `.docx` file. The uploader does not parse FHIR JSON or C-CDA XML.
- The live page uses the mock reader. It does not call a model.

## Files you can upload

| File | What it is | Expected required fields |
| --- | --- | --- |
| `data/vignettes/CTH-01.json` field `patient_notes` | Local fictional progress note | Age 67, Female, Glasgow, MT, lung cancer |
| `data/external-synthetic/jenny-m-referral.txt` | Plain-text copy of the public mCODE Jenny M. example | Age 55, Female, breast cancer. State stays empty. |
| `data/external-synthetic/eve-betterhalf-summary.txt` | Plain-text header from the fictional HL7 continuity-of-care sample | Beaverton, OR. Age and diagnosis stay empty. |

## Steps

1. Save the note as a `.txt` file if it is still inside a JSON vignette.
2. On the Provider Dashboard, upload that file.
3. Choose **Auto-fill intake form from note**.
4. Read the form. Empty required fields should stay empty.

Expected result: a field appears only when the note states it. `tests/test_intake_samples.py` checks the same three notes and an empty sentence.
