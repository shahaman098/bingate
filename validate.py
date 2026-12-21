#!/usr/bin/env python3
"""Deterministic offline validation harness for BinGate.

Run from the repository root:
    python3 validate.py

Every check is computed from local files only. Socket creation is disabled
before any check runs, so a network call would fail the harness.
"""
from __future__ import annotations

import copy
import json
import shutil
import socket
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Callable, List, Tuple

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# --- Offline guard: any attempt to open a network socket raises. -----------
NETWORK_ATTEMPTS = {"count": 0}


def _blocked_socket(*args, **kwargs):
    NETWORK_ATTEMPTS["count"] += 1
    raise RuntimeError("network access is disabled during validation")


from bingate.calibrator import calibrated_score, fit_calibration
from bingate.classifier import classify, load_classifier, validate_classifier
from bingate.engine import (
    ARTIFACT_PATH,
    CLASSIFIER_PATH,
    RULE_DIR,
    CatalogError,
    ClassifierError,
    build_state,
    validate_catalog,
)
from bingate.gate import CONSERVATIVE_THRESHOLD, evaluate_threshold, wilson_upper_error
from bingate.rules import RulePackError, load_rule_pack
from bingate.report import format_report
import server as bingate_server

# Install the offline guard after stdlib imports (ssl subclasses socket at import
# time); every check below runs with sockets disabled.
socket.socket = _blocked_socket  # type: ignore[assignment]
socket.create_connection = _blocked_socket  # type: ignore[assignment]

RESULTS: List[Tuple[str, bool, str]] = []


def check(name: str, fn: Callable[[], None]) -> None:
    try:
        fn()
        RESULTS.append((name, True, "ok"))
    except AssertionError as exc:
        RESULTS.append((name, False, f"assertion failed: {exc}"))
    except Exception as exc:
        RESULTS.append((name, False, f"{type(exc).__name__}: {exc}"))


def approx(a: float, b: float, tol: float = 1e-6) -> bool:
    return abs(float(a) - float(b)) <= tol


