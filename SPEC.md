# BinGate: A Selective Household Sorting Coach: project spec

**The resident sees a three-second Sort card: ACCEPT with bin name, local rule line and impact note, or ABSTAIN with one question, top confusable class and safe alternative. Answering the question updates the card. A municipality can swap the editable rule-pack file; no account or network is required. for Apartment-dwelling resident sorting mixed household waste at a shared bin bank, facing ambiguous items such as compostable cups, greasy boxes, batteries and mixed packaging..**

This is the contract for the build. The builder builds to it, and the reviewer is given it with the README to decide what to check. It says what must be true when the project is done, not how to write the code. If the build has to depart from it, the departure is recorded under Deviations at the end, with the reason.

## Problem
At the bin, the resident holds an ambiguous item and must classify it using local rules they may not know. Guessing feels risky and wrong sorting contaminates a stream, while looking up a municipal page or asking an always-answering chatbot takes too long and may be confidently wrong.

## Who it is for
Apartment-dwelling resident sorting mixed household waste at a shared bin bank, facing ambiguous items such as compostable cups, greasy boxes, batteries and mixed packaging.

## Goals
- Before: an always-answer classifier sends 6 of 20 held-out items to the wrong bin, including a compostable PLA cup routed to compost, and shows no doubt. After: the calibrated selective gate accepts 12 items with 0 observed mis-sorts on the held-out basket, abstains on 8 and asks one clarifying question on each, such as whether the cup is labeled PLA or number 1 PET. The accepted card gives bin, local rule citation and illustrative impact note; the PLA cup becomes an amber ABSTAIN card with a safe alternative instead of a wrong bin.

## Out of scope
- Optional local photo/OCR input: keep the judge path on text and material/label descriptors; do not let photo capture delay T1–T4.
- Additional municipalities or rule packs beyond one editable demo rule pack and one swap variant used to prove rule-pack authority.
- Accounts, persistence, hosted deployment, analytics or multi-user sharing.
- Real municipal rule research, official LCA data or claims of verified municipal compliance.
- Mobile layout, polished branding, extra charts beyond reliability and risk-coverage, and additional classifier variants.

## Features and their checks

A feature is done when every check listed under it passes for someone following the README. Must-haves come first; should and could items are built only once every must-have passes.

### F1: Fresh repo and end-to-end thin slice: fixture, rule pack, classifier, provisional basket comparison (must)
A new local repository ready for public publication containing the 40-item synthetic catalog (20 fit, 20 held-out) with intentional confusables including PLA cup, greasy pizza box, battery and mixed packaging; an editable illustrative demo-municipality rule pack; a deterministic local text/material classifier emitting raw candidate-path confidences; and a single-command UI showing the held-out 20-item basket in parallel always-guess and provisional-gate columns. README states one-command run, fixture provenance, illustrative rule pack and non-LCA impact note disclaimer. Start external waits now: entrant signs off publishing the fresh public repository and opening a Devpost draft; reserve the 2–3 minute screen-recording slot after T4 and storyboard the demo. Only account sign-off and Devpost availability are waited on; all data and compute are local.

- [ ] From a clean clone, the README command launches locally with no network, paid keys or account. The UI loads exactly 20 held-out items. The always-guess column shows 6/20 wrong-bin cards, including the PLA cup routed to compost. The provisional-gate column visibly separates accepted and abstained cards and labels itself provisional. A malformed or missing rule pack fails closed with a readable message and shows no bin advice. The public repository and Devpost draft exist and are linked in the handoff note.

### F2: Held-out calibrated selective gate, risk-coverage sweep and sample-size fallback (must)
Replace the provisional threshold with the full selective gate: fit a monotonic calibration remap with stored bin edges using only the 20 fit items; evaluate held-out reliability bins and risk-coverage; sweep acceptance thresholds on the 20 held-out items; select the smallest threshold whose accepted-set error lower confidence bound stays within the editable target error budget; report accepted count, mis-sorts, abstentions, coverage and denominators; and fall back to a fixed conservative threshold when held-out sample size is below the configured minimum. Expose the budget control, threshold marker, reliability diagram and risk-coverage curve in the UI.

