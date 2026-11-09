# Review the Provider Dashboard

Use this when you want to see the conflict-review panel, the profile selector, and the intake form on the running demo.

The screenshots are from `http://10.200.2.218:8094/`. They are not a mockup.

## Before you start

- The demo is already running. If `/_stcore/health` is not `ok`, follow [Run the demo](quickstart.md) first.
- On this computer, open `http://10.200.2.218:8094/`. Classmates on the `jonesnoaht` tailnet use the address in the quickstart, not this one.
- Stay on **Provider Dashboard**.
- This page does not determine eligibility. A selected profile, a saved form, and a recorded review are not an eligibility decision.

## Steps

1. Open the Provider Dashboard.

   The sidebar **Navigate** control is already on **Provider Dashboard**. The main column lists the order: conflict review, patient intake, then match.

   ![Provider Dashboard with the step order and the start of the conflict-review panel](images/provider-dashboard.png)

2. Read the conflict-review panel under **1. Conflict review**.

   The heading is **Clinician conflict review — synthetic demonstration**. The panel uses a fixed synthetic age pair: 45 years (`synthetic-conflict-note-0`) and 47 years (`synthetic-conflict-note-1`). It does not read the uploaded note or the selected vignette.

   The warning says resolving a fact does not determine trial eligibility. **Record conflict review** stores a reviewer name and a reason for this session only. After that record, **Download last accepted synthetic review** saves a text copy of that session review, and **Reset last accepted synthetic review** forgets only that review. Neither action changes intake values, trial ranking, or trial selection. Speech cannot control the panel.

   ![Conflict-review panel showing synthetic ages 45 and 47 and the review form](images/provider-conflict-review.png)

3. Read the intake area under **2. Patient intake**.

   **Select a loaded vignette profile** lists the 15 authored synthetic profiles already on disk. Choosing one fills the form from that stored profile. It is not a reading of the note.

   An untouched form leaves age, sex, city, state, diagnosis, and the notes box empty. The search radius starts at 100 miles. That radius is a search setting, not a patient fact. **Auto-fill intake form from note** is a keyword reader. It can miss a stated fact, and it can still misread some phrases. A filled box is not proof that the note stated the fact.

   ![Intake area with the vignette selector and an empty patient form](images/provider-intake-form.png)

4. Stop there if you only needed to see the page. Do not treat **Record conflict review**, **Save patient profile**, or **Find matching trials** as an eligibility result.

Expected result: the dashboard shows the step order, the fixed synthetic age pair, the vignette selector, and an empty intake form. A recorded review is not an eligibility determination.
