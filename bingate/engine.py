"""State builder shared by the report CLI, validation harness and local UI server."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .calibrator import calibrated_score, fit_calibration
from .classifier import classify, load_classifier, validate_classifier
from .gate import (
    CONSERVATIVE_THRESHOLD,
    DEFAULT_BUDGET,
    DEFAULT_MIN_SAMPLE,
    reliability_bins,
    select_gate,
)
from .rules import (
    RulePackError,
    clarification_for,
    effective_truth,
    list_rule_packs,
    load_rule_pack,
    option_for,
    resolve_card,
    routed_path,
)

ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT / "data" / "catalog.json"
CLASSIFIER_PATH = ROOT / "data" / "classifier.json"
RULE_DIR = ROOT / "rule_packs"
ARTIFACT_PATH = ROOT / "artifacts" / "calibration.json"

REQUIRED_ITEM_FIELDS = ("id", "split", "name", "descriptors", "material", "label", "condition", "truth_path")
VALID_PATHS = ("compost", "recycling", "landfill", "depot")


class CatalogError(Exception):
    pass


class ClassifierError(Exception):
    pass


def load_catalog(path: Path = CATALOG_PATH) -> Dict[str, Any]:
    p = Path(path)
    if not p.exists():
        raise CatalogError(f"catalog file not found: {p}")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CatalogError(f"catalog is not valid JSON: {exc}")
    validate_catalog(data)
    return data


def validate_catalog(data: Any) -> None:
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise CatalogError("catalog must be an object with an 'items' list")
    items = data["items"]
    ids = set()
    splits = {"fit": 0, "heldout": 0}
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise CatalogError(f"catalog item {idx} must be an object")
        for field in REQUIRED_ITEM_FIELDS:
            if field not in item or str(item[field]).strip() == "":
                if field in ("label", "condition", "descriptors"):
                    continue
                raise CatalogError(f"catalog item {idx} missing '{field}'")
        if item["split"] not in splits:
            raise CatalogError(f"catalog item {item['id']} has invalid split '{item['split']}'")
        if item["truth_path"] not in VALID_PATHS:
            raise CatalogError(f"catalog item {item['id']} has invalid truth_path")
        if item["id"] in ids:
            raise CatalogError(f"duplicate catalog item id '{item['id']}'")
        ids.add(item["id"])
        splits[item["split"]] += 1
    if len(items) != 40:
        raise CatalogError(f"catalog must contain exactly 40 items, found {len(items)}")
    if splits["fit"] != 20 or splits["heldout"] != 20:
        raise CatalogError(f"catalog split must be 20 fit / 20 held-out, found {splits}")
    confusable = {i.get("confusable") for i in items if i.get("truth_path")}
    # Require the four named confusable families called out by the spec.
    names = " ".join(str(i.get("name", "")).lower() for i in items)
    must_names = {
        "PLA cup": "compostable pla cold cup" in names,
        "greasy pizza box": "greasy pizza box" in names,
        "battery": "battery" in names or "batteries" in names,
        "mixed packaging": "mixed packaging" in names,
    }
    missing = [k for k, ok in must_names.items() if not ok]
    if missing:
        raise CatalogError("catalog missing required confusable families: " + ", ".join(missing))


def resolve_pack_path(pack: Optional[str], rule_dir: Path = RULE_DIR) -> Path:
    if not pack:
        return Path(rule_dir) / "demo_municipality.json"
    candidate = Path(pack)
    if candidate.is_absolute():
        return candidate
    if len(candidate.parts) > 1:
        # Relative path such as rule_packs/foo.json is resolved from repo root.
        return ROOT / candidate
    return Path(rule_dir) / candidate


def make_artifact(calibration: Dict[str, Any], pack: Dict[str, Any]) -> Dict[str, Any]:
    art = dict(calibration)
    art["rule_pack"] = {"file": pack.get("_file"), "municipality": pack["municipality"], "version": pack["version"]}
    return art


def write_artifact(art: Dict[str, Any], path: Path = ARTIFACT_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(art, indent=2) + "\n", encoding="utf-8")


def _base_record(item: Dict[str, Any], classifier: Dict[str, Any], pack: Dict[str, Any], calibration: Dict[str, Any]) -> Dict[str, Any]:
    raw = classify(classifier, item)
    cal = calibrated_score(raw["top_conf"], calibration)
    truth = effective_truth(item, pack)
    return {
        "id": item["id"],
        "raw_conf": raw["top_conf"],
        "top_path": raw["top_path"],
        "calibrated": cal,
        "correct": raw["top_path"] == truth,
        "truth": truth,
    }


def build_state(
    pack_file: Optional[str] = None,
    budget: float = DEFAULT_BUDGET,
    min_sample: int = DEFAULT_MIN_SAMPLE,
    gate_on: bool = True,
    answers: Optional[Dict[str, str]] = None,
    rule_dir: Path = RULE_DIR,
    conservative_threshold: float = CONSERVATIVE_THRESHOLD,
    write_calibration_artifact: bool = False,
    classifier_path: Path = CLASSIFIER_PATH,
) -> Dict[str, Any]:
    """Build the full UI/validation state for the active rule pack.

    Raises RulePackError on missing/malformed rule pack (fail closed: caller
    must not show bin advice).
    """
    try:
        budget_f = float(budget)
        min_sample_i = int(min_sample)
    except (TypeError, ValueError):
        raise ValueError("budget must be a number and min_sample must be an integer")
    if not (0.0 < budget_f <= 1.0):
        raise ValueError("budget must be in (0, 1]")
    answers = answers or {}
    pack_path = resolve_pack_path(pack_file, rule_dir)
    pack = load_rule_pack(pack_path)
    catalog = load_catalog()
    try:
        classifier = load_classifier(Path(classifier_path))
        validate_classifier(classifier)
    except Exception as exc:
        raise ClassifierError(f"classifier failed to load: {exc}")
    for p in classifier["paths"]:
        if p not in pack["paths"]:
            raise RulePackError(f"rule pack has no path '{p}' required by the classifier")
    items = catalog["items"]
    fit_items = [i for i in items if i["split"] == "fit"]
    heldout_items = [i for i in items if i["split"] == "heldout"]

    calibration = fit_calibration(fit_items, classifier, pack)
    art = make_artifact(calibration, pack)
    if write_calibration_artifact:
        write_artifact(art)

    records = [_base_record(it, classifier, pack, calibration) for it in heldout_items]
    gate = select_gate(records, budget_f, min_sample_i, conservative_threshold)
    threshold = gate["selected_threshold"]
    reliability = reliability_bins(records, calibration)

    cards: List[Dict[str, Any]] = []
    always_wrong = 0
    accepted_count = 0
    mis_sorts = 0
    abstentions = 0
    initial_abstain_total = 0
    resolved_count = 0

    for item, rec in zip(heldout_items, records):
        raw = classify(classifier, item)
        truth = rec["truth"]
        truth_bin = pack["paths"][truth]["bin"]
        ag_path = routed_path(item, raw["top_path"], pack)
        always_card = resolve_card(item, ag_path, pack)
        ag_correct = ag_path == truth
        if not ag_correct:
            always_wrong += 1

        clar = clarification_for(item, pack)
        # Base gate decision (before any answer)
        if not gate_on:
            base_decision = "ACCEPT"
            base_path = ag_path
            base_correct = ag_correct
        else:
            base_decision = "ACCEPT" if (threshold is not None and rec["calibrated"] >= float(threshold) - 1e-12) else "ABSTAIN"
            base_path = ag_path if base_decision == "ACCEPT" else None
            base_correct = ag_correct if base_decision == "ACCEPT" else None
        if base_decision == "ABSTAIN":
            initial_abstain_total += 1

        # Answered question recomputation (only when gate is on and question exists)
        answer_info = None
        final_decision = base_decision
        final_path = base_path
        final_correct = base_correct
        final_raw = raw
        final_cal = rec["calibrated"]
        answered_option_id = answers.get(item["id"])
        if gate_on and clar is not None and answered_option_id:
            opt = option_for(item, answered_option_id, pack)
            if opt is not None:
                new_raw = classify(classifier, item, opt["descriptors"])
                new_cal = calibrated_score(new_raw["top_conf"], calibration)
                promoted = threshold is not None and new_cal >= float(threshold) - 1e-12
                answer_info = {
                    "option_id": opt["id"],
                    "option_label": opt["label"],
                    "descriptors_added": opt["descriptors"],
                    "recomputed_raw": {
                        "top_path": new_raw["top_path"],
                        "top_conf": new_raw["top_conf"],
                        "second_path": new_raw["second_path"],
                        "second_conf": new_raw["second_conf"],
                        "gap": new_raw["gap"],
                        "confidences": new_raw["confidences"],
                    },
                    "recomputed_calibrated": round(new_cal, 6),
                    "promoted": bool(promoted),
                    "clears_threshold": bool(promoted),
                }
                if promoted:
                    final_decision = "ACCEPT"
                    final_path = routed_path(item, new_raw["top_path"], pack, opt["descriptors"])
                    final_correct = final_path == truth
                    final_raw = new_raw
                    final_cal = new_cal
                    if base_decision == "ABSTAIN":
                        resolved_count += 1
                else:
                    final_decision = "ABSTAIN"
                    final_path = None
                    final_correct = None
                    final_raw = new_raw
                    final_cal = new_cal

        gate_block: Dict[str, Any] = {
            "decision": final_decision,
            "gate_bypassed": not gate_on,
            "path": final_path,
            "correct": final_correct,
            "raw_top_conf": final_raw["top_conf"],
            "calibrated": round(float(final_cal), 6),
            "threshold": threshold,
        }
        if final_decision == "ACCEPT" and final_path:
            card = resolve_card(item, final_path, pack)
            gate_block.update({
                "bin": card["bin"],
                "citation": card["citation"],
                "rule_id": card["rule_id"],
                "rule_text": card["rule_text"],
                "impact_note": card["impact_note"],
                "impact_disclaimer": card["impact_disclaimer"],
            })
            if not gate_on:
                gate_block["note"] = "Gate off: raw always-guess route, no abstention check."
            elif answer_info and answer_info.get("promoted"):
                gate_block["note"] = "Promoted after answering the clarifying question: calibrated score cleared the threshold."
            accepted_count += 1
            if not final_correct:
                mis_sorts += 1
        else:
            abstentions += 1
            top_path = final_raw["top_path"]
            second_path = final_raw["second_path"]
            top_card = resolve_card(item, top_path, pack)
            gate_block["abstain"] = {
                "top_confusable_path": top_path,
                "top_confusable_bin": top_card["bin"],
                "top_confusable_conf": final_raw["top_conf"],
                "top_confusable_calibrated": round(float(final_cal), 6),
                "confidence_gap": final_raw["gap"],
                "next_path": second_path,
                "next_bin": pack["paths"][second_path]["bin"] if second_path in pack["paths"] else None,
                "next_conf": final_raw["second_conf"],
                "question": clar["question"] if clar else "No clarifying question is configured for this item; treat it as unknown.",
                "question_options": clar["options"] if clar else [],
                "clarify_key": clar["key"] if clar else None,
                "safe_fallback": clar["safe_fallback"] if clar else pack["paths"][truth]["bin"],
                "below_threshold": True,
            }
        if answer_info is not None:
            gate_block["answer"] = answer_info

        cards.append({
            "id": item["id"],
            "name": item["name"],
            "descriptors": item["descriptors"],
            "material": item["material"],
            "label": item["label"],
            "condition": item["condition"],
            "truth_path": truth,
            "truth_bin": truth_bin,
            "raw": {
                "top_path": raw["top_path"],
                "top_conf": raw["top_conf"],
                "second_path": raw["second_path"],
                "second_conf": raw["second_conf"],
                "gap": raw["gap"],
                "confidences": raw["confidences"],
                "scores": raw["scores"],
            },
            "calibrated": rec["calibrated"],
            "always_guess": {
                "path": ag_path,
                "bin": always_card["bin"],
                "citation": always_card["citation"],
                "correct": ag_correct,
            },
            "gate": gate_block,
        })

    # Demo helper: for each abstaining item, the first question option whose
    # recomputation promotes it to the locally correct route. Used only by the
    # UI "Answer all abstentions" button; validation recomputes independently.
    resolving_answers: Dict[str, str] = {}
    if gate_on and threshold is not None:
        for item in heldout_items:
            clar_i = clarification_for(item, pack)
            if clar_i is None:
                continue
            truth_i = effective_truth(item, pack)
            raw_i = classify(classifier, item)
            cal_i = calibrated_score(raw_i["top_conf"], calibration)
            if routed_path(item, raw_i["top_path"], pack) == truth_i and cal_i >= float(threshold) - 1e-12:
                continue  # already accepted
            for opt in pack["clarifications"][clar_i["key"]]["options"]:
                new_raw = classify(classifier, item, opt["descriptors"])
                new_cal = calibrated_score(new_raw["top_conf"], calibration)
                new_path = routed_path(item, new_raw["top_path"], pack, opt["descriptors"])
                if new_cal >= float(threshold) - 1e-12 and new_path == truth_i:
                    resolving_answers[item["id"]] = opt["id"]
                    break

    counters = {
        "total": len(heldout_items),
        "always_wrong": always_wrong,
        "always_correct": len(heldout_items) - always_wrong,
        "accepted": accepted_count,
        "mis_sorts": mis_sorts,
        "abstentions": abstentions,
        "coverage": round(accepted_count / len(heldout_items), 6) if heldout_items else 0.0,
        "abstention_rate": round(abstentions / len(heldout_items), 6) if heldout_items else 0.0,
        "question_resolved": resolved_count,
        "question_abstain_denominator": initial_abstain_total,
        "resolved_at_least_six": resolved_count >= 6,
    }

    # Include the question key on always-guess-only items too (UI question panel uses gate abstain block).
    return {
        "ok": True,
        "rule_pack": {
            "file": pack.get("_file"),
            "municipality": pack["municipality"],
            "version": pack["version"],
            "disclaimer": pack["disclaimer"],
            "impact_disclaimer": pack["impact_disclaimer"],
        },
        "rule_packs": list_rule_packs(rule_dir),
        "classifier": {
            "name": classifier.get("name"),
            "version": classifier.get("version"),
            "temperature": classifier.get("temperature"),
            "description": classifier.get("description"),
        },
        "catalog": {
            "total": len(items),
            "fit": len(fit_items),
            "heldout": len(heldout_items),
            "provenance": catalog.get("provenance"),
        },
        "budget": budget_f,
        "min_sample": min_sample_i,
        "gate_on": bool(gate_on),
        "conservative_threshold": float(conservative_threshold),
        "calibration": art,
        "sweep": gate["sweep"],
        "gate": gate,
        "reliability": reliability,
        "counters": counters,
        "heldout": cards,
        "answers": dict(answers),
        "resolving_answers": resolving_answers,
    }


def build_report(pack_file: Optional[str] = None, budget: float = DEFAULT_BUDGET, min_sample: int = DEFAULT_MIN_SAMPLE) -> Dict[str, Any]:
    return build_state(pack_file=pack_file, budget=budget, min_sample=min_sample, gate_on=True, answers={}, write_calibration_artifact=True)
