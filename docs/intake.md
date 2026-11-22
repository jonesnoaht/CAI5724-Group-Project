# Test intake

Use this when you want to try auto-fill on a fictional note.

## Before you start

- Stay on the Provider Dashboard.
- Use a `.txt`, `.pdf`, or `.docx` file. The uploader does not parse FHIR JSON or C-CDA XML.
- The live page uses the mock reader. It does not call a model.
- Auto-fill is a keyword reader. It can miss a stated fact, and it can still misread some phrases.
- **Select a loaded vignette profile** loads an authored synthetic profile. It does not read the uploaded note.
- An untouched form leaves age, sex, city, state, diagnosis, and notes empty.

## Files you can upload

| File | What it is | What the note contains |
| --- | --- | --- |
| `data/vignettes/CTH-01.json` field `patient_notes` | Local fictional progress note | Age 67, Female, Glasgow, MT, lung cancer |
| `data/external-synthetic/jenny-m-referral.txt` | Plain-text copy of the public mCODE Jenny M. example | Age 55, Female, breast cancer. The note does not name a state. |
| `data/external-synthetic/eve-betterhalf-summary.txt` | Plain-text header from the fictional HL7 continuity-of-care sample | Beaverton, OR. The header does not state age or a diagnosis. |

## Steps

1. Save the note as a `.txt` file if it is still inside a JSON vignette.
2. On the Provider Dashboard, upload that file.
3. Choose **Auto-fill intake form from note**.
4. Read the form. Auto-fill is a keyword reader. It can misread incidental words. An empty box is not proof that the note omitted the fact, and a filled box is not proof that the note stated it.

Expected result: the form may change. That change is a keyword match, not an eligibility determination. A recorded review on the panel above the form is also not an eligibility determination.
