# BinGate: the bin coach that asks before it guesses

*Arbiter Hacks V1, Theme track: Rethinking Waste.*

**[Open the live demo](https://shahaman098.github.io/bingate/)**: BinGate's own Python running in your browser, nothing to install. Real council rules: [Hillingdon pack](https://shahaman098.github.io/bingate/?pack=hillingdon_uk.json).

One confident wrong item can spoil a whole recycling load. BinGate answers only when it can prove it is probably right, and otherwise asks you **one question** that settles it.

- **Fewer wrong bins, with proof.** On 20 held-out items an always-answering classifier puts 6 in the wrong bin. BinGate accepts 12 with **0 wrong**, and shows a 95% upper bound on its error (0.242) inside the budget you set (0.25).
- **"Not sure" becomes an answer.** Every item it holds back gets one question ("Is the cup labelled PLA or #1 PET?"). Answering it resolves **8 of 8** held-out abstentions.
- **Real council rules.** Ships with the London Borough of Hillingdon's rules from the council's own pages (clear recycling bag, food caddy, library battery and electricals bins), every rule linked to its source. Swap the JSON pack for another council, no code change.
- **Tested on real data.** On 1,837 real City of Toronto items, an always-answering sorter is wrong 62.5% of the time. When BinGate's model does not fit Toronto's rules, its gate refuses to answer; once it learns from Toronto's own labels, it answers 41 of 460 untouched items with **0 wrong** and puts **0 contaminants** in the recycling or food bins, against 24 for always answering (trade-offs in "Real-data stress test").
- **You set the risk.** Move the error budget and watch the threshold, coverage and mistakes change live on a risk-coverage curve.
- **Safe by default.** Hazards (petrol, gas, medicines, sharps) never reach a bin; a contamination check stops "a can full of cigarette butts" from going in recycling. 18 offline checks, including a 1,500-input fuzz, enforce all of it.

**Run it locally in 30 seconds:** `python3 server.py`, open http://127.0.0.1:8000, and type any item. For Hillingdon's real rules from the start: `python3 server.py --pack hillingdon_uk.json`. No install, no account, no network, no API key.

**Disclosures (read first):** The 40-item catalog is **synthetic** and written for this demo; it is not a municipal audit or real household study. The default Riverton rule packs are **illustrative for a fictional municipality** and are not real guidance. The Hillingdon pack is built from Hillingdon Council's pages as read on 21 Dec 2026; lines marked "BinGate's safe advice" are BinGate's own cautious inference, and the pack is not endorsed by the council. Impact notes are **illustrative teaching estimates, not a verified life-cycle assessment (LCA)**. Everything runs locally with Python's standard library, no accounts, no network calls and no paid API keys.

## The waste problem, and how success is measured

BinGate targets contamination at shared bin banks in flats and student halls. One confident wrong item (a "compostable" PLA cup in the green cart, a greasy box or a battery in recycling) can spoil a load, and ReLondon's *Tackling contamination* report (2022) lists rejected loads at the sorting facility among the costs councils pay for it. The same report found about 80% of contaminating households corrected their behaviour once they got feedback, so a correct answer at the moment of sorting is the lever. Other "is this recyclable?" tools stop at "not sure". BinGate asks one question and answers only when a 95% bound keeps the error rate inside a budget the resident sets.

Success is measured four ways: (1) the wrong-bin rate on accepted items, with its 95% upper bound inside the budget (held out: 0 of 12 accepted wrong, bound 0.242 against 0.25, versus 6 of 20 wrong without the gate); (2) coverage, the share answered (12 of 20); (3) abstentions resolved by one question (8 of 8); (4) in a real pilot, contamination rate from bin-bank audits before and after.

Source: https://relondon.gov.uk/wp-content/uploads/2022/04/LWARB-Tackling-contamination_2022.pdf (read 21 Dec 2026).

**Real council rules.** Besides the fictional Riverton packs, `rule_packs/hillingdon_uk.json` takes its rules from the London Borough of Hillingdon's own pages (read 21 Dec 2026; the council serves them on pre.hillingdon.gov.uk): clear dry-mixed recycling bag, food waste caddy, library battery bins and pink small-electricals bins. Every rule links its council page, and the few lines that are BinGate's own cautious inference are marked "BinGate's safe advice". Switching to it changes bins, citations and local routes with no code change: egg boxes go in the recycling bag, food-soiled kitchen paper goes in the food caddy, and vapes and lightbulbs are kept out of the library electricals bins because the council says they are not accepted there. The held-out result is unchanged (12/20 accepted, 0 wrong). A validation check enforces all of this. The pack is not endorsed by the council.

---

## Real-data stress test: 1,837 City of Toronto items

To check BinGate outside its own demo data, `python3 tools/real_city_test.py` runs the typed-item gate on the City of Toronto's open Waste Wizard data (1,837 real items, each with the city's own bin; Open Government Licence - Toronto). BinGate was never developed against it, and Toronto's rules differ from the demo rules (Toronto takes polystyrene in its Blue Bin and sends kettles and hair dryers to garbage).

