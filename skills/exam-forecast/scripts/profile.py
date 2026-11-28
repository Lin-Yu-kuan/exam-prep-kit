"""Subject profile loader and workspace initializer for cross-subject exam-forecast."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = SKILL_DIR / "templates"
PROFILES_DIR = TEMPLATES_DIR / "profiles"

VALID_ARCHETYPES = ("law_mcq", "theory_mcq", "mixed_mcq", "passage_quant_mcq")

DEFAULT_LAW_TERMINOLOGY: dict[str, str] = {
    "subtitle": "整合歷屆目標考科、同年度跨考外溢考題、最新修法與實務裁定之視覺化複習指南",
    "signal_label": "最新修法與判決",
    "signal_desc": "融合最新修法、憲法法庭判決與最高法院大法庭裁定，專防冷門突襲題。",
    "signal_filter_btn": "只看有新修法／判決訊號",
    "tier_c_desc": "低頻但今年有強修法/裁定訊號",
    "search_placeholder": "搜尋考點代碼、法條關鍵字或變動訊號...",
    "signal_card_label": "C 型｜新法紅燈卡",
    "signal_card_short": "新法紅燈",
    "signal_section_heading": "⚠️ 新法／實務紅燈區",
    "old_rule_label": "舊題失效警示",
    "new_rule_label": "現行新制結論",
}


def deep_merge_dict(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge dicts; lists and scalar values in override replace base."""
    result = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(result.get(k), dict):
            result[k] = deep_merge_dict(result[k], v)
        else:
            result[k] = copy.deepcopy(v)
    return result


def get_archetype_template(archetype: str = "law_mcq") -> dict[str, Any]:
    """Load built-in archetype profile template JSON."""
    if archetype not in VALID_ARCHETYPES:
        raise ValueError(f"Unsupported archetype '{archetype}'. Expected one of {VALID_ARCHETYPES}.")
    tpl_path = PROFILES_DIR / f"{archetype}.json"
    if not tpl_path.is_file():
        raise FileNotFoundError(f"Profile template not found: {tpl_path}")
    return json.loads(tpl_path.read_text(encoding="utf-8"))


def resolve_profile_path(explicit: Path | None, work_dir: Path) -> Path | None:
    """Resolve subject profile JSON path if explicitly given or present in work_dir."""
    if explicit is not None:
        resolved = explicit.resolve()
        if not resolved.is_file():
            raise FileNotFoundError(f"Profile file not found: {resolved}")
        return resolved
    for cand in (work_dir / "config" / "profile.json", work_dir / "profile.json"):
        if cand.is_file():
            return cand.resolve()
    return None


def load_subject_profile(
    work_dir: Path | None = None,
    explicit_path: Path | None = None,
    archetype: str | None = None,
) -> tuple[dict[str, Any], Path | None]:
    """Load subject profile merged over its archetype template; returns (profile, path_or_none)."""
    found_path: Path | None = None
    if explicit_path is not None or work_dir is not None:
        wd = work_dir.resolve() if work_dir is not None else Path(".")
        found_path = resolve_profile_path(explicit_path, wd)

    if found_path is not None:
        raw = json.loads(found_path.read_text(encoding="utf-8"))
        arch = raw.get("archetype") or archetype or "law_mcq"
        if arch not in VALID_ARCHETYPES:
            arch = "law_mcq"
        base = get_archetype_template(arch)
        return deep_merge_dict(base, raw), found_path

    return get_archetype_template(archetype or "law_mcq"), None


def _infer_target_keywords(target_exam: str) -> list[str]:
    text = target_exam.strip()
    if not text:
        return ["地方"]
    if "高考" in text or "高等考試" in text:
        return ["高等考試三級", "高考三級", "高考"] if "三" in text else ["高等考試", "高考"]
    if "普考" in text or "普通考試" in text:
        return ["普通考試", "普考"]
    if "地方" in text or "地特" in text:
        if "三等" in text:
            return ["地方", "三等"]
        if "五等" in text:
            return ["地方", "五等"]
        return ["地方"]
    if "初等" in text:
        return ["初等"]
    if "司法" in text or "司特" in text:
        return ["司法"]
    if "關務" in text:
        return ["關務"]
    return [text]


def init_subject_workspace(
    work_dir: Path,
    subject: str,
    target_exam: str,
    archetype: str = "law_mcq",
    target_keyword: str | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Initialize a subject workspace with config/profile.json, weights.json, and standard folders."""
    wd = work_dir.resolve()
    for sub in ("config", "raw", "structured", "signals", "outputs"):
        (wd / sub).mkdir(parents=True, exist_ok=True)

    profile = get_archetype_template(archetype)
    profile["subject"] = subject
    profile["target_exam"] = target_exam

    ingestion = profile.setdefault("ingestion", {})
    if target_keyword and target_keyword.strip():
        kw_list = [k.strip() for k in target_keyword.split(",") if k.strip()]
        ingestion["target_keywords"] = kw_list
        ingestion["target_match_mode"] = "all" if len(kw_list) > 1 else "any"
    else:
        inferred = _infer_target_keywords(target_exam)
        ingestion["target_keywords"] = inferred
        ingestion["target_match_mode"] = "all" if (
            len(inferred) > 1 and ("地方" in inferred or "地特" in target_exam)
        ) else "any"
    ingestion["target_group_label"] = target_exam

    if archetype == "mixed_mcq" or "三等" in target_exam or "高考" in target_exam:
        excl = ingestion.get("exclude_keywords") or []
        ingestion["exclude_keywords"] = [k for k in excl if k not in ("三等", "申論")]

    profile_out = wd / "config" / "profile.json"
    if overwrite or not profile_out.exists():
        profile_out.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")

    weights_tpl_name = profile.get("default_weights_template") or (
        "weights_default.json" if archetype == "law_mcq" else "weights_theory.json"
    )
    weights_src = TEMPLATES_DIR / weights_tpl_name
    weights_out = wd / "config" / "weights.json"
    if (overwrite or not weights_out.exists()) and weights_src.is_file():
        weights_out.write_text(weights_src.read_text(encoding="utf-8"), encoding="utf-8")

    signals_out = wd / "signals" / "change_signals.json"
    if not signals_out.exists():
        signals_out.write_text(json.dumps({"schema_version": 1, "signals": []}, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "work_dir": str(wd),
        "archetype": archetype,
        "profile_path": str(profile_out),
        "weights_path": str(weights_out),
        "signals_path": str(signals_out),
    }
