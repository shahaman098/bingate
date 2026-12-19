"""Rule-pack loading, validation and citation resolution.

The rule pack is the municipal authority layer. It is reloaded from disk on
every state build, so editing the JSON file changes routing and citations
without code changes. Malformed or missing packs raise RulePackError and the
caller must fail closed (no bin advice).
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


class RulePackError(Exception):
    """Raised when the rule pack is missing, unreadable or malformed."""


REQUIRED_PATH_FIELDS = ("bin", "rules")


def _pattern(term: str) -> re.Pattern:
    escaped = re.escape(str(term).lower())
    return re.compile(r"(?<![a-z0-9])" + escaped + r"(?![a-z0-9])")


def text_matches(term: str, text_lower: str) -> bool:
    if not term:
        return False
    return _pattern(term).search(text_lower) is not None


def item_all_text(item: Dict[str, Any], extra: str = "") -> str:
    parts = [
        str(item.get("name", "")),
        str(item.get("descriptors", "")),
        str(item.get("material", "")),
        str(item.get("label", "")),
        str(item.get("condition", "")),
    ]
    if extra:
        parts.append(str(extra))
    return " | ".join(parts).lower()


def validate_rule_pack(data: Any) -> None:
    if not isinstance(data, dict):
        raise RulePackError("rule pack root must be a JSON object")
    for key in ("municipality", "version", "disclaimer", "impact_disclaimer", "paths", "clarifications"):
        if key not in data:
            raise RulePackError(f"rule pack missing required field '{key}'")
    if not isinstance(data["municipality"], str) or not data["municipality"].strip():
        raise RulePackError("rule pack 'municipality' must be a non-empty string")
    if not isinstance(data["paths"], dict) or not data["paths"]:
        raise RulePackError("rule pack 'paths' must be a non-empty object")
    for path_name, path in data["paths"].items():
        if not isinstance(path, dict):
            raise RulePackError(f"path '{path_name}' must be an object")
        for field in REQUIRED_PATH_FIELDS:
            if field not in path:
                raise RulePackError(f"path '{path_name}' missing '{field}'")
        if not isinstance(path["bin"], str) or not path["bin"].strip():
            raise RulePackError(f"path '{path_name}' needs a non-empty 'bin' label")
        if not isinstance(path["rules"], list) or not path["rules"]:
            raise RulePackError(f"path '{path_name}' needs at least one rule")
        for idx, rule in enumerate(path["rules"]):
            if not isinstance(rule, dict):
                raise RulePackError(f"path '{path_name}' rule {idx} must be an object")
            for rf in ("id", "citation", "match_terms", "impact_note"):
                if rf not in rule:
                    raise RulePackError(f"path '{path_name}' rule {idx} missing '{rf}'")
            if not isinstance(rule["citation"], str) or not rule["citation"].strip():
                raise RulePackError(f"path '{path_name}' rule {idx} needs a citation")
            if not isinstance(rule["match_terms"], list):
                raise RulePackError(f"path '{path_name}' rule {idx} 'match_terms' must be a list")
            if not isinstance(rule["impact_note"], str) or not rule["impact_note"].strip():
                raise RulePackError(f"path '{path_name}' rule {idx} needs an impact_note")
    if not isinstance(data["clarifications"], dict):
        raise RulePackError("rule pack 'clarifications' must be an object")
    for key, clar in data["clarifications"].items():
        if not isinstance(clar, dict):
            raise RulePackError(f"clarification '{key}' must be an object")
        if not isinstance(clar.get("question"), str) or not clar["question"].strip():
            raise RulePackError(f"clarification '{key}' needs one question string")
        if not isinstance(clar.get("safe_fallback"), str) or not clar["safe_fallback"].strip():
            raise RulePackError(f"clarification '{key}' needs a safe_fallback string")
        options = clar.get("options")
        if not isinstance(options, list) or len(options) < 2:
            raise RulePackError(f"clarification '{key}' needs at least two options")
        for idx, opt in enumerate(options):
            if not isinstance(opt, dict):
                raise RulePackError(f"clarification '{key}' option {idx} must be an object")
            if not isinstance(opt.get("id"), str) or not opt["id"].strip():
                raise RulePackError(f"clarification '{key}' option {idx} needs an id")
            if not isinstance(opt.get("label"), str) or not opt["label"].strip():
                raise RulePackError(f"clarification '{key}' option {idx} needs a label")
            if "descriptors" not in opt or not isinstance(opt["descriptors"], str):
                raise RulePackError(f"clarification '{key}' option {idx} needs descriptors")
    overrides = data.get("route_overrides", [])
    if not isinstance(overrides, list):
        raise RulePackError("'route_overrides' must be a list when present")
    for idx, ov in enumerate(overrides):
        if not isinstance(ov, dict):
            raise RulePackError(f"route_overrides[{idx}] must be an object")
        if not isinstance(ov.get("match_terms"), list) or not ov["match_terms"]:
            raise RulePackError(f"route_overrides[{idx}] needs match_terms")
        if ov.get("path") not in data["paths"]:
            raise RulePackError(f"route_overrides[{idx}] points to unknown path")
        if not isinstance(ov.get("citation"), str) or not ov["citation"].strip():
            raise RulePackError(f"route_overrides[{idx}] needs a citation")


def load_rule_pack(path: Path) -> Dict[str, Any]:
    p = Path(path)
    if not p.exists():
        raise RulePackError(f"rule pack file not found: {p}")
    try:
        raw = p.read_text(encoding="utf-8")
    except OSError as exc:
        raise RulePackError(f"rule pack could not be read: {exc}")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RulePackError(f"rule pack is not valid JSON: {exc}")
    validate_rule_pack(data)
    data = dict(data)
    data["_file"] = p.name
    data["_path"] = str(p)
    return data


def list_rule_packs(pack_dir: Path) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    if not pack_dir.exists():
        return out
    for p in sorted(pack_dir.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            title = data.get("municipality", p.stem) if isinstance(data, dict) else p.stem
            version = data.get("version", "") if isinstance(data, dict) else ""
            label = f"{title} ({version})" if version else str(title)
        except Exception:
            label = f"{p.name} (unreadable)"
        out.append({"file": p.name, "label": label})
    return out


def _find_override(item: Dict[str, Any], pack: Dict[str, Any], extra: str = "") -> Optional[Dict[str, Any]]:
    text = item_all_text(item, extra)
    for ov in pack.get("route_overrides", []):
        if any(text_matches(t, text) for t in ov.get("match_terms", [])):
            return ov
    return None


def effective_truth(item: Dict[str, Any], pack: Dict[str, Any], extra: str = "") -> str:
    """Local ground-truth path for the active rule pack."""
    ov = _find_override(item, pack, extra)
    if ov:
        return ov["path"]
    return item["truth_path"]


def routed_path(item: Dict[str, Any], raw_top_path: str, pack: Dict[str, Any], extra: str = "") -> str:
    """Apply the rule pack's route overrides to a raw classifier path."""
    ov = _find_override(item, pack, extra)
    if ov:
        return ov["path"]
    return raw_top_path


