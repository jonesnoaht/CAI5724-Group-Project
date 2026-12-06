# Walk the visit

Use this when you want to see the current pages on the running app.

The screenshots in `docs/images/` are from an earlier Provider Dashboard.

## Before you start

- Open the app with [Open the app](quickstart.md).
- Sign in with a testing login from that page.

## Steps

1. Sign in.

   **Sign in as patient** with `patient` opens record `CTH-01`. **Sign in as provider** with `provider` lists `CTH-01` and `CTH-02`.

   Expected result: the page shows that profile as labeled fields, then the tabs **Records** and **Conflict review**.

2. Read the saved fields.

   Age, sex, diagnosis, city, state, and the other authored details are labeled fields. Edit a field and save. The next sign-in shows the saved value.

3. Open **Records**.

   Upload a `.pdf`, `.txt`, `.docx`, or `.md` note or test result for this profile. A PDF shows the text layer and the OCR read.

   Expected result: the file remains on that profile after you sign out and sign in again.

4. Open **Conflict review**.

   With a note stored, choose **Scan the ingested note**. The tab reports age and creatinine mentions that disagree. **Record this resolution** stores the choice for this session.

5. Open **Matching**.

   Set **Search radius (miles)**. Choose **Find matching trials**. Keep one study with the button on its card.

   The selected trial shows a decision trace, an evidence key, and **Selected-trial readings**. Those readings are the similarity margin to the next displayed card, an allowlisted preview of the diagnosis used in matching and the saved NCT id, separate met / not_met / uncertain counts, and the stored site-distance comparison when this search already recorded it. **Search readings** shows the in-scope distance distribution and the store fingerprint when this search stored them. A missing stored value is named as a gap. The displayed cards are not used as the full in-scope set.

   **Provider review budget** is a nonnegative integer. The page shows how many uncertain flags exceed that budget. The flags stay visible.

   **Session review note** keeps a criterion identity and an intended follow-up for this profile and trial in the current session. **Keep session review note** stores that pair. Signing out drops it. The saved profile and the discussion stay unchanged.

   A criterion badge shows the status and the first 60 characters, and it expands to the complete saved wording.

6. Discuss that study.

   Type a question, or choose **Start Listening** and then send the filled question. The page shows the answer and its sources. The spoken reply uses the same text.

7. Optional: choose **Clear run** in the sidebar.

   Expected result: the session profile, notes, and transcripts on this screen are cleared. The saved patient store and a file already downloaded stay on disk.