def assert_true(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


# ---------------------------------------------------------------------------
def test_fixture_integrity() -> None:
    state = build_state()
    cat = state["catalog"]
    assert_true(cat["total"] == 40, f"expected 40 items, got {cat['total']}")
    assert_true(cat["fit"] == 20 and cat["heldout"] == 20, f"split counts wrong: {cat['fit']}/{cat['heldout']}")
    ids = [c["id"] for c in state["heldout"]]
    assert_true(len(ids) == 20 and len(set(ids)) == 20, "held-out ids not unique 20")
    raw = json.loads((ROOT / "data" / "catalog.json").read_text(encoding="utf-8"))
    fit_ids = [i["id"] for i in raw["items"] if i["split"] == "fit"]
    assert_true(len(fit_ids) == 20 and set(fit_ids).isdisjoint(set(ids)), "fit/held-out split overlap")
    names = " ".join(i["name"].lower() for i in raw["items"])
    for needle in ("compostable pla cold cup", "greasy pizza box", "battery", "mixed packaging"):
        assert_true(needle in names, f"missing confusable family: {needle}")
    # Catalog validation rejects a wrong split count.
    bad = copy.deepcopy(raw)
    bad["items"] = bad["items"][:-1]
    try:
        validate_catalog(bad)
        raise AssertionError("catalog with 39 items should be rejected")
    except CatalogError:
        pass


def test_always_guess_errors() -> None:
    state = build_state()
    c = state["counters"]
    assert_true(c["always_wrong"] == 6, f"expected 6 always-guess wrong, got {c['always_wrong']}")
    assert_true(c["total"] == 20, "held-out total should be 20")
    wrong = [h for h in state["heldout"] if not h["always_guess"]["correct"]]
    assert_true(len(wrong) == 6, f"expected 6 wrong-bin cards, got {len(wrong)}")
    pla = next(h for h in state["heldout"] if h["id"] == "h13")
    assert_true(pla["always_guess"]["path"] == "compost", "PLA cup always-guess should route to compost")
    assert_true("Green Cart" in pla["always_guess"]["bin"], "PLA cup always-guess bin should be Green Cart")
    assert_true(pla["always_guess"]["correct"] is False, "PLA cup always-guess should be marked wrong")


def test_default_gate_counts_and_evidence() -> None:
    state = build_state()
    g = state["gate"]
    c = state["counters"]
    assert_true(g["selected_threshold"] is not None, "default threshold should be selected")
    assert_true(approx(g["selected_threshold"], 0.866667, 1e-5), f"unexpected threshold {g['selected_threshold']}")
    assert_true(g["accepted"] == 12, f"expected 12 accepted, got {g['accepted']}")
    assert_true(g["mis_sorts"] == 0, f"expected 0 accepted mis-sorts, got {g['mis_sorts']}")
    assert_true(g["abstentions"] == 8, f"expected 8 abstentions, got {g['abstentions']}")
    assert_true(c["accepted"] == 12 and c["mis_sorts"] == 0 and c["abstentions"] == 8, "counter mismatch")
    assert_true(approx(g["coverage"], 0.6), f"coverage wrong: {g['coverage']}")
    assert_true(g["accepted_denominator"] == 20 and g["mis_sorts_denominator"] == 12, "denominators wrong")
    assert_true(g["error_upper_bound"] <= g["budget"] + 1e-9, "upper error bound should meet budget")
    assert_true(approx(g["error_upper_bound"], 0.242494, 1e-5), f"upper bound unexpected: {g['error_upper_bound']}")
    assert_true(approx(g["accuracy_lower_bound"], 0.757506, 1e-5), f"accuracy lower bound unexpected: {g['accuracy_lower_bound']}")
    assert_true(approx(g["accuracy_lower_bound"], 1.0 - wilson_upper_error(0, 12), 1e-5), "bound not Wilson")
    assert_true(approx(g["accuracy_lower_bound"] + g["error_upper_bound"], 1.0, 1e-6), "lower bound should be 1 - upper bound")
    assert_true(g["fallback_active"] is False, "fallback should be inactive by default")
    # No accepted card is wrong, and accepted set is exactly the top calibrated items.
    acc = [h for h in state["heldout"] if h["gate"]["decision"] == "ACCEPT"]
    assert_true(len(acc) == 12 and all(h["gate"]["correct"] for h in acc), "accepted cards not all correct")
    assert_true(all(h["gate"]["calibrated"] >= g["selected_threshold"] - 1e-9 for h in acc), "accepted below threshold")


def test_fit_only_remap_and_stored_edges() -> None:
    state = build_state()
    cal = state["calibration"]
    assert_true(cal["fit_count"] == 20 and cal["heldout_used_for_fit"] == 0, "fit-only metadata wrong")
    assert_true(len(cal["bin_edges"]) == 5, f"stored bin edges wrong: {cal['bin_edges']}")
    fit_ids = {i["id"] for i in json.loads((ROOT / "data" / "catalog.json").read_text())["items"] if i["split"] == "fit"}
    for b in cal["bins"]:
        assert_true(set(b["fit_ids"]).issubset(fit_ids), "non-fit id leaked into calibration training")
    vals = [b["calibrated_probability"] for b in cal["bins"]]
    assert_true(all(vals[i] <= vals[i + 1] + 1e-12 for i in range(len(vals) - 1)), f"calibration not monotone: {vals}")
    assert_true("isotonic" in cal["method"].lower(), "method should state isotonic remap")
    # Artifact on disk matches freshly fitted calibration (stored edges).
    assert_true(ARTIFACT_PATH.exists(), "artifacts/calibration.json missing")
    art = json.loads(ARTIFACT_PATH.read_text(encoding="utf-8"))
    assert_true(art["bin_edges"] == cal["bin_edges"], "stored artifact bin edges differ from report")
    # Input sensitivity: fit on a subset changes the remap; held-out item is rejected by fit.
    clf = load_classifier(CLASSIFIER_PATH)
    pack = load_rule_pack(RULE_DIR / "demo_municipality.json")
    items = json.loads((ROOT / "data" / "catalog.json").read_text())["items"]
    fit_items = [i for i in items if i["split"] == "fit"]
    cal_subset = fit_calibration(fit_items[:15], clf, pack)
    assert_true(cal_subset["fit_count"] == 15, "fit_calibration should report subset count")
    assert_true(cal_subset["bins"] != cal["bins"], "changing fit data should change calibration bins")
    held = next(i for i in items if i["split"] == "heldout")
    try:
        fit_calibration([held], clf, pack)
        raise AssertionError("fit_calibration accepted a held-out item")
    except ValueError:
        pass
    report = format_report(state)
    for token in ("FIT-ONLY CALIBRATION REMAP", "HELD-OUT-ONLY EVALUATION", "stored bin edges", "fit=20", "held-out=20"):
        assert_true(token in report, f"report missing '{token}'")


def test_pla_abstain_card_and_citations() -> None:
    state = build_state()
    pla = next(h for h in state["heldout"] if h["id"] == "h13")
    gt = pla["gate"]
    assert_true(gt["decision"] == "ABSTAIN", "PLA cup should be ABSTAIN under default gate")
    assert_true(gt["path"] is None and "bin" not in gt, "ABSTAIN card must not assign a bin")
    ab = gt["abstain"]
    assert_true(ab["top_confusable_path"] == "compost", f"top confusable should be compost, got {ab['top_confusable_path']}")
    assert_true("Green Cart" in ab["top_confusable_bin"], "top confusable bin should be Green Cart")
    assert_true(ab["confidence_gap"] > 0, "confidence gap should be positive")
    assert_true(isinstance(ab["question"], str) and ab["question"].count("?") == 1, "exactly one clarifying question required")
    assert_true("PLA" in ab["question"] and "PET" in ab["question"], f"unexpected PLA question: {ab['question']}")
    assert_true(isinstance(ab["safe_fallback"], str) and len(ab["safe_fallback"]) > 10, "safe fallback missing")
    assert_true(len(ab["question_options"]) >= 2, "question options missing")
    # Every accepted card has citation + illustrative non-LCA impact note.
    acc = [h for h in state["heldout"] if h["gate"]["decision"] == "ACCEPT"]
    assert_true(len(acc) == 12, "expected 12 accepted")
    for h in acc:
        gt_h = h["gate"]
        assert_true(bool(gt_h.get("citation")), f"{h['id']} missing citation")
        assert_true(bool(gt_h.get("impact_note")), f"{h['id']} missing impact note")
        assert_true("not a verified life-cycle assessment" in gt_h["impact_note"].lower() or "not an lca" in gt_h["impact_note"].lower(), f"{h['id']} impact note not marked illustrative/non-LCA")
        assert_true("not a verified life-cycle assessment" in gt_h["impact_disclaimer"].lower(), f"{h['id']} impact disclaimer missing")
        assert_true("§" in gt_h["citation"], f"{h['id']} citation has no section mark")


def test_one_question_resolution() -> None:
    base = build_state()
    abstain_ids = [h["id"] for h in base["heldout"] if h["gate"]["decision"] == "ABSTAIN"]
    assert_true(len(abstain_ids) == 8, f"expected 8 abstentions, got {len(abstain_ids)}")
    resolved = 0
    details = []
    for item_id in abstain_ids:
        card = next(h for h in base["heldout"] if h["id"] == item_id)
        ab = card["gate"]["abstain"]
        option_ids = [o["id"] for o in ab["question_options"]]
        promoted_correct = False
        for opt_id in option_ids:
            st = build_state(answers={item_id: opt_id})
            new_card = next(h for h in st["heldout"] if h["id"] == item_id)
            g = new_card["gate"]
            if g["decision"] == "ACCEPT" and g["correct"]:
                promoted_correct = True
                assert_true(g["calibrated"] >= st["gate"]["selected_threshold"] - 1e-9, "promoted below threshold")
                break
        if promoted_correct:
            resolved += 1
        details.append(f"{item_id}:{'yes' if promoted_correct else 'no'}")
    assert_true(resolved >= 6, f"only {resolved}/8 abstentions resolvable by one question: {details}")
    # PLA cup specific: A promotes to landfill, C stays abstained; counters update.
    st_a = build_state(answers={"h13": "A"})
    pla_a = next(h for h in st_a["heldout"] if h["id"] == "h13")
    assert_true(pla_a["gate"]["decision"] == "ACCEPT", "PLA answer A should promote")
    assert_true(pla_a["gate"]["path"] == "landfill", "PLA answer A should route to landfill")
    assert_true(pla_a["gate"]["correct"] is True, "PLA answer A should be correct")
    assert_true(st_a["counters"]["question_resolved"] == 1, "resolution counter should update to 1")
    assert_true(st_a["counters"]["accepted"] == 13 and st_a["counters"]["abstentions"] == 7, "counters should update after promotion")
    st_c = build_state(answers={"h13": "C"})
    pla_c = next(h for h in st_c["heldout"] if h["id"] == "h13")
    assert_true(pla_c["gate"]["decision"] == "ABSTAIN", "insufficient PLA answer C must stay ABSTAIN")
    assert_true(pla_c["gate"]["answer"]["promoted"] is False, "C must not mark promoted")
    assert_true(st_c["counters"]["question_resolved"] == 0, "C must not increment resolution counter")
    assert_true(pla_c["gate"]["abstain"]["safe_fallback"], "stayed-abstained card needs safe fallback")
    # All abstentions resolved by the fixture helper answers.
    st_all = build_state(answers=base["resolving_answers"])
    assert_true(st_all["counters"]["question_resolved"] == 8, f"expected 8 resolved, got {st_all['counters']['question_resolved']}")
    assert_true(st_all["counters"]["mis_sorts"] == 0, "resolved fixture answers should have 0 mis-sorts")
    assert_true(st_all["counters"]["accepted"] == 20, "all resolved should accept 20")


def test_gate_on_off() -> None:
    on = build_state(gate_on=True)
    off = build_state(gate_on=False)
    pla_on = next(h for h in on["heldout"] if h["id"] == "h13")
    pla_off = next(h for h in off["heldout"] if h["id"] == "h13")
    assert_true(pla_on["gate"]["decision"] == "ABSTAIN", "gate on PLA should abstain")
    assert_true(pla_off["gate"]["decision"] == "ACCEPT", "gate off PLA should be forced ACCEPT")
    assert_true(pla_off["gate"]["path"] == "compost", "gate off PLA must reproduce wrong compost routing")
    assert_true("Green Cart" in pla_off["gate"]["bin"], "gate off PLA bin should be Green Cart")
    assert_true(pla_off["gate"]["correct"] is False, "gate off PLA route should be wrong")
    assert_true(off["counters"]["abstentions"] == 0, "gate off should have 0 abstentions")
    assert_true(off["counters"]["accepted"] == 20, "gate off should accept all 20 raw")
    assert_true(off["counters"]["mis_sorts"] == 6, f"gate off should have 6 mis-sorts, got {off['counters']['mis_sorts']}")
    assert_true(pla_off["gate"]["gate_bypassed"] is True, "gate bypass flag missing")


def test_error_budget_sensitivity() -> None:
    labels = lambda st: [(h["id"], h["name"], h["truth_path"]) for h in st["heldout"]]
    st25 = build_state(budget=0.25)
    st35 = build_state(budget=0.35)
    st15 = build_state(budget=0.15)
    st60 = build_state(budget=0.60)
    assert_true(labels(st25) == labels(st35) == labels(st15) == labels(st60), "fixture labels changed with budget")
    assert_true(st25["gate"]["selected_threshold"] != st35["gate"]["selected_threshold"], "threshold did not change with budget")
    assert_true(st25["counters"]["accepted"] != st35["counters"]["accepted"], "coverage did not change with budget")
    assert_true(st25["counters"]["abstentions"] != st35["counters"]["abstentions"], "abstentions did not change with budget")
    assert_true(st35["gate"]["selected_threshold"] == 0.616667 and st35["gate"]["accepted"] == 15 and st35["gate"]["mis_sorts"] == 1, f"unexpected 0.35 state: {st35['gate']['selected_threshold']} {st35['gate']['accepted']} {st35['gate']['mis_sorts']}")
    assert_true(st15["gate"]["selected_threshold"] is None and st15["counters"]["accepted"] == 0 and st15["counters"]["abstentions"] == 20, "tight budget should accept none")
    assert_true(st60["gate"]["selected_threshold"] != st35["gate"]["selected_threshold"] and st60["counters"]["accepted"] == 20, "loose budget should change threshold/coverage")
    assert_true(st25["gate"]["fallback_active"] is False and st35["gate"]["fallback_active"] is False, "fallback should stay off")


def test_rule_pack_swap_and_edit() -> None:
    v1 = build_state()
    v2 = build_state(pack_file="demo_municipality_v2.json")
    assert_true(v2["rule_pack"]["version"] != v1["rule_pack"]["version"], "rule pack swap did not change version")
    h04_v1 = next(h for h in v1["heldout"] if h["id"] == "h04")
    h04_v2 = next(h for h in v2["heldout"] if h["id"] == "h04")
    assert_true(h04_v1["gate"]["citation"] != h04_v2["gate"]["citation"], "citation did not change after rule pack swap")
    assert_true("2027 revision" in h04_v2["gate"]["citation"], "v2 citation should show revision")
    pla_v1 = next(h for h in v1["heldout"] if h["id"] == "h13")
    pla_v2 = next(h for h in v2["heldout"] if h["id"] == "h13")
    assert_true(pla_v2["truth_path"] == "compost" and pla_v2["truth_bin"] != pla_v1["truth_bin"], "v2 route should change for PLA cup")
    assert_true(pla_v1["gate"]["abstain"]["safe_fallback"] != pla_v2["gate"]["abstain"]["safe_fallback"], "v2 fallback/question text should change")
    st_v2_a = build_state(pack_file="demo_municipality_v2.json", answers={"h13": "A"})
    pla_v2_a = next(h for h in st_v2_a["heldout"] if h["id"] == "h13")
    assert_true(pla_v2_a["gate"]["decision"] == "ACCEPT", "v2 PLA answer A should promote")
    assert_true(pla_v2_a["gate"]["path"] == "compost", "v2 PLA should route to compost pilot")
    assert_true("§2.4" in pla_v2_a["gate"]["citation"], "v2 PLA citation should reference pilot rule")
    # Edit a copy of the rule pack file in a temp dir: no code changes.
    tmp_root = ROOT / "artifacts"
    tmp = Path(tempfile.mkdtemp(prefix="pack-edit-", dir=str(tmp_root)))
    try:
        data = json.loads((RULE_DIR / "demo_municipality.json").read_text(encoding="utf-8"))
        data["paths"]["recycling"]["rules"][1]["citation"] = "Custom Edited Rule §9.9 - Glass goes in the Blue Bin"
        (tmp / "demo_municipality.json").write_text(json.dumps(data), encoding="utf-8")
        edited = build_state(pack_file="demo_municipality.json", rule_dir=tmp)
        h04_ed = next(h for h in edited["heldout"] if h["id"] == "h04")
        assert_true("§9.9" in h04_ed["gate"]["citation"], "edited rule-pack file citation not visible")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_min_sample_fallback() -> None:
    base = build_state(min_sample=15)
    assert_true(base["gate"]["fallback_active"] is False, "default min sample should not fall back")
    fb = build_state(min_sample=30)
    g = fb["gate"]
    assert_true(g["fallback_active"] is True, "min sample 30 should trigger fallback")
    assert_true(g["fallback_message"] and "below configured minimum" in g["fallback_message"], "fallback message missing")
    assert_true(approx(g["selected_threshold"], CONSERVATIVE_THRESHOLD, 1e-9), "fallback threshold should be fixed conservative 0.85")
    assert_true(g["selected_threshold"] == CONSERVATIVE_THRESHOLD, "fallback threshold mismatch")
    assert_true(g["accepted"] == 12 and g["mis_sorts"] == 0 and g["abstentions"] == 8, "fallback counts unexpected")
    assert_true("Fallback active" in g["note"], "fallback note missing")
    # Boundary: min sample equal to held-out size does not fall back.
    edge = build_state(min_sample=20)
    assert_true(edge["gate"]["fallback_active"] is False, "sample == min_sample should not fall back")


def test_malformed_and_missing_rule_pack() -> None:
    tmp_root = ROOT / "artifacts"
    tmp = Path(tempfile.mkdtemp(prefix="pack-bad-", dir=str(tmp_root)))
    try:
        bad_json = tmp / "broken.json"
        bad_json.write_text("{ this is not valid json", encoding="utf-8")
        try:
            build_state(pack_file=str(bad_json))
            raise AssertionError("malformed JSON rule pack should raise RulePackError")
        except RulePackError as exc:
            assert_true("not valid JSON" in str(exc), f"unreadable error message: {exc}")
        schema_bad = tmp / "schema_bad.json"
        data = json.loads((RULE_DIR / "demo_municipality.json").read_text(encoding="utf-8"))
        del data["paths"]["compost"]["rules"]
        schema_bad.write_text(json.dumps(data), encoding="utf-8")
        try:
            build_state(pack_file=str(schema_bad))
            raise AssertionError("schema-broken rule pack should raise RulePackError")
        except RulePackError as exc:
            assert_true("rules" in str(exc), f"schema error message unclear: {exc}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # Server fail-closed responses carry readable error, ok=false, no bin advice.
    for pack in ("definitely_missing_pack.json",):
        status, body = bingate_server.state_response({"pack": pack})
        assert_true(status == 422 and body["ok"] is False, f"expected 422 fail-closed, got {status} {body}")
        assert_true(body.get("no_advice") is True, "no_advice flag missing")
        assert_true("not found" in body["error"], f"missing pack error unclear: {body['error']}")
        assert_true("heldout" not in body and "cards" not in body, "fail-closed response leaked bin advice")


def test_missing_classifier_output_and_no_confidence() -> None:
    # Missing classifier file fails safely with readable ClassifierError.
    tmp = Path(tempfile.mkdtemp(prefix="clf-bad-", dir=str(ROOT / "artifacts")))
    try:
        try:
            build_state(classifier_path=tmp / "missing_classifier.json")
            raise AssertionError("missing classifier should raise ClassifierError")
        except ClassifierError as exc:
            assert_true("classifier failed to load" in str(exc), f"classifier error unclear: {exc}")
        # Classifier missing a required path/weight field is rejected.
        broken = tmp / "broken_classifier.json"
        broken.write_text(json.dumps({"paths": ["compost", "recycling"], "weights": {"compost": {}}, "temperature": 1.0}), encoding="utf-8")
        try:
            build_state(classifier_path=broken)
            raise AssertionError("broken classifier should raise ClassifierError")
        except ClassifierError:
            pass
        try:
            validate_classifier({"paths": ["compost"], "weights": {}, "temperature": 1.0})
            raise AssertionError("validate_classifier should reject missing path weights")
        except ValueError:
            pass
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    status, body = bingate_server.error_payload("classifier failed to load: missing file", 422, "classifier"), None
    assert_true(status["ok"] is False and status["no_advice"] is True, "classifier error payload should fail closed")

    # Low/no-confidence input: unknown item gets no signal, uniform raw confidence, abstains.
    clf = load_classifier(CLASSIFIER_PATH)
    pack = load_rule_pack(RULE_DIR / "demo_municipality.json")
    state = build_state()
    unknown = {
        "id": "x01", "split": "heldout", "name": "Mystery object",
        "descriptors": "unknown grey object found in hallway", "material": "unknown",
        "label": "none", "condition": "unknown", "truth_path": "landfill",
    }
    res = classify(clf, unknown)
    assert_true(approx(res["top_conf"], 0.25, 1e-6), f"no-signal item should have uniform raw confidence 0.25, got {res['top_conf']}")
    cal = calibrated_score(res["top_conf"], state["calibration"])
    assert_true(approx(cal, 0.2, 1e-6), f"no-signal calibrated score should be low 0.2, got {cal}")
    rec = {"raw_conf": res["top_conf"], "top_path": res["top_path"], "calibrated": cal, "correct": False}
    ev = evaluate_threshold([rec], state["gate"]["selected_threshold"])
    assert_true(ev["accepted"] == 0 and ev["abstentions"] == 1, "no-confidence item must abstain, not be accepted")
    assert_true(cal < state["gate"]["selected_threshold"], "no-confidence score must be below threshold")



def test_typed_item_gate() -> None:
    from bingate.freetext import try_item
    base = build_state()["counters"]
    for text, bin_name in (("empty aluminum can", "Blue Bin"), ("lithium battery", "Hazardous Depot"), ("clean glass jar", "Blue Bin")):
        r = try_item(text)
        assert_true(r["decision"] == "ACCEPT" and bin_name in r["bin"], f"{text!r} should ACCEPT to {bin_name}, got {r['decision']} {r.get('bin')}")
        assert_true(r["citation"] and r["impact_note"], f"{text!r} accepted card lacks citation/impact note")
        assert_true(r["calibrated"] >= r["threshold"] - 1e-12, f"{text!r} accepted below threshold")
        assert_true(r["scored_in_metrics"] is False, "typed items must not be scored in metrics")
    unknown = try_item("zorbled widget")
    assert_true(unknown["decision"] == "ABSTAIN" and unknown["abstain_reason"] == "no_known_cues", f"unknown item must abstain: {unknown}")
    assert_true("bin" not in unknown and unknown["top_confusable_bin"] is None, "no-cue abstain must not name a candidate bin")
    assert_true("Hazardous Depot" in unknown["safe_fallback"], "unknown item fallback must mention the depot for anything with a battery")
    vape = try_item("vape pen")
    assert_true(vape["read_as"]["materials"] == ["electronic e-waste"], f"vape pen should read as e-waste only: {vape['read_as']}")
    assert_true(vape["decision"] == "ACCEPT" and "Hazardous Depot" in vape["bin"] or vape["question"], f"vape pen should go to the depot or ask: {vape}")
    promoted = try_item("vape pen", answer="A")
    assert_true(promoted["decision"] == "ACCEPT" and "Hazardous Depot" in promoted["bin"], f"battery answer should promote to depot: {promoted}")
    cup = try_item("compostable cup")
    assert_true(cup["decision"] == "ABSTAIN" and cup["question"], "compostable cup should abstain with a question")
    assert_true(build_state()["counters"] == base, "typed items changed held-out counters")


def test_typed_item_input_hardening() -> None:
    from bingate.freetext import FreeTextError, try_item
    for bad in (None, "", "   ", "\t\n", 5, ["cup"], "x" * 161):
        try:
            try_item(bad)
            raise AssertionError(f"bad input {bad!r} should be rejected")
        except FreeTextError:
            pass
    r = try_item("  glass\x00\x07 jar\n ")
    assert_true(r["text"] == "glass jar", f"control characters not stripped: {r['text']!r}")
    try:
        try_item("compostable cup", answer="Z")
        raise AssertionError("unknown answer option should be rejected")
    except FreeTextError:
        pass
    for payload, want in (({"text": ""}, 400), ({"text": "cup", "budget": "abc"}, 400), ({"text": "cup", "budget": 0}, 400),
                          ({"text": "cup", "budget": float("nan")}, 400), ({"text": "cup", "pack": "definitely_missing_pack.json"}, 422)):
        status, body = bingate_server.try_response(payload)
        assert_true(status == want and body["ok"] is False and body["no_advice"] is True, f"{payload} -> {status} {body}")
        assert_true("bin" not in body, f"fail-closed body leaked a bin: {body}")
    for budget in ("abc", -1, 0, 1.5, float("inf"), float("nan"), None):
        status, body = bingate_server.state_response({"budget": budget})
        assert_true(status == 400 and body["no_advice"] is True, f"budget {budget!r} -> {status}")


def test_typed_item_safety_fuzz() -> None:
    import random
    from bingate.freetext import FreeTextError, try_item
    clf = json.loads((ROOT / "data" / "classifier.json").read_text(encoding="utf-8"))
    from bingate.freetext import _HAZARD, load_lexicon
    lex = load_lexicon()
    lex_words = sorted({m for e in lex["entries"] for m in e["match"]} | set(lex["spellings"]))
    vocab = sorted({t for w in clf["weights"].values() for t in w}) + lex_words + list(_HAZARD) + ["thing", "old", "blue", "my", "broken", "zzz", "<script>", "'", "%", "full of", "can of"]
    rng = random.Random(20261221)
    accepted = abstained = 0
    for _ in range(1500):
        text = " ".join(rng.choice(vocab) for _ in range(rng.randint(1, 5)))
        try:
            r = try_item(text)
        except FreeTextError:
            continue
        if r["decision"] == "ACCEPT":
            accepted += 1
            assert_true(r["matched_cues"], f"accepted with no cues: {text!r}")
            assert_true(not r["hazard_words"] or r["path"] == "depot", f"hazard word accepted to a cart: {text!r} -> {r['path']}")
            assert_true(r["threshold"] is not None and r["calibrated"] >= r["threshold"] - 1e-12, f"accepted below threshold: {text!r}")
        else:
            abstained += 1
            assert_true("bin" not in r and r["safe_fallback"], f"abstain without safe fallback or with a bin: {text!r}")
            cands = {r["raw_top_path"], r["second_path"]} & set(r["matched_cues"])
            if "depot" in cands:
                assert_true("Hazardous Depot" in r["safe_fallback"], f"hazard candidate not sent to depot: {text!r}")
    assert_true(accepted > 0 and abstained > 0, f"fuzz did not exercise both outcomes ({accepted}/{abstained})")
    strict = try_item("lithium battery", budget=0.05)
    assert_true(strict["decision"] == "ABSTAIN" and strict["abstain_reason"] == "no_threshold", "budget with no threshold must abstain typed items")



def test_real_council_pack() -> None:
    """Hillingdon pack: real citations only, same held-out counters, council-specific routes."""
    from bingate.freetext import try_item
    pack = json.loads((ROOT / "rule_packs" / "hillingdon_uk.json").read_text(encoding="utf-8"))
    cites = [r["citation"] for v in pack["paths"].values() for r in v["rules"]] + [o["citation"] for o in pack["route_overrides"]]
    assert_true(all("https://pre.hillingdon.gov.uk/" in c for c in cites), "every Hillingdon rule must cite the council page it came from (pre.hillingdon.gov.uk, checked by hand on 21 Dec 2026)")
    blob = json.dumps(pack)
    for word in ("Riverton", "Blue Bin", "Green Cart", "Grey Cart"):
        assert_true(word not in blob, f"Hillingdon pack still mentions {word}")
    from bingate.engine import build_report
    r = build_report("hillingdon_uk.json")
    base = build_report("demo_municipality.json")
    for key in ("accepted", "mis_sorts", "abstentions"):
        assert_true(r["counters"][key] == base["counters"][key], f"Hillingdon held-out {key} {r['counters'][key]} != {base['counters'][key]}")
    vape = try_item("vape", pack_file="hillingdon_uk.json")
    assert_true(vape["decision"] == "ACCEPT" and "not accepted" in vape["citation"].lower() and "library" not in vape["bin"].lower(), f"vape must not go to library bins: {vape}")
    egg = try_item("egg box", pack_file="hillingdon_uk.json")
    assert_true(not (egg["decision"] == "ACCEPT" and egg["path"] == "compost"), f"egg box must not go to the food caddy in Hillingdon: {egg}")
    for t in ("petrol can", "jar of pills", "gas canister"):
        h = try_item(t, pack_file="hillingdon_uk.json")
        assert_true(h["decision"] == "ABSTAIN" and "waste and recycling centre" in h["safe_fallback"] and "safe advice" in h["safe_fallback"], f"hazard under Hillingdon: {h}")
    print(f"       Hillingdon pack: {len(cites)} rules, all cite hillingdon.gov.uk")


def test_typed_safety_set() -> None:
    from bingate.freetext import try_item
    data = json.loads((ROOT / "data" / "typed_safety_set.json").read_text(encoding="utf-8"))
    wrong = []
    accepted = 0
    for row in data["items"]:
        r = try_item(row["text"], pack_file=data["pack"])
        if r["decision"] == "ACCEPT":
            accepted += 1
            ok = row.get("allowed_paths") or [row["truth_path"]]
            if r["path"] not in ok:
                wrong.append(f"{row['text']!r} -> {r['path']} (allowed {ok})")
    assert_true(not wrong, "wrong typed ACCEPTs: " + "; ".join(wrong))
    assert_true(accepted >= len(data["items"]) // 3, f"typed coverage collapsed: {accepted}/{len(data['items'])}")
    print(f"       typed safety set: {accepted}/{len(data['items'])} accepted, 0 wrong")
    dirty = try_item("drink can full of cigarette butts")
    assert_true(dirty["decision"] == "ABSTAIN" and dirty["abstain_reason"] == "contaminated", f"contaminated can must abstain: {dirty}")
    unsure = try_item("drink can full of cigarette butts", answer="C")
    assert_true(unsure["decision"] == "ABSTAIN", f"'Not sure' must not clear the contamination guard: {unsure}")
    cleaned = try_item("drink can full of cigarette butts", answer="A")
    assert_true(cleaned["decision"] == "ACCEPT" and "Blue Bin" in cleaned["bin"], f"emptied and rinsed can should be accepted: {cleaned}")
    # Attack set: written to break it. A cart answer here is a confident wrong answer on something dangerous.
    for text in ("gas can", "petrol can", "camping gas canister", "lighter fluid can", "jar of pills", "syringe",
                 "propane tank", "bottle of bleach", "can of paint", "aerosol can of fly spray", "tin of motor oil",
                 "box of fireworks"):
        r = try_item(text)
        assert_true(r["decision"] == "ABSTAIN" or r.get("path") == "depot", f"hazard {text!r} routed to a cart: {r.get('bin')}")
        if r["decision"] == "ABSTAIN":
            assert_true("Never put it in any cart" in r["safe_fallback"] or "Hazardous Depot" in r["safe_fallback"], f"hazard {text!r} fallback not the depot: {r['safe_fallback']}")
            assert_true(not r["question_options"], f"hazard {text!r} must not offer a question that implies a cart")

def test_network_free() -> None:
    assert_true(NETWORK_ATTEMPTS["count"] == 0, f"validation attempted {NETWORK_ATTEMPTS['count']} network socket calls")
    # Sanity: the guard itself is active (then restore the counter for reporting).
    saved = NETWORK_ATTEMPTS["count"]
    try:
        try:
            socket.socket()
            raise AssertionError("socket guard not active")
        except RuntimeError:
            pass
    finally:
        NETWORK_ATTEMPTS["count"] = saved


def main() -> int:
    checks = [
        ("fixture integrity, split counts and required confusables", test_fixture_integrity),
        ("always-guess errors = 6/20 including PLA cup routed to compost", test_always_guess_errors),
        ("default gate: 12 accepted, 0 mis-sorts, 8 abstentions, threshold and lower-bound evidence", test_default_gate_counts_and_evidence),
        ("fit-only remap training, held-out-only evaluation and stored bin edges", test_fit_only_remap_and_stored_edges),
        ("PLA cup ABSTAIN card, one question, safe fallback and accepted-card citations/impact notes", test_pla_abstain_card_and_citations),
        ("one-question resolution (>=6/8), promotion rule and insufficient answers", test_one_question_resolution),
        ("gate on/off behavior restores PLA cup wrong compost route", test_gate_on_off),
        ("error-budget sensitivity changes threshold, coverage and abstentions", test_error_budget_sensitivity),
        ("rule-pack swap and file edit change citation/route without code edits", test_rule_pack_swap_and_edit),
        ("minimum-sample fallback switches to fixed conservative threshold", test_min_sample_fallback),
        ("malformed and missing rule pack fail closed with no bin advice", test_malformed_and_missing_rule_pack),
        ("missing classifier output and low/no-confidence input fail safely", test_missing_classifier_output_and_no_confidence),
        ("typed item: same gate, accepts known items, abstains on unknown, promotes on answer, metrics untouched", test_typed_item_gate),
        ("typed item and request hardening: empty, oversized, control chars, bad answers, bad budgets fail closed", test_typed_item_input_hardening),
        ("typed item safety fuzz: 1500 random inputs never accept without cues, never send a hazard word to a cart", test_typed_item_safety_fuzz),
        ("real council pack (Hillingdon): cited rules, vape and egg box follow the council, hazards to a recycling centre", test_real_council_pack),
        ("typed safety and attack sets: zero wrong ACCEPTs, contamination and 'Not sure' blocked, hazards never reach a cart", test_typed_safety_set),
        ("validation completes without any network call", test_network_free),
    ]
    print("BinGate deterministic validation harness")
    print("=" * 60)
    for name, fn in checks:
        check(name, fn)
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    for name, ok, detail in RESULTS:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f"\n       {detail}"))
    print("-" * 60)
    print(f"{passed}/{len(RESULTS)} checks passed; network socket attempts: {NETWORK_ATTEMPTS['count']}")
    if passed != len(RESULTS):
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
