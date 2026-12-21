"""Score an item the resident types in, with the same calibrated gate.

The typed item has no ground truth, so it never enters any held-out metric.
It reuses the threshold and calibration remap selected for the current
rule pack, budget and minimum sample, so the judge sees the same gate that
produced the 20-item results, applied to an item it has never seen.

Safety rules on top of the gate (fail closed):
- No known material cue in the text: always ABSTAIN, never guess.
- No threshold meets the budget: always ABSTAIN.
- When hazardous drop-off is the top or second candidate on an ABSTAIN, the
  safe fallback sends the item to the depot, never to a cart.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional

from .calibrator import calibrated_score
from .classifier import classify
from .engine import RULE_DIR, build_state, resolve_pack_path
from .rules import load_rule_pack, resolve_card, routed_path

MAX_TEXT_LEN = 160
LEXICON_PATH = Path(__file__).resolve().parent.parent / "data" / "typed_lexicon.json"
_NO_SINGULAR = {"glass", "grass", "leaves", "scraps", "grounds", "eggshells", "batteries", "wipes",
                "headphones", "earbuds", "trimmings", "weeds", "flowers", "crisps", "nappies", "chips", "less", "this", "gas"}
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")

# Which clarifying question fits a typed item, checked in order.
_CLARIFY_HINTS = [
    ("device_battery", ("battery", "batteries", "vape", "e-cig", "e-cigarette", "phone", "laptop", "tablet", "toy",
                        "electronic", "power bank", "charger", "headphones", "earbuds", "watch", "device")),
    ("cup_lining", ("paper cup", "coffee cup", "takeaway cup", "takeout cup")),
    ("cup_pla_or_pet", ("cup", "pla", "bioplastic")),
    ("napkin_soiled", ("napkin", "tissue", "paper towel", "kitchen roll")),
    ("box_greasy", ("pizza", "greasy", "oily")),
    ("carton_clean", ("carton",)),
    ("bag_film_or_rigid", ("bag", "film", "wrap", "cling")),
    ("packaging_layers", ("pouch", "packaging", "wrapper", "sachet", "blister", "crisp packet")),
    ("container_empty", ("bottle", "jar", "can", "tin", "jug", "tub", "tray", "container")),
    ("paper_clean_dry", ("paper", "cardboard", "newspaper", "magazine", "box", "envelope", "leaflet", "junk mail")),
    ("food_only", ("food", "peel", "banana", "apple", "fruit", "vegetable", "bread", "rice", "pasta", "leftover", "core")),
]

# Contents or condition words that can spoil a recycling or compost load.
_CONTAMINATION = ("full of", "filled with", "half full", "with food", "with liquid", "still has", "leftover in",
                  "dirty", "greasy", "oily", "wet", "soiled", "food-soiled",
                  "cigarette", "ash", "paint", "oil", "sticky", "contaminated", "poo", "dog poo",
                  "can of", "tin of", "jar of", "bottle of", "box of", "bag of", "tub of", "pot of", "carton of")
_CLEAN_LOADS = ("recycling", "compost")

# Hazard floor: any of these and BinGate never routes the item to a cart.
_HAZARD = ("gas", "petrol", "gasoline", "diesel", "fuel", "propane", "butane", "camping gas", "lighter",
           "lighter fluid", "needle", "syringe", "sharps", "chemical", "pesticide", "weedkiller", "solvent",
           "bleach", "acid", "medicine", "pill", "pills", "tablets of", "prescription", "fire extinguisher",
           "gas canister", "canister", "aerosol", "ammunition", "firework", "fireworks", "flare", "asbestos",
           "motor oil", "antifreeze", "pool chlorine", "chlorine", "paint", "nail polish", "thermometer")
HAZARD_FALLBACK = (
    "This may be hazardous (fuel, gas, chemicals, medicines or sharps). Never put it in any cart. "
    "Take it to the Household Hazardous Depot; return medicines and sharps to a pharmacy."
)

DEPOT_FALLBACK = (
    "Not sure? This might contain a battery or electronics. Keep it out of every cart "
    "and take it to the Household Hazardous Depot."
)
UNKNOWN_FALLBACK = (
    "Not sure what this is. If it has a battery, plug or screen, take it to the Household "
    "Hazardous Depot. Otherwise use the Grey Cart (Landfill), never the Blue Bin or Green Cart."
)
GENERIC_FALLBACK = (
    "Not sure? Keep it out of the Blue Bin and Green Cart so it cannot contaminate a whole load. "
    "Use the Grey Cart (Landfill) unless the label clearly says otherwise."
)


class FreeTextError(ValueError):
    pass


def clean_text(raw: Any) -> str:
    if raw is None:
        raise FreeTextError("type an item to sort")
    if not isinstance(raw, str):
        raise FreeTextError("item text must be a string")
    text = unicodedata.normalize("NFKC", raw)
    text = _CONTROL.sub(" ", text)
    text = " ".join(text.split())
    if not text:
        raise FreeTextError("type an item to sort")
    if len(text) > MAX_TEXT_LEN:
        raise FreeTextError(f"item text must be {MAX_TEXT_LEN} characters or fewer")
    return text


def load_lexicon(path: Path = LEXICON_PATH) -> Dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list) or not isinstance(data.get("spellings"), dict):
        raise ValueError("typed lexicon must have 'spellings' and 'entries'")
    for e in data["entries"]:
        if not isinstance(e.get("match"), list) or not e["match"] or not isinstance(e.get("material"), str):
            raise ValueError("each typed lexicon entry needs a 'match' list and a 'material' string")
    return data


def _singular(word: str) -> str:
    if word in _NO_SINGULAR or len(word) <= 3:
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith(("xes", "ches", "shes", "sses")):
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def normalize(text: str, lexicon: Dict[str, Any]) -> Dict[str, Any]:
    """Lower-case, fix spellings and plurals, and look up material words.

    Returns the text the classifier reads and what the lexicon added, so the
    UI can show exactly how the typed words were interpreted.
    """
    lower = text.lower()
    for src in sorted(lexicon["spellings"], key=len, reverse=True):
        lower = re.sub(r"(?<![a-z0-9])" + re.escape(src) + r"(?![a-z0-9])", lexicon["spellings"][src], lower)
    words = re.findall(r"[a-z0-9#+\-]+", lower)
    singular = " ".join(_singular(w) for w in words)
    reading = singular if singular == lower else f"{lower} {singular}"
    materials: List[str] = []
    matched_names: List[str] = []
    # Longest phrase first, and a matched phrase is used up, so "electric toothbrush"
    # is not also read as "toothbrush" and "tin can" is not also read as "can".
    work = reading
    pairs = sorted(((m, e["material"]) for e in lexicon["entries"] for m in e["match"]), key=lambda x: -len(x[0]))
    for phrase, material in pairs:
        pat = re.compile(r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])")
        if pat.search(work):
            work = pat.sub(" ", work)
            if material not in materials:
                materials.append(material)
                matched_names.append(phrase)
    return {"reading": reading, "materials": materials, "lexicon_hits": matched_names}


def _has_word(text_lower: str, phrase: str) -> bool:
    return re.search(r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])", text_lower) is not None


def _clarify_key(text_lower: str, pack: Dict[str, Any]) -> Optional[str]:
    for key, hints in _CLARIFY_HINTS:
        if key in pack["clarifications"] and any(_has_word(text_lower, h) for h in hints):
            return key
    return None


def _decide(classifier: Dict[str, Any], item: Dict[str, Any], extra: str,
            calibration: Dict[str, Any], threshold: Optional[float]) -> Dict[str, Any]:
    raw = classify(classifier, item, extra)
    cal = calibrated_score(raw["top_conf"], calibration)
    cues = {p: hits for p, hits in raw["matched_features"].items() if hits}
    if not cues:
        reason = "no_known_cues"
    elif threshold is None:
        reason = "no_threshold"
    elif cal >= float(threshold) - 1e-12:
        reason = None
    else:
        reason = "below_threshold"
    return {"raw": raw, "calibrated": round(float(cal), 6), "cues": cues, "abstain_reason": reason}


_CONTEXT_CACHE: Dict[Any, Any] = {}


def _gate_context(pack_file, budget, min_sample, rule_dir):
    """Gate, pack and classifier for these settings, rebuilt whenever an input file changes."""
    from .engine import CATALOG_PATH, CLASSIFIER_PATH  # local import keeps the module graph flat
    from .classifier import load_classifier
    pack_path = resolve_pack_path(pack_file, rule_dir)

    def stamp(p):
        try:
            return Path(p).stat().st_mtime_ns
        except OSError:
            return None
    key = (str(pack_path), stamp(pack_path), stamp(CATALOG_PATH), stamp(CLASSIFIER_PATH), str(budget), str(min_sample))
    hit = _CONTEXT_CACHE.get(key)
    if hit is None:
        state = build_state(pack_file=pack_file, budget=budget, min_sample=min_sample,
                            gate_on=True, answers={}, rule_dir=rule_dir)
        hit = (state, load_rule_pack(pack_path), load_classifier(CLASSIFIER_PATH))
        if len(_CONTEXT_CACHE) > 64:
            _CONTEXT_CACHE.clear()
        _CONTEXT_CACHE[key] = hit
    return hit


def try_item(text: Any, pack_file: Optional[str] = None, budget: Any = 0.25, min_sample: Any = 15,
             answer: Optional[str] = None, rule_dir=RULE_DIR) -> Dict[str, Any]:
    clean = clean_text(text)
    state, pack, classifier = _gate_context(pack_file, budget, min_sample, rule_dir)
    calibration = state["calibration"]
    threshold = state["gate"]["selected_threshold"]

    norm = normalize(clean, load_lexicon())
    item: Dict[str, Any] = {"id": "typed", "name": norm["reading"], "descriptors": "",
                            "material": " ".join(norm["materials"]), "label": "", "condition": ""}
    lower = norm["reading"]
    key = _clarify_key(lower, pack)
    clar = pack["clarifications"].get(key) if key else None

    extra = ""
    answer_info = None
    if answer and clar:
        opt = next((o for o in clar["options"] if o["id"] == str(answer)), None)
        if opt is None:
            raise FreeTextError("unknown answer option for this question")
        extra = opt["descriptors"]
        answer_info = {"option_id": opt["id"], "option_label": opt["label"]}

    d = _decide(classifier, item, extra, calibration, threshold)
    raw = d["raw"]
    contamination = [w for w in _CONTAMINATION if _has_word(lower, w)]
    hazards = [w for w in _HAZARD if _has_word(lower, w)]
    # An answer only clears the guard when it actually adds information ("Not sure" adds none).
    informative_answer = bool(answer_info and extra.strip())
    if hazards and (d["abstain_reason"] is None and raw["top_path"] != "depot" or d["abstain_reason"] is not None):
        d["abstain_reason"] = "hazard"
    elif (d["abstain_reason"] is None and not informative_answer and contamination
            and routed_path(item, raw["top_path"], pack, extra) in _CLEAN_LOADS):
        d["abstain_reason"] = "contaminated"
    result: Dict[str, Any] = {
        "ok": True,
        "text": clean,
        "threshold": threshold,
        "fallback_active": state["gate"]["fallback_active"],
        "budget": state["budget"],
        "raw_top_path": raw["top_path"],
        "raw_top_conf": raw["top_conf"],
        "second_path": raw["second_path"],
        "second_conf": raw["second_conf"],
        "confidence_gap": raw["gap"],
        "calibrated": d["calibrated"],
        "matched_cues": d["cues"],
        "contamination_words": contamination,
        "hazard_words": hazards,
        "read_as": {"materials": norm["materials"], "from_words": norm["lexicon_hits"]},
        "answer": answer_info,
        "scored_in_metrics": False,
        "note": "Typed items have no ground truth and are never counted in the held-out results.",
    }
    if d["abstain_reason"] is None:
        path = routed_path(item, raw["top_path"], pack, extra)
        card = resolve_card(item, path, pack, extra)
        result.update({"decision": "ACCEPT", "path": path, "bin": card["bin"],
                       "citation": card["citation"], "rule_text": card.get("rule_text", ""), "impact_note": card["impact_note"],
                       "impact_disclaimer": card["impact_disclaimer"]})
        return result

    # With no cues the softmax is flat, so the ranked paths mean nothing.
    top_two = {raw["top_path"], raw["second_path"]} & set(d["cues"])
    if d["abstain_reason"] == "hazard":
        fallback = pack.get("fallbacks", {}).get("hazard", HAZARD_FALLBACK)
    elif "depot" in top_two or key == "device_battery":
        fallback = pack.get("fallbacks", {}).get("depot", DEPOT_FALLBACK)
    elif not d["cues"]:
        fallback = pack.get("fallbacks", {}).get("unknown", UNKNOWN_FALLBACK)
    elif clar:
        fallback = clar["safe_fallback"]
    else:
        fallback = pack.get("fallbacks", {}).get("generic", GENERIC_FALLBACK)
    reasons = {
        "no_known_cues": "None of the words match a material BinGate knows, so it will not guess.",
        "no_threshold": "No calibrated threshold meets this error budget, so the gate accepts nothing.",
        "hazard": f"The words {', '.join(repr(w) for w in hazards)} suggest something hazardous, so BinGate will not send it to any cart.",
        "contaminated": f"The words {', '.join(repr(w) for w in contamination)} suggest contents or dirt that could spoil a whole {pack['paths'][raw['top_path']]['bin']} load, so BinGate will not send it there without asking.",
        "below_threshold": f"Calibrated score {d['calibrated']:.3f} is below the threshold {float(threshold or 0):.3f}.",
    }
    options: List[Dict[str, str]] = [{"id": o["id"], "label": o["label"]} for o in clar["options"]] if clar else []
    result.update({
        "decision": "ABSTAIN",
        "abstain_reason": d["abstain_reason"],
        "reason_text": reasons[d["abstain_reason"]],
        "top_confusable_bin": pack["paths"][raw["top_path"]]["bin"] if d["cues"] else None,
        "next_bin": pack["paths"][raw["second_path"]]["bin"] if d["cues"] and raw["second_path"] else None,
        "question": clar["question"] if clar and d["abstain_reason"] != "hazard" else None,
        "question_options": options if not answer_info and d["abstain_reason"] != "hazard" else [],
        "safe_fallback": fallback,
    })
    return result
