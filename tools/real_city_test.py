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

def learned(budgets=(0.15, 0.25), min_n=30):
    """Learn the city's words from its own labels (half), pick the threshold on a quarter, test on the last quarter."""
    import collections, re
    data = json.loads((ROOT / "data" / "toronto_waste_wizard_items.json").read_text(encoding="utf-8"))["items"]
    def toks(t):
        w = re.findall(r"[a-z0-9]+", t.lower()); return w + [a + "_" + b for a, b in zip(w, w[1:])]
    rng = random.Random(42); idx = list(range(len(data))); rng.shuffle(idx); n = len(idx)
    tr = [data[i] for i in idx[: n // 2]]; ca = [data[i] for i in idx[n // 2: 3 * n // 4]]; te = [data[i] for i in idx[3 * n // 4:]]
    paths = ["recycling", "compost", "landfill", "depot"]
    cnt = {p: collections.Counter() for p in paths}; prior = collections.Counter()
    for r in tr:
        prior[r["truth_path"]] += 1; cnt[r["truth_path"]].update(set(toks(r["text"])))
    vocab = len(set().union(*cnt.values()))
    def post(t):
        ts = [x for x in toks(t) if any(x in cnt[p] for p in paths)]
        lp = {p: math.log(prior[p] / len(tr)) + sum(math.log((cnt[p][x] + 0.5) / (prior[p] + vocab * 0.5)) for x in ts) for p in paths}
        m = max(lp.values()); z = sum(math.exp(v - m) for v in lp.values())
        pr = {p: math.exp(v - m) / z for p, v in lp.items()}
        return max(pr, key=pr.get), max(pr.values()), len(ts)
    sc = [(post(r["text"]), r["truth_path"]) for r in ca]; st = [(post(r["text"]), r["truth_path"]) for r in te]
    ag = sum(c[0] != y for c, y in st)
    print(f"learned from {len(tr)} Toronto items, threshold on {len(ca)}, tested on {len(te)} untouched: always-guess wrong {ag} ({ag/len(te):.1%})")
    for budget in budgets:
        th = None
        for t in sorted({round(c[1], 4) for c, _ in sc if c[2] > 0}):
            a = [(c, y) for c, y in sc if c[2] > 0 and c[1] >= t]
            if len(a) < min_n: break
            if upper(sum(c[0] != y for c, y in a), len(a)) <= budget: th = t; break
        a = [(c, y) for c, y in st if th is not None and c[2] > 0 and c[1] >= th]; k = sum(c[0] != y for c, y in a)
        bound = f"{upper(k, len(a)):.3f}" if a else "n/a"
        print(f"  budget {budget}: gate answers {len(a)} ({len(a)/len(te):.1%}), wrong {k} ({k/max(len(a),1):.1%}), 95% upper {bound}")
        # Whole-stream outcome. Items the gate holds back get BinGate's fallback, modelled pessimistically:
        # the drop-off if a hazard word or battery/electronics cue was seen, otherwise general rubbish
        # (no clarifying question answered).
        def outcome(final, truth):
            return {"contaminants into recycling/food bins": final in ("recycling", "compost") and final != truth,
                    "recyclables or food sent elsewhere": truth in ("recycling", "compost") and final not in ("recycling", "compost"),
                    "drop-off items put in a bin": truth == "depot" and final != "depot"}
        tot_ag, tot_bg = collections.Counter(), collections.Counter()
        for (c, y), r in zip(st, te):
            if th is not None and c[2] > 0 and c[1] >= th:
                final = c[0]
            else:
                tr_ = try_item(r["text"])
                final = "depot" if tr_.get("abstain_reason") == "hazard" or (tr_.get("raw_top_path") == "depot" and tr_.get("matched_cues", {}).get("depot")) else "landfill"
            tot_bg.update({k: int(v) for k, v in outcome(final, y).items()})
            tot_ag.update({k: int(v) for k, v in outcome(c[0], y).items()})
        for key in tot_ag:
            print(f"    {key}: always-answer {tot_ag[key]}, BinGate {tot_bg[key]}")


if __name__ == "__main__":
    main()
    learned()