def resolve_card(item: Dict[str, Any], path: str, pack: Dict[str, Any], extra: str = "") -> Dict[str, Any]:
    """Return bin, exact rule citation and illustrative impact note for a path."""
    if path not in pack["paths"]:
        raise RulePackError(f"unknown path '{path}' requested for card")
    path_obj = pack["paths"][path]
    text = item_all_text(item, extra)
    rule = None
    fallback_rule = None
    for candidate in path_obj["rules"]:
        if candidate.get("fallback"):
            if fallback_rule is None:
                fallback_rule = candidate
            continue
        if any(text_matches(t, text) for t in candidate.get("match_terms", [])):
            rule = candidate
            break
    if rule is None:
        rule = fallback_rule or path_obj["rules"][0]
    citation = rule["citation"]
    impact_note = rule["impact_note"]
    rule_id = rule["id"]
    rule_text = rule.get("text", "")
    ov = _find_override(item, pack, extra)
    if ov and ov["path"] == path:
        citation = ov["citation"]
        impact_note = ov.get("impact_note", impact_note)
        rule_id = "override"
        rule_text = ov.get("text", "Rule-pack route override")
    return {
        "path": path,
        "bin": path_obj["bin"],
        "rule_id": rule_id,
        "citation": citation,
        "rule_text": rule_text,
        "impact_note": impact_note,
        "impact_disclaimer": pack["impact_disclaimer"],
    }


def clarification_for(item: Dict[str, Any], pack: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    key = item.get("clarify_key")
    if not key:
        return None
    clar = pack["clarifications"].get(key)
    if clar is None:
        return None
    return {
        "key": key,
        "question": clar["question"],
        "safe_fallback": clar["safe_fallback"],
        "options": [
            {"id": o["id"], "label": o["label"]} for o in clar["options"]
        ],
    }


def option_for(item: Dict[str, Any], option_id: str, pack: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    key = item.get("clarify_key")
    if not key:
        return None
    clar = pack["clarifications"].get(key)
    if not clar:
        return None
    for opt in clar["options"]:
        if opt["id"] == option_id:
            return opt
    return None
