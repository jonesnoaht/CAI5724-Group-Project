# Walk the visit

Use this when you want to see the current pages on the running app.

The screenshots in `docs/images/` are from an earlier Provider Dashboard.

## Before you start

- Open the app with [Open the app](quickstart.md).
- Stay on the page radio labeled **Page**.

## Steps

1. Open **Patient workspace**.

   With no saved profile, the page shows **Profile start**. Choose **Create a new profile** or **Select an existing profile**.

2. Save a profile.

   **Create a new profile** asks for age, sex, diagnosis, city, and state, then **Review profile**, then **Save profile**. **Select an existing profile** lists the authored files and loads the one you choose with **Use this profile**.

   Expected result: the page shows the saved profile, then the tabs **Records** and **Conflict review**.

3. Open **Records**.

   An authored profile offers **View this profile's source record**. A profile you created on this visit offers an uploader for `.pdf`, `.txt`, `.docx`, and `.md`. A PDF shows the text layer and the OCR read.

4. Open **Conflict review**.

   With a note stored, choose **Scan the ingested note**. The tab reports age and creatinine mentions that disagree. **Record this resolution** stores the choice for this session.

5. Open **Matching**.

   Set **Search radius (miles)**. The control starts at 100. When the authored file stored a radius from 10 to 3000, that value is the starting number. Choose **Find matching trials**.

   Keep one study with the button on its card. **Discuss selected trials** then accepts a question for that study. **Start Listening** is on that pane after a study is kept.

6. Optional: choose **Clear run** in the sidebar.

   Expected result: the session profile, notes, and transcripts are gone. A file already downloaded stays on disk.
