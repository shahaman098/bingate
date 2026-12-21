# BinGate build notes

Build date: 2026-12-19 (UTC). Location: fresh local git repository.

## What works (verified locally)

All acceptance checks for the local, offline judge path pass:

- **Fixture and provenance**: `data/catalog.json` has exactly 40 synthetic items, 20 fit + 20 held-out, unique ids, ground-truth paths, and deliberate confusables including Compostable PLA cold cup, greasy pizza box, batteries/electric toothbrush and mixed packaging. Provenance disclaimer is shown in the UI and README.
- **Classifier**: deterministic local linear softmax over phrase indicators in item name/descriptors/material/label/condition (`data/classifier.json`, `bingate/classifier.py`). Raw candidate-path confidences are computed from inputs; no network or external calls.
- **Always-guess baseline**: 6 of 20 held-out wrong-bin cards, including the PLA cup routed to compost (Green Cart).
- **Fit-only calibration**: monotonic remap trained only on the 20 fit items with fixed stored bin edges `[0.0, 0.62, 0.70, 0.95, 1.000001]`, Laplace-smoothed bin accuracy (`alpha=1`) and weighted isotonic regression (PAV). Stored in `artifacts/calibration.json`; `fit_calibration` rejects held-out items, and changing the fit subset changes the map.
- **Held-out selective gate**: default budget 0.25 selects threshold 0.866667, accepts 12/20 with 0/12 observed mis-sorts, abstains on 8/20, coverage 0.60, 95% Wilson upper accepted-error bound 0.242494 <= 0.25, lower accuracy bound 0.757506. Denominators shown in UI/report. Risk-coverage sweep and held-out reliability bins are computed and displayed.
- **Budget sensitivity**: budget 0.35 → threshold 0.616667, accepted 15/20, 1/15 mis-sort, abstentions 5/20, upper bound 0.298; budget 0.15 → no threshold meets budget, accepts 0/20, abstains 20/20; budget 0.60 → threshold 0.2, accepts 20/20 with 6 mis-sorts. Fixture labels never change.
- **Minimum-sample fallback**: setting minimum sample above 20 (e.g. 30) switches to fixed conservative threshold 0.85, displays an amber banner explaining held-out sample 20 < minimum 30, and reports fallback in the report JSON. Min sample exactly 20 does not fall back. The evidence card compares the fixed threshold's upper error bound truthfully against the current budget; at budget 0.15 it shows `upper error 0.242 > budget 0.15` and identifies the fixed fallback, not calibrated selection.
- **Sort-card UX**: clicking PLA cup shows amber ABSTAIN with top confusable compost/Green Cart, raw confidence 0.572, calibrated 0.2, gap 0.207, exactly one question ("Is the cup labeled PLA (compostable plastic) or #1 PET?"), and safe fallback with no bin assigned. Accepted cards show bin, exact rule citation from the rule pack, rule text and an illustrative impact note clearly marked not an LCA. Every ACCEPT basket card, including accepted wrong-bin cards at budget 0.35 and raw gate-off cards, shows its citation and the impact tag/non-LCA note. The **Sort 20-item basket** button refreshes state and scrolls to the basket without a DOM error.
- **One-question resolution**: answering PLA option A appends verified descriptors, recomputes raw confidence 0.993 and calibrated score 0.867, clears threshold and promotes to ACCEPT Grey Cart (Landfill) with citation `§4.1`; counters update. Option C (not sure) stays ABSTAIN with safe fallback and does not increment resolution counter. All 8 fixture abstentions resolve with their matching option (≥6 required); the UI's "Answer all abstentions" helper shows 8/8.
- **Gate on/off**: gate off shows raw always-guess routes, accepts all 20 raw with 6 mis-sorts and 0 abstentions; the PLA cup returns to wrong Green Cart (compost), labelled `ACCEPT (WRONG BIN)` / `GATE OFF - WRONG BIN`.
- **Rule-pack authority**: UI dropdown swaps `demo_municipality.json` ↔ `demo_municipality_v2.json` without code changes. The 2027 pilot variant changes citations and adds a route override sending labeled PLA to the Green Cart pilot; answering PLA A under v2 promotes with the pilot citation `§2.4`. Editing a copied rule-pack JSON file in a temp dir also changes the visible citation with no code changes.
- **Fail closed**: missing rule pack, malformed JSON, schema-broken rule pack, missing classifier file and broken classifier weights all return a readable error and `no_advice: true`; the UI hides all cards/counters/charts and shows only the error screen. Low/no-confidence unknown item gets raw confidence 0.25, calibrated 0.2 and is rejected by the gate.
- **Deterministic validation**: `python3 validate.py` → 17/17 PASS, network socket attempts 0 (sockets disabled during checks).
- **Report command**: `python3 -m bingate.report` prints fit-only remap training with stored bin edges and fit counts, held-out-only evaluation with split counts, selected threshold, accepted/mis-sort/abstention/coverage counts, lower/upper bounds, reliability bins and the threshold sweep.
- **Assets**: 5 main screenshots from real headless-browser runs of the UI (plus 3 extra state screenshots in `screenshots/extra/`), `demo/bingate-demo.mp4` (172.5 s, 1280x720 with audio) recorded from the real local UI with locally synthesized narration (see verification note below), `DESCRIPTION.md`, `DEMO_SCRIPT.md`, `HANDOFF.md`.

