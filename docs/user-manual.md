# User manual

Use this when you want to walk the running visit from sign-in through a spoken question.

The app is `https://nixos-1.tail3ccf11.ts.net:8443/`. These docs are `https://nixos-1.tail3ccf11.ts.net/`. Testing logins are on [Open the app](quickstart.md).

## 1. Sign in

In the sidebar, choose **Sign in as patient** or **Sign in as provider**. There is no role selector.

A patient login opens that patient's saved profile. A provider login lists the saved profiles. Choose one from **Existing profile**.

Expected result: labeled fields for age, sex, diagnosis, city, and state. A field the saved profile left empty stays empty.

## 2. Read or edit the saved profile

On **Patient workspace**, the saved fields are editable. **Save record details** asks for a reviewer identity, then stores the edit for that profile.

**Visit entry** can hold a typed note, a chart file, and a photo in one step. Each input stays in its own slot. The photo is not transcribed. This entry does not answer a patient question. **Read FHIR Patient** reads name, gender, birth date, and city from a Patient JSON file. That read stays unconfirmed and does not change the saved profile.

**Saved profile and note read** compares the saved fields with an unconfirmed read of an ingested note. Matching continues to use the saved profile.

## 3. Add a note

Open **Records**. Upload a `.pdf`, `.txt`, `.docx`, or `.md` file for this profile.

A PDF shows the text layer and the OCR read. A disagreement stays visible for confirmation. An OCR library that is not installed leaves the OCR read empty.

The file remains on that profile after you sign out and sign in again.

## 4. Scan the note

Open **Conflict review**. With a note stored, choose **Scan the ingested note**.

The tab reports age and creatinine mentions that disagree. **Record this resolution** stores the choice for this session. The saved profile fields stay as saved.

On **Records**, **Ask the stored note** answers from captured sentences before a trial is kept. A sentence that was not captured stays uncaptured. When the question names a saved field, that saved value is the answer, and a disagreeing note sentence is shown beside it. A patient-facing trial question stays on Matching after one trial is kept.

## 5. Find matching trials

Open **Matching**. Set **Search radius (miles)**. Choose **Find matching trials**.

The search keeps studies whose title or condition lists the saved diagnosis and that have an open U.S. site inside the radius. Similarity orders that set. Similarity is wording closeness.

The page shows the search inputs used for that run. A later edit on Patient workspace does not change the cards from this search.

**Eligibility wording groups** sit under the cards. Similar sentences are grouped for review. A numbered cutoff stays in its own group. The grouping does not change which studies are shown or their order.

If the list is empty, the page names the gap: no stored studies, none list this diagnosis, or none inside the radius.

## 6. Keep one study

Choose the keep button on one card. That replaces the selection with that one study.

The selected trial shows:

- **Decision trace**: diagnosis listed in the title or condition, an open U.S. site, the radius comparison, and the similarity order.
- **Evidence key**: saved study facts, computed matching decisions, and generated discussion text in separate groups.
- **Selected-trial readings**: the similarity margin to the next displayed card, an allowlisted preview of the diagnosis used in matching and the saved NCT id, separate met / not_met / uncertain counts, and the stored site comparison when this search recorded it.
- **Search readings**: the in-scope distance distribution and the store fingerprint when this search stored them. A missing stored value is named as a gap. The displayed cards are not the full in-scope set.
- **Provider review budget**: a nonnegative integer. The page shows how many uncertain flags exceed that budget. The flags stay visible.
- **Session review note**: a criterion identity and an intended follow-up for this profile and trial. **Keep session review note** stores that pair for this session. It is not written into the saved profile or the discussion.
- **Criterion review**: a reviewer identity and a reason for one displayed flag. The original status and wording stay. The reason is stored beside them.
- A criterion badge shows the status and the first 60 characters, and it expands to the complete saved wording.
- **Confirmed summary**: the saved profile fields and the kept trial title and summary. A missing field says `not stored`. The ingested note is not copied into this summary.

## 7. Ask a question, by typing or by voice

**Discuss selected trials** opens after one trial is kept. The microphone is not on the page before that keep.

1. Type a question, or choose **Start Listening** and speak. A denied microphone leaves the typed question usable. The transcript fills **Ask about this selected trial**.
2. Choose **Get answer** for the typed question, or **Ask spoken question** for the transcript.
3. The page shows the answer and its sources. **Replay with captions** speaks that same checked answer again and shows it as captions. A typed answer is not spoken until you choose replay.

Both buttons call Navigator `medgemma-27b-it` for this one kept trial. Voice does not edit records, flags, or the selection. A question that asks whether someone qualifies, or that names another trial, stays on the kept-trial evidence and does not return an enrollment assurance. If Navigator does not return an answer, the page says to retry the question.

## 8. Download the reading, then clear the session

Choose **Download this visit reading** in the sidebar. The file lists the saved profile fields, the search receipt, the kept trial, and the discussion answer that are on this screen. A section with nothing stored says `not stored`.

Choose **Clear run**.

Expected result: the session profile, notes, and transcripts on this screen are cleared. The downloaded file stays on your device. The saved patient store and a file already uploaded stay on disk.

## What this checkout does not do yet

These items are in the implementation plan and are not on this page:

- C-CDA intake. A FHIR Patient JSON can be read on Visit entry, and that read does not change the saved profile.
- A private Qdrant index. Matching reads the local SQLite eligibility store.
- A public-dictionary question store, a curator-approved explanation store, and a drafter-plus-checker ensemble
- Table question answering, visual page retrieval, and a patient-facing note answer before the keep
- Pill-bottle photo transcription. A photo can be stored on Visit entry, and it is not read into a medication.
- An expanded-access suggestion when the trial list is empty. No sourced public list is stored, so the page leaves that suggestion blank.

The evaluation notebook records offline checks for the current ranker. A check with a missing authored reference prints `gap`.
