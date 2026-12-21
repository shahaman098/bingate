# BinGate demo script (2–3 minutes)

Recorded video: `demo/bingate-demo.mp4` (real local UI, narration generated locally, no simulated outputs).

| Time | Screen action | Narration / point |
|---|---|---|
| 0:00–0:20 | Open `python3 server.py`, show top banner and disclosure strip | Synthetic 40-item fixture (20 fit / 20 held-out), illustrative fictional Riverton rule pack, text/material descriptors only, no accounts/network/paid APIs, impact notes are illustrative not an LCA. |
| 0:20–0:50 | Click **Sort 20-item basket**; show left always-guess column and right gate column | Left: 6 red `WRONG BIN` cards out of 20, including Compostable PLA cold cup routed to Green Cart (compost). Right: 12 green ACCEPT and 8 amber ABSTAIN cards. |
| 0:50–1:20 | Scroll to counters, held-out reliability diagram and risk-coverage sweep | Fit-only remap with stored bin edges. Default budget 0.25 selects threshold 0.867: accepted 12/20, mis-sorts 0/12, abstentions 8/20, coverage 60%, 95% upper error bound 0.242 <= 0.25, lower accuracy bound 0.758. |
| 1:20–1:50 | Click the amber PLA cup gate card | Amber ABSTAIN, no bin assigned, top confusable compost / Green Cart, confidence and gap, exactly one question ("Is the cup labeled PLA or #1 PET?"), safe fallback. |
| 1:50–2:10 | Click option A (Labeled PLA / compostable plastic) | Card recomputes and promotes to ACCEPT: Grey Cart (Landfill), exact rule citation §4.1, illustrative impact note marked NOT AN LCA. Counters update; resolved 1/8. |
| 2:10–2:25 | Change budget to 0.35 | Threshold moves to 0.617, accepted 15/20, mis-sorts 1/15, abstentions 5/20; fixture labels unchanged. |
| 2:25–2:33 | Set minimum held-out sample to 30 | Amber fallback banner: fixed conservative threshold 0.85 instead of held-out selection. |
| 2:33–2:45 | Reset, toggle gate off, click PLA cup | Gate off shows raw routing; PLA cup returns to wrong Green Cart (compost), proving the gate is doing real work. |
| 2:45–3:00 | Toggle gate on, swap rule pack to `demo_municipality_v2.json` | 2027 pilot banner and revised citations appear; PLA pilot route citation shown. No code edits. Close on reproducibility: README one-command path, offline validation 17/17, synthetic/illustrative disclosures. |

Reproduce every state by following README section 5. Screenshots `01`–`05` correspond to the basket comparison, PLA abstention, question resolution, budget change and gate-off proof.
