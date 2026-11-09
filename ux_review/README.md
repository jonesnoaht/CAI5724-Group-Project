# Close to Home flow review

This package reviews the visit, then keeps a report the next change can be scored against.

Run it from the frontend worktree:

```bash
./.venv/bin/python -m ux_review
./.venv/bin/python -c 'import tests.test_ux_flow_review as t; [getattr(t, n)() for n in dir(t) if n.startswith("test_")]'
```

`pytest` is listed in `requirements.txt` and is not installed in this worktree's `.venv`. The second command runs the same checks with the interpreter that is installed.

A blocking finding exits 1. The report is `ux_review/reports/latest.md`.

## What this run checks

It reads `streamlit_app.py`, `src/styles.css`, and `src/conflict_review_panel.py`. It does not open a browser, call a model, or send note text anywhere.

The gate is the visit contract in `contract.py`: missing fields stay empty, the clinician keeps one trial, voice starts after that keep, and criterion status stays readable. Contrast is computed from the theme hex values. A pair under 4.5:1 for normal text is a finding.

`gap` means a planned step has no screen yet. It does not fail the gate. `warn` is a UX defect that is not an honesty or contrast failure. `block` fails the gate.

## Improvement loop

1. Run the review.
2. Fix one blocking finding.
3. Run it again. That finding id must be gone, and no new block id may appear.
4. After the gate passes, a person looks at a synthetic vignette in the browser. Do not use a real chart for that pass.
5. Patient-facing wording changes only after a curator accepts them. Approving a phrase does not change model weights.
6. Do not train a reward on enrollment, persuasion, or "the patient continued."

## Which model, and which system

The job splits. One leaderboard does not answer all three parts.

**Generating or restyling the interface.** As of 1 October 2026, Design Arena blind votes put Claude Opus 5.5 first for UI design (Elo 1368), then Kimi K3 and Muse Spark 1.3. As of 8 November 2026, Model Matchbook ranks Claude Opus 5.5 first for frontend and UI on LMArena WebDev and image-to-web, and notes it is fourth on Design Arena's narrower UI-component category. Claude Sonnet 5.5 is the next pick when cost matters. A design skill changes the output: the October 2026 frontend comparison built the same briefs with and without a pinned skill. Use Opus 5.5 with the repo's honesty rules in the prompt. Do not ask it to invent eligibility language.

**Implementing this Streamlit app.** BenchLM's 7 November 2026 frontend-app-dev slice leads with GPT-5.5. That slice is code and app benchmarks (Vibe Code Bench, Design2Code, Vision2Web). BenchLM also says a coding score does not establish visual design quality. For this repository the implementer is whichever coding model can edit the worktree, fenced by this review. A prettier screen that fails `voice_before_keep` is a failed change.

**Reviewing the visit continuously.** The gate is this package. A vision model is an advisory second pass on synthetic screenshots after the gate is green. Bug0's October 2026 QA agent is the pattern to copy later, not to install as the authority: natural-language steps, cached browser actions for replay, and assertions that are re-judged every run rather than cached. Two vision models can disagree; a disagreement becomes a human item. It does not become an eligibility finding.

Grok can run this harness. Design Arena's 1 October 2026 table places Grok 4.6 around rank 15 for UI design. That is a reason not to use it as the design generator of record. It is not a reason to skip the deterministic review.

## What not to use as the system

- A fully autonomous click-agent as the gate. It can press Select and then treat a fluent explanation as success.
- Reinforcement learning on wording or display. The implementation plan rejects a reward on enrollment or persuasion.
- Weights & Biases, or any hosted experiment tracker, for this loop. The visit plan keeps patient-shaped text off public services. A local JSON report is the tracker. Hosted tracking fits public model benchmarks, not this demo.
- Design Arena rank as a clinical-safety score. Blind votes measure taste. They do not measure the keep gate.

## Later layer

When the app boots headless on the mock trial snapshot, add a Streamlit AppTest or Playwright walk of vignettes CTH-01 through CTH-15. That walk should assert the same ids this package already names. It should not replace them. Screenshot review, if added, uses a local or private vision call and synthetic pages only.
