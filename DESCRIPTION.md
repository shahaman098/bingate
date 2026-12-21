# BinGate: A Selective Household Sorting Coach

## Concise project description (for Devpost)

At a shared apartment bin bank, residents hold ambiguous items such as compostable PLA cups, greasy pizza boxes, batteries and mixed packaging. An always-answering classifier guesses a bin even when it is confused: on our synthetic 20-item held-out basket it sends 6 of 20 items to the wrong bin, including routing a compostable PLA cup to compost.

BinGate adds a calibrated selective gate. A local deterministic text/material classifier emits raw path confidences. A monotonic calibration remap is fitted on a separate 20-item fit split using stored bin edges and isotonic regression. On the 20 held-out items the gate sweeps thresholds and selects the smallest threshold whose accepted-set 95% Wilson upper error bound fits the user's target error budget. At the default 0.25 budget it accepts 12 items with 0 observed mis-sorts, abstains on 8, and shows the threshold and lower-bound evidence. Each ACCEPT sort card gives the bin, the exact local rule citation and an illustrative impact note. Each ABSTAIN card gives the top confusable path, confidence gap, one clarifying question and a safe fallback instead of a bin.

Answering the PLA cup question ("Is the cup labeled PLA or #1 PET?") recomputes the classifier and calibrated score; it promotes the card to ACCEPT only if it clears the selected threshold, otherwise the card stays abstained with its safe fallback. Moving the error budget moves the threshold, coverage and abstention count. Setting the minimum held-out sample above 20 switches to a documented fixed conservative fallback and says so on screen. Toggling the gate off restores the raw wrong compost routing for the PLA cup. Swapping the editable rule-pack JSON file changes citations and routes with no code edits, and a malformed or missing rule pack fails closed with no bin advice.

Judges can also type any item, in everyday words. "Coke can" is accepted to the Blue Bin with its rule and "vape pen" to the hazardous depot. "Glass bottle" asks "Is it empty and rinsed?" first. "Can full of cigarette butts" is held back by a contamination guard until you say it was emptied, and "Not sure" does not count as an answer. "Petrol can", "syringe" or "jar of pills" never reach any cart: a hazard floor sends them to the depot or pharmacy. Something BinGate has never heard of gets no bin, just a safe fallback. Typed items are never counted in the held-out results.

Everything is local and offline: Python standard-library server, vanilla browser UI, inline SVG charts, no accounts, no network calls, no paid APIs. A deterministic validation command runs 18 checks with sockets disabled, including a seeded fuzz of 1500 random typed inputs and 86 hand-labelled everyday items that must get zero wrong ACCEPTs (30 accepted, the rest abstained).

## What is mocked / illustrative

- The 40-item catalog (20 fit, 20 held-out) is synthetic.
- The Riverton rule pack and 2027 pilot variant are illustrative for one fictional demo municipality, not real municipal guidance.
- Impact notes are illustrative teaching estimates, not a verified life-cycle assessment (LCA).
- The demo video narration is a synthetic text-to-speech voice (Kokoro), generated locally.
- The classifier is a deterministic keyword-weighted linear softmax model over text/label/material descriptors, not a trained neural network.

## Tech stack

Python 3 standard library, vanilla HTML/CSS/JS, inline SVG, JSON rule packs and fixture. Optional demo-recording helper uses Playwright, ffmpeg and a local Kokoro text-to-speech voice but is not needed to run or test the project.

## Links

- Local repository: this directory (fresh git repository initialized for this build).
- Screenshots: `screenshots/01-basket-comparison.png` through `screenshots/05-gate-off.png`.
- Demo video: `demo/bingate-demo.mp4` (~2.8 minutes, recorded from the real local UI).
- Public GitHub repository and Devpost submission: pending entrant account actions (see `HANDOFF.md`); the build rules for this session prohibited pushing or publishing.


Besides the fictional Riverton packs, BinGate ships a real rule pack for the London Borough of Hillingdon, built from the council's own pages (21 Dec 2026), with every rule linking its source and BinGate's own inferences marked as such. Switching packs changes bins, citations and local routes without code changes; held-out results are unchanged. Not endorsed by the council.
