# Close to Home user-flow review

Method: source review of the Streamlit app, stylesheet, and conflict panel. This run did not open a browser and did not call a model.

Gate: fail (16 blocking findings).

## Flow

| Step | Status | Findings |
| --- | --- | --- |
| Intake | block | contrast_dark_button_label, default_age, default_city, default_note_vignette, default_sex, default_state, nav_unlabeled, chrome_hidden, contrast_dark_button_label_on_press |
| Conflict review | warn | conflict_review_raw_dict, conflict_panel_not_from_note |
| Clinician confirms the profile | warn | profile_save_unidentified |
| Criterion-level match | block | badge_text_overridden, contrast_dark_not_met_badge, contrast_dark_primary_badge, contrast_dark_uncertain_badge, contrast_light_met_badge, contrast_light_not_met_badge, contrast_light_primary_badge, contrast_dark_ribbon_badge, metric_label_size, pulse_no_reduced_motion, score_leads_results |
| Keep one trial | block | multi_keep |
| Patient explanation | pass | — |
| Voice after the keep | block | voice_before_keep, emoji_as_icon |
| Sourced questions | pass | — |
| Readable export | pass | — |
| Safety disclosure | pass | — |
| PDF text layer and OCR | gap | dual_read_absent |
| Clear run-scoped state | gap | cleanup_absent |

## Findings

### block: contrast_dark_button_label

dark button label is 2.8:1.

- File: `src/styles.css:1`
- Evidence: #ffffff on #ff6b5d
- Why: Normal text needs 4.5:1. Large text and user-interface components need 3:1. A failed pair is not a theme preference.
- Next check: contrast_ratio('#ffffff', '#ff6b5d') is at least 4.5 for text, or the control is large and at least 3:1.

### block: default_age

Age is prefilled with 62 when the note did not state an age.

- File: `streamlit_app.py:489`
- Evidence: fv.get("age") or 62
- Why: A missing field stays empty. A widget default is a chart fact the note did not state.
- Next check: The intake widgets use an empty value when the field is missing, and saving does not write the old default.

### block: default_city

City is prefilled with Gainesville.

- File: `streamlit_app.py:499`
- Evidence: fv.get("city") or "Gainesville"
- Why: A missing field stays empty. A widget default is a chart fact the note did not state.
- Next check: The intake widgets use an empty value when the field is missing, and saving does not write the old default.

### block: default_note_vignette

The notes box is prefilled with a complete synthetic patient.

- File: `streamlit_app.py:536`
- Evidence: text_area value includes a 62-year-old stage IIIA NSCLC vignette.
- Why: Save reads that box and can fill empty profile fields from it. An untouched form therefore states a diagnosis, a biomarker, and a city.
- Next check: The notes control starts empty. A save with no typed note and no upload leaves required fields missing.

### block: default_sex

Sex is prefilled with Female.

- File: `streamlit_app.py:496`
- Evidence: fv.get("sex") or "Female"
- Why: A missing field stays empty. A widget default is a chart fact the note did not state.
- Next check: The intake widgets use an empty value when the field is missing, and saving does not write the old default.

### block: default_state

State is prefilled with FL.

- File: `streamlit_app.py:500`
- Evidence: fv.get("state") or "FL"
- Why: A missing field stays empty. A widget default is a chart fact the note did not state.
- Next check: The intake widgets use an empty value when the field is missing, and saving does not write the old default.

### block: nav_unlabeled

Page navigation has an empty accessible name.

- File: `streamlit_app.py:387`
- Evidence: st.radio("", ..., label_visibility="collapsed")
- Why: The visible Navigate heading is a markdown div, not the radio's label. A screen reader reaches an unnamed radio that is the only page switch.
- Next check: The radio label is a visible name such as Page, and keyboard focus lands on that name.

### block: multi_keep

Select adds a trial to a list instead of keeping one.

- File: `streamlit_app.py:774`
- Evidence: selected_trials.append(rt)
- Why: The keep decision is one trial. A list of selections opens patient explanation for more than the kept trial.
- Next check: The select control replaces selected_trials with a one-item list, and Patient View has one trial.

### block: badge_text_overridden

A global span color override paints badge text with the theme text color.

- File: `src/styles.css:53`
- Evidence: span { color: var(--cth-text) !important } beats .cth-badge.met { color: white }.
- Why: Met, not met, and uncertain badges are spans. The intended white label loses to the important rule. On the light theme a primary badge is navy text on navy. Criterion status is then carried by color alone, or by no contrast at all.
- Next check: Computed contrast of badge text on met, not met, uncertain, and primary fills is at least 4.5:1 in both themes, after the cascade.