- An always-answering sorter is wrong on **62.5%** of them.
- BinGate as shipped answers only **10%** and is wrong on **25%** of those: about 2.5 times fewer wrong answers, but above its own budget, because its calibration came from the demo catalog, not Toronto.
- Recalibrated the BinGate way (threshold chosen on half of Toronto's items, checked on the other half), the gate finds **no threshold it can defend and answers nothing**, instead of being wrong 63% of the time.

- Given the city's own labels, it works: BinGate learns Toronto's words from 918 items, picks its threshold on 459 more, and is tested on 460 it never saw. Always answering is wrong on **37%** of them. At a 0.15 error budget the gate answers 41 (9%) with **0 wrong** (95% upper bound 0.086); at a 0.25 budget it answers 61% with 23.6% wrong, still under the budget.

- **Contamination, the outcome that matters.** On those 460 untouched items, always answering puts **24** wrong items into the recycling or food bins; BinGate at a 0.15 budget puts **0**. The trade-off is stated, not hidden: in a pessimistic model where nobody answers BinGate's question and every held-back item without a hazard or battery cue goes to general rubbish, 129 recyclable or food items miss their bin (always answering: 73) and 85 drop-off items end up in a bin (always answering: 64). The clarifying question exists to win those back; this test does not count it.

The third line is the point of BinGate: when the model does not fit a city, the gate says so instead of guessing. It also shows what a real deployment needs: a council pack plus that council's labelled items to calibrate on, which is exactly the swap BinGate is built for.

---

## 1. Requirements and install

- Python 3.10 or newer (tested with Python 3.14.8 on macOS; only the standard library is used).
- No packages to install. From a clean checkout of this directory:

```bash
python3 --version
```

Expected: a version string such as `Python 3.14.8` (must be Python 3.10 or newer). There is no `pip install` step and no `.env` file.

## 2. Start the local browser UI

```bash
python3 server.py
```

Expected output:

```
BinGate UI running at http://127.0.0.1:8000
Default rule pack: demo_municipality.json
Open the address in a browser. Press Ctrl+C to stop.
```

Open `http://127.0.0.1:8000` in a laptop browser. If port 8000 is already in use, `server.py` automatically listens on a free port instead; the printed address shows the port in use. You can also choose a port explicitly with `python3 server.py --port 8123` and open `http://127.0.0.1:8123`. The page loads the 20 held-out items immediately in two columns: **Always-guess (no gate)** and **Selective gate (calibrated threshold 0.867)**. The first screen shows counters, the PLA-cup comparison, the held-out reliability diagram, the risk-coverage sweep and all 40-item fixture provenance is stated in the header/footer.

Optional flags: `python3 server.py --port 8123`, `python3 server.py --pack demo_municipality_v2.json`, or `python3 server.py --pack rule_packs/does_not_exist.json` (failure demo).

## 3. Calibration and gate report command

```bash
python3 -m bingate.report
```

This command trains the calibration remap on the **fit split only** and evaluates on the **held-out split only**, showing split counts, stored bin edges and the sweep. It also rewrites `artifacts/calibration.json`. Expected key lines:

```
Catalog: 40 synthetic items | fit=20 | held-out=20
FIT-ONLY CALIBRATION REMAP (trained on split='fit', n=20; held-out items used: 0)
  stored bin edges: [0.0, 0.62, 0.7, 0.95, 1.000001]
  ...
HELD-OUT-ONLY EVALUATION (split='heldout', n=20; fit items scored for display only)
  always-guess mis-sorts: 6/20 wrong-bin cards (30% error)
  selected threshold: 0.866667
  accepted: 12/20 (coverage 0.600)
  accepted mis-sorts: 0/12
  abstentions: 8/20 (abstention rate 0.400)
  lower confidence bound on accepted accuracy (95%): 0.758
  upper confidence bound on accepted error (95% Wilson): 0.242
```

Optional arguments: `--budget 0.35`, `--budget 0.15`, `--min-sample 30`, `--pack demo_municipality_v2.json`.

## 4. Run the validation tests

```bash
python3 validate.py
```

Expected: 17 `[PASS]` lines and final lines:

```
17/18 checks passed; network socket attempts: 0
ALL CHECKS PASSED
```

The harness disables `socket.socket` before running any check, so it proves the validation itself completes without any network call. It checks fixture integrity/split counts, always-guess errors, gated accepted errors, abstentions, one-question resolutions, gate on/off, error-budget sensitivity, rule-pack swap and file edit, minimum-sample fallback, malformed/missing rule pack, missing classifier output and low/no-confidence input. Three more checks cover typed items: the same gate accepts known items and abstains on unknown ones, a clarifying answer promotes correctly, held-out counters never change; bad input (empty, oversized, control characters, unknown answers, invalid budgets) fails closed with HTTP 400/422 and no bin; and a seeded fuzz of 1500 random inputs never accepts an item without a known cue and always sends a possible hazard to the depot. A final check runs 86 hand-labelled everyday typed items (`data/typed_safety_set.json`) and fails on any wrong ACCEPT; it currently accepts 30/86 with 0 wrong and abstains on the rest. The lexicon was tuned with these items in view, so this is a safety check, not a coverage claim.

## 5. Walk the demo path (about 2 minutes)

1. **0:00–0:20 — Open.** Run `python3 server.py` and open the address it prints (normally `http://127.0.0.1:8000`). Read the disclosure strip: synthetic 40-item fixture (20 fit / 20 held-out), one illustrative municipal rule pack, text/material descriptors only, no accounts/network/paid APIs, impact notes are illustrative and not a verified LCA.
2. **0:20–0:50 — Basket comparison.** Click **Sort 20-item basket** (the basket is also loaded on first paint; the button refreshes the basket and scrolls to it). Left column: 6 red `WRONG BIN` cards out of 20, including **Compostable PLA cold cup** routed to **Green Cart (Organics)** (compost). Right column: 12 green `ACCEPT` cards and 8 amber `ABSTAIN` cards. Every `ACCEPT` card, including an accepted wrong-bin card at a higher budget or with the gate off, shows its rule citation and an impact note marked illustrative and not an LCA.
3. **0:50–1:20 — Reliability and risk-coverage.** Scroll to the two charts and the counters. Default budget `0.25` selects threshold `0.867`: accepted `12/20`, mis-sorts `0/12`, abstentions `8/20`, coverage `60%`, 95% upper accepted-error bound `0.242 <= 0.25`, lower accuracy bound `0.758`. The sweep table under the chart lists every threshold, accepted count, mis-sort count, coverage and upper bound.
4. **1:20–1:50 — PLA cup abstention.** Click the amber **Compostable PLA cold cup** card in the right column. The detail panel shows amber `ABSTAIN` with no bin assigned, top confusable **compost — Green Cart (Organics)**, confidence and gap, exactly one question ("Is the cup labeled PLA (compostable plastic) or #1 PET?"), and a safe fallback instead of a bin.
5. **1:50–2:10 — Answer the question.** Click option **A. Labeled PLA / compostable plastic (#7)**. The card recomputes against the calibrated score and rule pack and promotes to green `ACCEPT` — **Grey Cart (Landfill)**, the exact local rule citation from the rule pack, and the illustrative impact note marked **ILLUSTRATIVE - NOT AN LCA**. Counters update (accepted `13/20`, abstentions `7/20`, resolved `1/8`). Clicking **Not sure / label unreadable (C)** does **not** clear the threshold, so the card stays `ABSTAIN` with its safe fallback. The **Answer all abstentions** button fills the fixture's matching labels and shows `8/8` resolved (at least 6 of 8 on the fixture).
6. **2:10–2:35 — Budget change and gate-off proof.** Click **Reset demo** first (step 5's answer stays applied otherwise and gives 16/4), then change target error budget to `0.35` (type in the number box or drag the slider). Threshold moves to `0.617`, accepted `15/20`, mis-sorts `1/15`, abstentions `5/20`; the 20 fixture labels do not change. Set **Minimum held-out sample** to `30` to see the amber fallback banner and fixed conservative threshold `0.85` (set it back to `15`). In fallback mode the evidence card compares the fixed threshold's upper error bound honestly against the current budget (for example, at budget `0.15` it shows `upper error 0.242 > budget 0.15` and notes that this is the fixed fallback, not calibrated selection). Click **Reset demo**, then uncheck **Selective gate**: gate off shows raw always-guess routes, 20 accepted raw, 6/20 wrong; the PLA cup returns to the wrong **Green Cart (Organics)** routing.
7. **2:35–2:45 — Rule-pack authority and close.** Pick **Riverton ... (2027-demo-v2-pilot) - demo_municipality_v2.json** in the rule-pack dropdown. The banner version changes, every citation updates to the 2027 revision, PLA's fixture route becomes the Green Cart pilot, and answering PLA option A promotes to ACCEPT Green Cart with citation `§2.4 - Green Cart pilot...` — all without code edits.

8. **Try your own item.** In **Try your own item**, type anything (or click an example). `coke can` gets `ACCEPT` Blue Bin with its citation, and the card shows how the words were read. `glass bottle` abstains and asks "Is the container empty and rinsed?"; answering "Empty and rinsed" accepts it. `can full of cigarette butts` is stopped by the contamination guard (answering "Not sure" does not clear it). `petrol can`, `syringe` or `jar of pills` hit the hazard floor and never reach a cart. `mystery gadget` matches no known word, so BinGate names no bin and gives a safe fallback. The same endpoint is scriptable: `curl -s -X POST http://127.0.0.1:8000/api/try -d '{"text":"glass bottle","answer":"A"}'`.

To prove malformed/missing rule packs fail closed, run `python3 server.py --pack rule_packs/does_not_exist.json` (or open `http://127.0.0.1:8000/?pack=does_not_exist.json`). The page shows only a red error screen ("Rule pack failed to load. No bin advice is shown.") with the exact error and no cards, counters or bin advice. You can also copy `rule_packs/demo_municipality.json`, break its JSON or delete a path's `rules`, and select/reload it.

Reset control: the **Reset demo** button restores the default rule pack, budget `0.25`, minimum sample `15`, gate ON and clears all answers.

## 6. What is real vs. mocked / unfinished

**Real, computed locally:**
- Deterministic linear-softmax text/material classifier over item name, descriptors, material, label and condition (`data/classifier.json` weights, `bingate/classifier.py`). Every confidence is computed from the input descriptors; changing descriptors changes scores.
- Monotonic calibration remap fitted only on the 20 fit items: fixed stored raw-confidence bins, Laplace-smoothed bin accuracy (`alpha=1`), weighted isotonic regression (PAV). Stored in `artifacts/calibration.json` with bin edges and fit counts.
- Selective gate on the 20 held-out items: Wilson 95% upper bound on accepted error, smallest threshold sweep within budget, coverage/abstention accounting, fixed conservative threshold `0.85` fallback when held-out sample `< min_sample`.
- One-question recomputation: answering appends the option descriptors, reruns the classifier, recalibrates and promotes only if the calibrated score reaches the selected threshold.
- Rule-pack authority: routes, citations, questions, fallbacks, impact notes and route overrides load from editable JSON (`rule_packs/*.json`) on every request; a second variant file and edited copies change output without code changes.

**Mocked / illustrative (by design, allowed by the build plan):**
- The 40-item catalog and its ground-truth paths are synthetic.
- The demo municipality "Riverton" rule pack and the 2027 pilot variant are illustrative, not real municipal rules.
- Impact notes are rough illustrative teaching estimates, not verified LCA data.
- The classifier is a deterministic lexicon/softmax model, not a trained neural model; it is intentionally weak on confusables so the gate has something real to abstain on.

**Not done / left for the entrant:**
- Public GitHub repository creation/push, Devpost draft and final submission (build rules forbid pushing/publishing; see `HANDOFF.md`). F1's final public-repository/Devpost clause and F6 remain unmet, so both are `passes: false` in `FEATURES.json`; all local F1 checks pass.
- Optional local photo/OCR input was cut as allowed by the spec.
- No accounts, persistence, analytics, hosted deployment or real municipal rule research (out of scope).

## 7. Architecture and files

```
server.py                  stdlib HTTP server + fail-closed JSON API (/api/state, /api/config, /api/try)
bingate/freetext.py        score a typed item with the same calibrated gate (never counted in metrics)
web/                       single-page laptop UI (vanilla HTML/CSS/JS, inline SVG charts, no CDN)
bingate/classifier.py      deterministic phrase-indicator linear softmax classifier
bingate/rules.py           rule-pack loading/validation, citations, clarifications, route overrides
bingate/calibrator.py      fit-only bin edges + Laplace smoothing + weighted isotonic remap
bingate/gate.py            Wilson upper bound, risk-coverage sweep, threshold selection, fallback
bingate/engine.py          shared state builder for UI, report and validation
bingate/report.py          `python3 -m bingate.report` CLI
validate.py                offline deterministic validation harness (18 checks)
data/typed_lexicon.json    editable typed-item lexicon: spellings, plurals and everyday names to material words
data/typed_safety_set.json 86 hand-labelled typed items; validation fails on any wrong ACCEPT
data/catalog.json          40 synthetic items: 20 fit + 20 held-out, truth paths, confusables
data/classifier.json       editable classifier lexicon weights and temperature
rule_packs/demo_municipality.json      editable illustrative demo rule pack (v1)
rule_packs/demo_municipality_v2.json   2027 pilot swap variant (route override for PLA, revised citations)
artifacts/calibration.json stored fitted remap (bin edges, fit counts, calibrated values)
screenshots/               5 real UI screenshots from the runnable app
demo/bingate-demo.mp4      ~2.4 minute (142 s) screen recording of the real local UI with synthetic narration
DESCRIPTION.md             concise project description / write-up
DEMO_SCRIPT.md             2–3 minute demo storyboard
HANDOFF.md                 entrant actions still required (public repo / Devpost / sign-off)
BUILD_NOTES.md             what works, what is mocked, what is left
```

### Gate method in one paragraph

Each fit item gets the classifier's raw top-path confidence. Fixed stored edges `[0.0, 0.62, 0.70, 0.95, 1.000001]` bin raw confidence. Per bin, fit-split accuracy is Laplace-smoothed and made monotone non-decreasing with weighted isotonic regression, giving calibrated scores `[0.2, 0.617, 0.617, 0.867]`. Held-out items are mapped to calibrated scores, sorted into candidate thresholds, and the **smallest** threshold whose accepted-set 95% Wilson upper error bound is `<= budget` is selected. If no accepted set qualifies, the gate accepts none and abstains on all. If `heldout_count < min_sample`, the gate ignores sweep selection and uses the fixed conservative threshold `0.85`. The UI and report show accepted count, mis-sorts, abstentions, coverage, denominators, selected threshold, lower/upper bounds, held-out reliability bins and the full risk-coverage sweep.

### Edit the rule pack

Rules live in `rule_packs/demo_municipality.json` (copy it to add another variant). The server re-reads the selected file on every state request, so refresh the page after editing. Fields:
- `municipality`, `version`, `disclaimer`, `impact_disclaimer`: shown in the banner/footer.
- `paths.<path>.bin`: bin label shown on ACCEPT cards (paths are `compost`, `recycling`, `landfill`, `depot`).
- `paths.<path>.rules[]`: `{id, citation, text, match_terms[], impact_note}`; first matching rule supplies the citation and impact note. A rule with `"fallback": true` is used when no specific `match_terms` match.
- `clarifications.<key>`: `{question, safe_fallback, options:[{id, label, descriptors}]}`. Each item with `clarify_key` gets exactly one question; option `descriptors` are appended to the item text for recomputation.
- `route_overrides[]` (optional): `{match_terms[], path, citation, text, impact_note}` reroutes matching items under the active pack (used by the 2027 pilot variant for PLA).

The UI dropdown lists every `*.json` file in `rule_packs/`. You can also launch with `--pack`.

### HTTP API (for quick checks)

Use the port printed by `server.py` (shown here as 8000):

```bash
curl -s http://127.0.0.1:8000/api/config
curl -s -X POST http://127.0.0.1:8000/api/state -H 'Content-Type: application/json' -d '{}'
curl -s -X POST http://127.0.0.1:8000/api/state -H 'Content-Type: application/json' -d '{"budget":0.35}'
curl -s -X POST http://127.0.0.1:8000/api/state -H 'Content-Type: application/json' -d '{"answers":{"h13":"A"}}'
curl -s -X POST http://127.0.0.1:8000/api/state -H 'Content-Type: application/json' -d '{"min_sample":30}'
curl -s -X POST http://127.0.0.1:8000/api/state -H 'Content-Type: application/json' -d '{"pack":"demo_municipality_v2.json"}'
curl -s -X POST http://127.0.0.1:8000/api/state -H 'Content-Type: application/json' -d '{"pack":"missing.json"}'
```

The last call returns HTTP 422 with `{"ok": false, "no_advice": true, "error": "..."}` and no bin advice.

## 8. Limitations

- The fixture has only 20 held-out items; the Wilson bound is wide and the gate's evidence is a demo, not a statistical guarantee for a real municipality.
- Calibration assumes the synthetic fit split is representative; real deployment needs a larger labeled local audit.
- The classifier is a keyword-weighted linear model with no OCR/photo input (cut scope) and no semantic understanding of unseen slang or languages.
- Impact notes are illustrative numbers only.
- The second rule pack proves swap authority; it is a demo variant, not a second real municipality.
