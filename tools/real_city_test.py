"""Real-data stress test: BinGate's typed-item gate on the City of Toronto's Waste Wizard items.

Toronto's rules are not Riverton's (Toronto takes polystyrene in its Blue Bin and sends small
appliances to garbage), so this measures what happens when BinGate meets a city it was not built for.
  1. As shipped: the gate with its catalog calibration, scored against Toronto's bins.
  2. Recalibrated: choose a threshold on a random half of Toronto's items with the same 95% Wilson
     rule, then score the other half. If no threshold can be defended, the gate accepts nothing.
Data: data/toronto_waste_wizard_items.json (Open Government Licence - Toronto). Offline, deterministic.
"""
import json, math, random, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bingate.freetext import try_item

def upper(k, n, z=1.96):
    p = k / n; den = 1 + z * z / n
    return (p + z * z / (2 * n) + z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / den

def main(budget=0.25, min_n=30):
    data = json.loads((ROOT / "data" / "toronto_waste_wizard_items.json").read_text(encoding="utf-8"))
    recs = []
    for row in data["items"]:
        r = try_item(row["text"])
        recs.append({"truth": row["truth_path"], "pred": r["raw_top_path"], "gap": r.get("confidence_gap", 0.0),
                     "accepted": r["decision"] == "ACCEPT", "path": r.get("path"),
                     "eligible": r.get("abstain_reason") not in ("hazard", "no_known_cues", "contaminated")})
    n = len(recs)
    ag = sum(r["pred"] != r["truth"] for r in recs)
    acc = [r for r in recs if r["accepted"]]; k = sum(r["path"] != r["truth"] for r in acc)
    print(f"Toronto items: {n}")
    print(f"always-guess: {ag}/{n} wrong ({ag/n:.1%})")
    print(f"as shipped (catalog calibration): accepts {len(acc)} ({len(acc)/n:.1%}), wrong {k}/{len(acc)} ({k/len(acc):.1%}), 95% upper {upper(k, len(acc)):.3f}")
    rng = random.Random(42); idx = list(range(n)); rng.shuffle(idx)
    fit = [recs[i] for i in idx[: n // 2]]; hold = [recs[i] for i in idx[n // 2:]]
    th = None
    el = [r for r in fit if r["eligible"]]
    for t in sorted({round(r["gap"], 3) for r in el}):
        a = [r for r in el if r["gap"] >= t]
        if len(a) < min_n: break
        if upper(sum(r["pred"] != r["truth"] for r in a), len(a)) <= budget: th = t; break
    hold_ag = sum(r["pred"] != r["truth"] for r in hold)
    if th is None:
        print(f"recalibrated on {len(fit)} Toronto items (budget {budget}): no threshold meets the budget, so the gate accepts 0 of {len(hold)} held-out items (always-guess would be wrong on {hold_ag}, {hold_ag/len(hold):.1%})")
    else:
        a = [r for r in hold if r["eligible"] and r["gap"] >= th]; kk = sum(r["pred"] != r["truth"] for r in a)
        print(f"recalibrated threshold {th}: held-out accepts {len(a)}, wrong {kk}, 95% upper {upper(kk, len(a)):.3f}")

if __name__ == "__main__":
    main()