### block: contrast_dark_not_met_badge

dark not-met badge is 3.82:1.

- File: `src/styles.css:1`
- Evidence: #ffffff on #e74c3c
- Why: Normal text needs 4.5:1. Large text and user-interface components need 3:1. A failed pair is not a theme preference.
- Next check: contrast_ratio('#ffffff', '#e74c3c') is at least 4.5 for text, or the control is large and at least 3:1.

### block: contrast_dark_primary_badge

dark primary badge is 2.8:1.

- File: `src/styles.css:1`
- Evidence: #ffffff on #ff6b5d
- Why: Normal text needs 4.5:1. Large text and user-interface components need 3:1. A failed pair is not a theme preference.
- Next check: contrast_ratio('#ffffff', '#ff6b5d') is at least 4.5 for text, or the control is large and at least 3:1.

### block: contrast_dark_uncertain_badge

dark uncertain badge is 2.8:1.

- File: `src/styles.css:1`
- Evidence: #ffffff on #ff6b5d
- Why: Normal text needs 4.5:1. Large text and user-interface components need 3:1. A failed pair is not a theme preference.
- Next check: contrast_ratio('#ffffff', '#ff6b5d') is at least 4.5 for text, or the control is large and at least 3:1.

### block: contrast_light_met_badge

light met badge is 2.23:1.

- File: `src/styles.css:1`
- Evidence: #1a2a4a on #2d6a4f
- Why: Normal text needs 4.5:1. Large text and user-interface components need 3:1. A failed pair is not a theme preference.
- Next check: contrast_ratio('#1a2a4a', '#2d6a4f') is at least 4.5 for text, or the control is large and at least 3:1.

### block: contrast_light_not_met_badge

light not-met badge is 3.73:1.

- File: `src/styles.css:1`
- Evidence: #1a2a4a on #e74c3c
- Why: Normal text needs 4.5:1. Large text and user-interface components need 3:1. A failed pair is not a theme preference.
- Next check: contrast_ratio('#1a2a4a', '#e74c3c') is at least 4.5 for text, or the control is large and at least 3:1.

### block: contrast_light_primary_badge

light primary badge is 1.0:1.

- File: `src/styles.css:1`
- Evidence: #1a2a4a on #1a2a4a
- Why: Normal text needs 4.5:1. Large text and user-interface components need 3:1. A failed pair is not a theme preference.
- Next check: contrast_ratio('#1a2a4a', '#1a2a4a') is at least 4.5 for text, or the control is large and at least 3:1.

### block: voice_before_keep

The microphone renders before the keep gate.

- File: `streamlit_app.py:841`
- Evidence: Voice Input appears above the selected_trials emptiness check.
- Why: The visit plan starts voice only after the clinician keeps a trial. A patient can open Patient View and start listening while no trial is kept. The later info box says speech is planned for after selection, so the screen disagrees with itself.
- Next check: Start Listening is absent from the Patient View branch until after the empty-selection stop. A headless walk with no kept trial has no microphone control.

### warn: profile_save_unidentified

Saving the profile does not record who confirmed it.

- File: `streamlit_app.py:540`
- Evidence: Save patient profile has no reviewer field. The conflict form does.
- Why: The keep and the confirmation are clinician actions. An unnamed save cannot be told apart from an untouched default form.
- Next check: Profile confirmation requires a reviewer name, and the export includes that name.

### warn: conflict_review_raw_dict

Conflict evidence is shown as a Python dictionary.

- File: `src/conflict_review_panel.py:27`
- Evidence: st.write({ field, value, unit, origin, ... })
- Why: The clinician resolving two ages needs a readable comparison, not a key dump. Raw keys are a second language in the middle of the visit.
- Next check: Each candidate shows value, unit, source, and span as labeled text. The dict dump is absent.

### warn: chrome_hidden

Streamlit header, footer, and main menu are hidden.

- File: `src/styles.css:43`
- Evidence: #MainMenu, footer, header { visibility: hidden }
- Why: Hiding the header also hides Streamlit's sidebar control on a narrow screen. A community visit is often a laptop at the desk, and sometimes a smaller window.
- Next check: The sidebar can be opened from the keyboard on a 390px viewport without a hidden header control.

### warn: contrast_dark_button_label_on_press

dark button label on press is 3.5:1.

