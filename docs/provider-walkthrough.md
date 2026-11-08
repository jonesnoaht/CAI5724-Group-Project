# Review the Provider Dashboard

Use this when you want to see the intake area and the conflict-review panel on the running demo.

The screenshots are from `http://10.200.2.218:8094/`. They are not a mockup.

## Before you start

- The demo is already running. If `/_stcore/health` is not `ok`, follow [Run the demo](quickstart.md) first.
- On this computer, open `http://10.200.2.218:8094/`. Classmates on the `jonesnoaht` tailnet use the address in the quickstart, not this one.
- Stay on **Provider Dashboard**.
- This page does not determine eligibility. A filled form, a saved profile, and a recorded review are not an eligibility decision.

## Steps

1. Open the Provider Dashboard.

   The sidebar **Navigate** control is already on **Provider Dashboard**. The main column starts with **Step 1 — Patient Intake** and the upload card.

   ![Provider Dashboard on Step 1, with the clinical-note upload card and the start of the conflict-review panel](images/provider-dashboard.png)

2. Read the intake area. You do not have to upload a file to see it.

   The upload card accepts a `.pdf`, `.txt`, or `.docx` note. **Auto-fill intake form from note** is a keyword reader. It can misread incidental words. Values already in the form in the screenshot are page defaults. They are not the conflict pair, and they are not a reading of an uploaded note.

   ![Typed intake form, including Age, Sex, City, and Save patient profile](images/provider-intake-form.png)

3. Read the conflict-review panel. It sits in **Patient details**, above the typed form.

   The heading is **Clinician conflict review — synthetic demonstration**. The panel uses a fixed synthetic age pair: 45 years (`synthetic-conflict-note-0`) and 47 years (`synthetic-conflict-note-1`). It does not read the uploaded note. Uploading a file, or leaving the uploader empty, does not change this pair.

   The warning on the panel says resolving a fact does not determine trial eligibility. **Record conflict review** can store a reviewer name and a reason for this session only. A recorded review is not an eligibility determination. It does not change intake values, trial ranking, or trial selection.

   ![Conflict-review panel showing synthetic ages 45 and 47, the review form, and the start of the intake fields](images/provider-conflict-review.png)

4. Stop there if you only needed to see the panel. Do not treat **Record conflict review** or **Save patient profile** as an eligibility result.

Expected result: the dashboard shows the upload card, the typed intake form, and the fixed synthetic age pair. A recorded review is not an eligibility determination. The page does not mark a person or a trial eligible.