- [ ] README command shows fit-only remap training and held-out-only evaluation with split counts and stored bin edges. Under the default budget the gate accepts 12 items with 0 observed accepted mis-sorts, abstains on 8, and displays the selected threshold and lower-bound evidence. Moving the target error budget up or down changes the threshold, coverage and abstention count without changing fixture labels. Setting the minimum sample above the available held-out count switches to the documented conservative fallback and says so on screen.

### F3: Resident Sort-card UX, one-question resolution and rule-pack authority (must)
Final ACCEPT and ABSTAIN cards. ACCEPT shows the rule-pack bin/path, exact local rule citation and editable illustrative impact note. ABSTAIN shows the top confusable path, confidence gap, one clarifying question and safe fallback. Answering the question recomputes the card and promotes it only if the calibrated score clears the selected threshold; otherwise it remains abstained with the safe fallback. Add the gate on/off toggle and support swapping the editable rule-pack file without code changes.

- [ ] Clicking the PLA cup shows an amber ABSTAIN card with the compost path as the top confusable, a confidence gap, one material question and a safe fallback instead of a bin. Answering the question updates the card and counters; insufficient answers do not force acceptance. Every accepted card contains a rule citation and the clearly marked illustrative-not-LCA impact note. Toggling the gate off reproduces the wrong compost routing for the PLA cup. Swapping to a second rule-pack variant changes the visible citation and/or route without code edits.

### F4: Deterministic validation harness and failure-handling hardening (should)
A README-runnable validation command plus deterministic test coverage for the held-out fixture and failure cases: fixture integrity and split counts, always-guess errors, gated accepted errors, abstention count, one-question resolutions, gate on/off behavior, error-budget sensitivity, rule-pack swap, minimum-sample fallback, malformed rule pack, missing classifier output and low/no-confidence input.

- [ ] Running the documented validation command from a clean clone passes all checks: always-guess 6/20 wrong; gated accepted mis-sorts 0/12; abstentions 8; at least 6 of 8 abstentions resolved by one question on the fixture; budget change alters threshold, coverage and abstentions; gate-off restores the PLA-cup error; malformed inputs fail safely without bin advice; validation completes without any network call.

### F5: Judge-facing README, project description, screenshots and 2–3 minute demo video (should)
Public-repository documentation and submission assets: concise project description; README with judge quickstart, architecture, synthetic-fixture and illustrative-rule-pack disclosure, gate method, limitations and rule-pack edit instructions; 3–5 screenshots of the actual always-guess versus gate comparison, PLA-cup abstention, question resolution and budget-change state; and a 2–3 minute video recorded from the real local UI using the demo script, with no simulated outputs.

- [ ] All assets exist in the repository or linked submission draft. The video is 2–3 minutes, shows the real runnable UI and includes the PLA-cup abstention, question resolution, budget change and gate-off proof. Screenshots match states reproducible by the README command. The description and README disclose that the catalog is synthetic, the rule pack is illustrative for one demo municipality, and impact notes are not a verified life-cycle assessment.

### F6: Final repository publication and Devpost submission sign-off (should)
Final public GitHub repository and completed Devpost submission with repository link, project description, screenshots, 2–3 minute demo video, tags/themes as applicable, and entrant confirmation that the submission page rules match the prepared artifacts. Confirm the fresh-build statement and absence of secrets or private dependencies.

- [ ] A logged-out browser can open the public repository, README and demo video. A judge can follow the README without credentials or paid APIs. Devpost shows the submitted repository, description, screenshots and video, and the submission confirmation is recorded before 21 Dec 2026 05:00 UTC. Entrant confirms official submission requirements shown on the Devpost page at submission time.

## Demo path

What a judge is shown, in order. It should take about two minutes.