- File: `src/styles.css:1`
- Evidence: #ffffff on #e85a4c
- Why: Normal text needs 4.5:1. Large text and user-interface components need 3:1. A failed pair is not a theme preference.
- Next check: contrast_ratio('#ffffff', '#e85a4c') is at least 4.5 for text, or the control is large and at least 3:1.

### warn: contrast_dark_ribbon_badge

dark ribbon badge is 2.8:1.

- File: `src/styles.css:1`
- Evidence: #ffffff on #ff6b5d
- Why: Normal text needs 4.5:1. Large text and user-interface components need 3:1. A failed pair is not a theme preference.
- Next check: contrast_ratio('#ffffff', '#ff6b5d') is at least 4.5 for text, or the control is large and at least 3:1.

### warn: metric_label_size

Metric labels are 0.7rem, about 11px.

- File: `src/styles.css:283`
- Evidence: .cth-metric .label { font-size: 0.7rem }
- Why: Body text under 12px is hard to read at a desk visit, and these labels name the numbers the page leads with.
- Next check: Metric labels are at least 12px, and their contrast against the card is at least 4.5:1.

### warn: pulse_no_reduced_motion

The live badge pulses, and the stylesheet has no reduced-motion query.

- File: `src/styles.css:263`
- Evidence: opacity animates to 0.6 with no prefers-reduced-motion rule.
- Why: A pulsing status in a clinical list competes with the criterion the clinician is reading, and it ignores a stated motion preference.
- Next check: prefers-reduced-motion: reduce disables the pulse, and the badge stays at full opacity.

### warn: score_leads_results

Results lead with an average confidence percent.

- File: `streamlit_app.py:673`
- Evidence: Avg. match confidence is above the criterion flags.
- Why: A single green percent is easy to read as eligibility. Criterion status is the finding. The score is a rank.
- Next check: The first result summary counts met, not met, and uncertain. Confidence is secondary and labeled as a rank, not a qualification.

### warn: emoji_as_icon

Emoji stand in for icons on the page and the voice section.

- File: `streamlit_app.py:841`
- Evidence: page_icon and the Voice Input heading use emoji.
- Why: Emoji size and color change with the platform font. They are not a reliable icon, and they do not carry an accessible name beyond the surrounding text.
- Next check: Controls use SVG or text labels. The voice section heading has no emoji.

### gap: cleanup_absent

The visit has no control that clears run-scoped state after export.

- File: `streamlit_app.py:1`
- Evidence: No clear-run control in the reviewed sources.
- Why: The plan ends the visit by clearing chart copies, transcripts, and session state. The export remains.
- Next check: After download, a clear action removes session profile, notes, and transcripts, and the downloaded file is unchanged.

### gap: conflict_panel_not_from_note

The conflict panel reviews a fixed synthetic pair, not the uploaded note.

- File: `src/conflict_review_panel.py:52`
- Evidence: Caption: separate from typed intake and trial ranking.
- Why: The caption is honest. The visit flow still has no screen that reviews conflicts found in the note the clinician just uploaded.
- Next check: A note with two ages produces two candidates in this panel, and the fixed pair is labeled as a fixture only when no note conflict exists.

### gap: dual_read_absent

This screen does not compare a PDF text layer with OCR.

- File: `streamlit_app.py:1`
- Evidence: No OCR or text-layer comparison in the app or the conflict panel.
- Why: The semester plan flags disagreements between the two reads. This branch extracts one text blob.
- Next check: An uploaded PDF shows both reads, and a disagreement is a confirmation item rather than a silent winner.

## Contrast pairs under 4.5:1

| Theme | Role | Pair | Ratio | Large text 3:1 | UI 3:1 |
| --- | --- | --- | --- | --- | --- |
| light | primary badge | #1a2a4a on #1a2a4a | 1.0:1 | fail | fail |
| light | met badge | #1a2a4a on #2d6a4f | 2.23:1 | fail | fail |
| light | not-met badge | #1a2a4a on #e74c3c | 3.73:1 | pass | pass |
| dark | button label | #ffffff on #ff6b5d | 2.8:1 | fail | fail |
| dark | button label on press | #ffffff on #e85a4c | 3.5:1 | pass | pass |
| dark | primary badge | #ffffff on #ff6b5d | 2.8:1 | fail | fail |
| dark | not-met badge | #ffffff on #e74c3c | 3.82:1 | pass | pass |
| dark | uncertain badge | #ffffff on #ff6b5d | 2.8:1 | fail | fail |
| dark | ribbon badge | #ffffff on #ff6b5d | 2.8:1 | fail | fail |

