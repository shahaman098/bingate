"""Print the fit-only calibration training and held-out-only gate report.

Usage: python3 -m bingate.report [--pack FILE] [--budget 0.25] [--min-sample 15]
"""
from __future__ import annotations

import argparse
from typing import Any, Dict

from .engine import build_report


def format_report(state: Dict[str, Any]) -> str:
    cal = state["calibration"]
    gate = state["gate"]
    c = state["counters"]
    lines = []
    lines.append("BinGate calibration and selective-gate report")
    lines.append("=" * 52)
    lines.append(f"Rule pack: {state['rule_pack']['municipality']} [{state['rule_pack']['version']}] ({state['rule_pack']['file']})")
    lines.append(f"Catalog: {state['catalog']['total']} synthetic items | fit={state['catalog']['fit']} | held-out={state['catalog']['heldout']}")
    lines.append(f"Classifier: {state['classifier']['name']} v{state['classifier']['version']} (local, deterministic, no network)")
    lines.append("")
    lines.append(f"FIT-ONLY CALIBRATION REMAP (trained on split='fit', n={cal['fit_count']}; held-out items used: {cal['heldout_used_for_fit']})")
    lines.append(f"  method: {cal['method']}")
    lines.append(f"  stored bin edges: {cal['bin_edges']}")
    lines.append("  bin range            fit_n  fit_correct  empirical  calibrated")
    for b in cal["bins"]:
        emp = "n/a" if b["empirical_accuracy"] is None else f"{b['empirical_accuracy']:.3f}"
        lines.append(
            f"  [{b['lower']:.3f}, {b['upper']:.3f})   {b['fit_count']:>5}  {b['fit_correct']:>11}  {emp:>9}  {b['calibrated_probability']:.3f}"
        )
    lines.append("")
    lines.append(f"HELD-OUT-ONLY EVALUATION (split='heldout', n={state['catalog']['heldout']}; fit items scored for display only)")
    lines.append(f"  always-guess mis-sorts: {c['always_wrong']}/{c['total']} wrong-bin cards ({c['always_wrong'] / c['total']:.0%} error)")
    lines.append(f"  target error budget: {gate['budget']:.2f} | min sample: {gate['min_sample']} | held-out sample: {gate['heldout_sample_size']}")
    lines.append(f"  fallback active: {gate['fallback_active']}")
    if gate["fallback_active"]:
        lines.append(f"  fallback note: {gate['fallback_message']}")
    lines.append(f"  selected threshold: {gate['selected_threshold']}")
    lines.append(f"  accepted: {gate['accepted']}/{gate['accepted_denominator']} (coverage {gate['coverage']:.3f})")
    lines.append(f"  accepted mis-sorts: {gate['mis_sorts']}/{gate['mis_sorts_denominator']}")
    lines.append(f"  abstentions: {gate['abstentions']}/{gate['abstentions_denominator']} (abstention rate {gate['abstention_rate']:.3f})")
    lines.append(f"  lower confidence bound on accepted accuracy (95%): {gate['accuracy_lower_bound']:.3f}")
    lines.append(f"  upper confidence bound on accepted error (95% Wilson): {gate['error_upper_bound']:.3f}")
    lines.append(f"  evidence: {gate['note']}")
    lines.append("")
    lines.append("HELD-OUT RELIABILITY BINS (stored calibration bins)")
    lines.append("  bin range            heldout_n  observed_acc  mean_calibrated  gap")
    for r in state["reliability"]:
        if r["heldout_count"] == 0:
            lines.append(f"  [{r['lower']:.3f}, {r['upper']:.3f})   {r['heldout_count']:>9}  n/a           n/a              n/a")
        else:
            lines.append(
                f"  [{r['lower']:.3f}, {r['upper']:.3f})   {r['heldout_count']:>9}  {r['observed_accuracy']:.3f}         {r['mean_calibrated']:.3f}            {r['calibration_gap']:+.3f}"
            )
    lines.append("")
    lines.append("RISK-COVERAGE SWEEP (held-out thresholds, ascending)")
    lines.append("  threshold  accepted  mis_sorts  coverage  observed_err  error_upper_95  within_budget")
    for row in gate["sweep"]:
        within = "yes" if (row["accepted"] > 0 and row["error_upper_bound"] <= gate["budget"] + 1e-12) else "no"
        lines.append(
            f"  {row['threshold']:.3f}      {row['accepted']:>8}  {row['mis_sorts']:>9}  {row['coverage']:.3f}     {row['observed_error_rate']:.3f}         {row['error_upper_bound']:.3f}           {within}"
        )
    lines.append("")
    lines.append("Disclosure: catalog is synthetic; rule pack is illustrative for one demo municipality; impact notes are illustrative and not a verified LCA.")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Print BinGate calibration and gate report")
    parser.add_argument("--pack", default=None, help="rule pack filename or path (default demo_municipality.json)")
    parser.add_argument("--budget", type=float, default=0.25)
    parser.add_argument("--min-sample", type=int, default=15)
    args = parser.parse_args()
    state = build_report(pack_file=args.pack, budget=args.budget, min_sample=args.min_sample)
    print(format_report(state))


if __name__ == "__main__":
    main()
