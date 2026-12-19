"""Deterministic local linear classifier over text and material descriptors.

No network, no external model. Each path gets a score equal to the sum of
weights of matched binary phrase indicators, then a softmax turns scores into
raw candidate-path confidences.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


def load_classifier(path: Path) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    validate_classifier(data)
    return data


def validate_classifier(data: Any) -> None:
    if not isinstance(data, dict):
        raise ValueError("classifier file must be a JSON object")
    for key in ("paths", "weights", "temperature"):
        if key not in data:
            raise ValueError(f"classifier missing '{key}'")
    if not isinstance(data["paths"], list) or not data["paths"]:
        raise ValueError("classifier 'paths' must be a non-empty list")
    if not isinstance(data["weights"], dict):
        raise ValueError("classifier 'weights' must be an object")
    for p in data["paths"]:
        if p not in data["weights"] or not isinstance(data["weights"][p], dict):
            raise ValueError(f"classifier weights missing for path '{p}'")
    try:
        t = float(data["temperature"])
    except (TypeError, ValueError):
        raise ValueError("classifier 'temperature' must be a number")
    if t <= 0:
        raise ValueError("classifier 'temperature' must be positive")


def item_text(item: Dict[str, Any], extra: str = "") -> str:
    parts = [
        str(item.get("name", "")),
        str(item.get("descriptors", "")),
        str(item.get("material", "")),
        str(item.get("label", "")),
        str(item.get("condition", "")),
    ]
    if extra:
        parts.append(str(extra))
    return " | ".join(parts)


_TERM_CACHE: Dict[str, re.Pattern] = {}


def _term_pattern(term: str) -> re.Pattern:
    pat = _TERM_CACHE.get(term)
    if pat is None:
        escaped = re.escape(term.lower())
        pat = re.compile(r"(?<![a-z0-9])" + escaped + r"(?![a-z0-9])")
        _TERM_CACHE[term] = pat
    return pat


def _matches(text_lower: str, term: str) -> bool:
    return _term_pattern(term).search(text_lower) is not None


def classify(classifier: Dict[str, Any], item: Dict[str, Any], extra: str = "") -> Dict[str, Any]:
    """Return raw path scores, matched features and softmax confidences."""
    text = item_text(item, extra).lower()
    weights = classifier["weights"]
    paths: List[str] = list(classifier["paths"])
    scores: Dict[str, float] = {}
    matched: Dict[str, List[str]] = {}
    for p in paths:
        s = 0.0
        hits: List[str] = []
        for term, w in weights[p].items():
            if _matches(text, term):
                s += float(w)
                hits.append(term)
        scores[p] = round(s, 6)
        matched[p] = hits
    temperature = float(classifier["temperature"])
    max_s = max(scores.values())
    exps = {p: math.exp((scores[p] - max_s) / temperature) for p in paths}
    total = sum(exps.values()) or 1.0
    confidences = {p: exps[p] / total for p in paths}
    ranked = sorted(paths, key=lambda p: (-confidences[p], scores[p] * -1, p))
    top_path = ranked[0]
    top_conf = confidences[top_path]
    second_path = ranked[1] if len(ranked) > 1 else None
    second_conf = confidences[second_path] if second_path else 0.0
    return {
        "scores": scores,
        "confidences": {p: round(confidences[p], 6) for p in paths},
        "matched_features": matched,
        "ranked_paths": ranked,
        "top_path": top_path,
        "top_conf": round(top_conf, 6),
        "second_path": second_path,
        "second_conf": round(second_conf, 6),
        "gap": round(top_conf - second_conf, 6),
    }
