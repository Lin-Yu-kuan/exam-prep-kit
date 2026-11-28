"""Pack extractor for mcq-playbook: slices forecast, annotated MCQs, and change signals into per-topic packs."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

DECISION_TREE_KEYWORDS = re.compile(
    r"(區分|比較|救濟|類型|要件|流程|步驟|判斷|歸屬|途徑|管轄|委任|委託|委辦|處分|訴訟|"
    r"撤銷|廢止|附款|責任|賠償|原則|構成|爭議|順序|模型|學派|推導|效果|移動|分錄)"
)


def _find_first_existing(candidates: list[Path]) -> Path | None:
    for path in candidates:
        if path.is_file():
            return path
    return None


def resolve_inputs(
    work_dir: Path,
    forecast_path: Path | None = None,
    dataset_path: Path | None = None,
    signals_path: Path | None = None,
) -> dict[str, Path | None]:
    """Auto-discover forecast JSON, annotated MCQ dataset, signals, and optional config files."""
    wd = work_dir.resolve()

    if forecast_path is None:
        fc_candidates: list[Path] = []
        for folder in (wd / "outputs", wd):
            if folder.is_dir():
                fc_candidates.extend(sorted(folder.glob("forecast_*.json")))
        if not fc_candidates:
            raise FileNotFoundError(
                f"No forecast_*.json found under {wd} or {wd / 'outputs'}. Pass --forecast explicitly."
            )
        forecast_path = fc_candidates[-1]
    else:
        forecast_path = forecast_path.resolve()
        if not forecast_path.is_file():
            raise FileNotFoundError(f"Forecast file not found: {forecast_path}")

    if dataset_path is None:
        dataset_path = _find_first_existing(
            [
                wd / "structured" / "mcq_annotated.json",
                wd / "mcq_annotated.json",
            ]
        )
        if dataset_path is None:
            raise FileNotFoundError(
                f"No mcq_annotated.json found under {wd} or {wd / 'structured'}. Pass --dataset explicitly."
            )
    else:
        dataset_path = dataset_path.resolve()
        if not dataset_path.is_file():
            raise FileNotFoundError(f"Dataset file not found: {dataset_path}")

    if signals_path is None:
        signals_path = _find_first_existing(
            [
                wd / "signals" / "change_signals.json",
                wd / "change_signals.json",
            ]
        )
    else:
        signals_path = signals_path.resolve()
        if not signals_path.is_file():
            raise FileNotFoundError(f"Signals file not found: {signals_path}")

    taxonomy_path = _find_first_existing([wd / "config" / "taxonomy.json", wd / "taxonomy.json"])
    profile_path = _find_first_existing([wd / "config" / "profile.json", wd / "profile.json"])

    return {
        "forecast": forecast_path,
        "dataset": dataset_path,
        "signals": signals_path,
        "taxonomy": taxonomy_path,
        "profile": profile_path,
    }


def _suggest_card_type(
    ranking: dict[str, Any],
    active_signals: list[dict[str, Any]],
    preferred_card_type: str | None = None,
) -> str:
    """Heuristically recommend decision_tree, matrix_card, or signal_alert."""
    tier = ranking.get("tier", "A")
    s_change = float(ranking.get("components", {}).get("S_change", 0.0) or 0.0)
    label = str(ranking.get("label", ""))

    if (tier == "C" and active_signals) or s_change >= 0.4:
        return "signal_alert"
    if preferred_card_type in ("decision_tree", "matrix_card", "signal_alert"):
        return preferred_card_type
    if DECISION_TREE_KEYWORDS.search(label):
        return "decision_tree"
    return "matrix_card"


def _merge_signals(
    raw_signals: list[dict[str, Any]],
    signal_catalog: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    for sig in raw_signals:
        sid = str(sig.get("signal_id", "")).strip()
        if not sid or sid in seen:
            continue
        seen.add(sid)
        full = signal_catalog.get(sid, {})
        item = {
            "signal_id": sid,
            "type": full.get("type", sig.get("type", "")),
            "title": full.get("title", sig.get("title", "")),
            "published_date": full.get("published_date", sig.get("published_date", "")),
            "effective_date": full.get("effective_date", ""),
            "mapped_articles": full.get("mapped_articles", []),
            "source_url": full.get("source_url", ""),
            "effective_weight": sig.get("effective_weight"),
        }
        merged.append(item)
    return merged


def _build_question_record(paper: dict[str, Any], q: dict[str, Any], match_role: str) -> dict[str, Any]:
    rec: dict[str, Any] = {
        "question_id": q.get("question_id"),
        "paper_id": paper.get("paper_id"),
        "year": q.get("year", paper.get("year")),
        "exam_group": q.get("exam_group", paper.get("exam_group")),
        "is_target": bool(q.get("is_target", paper.get("is_target", False))),
        "question_number": q.get("question_number"),
        "match_role": match_role,
        "stem": q.get("stem", ""),
        "options": q.get("options", {}),
        "answer": q.get("answer") or q.get("official_answer"),
        "citations": q.get("citations", {}),
        "annotation_reason": q.get("annotation_reason", ""),
    }
    if q.get("passage_context"):
        rec["passage_context"] = q["passage_context"]
    if q.get("warnings"):
        rec["warnings"] = q["warnings"]
    return rec


def extract_packs(
    work_dir: Path,
    out_dir: Path,
    forecast_path: Path | None = None,
    dataset_path: Path | None = None,
    signals_path: Path | None = None,
    tiers: list[str] | None = None,
    topics: list[str] | None = None,
    top: int | None = None,
) -> dict[str, Any]:
    """Slice forecast rankings, annotated questions, and signals into per-topic JSON packs."""
    resolved = resolve_inputs(
        work_dir=work_dir,
        forecast_path=forecast_path,
        dataset_path=dataset_path,
        signals_path=signals_path,
    )
    forecast_data = json.loads(resolved["forecast"].read_text(encoding="utf-8"))
    dataset_data = json.loads(resolved["dataset"].read_text(encoding="utf-8"))

    preferred_types: dict[str, str] = {}
    if resolved["taxonomy"] is not None:
        tax_data = json.loads(resolved["taxonomy"].read_text(encoding="utf-8"))
        for t in tax_data.get("topics", []):
            if t.get("topic_id") and t.get("preferred_card_type"):
                preferred_types[str(t["topic_id"])] = str(t["preferred_card_type"])

    terminology: dict[str, Any] | None = None
    if resolved["profile"] is not None:
        prof_data = json.loads(resolved["profile"].read_text(encoding="utf-8"))
        if isinstance(prof_data.get("terminology"), dict):
            terminology = prof_data["terminology"]

    signal_catalog: dict[str, dict[str, Any]] = {}
    if resolved["signals"] is not None:
        sig_data = json.loads(resolved["signals"].read_text(encoding="utf-8"))
        for entry in sig_data.get("signals", []):
            sid = str(entry.get("signal_id", "")).strip()
            if sid:
                signal_catalog[sid] = entry

    rankings = forecast_data.get("rankings", [])
    if topics:
        wanted = {t.strip() for t in topics if t.strip()}
        selected = [r for r in rankings if r.get("topic_id") in wanted]
    else:
        allowed_tiers = {t.strip().upper() for t in (tiers or ["A", "B", "C"]) if t.strip()}
        selected = [r for r in rankings if str(r.get("tier", "")).upper() in allowed_tiers]
        if top is not None and top > 0:
            selected = selected[:top]

    topic_questions: dict[str, list[dict[str, Any]]] = {}
    for paper in dataset_data.get("papers", []):
        for q in paper.get("questions", []):
            primary = q.get("primary_topic")
            secondaries = q.get("secondary_topics") or []
            if primary:
                topic_questions.setdefault(primary, []).append(
                    _build_question_record(paper, q, "primary")
                )
            for sec in secondaries:
                if sec and sec != primary:
                    topic_questions.setdefault(sec, []).append(
                        _build_question_record(paper, q, "secondary")
                    )

    spillover_years = set(forecast_data.get("spillover_years") or [])
    train_years = forecast_data.get("train_years") or []
    latest_train_year = max(train_years) if train_years else None

    out_resolved = out_dir.resolve()
    packs_dir = out_resolved / "packs"
    packs_dir.mkdir(parents=True, exist_ok=True)
    (out_resolved / "cards").mkdir(parents=True, exist_ok=True)

    manifest_items: list[dict[str, Any]] = []
    for ranking in selected:
        tid = ranking["topic_id"]
        all_qs = topic_questions.get(tid, [])
        all_qs_sorted = sorted(
            all_qs,
            key=lambda x: (int(x.get("year") or 0), str(x.get("paper_id") or ""), int(x.get("question_number") or 0)),
        )

        val_qs: list[dict[str, Any]] = []
        hist_qs: list[dict[str, Any]] = []
        for q in all_qs_sorted:
            q_year = q.get("year")
            if q_year in spillover_years or (latest_train_year is not None and q_year == latest_train_year):
                val_qs.append(q)
            else:
                hist_qs.append(q)

        if not val_qs and hist_qs:
            split_idx = max(0, len(hist_qs) - 5)
            val_qs = hist_qs[split_idx:]
            hist_qs = hist_qs[:split_idx]

        raw_sigs = ranking.get("raw", {}).get("active_signals", [])
        merged_sigs = _merge_signals(raw_sigs, signal_catalog)
        suggested = _suggest_card_type(ranking, merged_sigs, preferred_types.get(tid))

        pack_obj = {
            "schema_version": 1,
            "topic_id": tid,
            "topic_label": ranking.get("label", ""),
            "domain": ranking.get("domain", ""),
            "tier": ranking.get("tier", "A"),
            "rank": ranking.get("rank", 0),
            "score": ranking.get("score", 0.0),
            "components": ranking.get("components", {}),
            "suggested_card_type": suggested,
            "active_signals": merged_sigs,
            "total_questions": len(all_qs_sorted),
            "validation_questions": val_qs,
            "history_questions": hist_qs,
        }
        pack_file = packs_dir / f"{tid}.json"
        pack_file.write_text(json.dumps(pack_obj, ensure_ascii=False, indent=2), encoding="utf-8")

        manifest_items.append(
            {
                "topic_id": tid,
                "topic_label": pack_obj["topic_label"],
                "domain": pack_obj["domain"],
                "tier": pack_obj["tier"],
                "rank": pack_obj["rank"],
                "score": pack_obj["score"],
                "suggested_card_type": suggested,
                "active_signal_count": len(merged_sigs),
                "total_questions": len(all_qs_sorted),
                "validation_count": len(val_qs),
                "history_count": len(hist_qs),
                "pack_path": str(pack_file),
            }
        )

    manifest: dict[str, Any] = {
        "schema_version": 1,
        "work_dir": str(work_dir.resolve()),
        "out_dir": str(out_resolved),
        "sources": {
            "forecast": str(resolved["forecast"]),
            "dataset": str(resolved["dataset"]),
            "signals": str(resolved["signals"]) if resolved["signals"] else None,
        },
        "as_of": forecast_data.get("as_of"),
        "train_years": train_years,
        "spillover_years": sorted(spillover_years),
        "pack_count": len(manifest_items),
        "topics": manifest_items,
    }
    if terminology:
        manifest["terminology"] = terminology
    manifest_file = packs_dir / "manifest.json"
    manifest_file.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "manifest_path": str(manifest_file),
        "pack_count": len(manifest_items),
        "topic_ids": [item["topic_id"] for item in manifest_items],
    }
