"""Monotonic calibration remap fitted only on the 20 fit-split items.

Method:
1. Use fixed stored raw-confidence bin edges.
2. In each bin, compute Laplace-smoothed accuracy: (correct + alpha)/(n + 2*alpha).
3. Apply weighted isotonic regression (pool-adjacent-violators) so the remap is
   monotone non-decreasing in raw confidence.
4. Store bin edges, per-bin fit counts, smoothed accuracies and calibrated values.

The held-out split is never read here.
"""
from __future__ import annotations

from typing import Any, Dict, List

from .classifier import classify
from .rules import effective_truth

DEFAULT_BIN_EDGES = [0.0, 0.62, 0.70, 0.95, 1.000001]
DEFAULT_ALPHA = 1.0


def bin_index(raw_conf: float, edges: List[float]) -> int:
    x = float(raw_conf)
    for i in range(len(edges) - 1):
        if edges[i] <= x < edges[i + 1]:
            return i
    if x >= edges[-1]:
        return len(edges) - 2
    return 0


def calibrated_score(raw_conf: float, calibration: Dict[str, Any]) -> float:
    idx = bin_index(raw_conf, calibration["bin_edges"])
    return float(calibration["calibrated_by_bin"][idx])


def _pav(values: List[float], weights: List[float]) -> List[float]:
    """Weighted pool-adjacent-violators for a non-decreasing fit."""
    blocks: List[List[float]] = []  # [weighted_sum, weight, count]
    for v, w in zip(values, weights):
        blocks.append([v * w, w, 1])
        while len(blocks) > 1 and (blocks[-2][0] / blocks[-2][1]) > (blocks[-1][0] / blocks[-1][1]) + 1e-12:
            b = blocks.pop()
            a = blocks.pop()
            blocks.append([a[0] + b[0], a[1] + b[1], a[2] + b[2]])
    out: List[float] = []
    for b in blocks:
        out.extend([b[0] / b[1]] * int(b[2]))
    return out


def fit_calibration(
    fit_items: List[Dict[str, Any]],
    classifier: Dict[str, Any],
    pack: Dict[str, Any],
    bin_edges: List[float] | None = None,
    alpha: float = DEFAULT_ALPHA,
) -> Dict[str, Any]:
    """Fit the monotonic remap using only fit_items."""
    edges = list(bin_edges or DEFAULT_BIN_EDGES)
    edges[0] = 0.0
    edges[-1] = 1.000001
    n_bins = len(edges) - 1
    counts = [0] * n_bins
    corrects = [0] * n_bins
    ids_by_bin: List[List[str]] = [[] for _ in range(n_bins)]
    for item in fit_items:
        if item.get("split") != "fit":
            raise ValueError("fit_calibration received a non-fit item: " + str(item.get("id")))
        result = classify(classifier, item)
        b = bin_index(result["top_conf"], edges)
        counts[b] += 1
        ok = result["top_path"] == effective_truth(item, pack)
        if ok:
            corrects[b] += 1
        ids_by_bin[b].append(str(item["id"]))
    empirical: List[float | None] = []
    smoothed: List[float] = []
    for b in range(n_bins):
        n = counts[b]
        c = corrects[b]
        empirical.append((c / n) if n else None)
        smoothed.append((c + alpha) / (n + 2 * alpha))
    # Isotonic regression over populated bins only; empty bins inherit the nearest
    # populated bin value so every stored edge still has a defined remap value.
    populated = [b for b in range(n_bins) if counts[b] > 0]
    if not populated:
        raise ValueError("calibration needs at least one fit item")
    pav_vals = _pav([smoothed[b] for b in populated], [float(counts[b]) for b in populated])
    calibrated = [0.0] * n_bins
    for b, v in zip(populated, pav_vals):
        calibrated[b] = round(float(v), 6)
    for b in range(n_bins):
        if counts[b] == 0:
            lower = [p for p in populated if p < b]
            upper = [p for p in populated if p > b]
            src = lower[-1] if lower else upper[0]
            calibrated[b] = calibrated[src]
    bins = []
    for b in range(n_bins):
        bins.append({
            "index": b,
            "lower": edges[b],
            "upper": edges[b + 1],
            "fit_count": counts[b],
            "fit_correct": corrects[b],
            "fit_ids": ids_by_bin[b],
            "empirical_accuracy": None if empirical[b] is None else round(float(empirical[b]), 6),
            "laplace_smoothed_accuracy": round(float(smoothed[b]), 6),
            "calibrated_probability": calibrated[b],
        })
    return {
        "method": "fixed stored raw-confidence bins + Laplace-smoothed bin accuracy (alpha=1) + weighted isotonic regression (PAV)",
        "fitted_on_split": "fit",
        "fit_count": len(fit_items),
        "heldout_used_for_fit": 0,
        "alpha": alpha,
        "bin_edges": [round(float(e), 6) for e in edges[:-1]] + [edges[-1]],
        "bins": bins,
        "calibrated_by_bin": calibrated,
    }
