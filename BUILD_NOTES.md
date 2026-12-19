# BinGate build notes

Build date: 2026-12-19 (UTC). Location: `/Users/efi/Hackathons/arbiter-hacks-v1/product` (fresh local git repository).

## What works (verified locally)

All acceptance checks for the local, offline judge path pass:

- **Fixture and provenance**: `data/catalog.json` has exactly 40 synthetic items, 20 fit + 20 held-out, unique ids, ground-truth paths, and deliberate confusables including Compostable PLA cold cup, greasy pizza box, batteries/electric toothbrush and mixed packaging. Provenance disclaimer is shown in the UI and README.
- **Classifier**: deterministic local linear softmax over phrase indicators in item name/descriptors/material/label/condition (`data/classifier.json`, `bingate/classifier.py`). Raw candidate-path confidences are computed from inputs; no network or external calls.
- **Always-guess baseline**: 6 of 20 held-out wrong-bin cards, including the PLA cup routed to compost (Green Cart).
- **Fit-only calibration**: monotonic remap trained only on the 20 fit items with fixed stored bin edges `[0.0, 0.62, 0.70, 0.95, 1.000001]`, Laplace-smoothed bin accuracy (`alpha=1`) and weighted isotonic regression (PAV). Stored in `artifacts/calibration.json`; `fit_calibration` rejects held-out items, and changing the fit subset changes the map.
- **Held-out selective gate**: default budget 0.25 selects threshold 0.866667, accepts 12/20 with 0/12 observed mis-sorts, abstains on 8/20, coverage 0.60, 95% Wilson upper accepted-error bound 0.242494 <= 0.25, lower accuracy bound 0.757506. Denominators shown in UI/report. Risk-coverage sweep and held-out reliability bins are computed and displayed.
- **Budget sensitivity**: budget 0.35 → threshold 0.616667, accepted 15/20, 1/15 mis-sort, abstentions 5/20, upper bound 0.298; budget 0.15 → no threshold meets budget, accepts 0/20, abstains 20/20; budget 0.60 → threshold 0.2, accepts 20/20 with 6 mis-sorts. Fixture labels never change.
- **Minimum-sample fallback**: setting minimum sample above 20 (e.g. 30) switches to fixed conservative threshold 0.85, displays an amber banner explaining held-out sample 20 < minimum 30, and reports fallback in the report JSON. Min sample exactly 20 does not fall back.
- **Sort-card UX**: clicking PLA cup shows amber ABSTAIN with top confusable compost/Green Cart, raw confidence 0.572, calibrated 0.2, gap 0.207, exactly one question ("Is the cup labeled PLA (compostable plastic) or #1 PET?"), and safe fallback with no bin assigned. Accepted cards show bin, exact rule citation from the rule pack, rule text and an illustrative impact note clearly marked not an LCA.
- **One-question resolution**: answering PLA option A appends verified descriptors, recomputes raw confidence 0.993 and calibrated score 0.867, clears threshold and promotes to ACCEPT Grey Cart (Landfill) with citation `§4.1`; counters update. Option C (not sure) stays ABSTAIN with safe fallback and does not increment resolution counter. All 8 fixture abstentions resolve with their matching option (≥6 required); the UI's "Answer all abstentions" helper shows 8/8.
- **Gate on/off**: gate off shows raw always-guess routes, accepts all 20 raw with 6 mis-sorts and 0 abstentions; the PLA cup returns to wrong Green Cart (compost), labelled `ACCEPT (WRONG BIN)` / `GATE OFF - WRONG BIN`.
- **Rule-pack authority**: UI dropdown swaps `demo_municipality.json` ↔ `demo_municipality_v2.json` without code changes. The 2027 pilot variant changes citations and adds a route override sending labeled PLA to the Green Cart pilot; answering PLA A under v2 promotes with the pilot citation `§2.4`. Editing a copied rule-pack JSON file in a temp dir also changes the visible citation with no code changes.
- **Fail closed**: missing rule pack, malformed JSON, schema-broken rule pack, missing classifier file and broken classifier weights all return a readable error and `no_advice: true`; the UI hides all cards/counters/charts and shows only the error screen. Low/no-confidence unknown item gets raw confidence 0.25, calibrated 0.2 and is rejected by the gate.
- **Deterministic validation**: `python3 validate.py` → 13/13 PASS, network socket attempts 0 (sockets disabled during checks).
- **Report command**: `python3 -m bingate.report` prints fit-only remap training with stored bin edges and fit counts, held-out-only evaluation with split counts, selected threshold, accepted/mis-sort/abstention/coverage counts, lower/upper bounds, reliability bins and the threshold sweep.
- **Assets**: 5 main screenshots from real headless-browser runs of the UI (plus 3 extra state screenshots in `screenshots/extra/`), `demo/bingate-demo.mp4` (172.5 s, 1280x720 with audio) recorded from the real local UI with locally synthesized narration (see verification note below), `DESCRIPTION.md`, `DEMO_SCRIPT.md`, `HANDOFF.md`.

## What is mocked / illustrative (permitted by the build plan)

- Synthetic 40-item catalog and ground-truth paths (fabricated for the demo; not a municipal audit).
- Illustrative rule pack for fictional Riverton and its 2027 pilot swap variant (not real municipal rules or compliance advice).
- Illustrative impact notes (rough teaching estimates; not a verified life-cycle assessment). Every accepted card and the footer state this.
- Classifier is a hand-weighted deterministic lexicon-softmax model, not a trained neural model; it is intentionally weak on confusable families so abstention is meaningful. No photo/OCR input (cut scope).
- Demo voiceover is generated locally with macOS `say`; it narrates the real UI recording, and no output on screen is simulated.

## What is left / not done

- **F6 external publication and Devpost submission**: not performed because build rules forbid pushing, deploying, publishing, signing up or sending anything. Public GitHub repo, Devpost draft/submission, logged-out URL check and entrant confirmation remain in `HANDOFF.md`; F6 is `passes: false`.
- **F1 external clause** (public repository and Devpost draft exist and are linked in handoff): the local fresh repo and handoff link placeholders exist; actual publication is the same blocked entrant account action as F6. All local F1 acceptance checks pass.
- Optional local photo/OCR, extra municipalities, accounts, persistence, analytics, hosted deployment and real LCA data are out of scope and not built.

## Deviations from SPEC

See `SPEC.md` Deviations section: only the blocked external publication/Devpost actions (build rules vs F1 last clause / F6) and the F5 video being committed locally rather than uploaded to a video host. No technical contract feature was weakened.

## How to re-verify from clean state

```bash
python3 -m bingate.report
python3 validate.py
python3 server.py            # open http://127.0.0.1:8000
python3 server.py --pack rule_packs/does_not_exist.json   # fail-closed error screen
```