1. 0:00–0:20 — Open the README one-command local UI. State: this is a synthetic 40-item fixture, one illustrative municipal rule pack, text/material descriptors only, no accounts, no network, no paid APIs; impact notes are illustrative, not a verified LCA.
2. 0:20–0:50 — Click Sort 20-item basket. Left always-guess column shows 6 red wrong-bin cards out of 20, including the PLA cup routed to compost. Right gate column shows accepted green cards and amber abstention cards.
3. 0:50–1:20 — Show the held-out reliability diagram and risk-coverage sweep. Point to the selected threshold and lower-bound error evidence: 12 accepted with 0 observed accepted mis-sorts, 8 abstentions, denominators visible.
4. 1:20–1:50 — Click the PLA cup amber card. Show the top confusable path, confidence gap, exactly one question such as whether the cup is labeled PLA or #1 PET, safe fallback and local rule citation.
5. 1:50–2:10 — Answer the question. The card updates against the calibrated score and rule pack: it promotes to ACCEPT with bin, citation and illustrative impact note only if it clears the threshold; otherwise it stays ABSTAIN with the safe fallback. The resolution counter updates, with at least 6 of 8 resolutions on the fixture.
6. 2:10–2:35 — Change the target error budget. The threshold marker, coverage and abstention count move while the 20-item fixture stays unchanged. Toggle the gate off: the PLA cup returns to the wrong compost bin, proving the gate and its threshold are data-derived.
7. 2:35–2:45 — Close on reproducibility: public repository, one-command judge path, editable rule pack, synthetic fixture and clear illustrative disclaimers.

## Required technology

- **Devpost**: Required event platform; hosts project page, repo link, screenshots, description and demo video.
- **Public GitHub repository**: Required fresh artifact containing local classifier, selective gate, rule pack, fixture, local UI, README and screenshots.
- **Local browser UI**: Single-command no-account UI with laptop layout; shows Sort cards, reliability diagram, risk-coverage curve, accepted/abstain counters and question flow.
- **Selective prediction gate**: Fits and serializes monotonic calibration map and bin edges, sweeps held-out thresholds, enforces minimum sample fallback and reports abstention rate and lower-bound error.
- **Local item classifier**: Lightweight model over item text, label and material descriptors; produces raw candidate-path confidences without external calls.
- **Editable rule pack and fixture**: Demo municipality rule JSON plus deterministic item catalog supplying ground-truth demo paths and rule citations for the judge.

## How it meets the judging criteria

- **Technical execution**: Shown in the demo path; see the features above.
- **Originality**: Shown in the demo path; see the features above.
- **Impact / usefulness**: Shown in the demo path; see the features above.
- **Design / UX**: Shown in the demo path; see the features above.
- **Presentation (demo video)**: Shown in the demo path; see the features above.

## Done when

- Every must-have feature passes its acceptance checks when a reviewer follows the README.
- The demo path runs from a clean checkout without manual fixes.

## Competition facts

- Competition: Arbiter Hacks V1
- Deadline: 2026-12-21T05:00:00Z
- Today is 2026-12-19. 40 hours (1.7 days) remain until the deadline as of today.
- Must be submitted: Public GitHub repository; Project description / write-up; Demo video (about 2-3 minutes); Screenshots
- Demo requirements: A demo video of about 2-3 minutes (standard Devpost expectation, not confirmed on the event page).; The project must be runnable and demonstrable by a judge without paid API keys or private accounts.

## What the README must contain

- What the project is, in the one sentence at the top of this spec.
- Exact commands to install, start and test it from a clean checkout, and what each should print or show.
- How to walk the demo path above.
- What is mocked or stubbed, and what is not finished.

## Deviations

- **External publication, Devpost draft/submission (F1 last clause, F6)**: not performed. The build task rules forbid pushing, deploying, publishing, signing up for services or sending anything anywhere; building a fresh public GitHub repository and Devpost submission requires the entrant's accounts and explicit sign-off. A fresh local git repository, handoff note with placeholders (`HANDOFF.md`), description, screenshots and local demo video are ready. F1's local acceptance checks all pass; F6 remains `passes: false`.
- **F5 demo video hosting**: the 2–3 minute video was recorded from the real local UI and committed locally as `demo/bingate-demo.mp4` with locally synthesized narration; uploading to a video host/Devpost is part of the blocked entrant action above.

<sub>Spec source: derived from the idea and build plan (no model call).</sub>
