# Visit readings report

Date: 2026-12-04

This report covers the approved readings added to the Matching page and the evaluation notebook. Concept 8 was skipped. The ranker is the existing saved-store ranker.

## On the phone

App: `https://nixos-1.tail3ccf11.ts.net:8443/`

After **Find matching trials** and a keep, the selected trial shows:

- Decision trace and evidence key from the earlier visit work.
- Similarity margin: selected similarity minus the next displayed card.
- Allowlisted preview: diagnosis used in matching, and the saved NCT id.
- Separate `met`, `not_met`, and `uncertain` counts.
- Provider review budget, with the excess of uncertain flags. The flags stay visible.
- Session review note, kept for this profile and trial until the session ends.
- Criterion badge expansion to the complete saved wording.

Search readings show the in-scope distance distribution and the store fingerprint when that search stored them. A missing stored value is named as a gap. The top cards are not treated as the full in-scope set.

## Offline checks

`notebooks/evaluation.ipynb` has one section for each module in `src/eval_checks/`. Concepts 11–18, 20–22, 24, 26, and 28–34 are those modules. Concepts 19, 23, 25, 27, and 35–39 are the page readings above.

A check returns `gap` when its authored reference is absent. Relevance labels, partitions, themes, paraphrases, and a review-cost weight were not invented. Concepts 21 and 31 compare supplied vectors and can return `ok` from that arithmetic.

## Tests run on 2026-12-04

- Evaluation checks, page readings, notebook contract, visit identity, and visit voice: 380 passed in 8.64s.

That command used `/home/noahtjones/.hermes/worktrees/close-to-home-frontend/.venv/bin/python`. The flow review gate passed with 0 blocking findings and wrote `ux_review/reports/latest.md`.

## What is still open

The notebook sections for concepts 11–18, 20, 22, 24, 26, and 28–34 print `gap` until the authored references exist on disk. The cells that would embed the store are present and unexecuted. This report does not treat those cells as a corpus result.
