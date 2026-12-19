"""Selective prediction gate: Wilson error bound, held-out threshold sweep and
minimum-sample fallback.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence

DEFAULT_Z = 1.959963984540054  # 95% two-sided normal quantile
CONSERVATIVE_THRESHOLD = 0.85
DEFAULT_MIN_SAMPLE = 15
DEFAULT_BUDGET = 0.25
DEFAULT_FALLBACK_MESSAGE = (
    "Fallback active: held-out sample size {n} is below configured minimum {min_sample}. "
    "Using the documented fixed conservative threshold {threshold:.2f} instead of a held-out-selected threshold."
)


def wilson_upper_error(errors: int, n: int, z: float = DEFAULT_Z) -> float:
    """Upper bound of the Wilson score interval for the accepted error rate.

    Equivalently 1 - lower confidence bound on accepted accuracy.
    """
    if n <= 0:
        return 1.0
    p = errors / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    half = (z / denom) * math.sqrt(p * (1.0 - p) / n + z2 / (4.0 * n * n))
    return max(0.0, min(1.0, center + half))


def lower_confidence_bound_accuracy(errors: int, n: int, z: float = DEFAULT_Z) -> float:
    return max(0.0, 1.0 - wilson_upper_error(errors, n, z))


def evaluate_threshold(records: Sequence[Dict[str, Any]], threshold: Optional[float]) -> Dict[str, Any]:
    n_total = len(records)
    if threshold is None:
        accepted = []
    else:
        accepted = [r for r in records if float(r["calibrated"]) >= float(threshold) - 1e-12]
    n_acc = len(accepted)
    errors = sum(0 if r["correct"] else 1 for r in accepted)
    abstentions = n_total - n_acc
    upper = wilson_upper_error(errors, n_acc)
    lower_acc = 1.0 - upper if n_acc else 0.0
    return {
        "threshold": None if threshold is None else round(float(threshold), 6),
        "total": n_total,
        "accepted": n_acc,
        "accepted_denominator": n_total,
        "mis_sorts": errors,
        "mis_sorts_denominator": n_acc,
        "abstentions": abstentions,
        "abstentions_denominator": n_total,
        "coverage": round(n_acc / n_total, 6) if n_total else 0.0,
        "abstention_rate": round(abstentions / n_total, 6) if n_total else 0.0,
        "observed_error_rate": round(errors / n_acc, 6) if n_acc else 0.0,
        "error_upper_bound": round(upper, 6) if n_acc else 1.0,
        "accuracy_lower_bound": round(lower_acc, 6) if n_acc else 0.0,
        "z": DEFAULT_Z,
        "bound_method": "one-sided 95% Wilson upper bound on accepted error (= 1 - lower confidence bound on accuracy)",
    }


def sweep_thresholds(records: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    values = sorted(set(round(float(r["calibrated"]), 6) for r in records))
    return [evaluate_threshold(records, t) for t in values]


def select_gate(
    records: Sequence[Dict[str, Any]],
    budget: float,
    min_sample: int = DEFAULT_MIN_SAMPLE,
    conservative_threshold: float = CONSERVATIVE_THRESHOLD,
) -> Dict[str, Any]:
    """Select the smallest calibrated threshold whose accepted-set error upper
    bound is within budget. Fall back to a fixed conservative threshold when
    the held-out sample is below min_sample.
    """
    n_total = len(records)
    sweep = sweep_thresholds(records)
    fallback = n_total < int(min_sample)
    selected: Optional[float] = None
    fallback_message = None
    if fallback:
        selected = float(conservative_threshold)
        fallback_message = DEFAULT_FALLBACK_MESSAGE.format(
            n=n_total, min_sample=int(min_sample), threshold=selected
        )
    else:
        for row in sweep:  # ascending threshold = smallest threshold first
            if row["accepted"] > 0 and row["error_upper_bound"] <= float(budget) + 1e-12:
                selected = row["threshold"]
                break
        # Defensive: a threshold not present in the sweep could matter only at the
        # very top; sweep already contains every unique calibrated score.
    decision = evaluate_threshold(records, selected)
    decision.update({
        "budget": round(float(budget), 6),
        "min_sample": int(min_sample),
        "heldout_sample_size": n_total,
        "fallback_active": bool(fallback),
        "fallback_threshold": float(conservative_threshold),
        "fallback_message": fallback_message,
        "selected_threshold": decision["threshold"],
        "sweep": sweep,
        "meets_budget": bool(decision["accepted"] > 0 and decision["error_upper_bound"] <= float(budget) + 1e-12) if not fallback else None,
    })
    if selected is None:
        decision["note"] = (
            "No calibrated threshold meets the target error budget on this held-out sample; "
            "the gate accepts no items and abstains on all of them."
        )
    elif fallback:
        decision["note"] = fallback_message
    else:
        decision["note"] = (
            f"Selected smallest threshold {selected:.3f}: accepted {decision['accepted']}/{n_total}, "
            f"accepted mis-sorts {decision['mis_sorts']}/{decision['accepted']}, "
            f"95% upper error bound {decision['error_upper_bound']:.3f} <= budget {float(budget):.3f}."
        )
    return decision


def reliability_bins(records: Sequence[Dict[str, Any]], calibration: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Held-out reliability per stored calibration bin."""
    out: List[Dict[str, Any]] = []
    for b in calibration["bins"]:
        lo, hi = float(b["lower"]), float(b["upper"])
        rows = [
            r for r in records
            if (float(r["raw_conf"]) >= lo - 1e-12 and float(r["raw_conf"]) < hi) or (b["index"] == len(calibration["bins"]) - 1 and float(r["raw_conf"]) >= lo)
        ]
        n = len(rows)
        correct = sum(1 for r in rows if r["correct"])
        calibrated_val = float(b["calibrated_probability"])
        out.append({
            "bin": b["index"],
            "lower": lo,
            "upper": hi,
            "heldout_count": n,
            "heldout_correct": correct,
            "mean_calibrated": calibrated_val if n else None,
            "observed_accuracy": round(correct / n, 6) if n else None,
            "calibration_gap": round((correct / n) - calibrated_val, 6) if n else None,
        })
    return out