## Review fixes (verified after fix)

- **Review finding 1 — README start command on occupied port 8000**: Reproduced `python3 server.py` exiting 1 with `OSError: [Errno 48] Address already in use` while an unrelated `uvicorn app:app --host 127.0.0.1 --port 8000` process owned port 8000. `server.py` now falls back to an OS-assigned free port when the default port 8000 is busy (an explicit `--port` still uses that port); the printed URL shows the actual port. Verified `python3 server.py` started and printed `BinGate UI running at http://127.0.0.1:53314`, `GET /` returned 200, and explicit `--port` startup, `python3 validate.py` (13/13, 0 network socket attempts) and `python3 -m bingate.report` all still pass. README updated to describe the fallback and use the printed address.
- **Demo step 2 — Sort 20-item basket**: `web/app.js` now finds the basket section with a real query selector and scrolls to it after refreshing. With `python3 server.py --port 8123` running, a temporary linkedom DOM harness (scratch only; removed afterward) executed the served HTML/JS against the real HTTP API. `sort` printed initial 20/20 lists, wrong=6, accepted=12/20, abstentions=8/20; `SORT CLICK ERROR: none`, `UNHANDLED REJECTIONS: 0`, `SCROLLED TO BASKET: true`.
- **F2 fallback evidence comparison**: `web/app.js` now compares the fixed fallback threshold's upper error bound to the active budget instead of always printing `<= budget`. At budget 0.15 and minimum sample 30 the harness printed the fallback banner, `DISPLAYED EVIDENCE: upper error 0.242 > budget 0.15`, `DISPLAYED EVIDENCE SUB: lower accuracy bound 0.758 (95% Wilson); fixed conservative fallback threshold 0.85, not calibrated selection`, and counters accepted=12/20, mis-sorts=0/12. Default budget 0.25 still shows `upper error 0.242 <= budget 0.25`.
- **F3 impact disclosure on every ACCEPT card**: `web/app.js` now renders the `impact-tag` and illustrative impact note on the accepted wrong-bin card branch too. At budget 0.35 the harness found the `ACCEPT (WRONG BIN)` card with impact tag=true, non-LCA disclosure=true, impact note=true. All accepted cards at default budget, budget 0.35, after Answer all abstentions (20 accepted, 0 mis-sorts, resolved 8/8), and with gate off had citation and non-LCA impact disclosure; the full DOM walkthrough had 0 unhandled rejections. PLA option C stayed ABSTAIN/resolved 0/8, option A promoted to ACCEPT Grey Cart (Landfill) at 13/20 accepted/resolved 1/8, and v2 pack swap updated the banner. `python3 validate.py` still passed 13/13 with 0 network socket attempts, and `python3 -m bingate.report` still matched the expected output.

## Review findings not reproduced

- **Finding 2 / F1 local thin slice**: Local checks pass, not a code defect. Ran `python3 validate.py` → 13/13 PASS, 0 network socket attempts; `python3 -m bingate.report` printed the expected fit-only remap and held-out split counts. With `python3 server.py --port 8123` running, `curl -sS -i http://127.0.0.1:8123/` returned HTTP/1.0 200 OK and `POST /api/state` returned 20 held-out items, always-guess 6/20 wrong, 12 ACCEPT / 8 ABSTAIN, threshold 0.866667; `POST /api/state {"pack":"missing.json"}` returned HTTP 422 with `ok=false`, `no_advice=true` and a readable error. The UI uses the final calibrated gate instead of the earlier provisional label, as the reviewer noted. The only unmet F1 clause is the external public repository/Devpost action below.
- **Finding 3 / F6 external clause — public repository, Devpost draft/submission, public video link and entrant sign-off**: Confirmed still absent by running `sed -n '18,32p' HANDOFF.md`, which prints `Repository URL: _to be added after step 1_` and unchecked public-repository/Devpost/submission sign-off boxes. This is an external entrant-account action prohibited by the build rules (no pushing, deploying, publishing, signing up or sending anything, and work only inside this directory), not a local source defect. Nothing was published or submitted; `HANDOFF.md` records the required steps and `FEATURES.json` marks F1 and F6 `passes: false` with this reason.

## What is mocked / illustrative (permitted by the build plan)

