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

6. Discuss that study.

   Type a question, or choose **Start Listening** and then send the filled question. The page shows the answer and its sources. The spoken reply uses the same text.

7. Optional: choose **Clear run** in the sidebar.

   Expected result: the session profile, notes, and transcripts on this screen are cleared. The saved patient store and a file already downloaded stay on disk.