- Synthetic 40-item catalog and ground-truth paths (fabricated for the demo; not a municipal audit).
- Illustrative rule pack for fictional Riverton and its 2027 pilot swap variant (not real municipal rules or compliance advice).
- Illustrative impact notes (rough teaching estimates; not a verified life-cycle assessment). Every accepted card and the footer state this.
- Classifier is a hand-weighted deterministic lexicon-softmax model, not a trained neural model; it is intentionally weak on confusable families so abstention is meaningful. No photo/OCR input (cut scope).
- Demo voiceover is a synthetic voice generated locally with Kokoro (`narrate`); it narrates the real UI recording, and no output on screen is simulated.

## What is left / not done

- **F1 external clause and F6 external publication/Devpost submission**: not performed because build rules forbid pushing, deploying, publishing, signing up or sending anything. Public GitHub repo, Devpost draft/submission, logged-out URL check and entrant confirmation remain in `HANDOFF.md`; all local F1 acceptance checks pass, but F1's final public-repository/Devpost clause is unmet, so F1 and F6 are both `passes: false` in `FEATURES.json`.
- Optional local photo/OCR, extra municipalities, accounts, persistence, analytics, hosted deployment and real LCA data are out of scope and not built.

## Deviations from SPEC

See `SPEC.md` Deviations section: only the blocked external publication/Devpost actions (build rules vs F1 last clause / F6) and the F5 video being committed locally rather than uploaded to a video host. No technical contract feature was weakened.

## How to re-verify from clean state

```bash
python3 -m bingate.report
python3 validate.py
python3 server.py            # open the printed URL (normally http://127.0.0.1:8000; auto-selects a free port if 8000 is busy)
python3 server.py --pack rule_packs/does_not_exist.json   # fail-closed error screen
```

## 2026-12-21 hardening and typed items

- **Try your own item** (`bingate/freetext.py`, `POST /api/try`, UI panel): any typed item is scored with the same rule pack, calibration remap and selected threshold as the held-out basket. It is never counted in the held-out metrics. Extra fail-closed rules: no known material cue means ABSTAIN with no candidate bin; no threshold under the budget means ABSTAIN; when the hazardous depot is a real candidate (or the item looks like a device) the safe fallback is the depot, never a cart. Typed items can get the matching clarifying question and are re-scored on the answer.
- **Input hardening**: text is NFKC-normalised, control characters stripped, capped at 160 characters; empty, non-string, oversized and unknown-answer requests return HTTP 400 with `no_advice=true`. Invalid budgets (text, 0, negative, above 1, NaN, infinity) return 400.
- **Gate-off evidence**: with the gate off, the evidence card now says no error bound applies instead of repeating the gated bound.
- **Validation**: 17/17 checks (1.4 s), 0 network socket attempts, including a seeded 1500-input fuzz over classifier, lexicon and hazard words, a 46-item hand-labelled set and a 12-item hazard attack set. A mutation test (removing the no-cue guard) makes the harness fail as expected. A fresh `git clone` passes validation and serves the UI.
- **Demo video**: re-recorded with a synthetic Kokoro voice (`narrate`), tightened to fit 3 minutes, and now ends on the typed-item flow.
- **Typed-item lexicon and questions** (later on 21 Dec): `data/typed_lexicon.json` maps spellings, plurals and everyday names to material words only (never a condition). Three new clarifications in both rule packs (`paper_clean_dry`, `container_empty`, `food_only`) let typed paper, containers and food resolve with one answer; no catalog item uses them, so held-out numbers are unchanged. A contamination guard blocks recycling and compost when typed text mentions contents or dirt. A probe of 43 everyday items went from 3 accepted to about 21 with 0 wrong; it also found one wrong ACCEPT (a can full of cigarette butts to recycling), which the guard now blocks and the 46-item safety set checks. Validation 17/17.
- **Hazard floor and attack set**: a written-to-break attack set found `gas can`, `petrol can`, `lighter fluid can` and `jar of pills` routed to the Blue Bin, and "Not sure" clearing the contamination guard. Fixed with a hazard word floor (never a cart), a contents rule (`can of`, `jar of`...), and an answer only counting when it adds information. The gate context is cached per pack file and settings (keyed on file modification times), so validation runs in about 1.4 s.

- **Blind probe and longest-match lexicon** (21 Dec, ~01:45 GMT): 40 new items written with allowed bins before running. Result: 5 accepted, 1 wrong ("phone case" read as electronics and sent to the depot). Fix: the lexicon now matches the longest phrase first and uses it up, and accessories ("phone case", "laptop sleeve") rewrite to their material. After tuning: 7/40 accepted, 0 wrong. These items joined the safety set (now 86), labelled as tuned.
- **Rival check**: CurbCheck and can-i-recycle-this-here (both Rethinking Waste entries) also abstain. Neither asks a clarifying question or lets the resident set an error budget; that is BinGate's pitch now.
