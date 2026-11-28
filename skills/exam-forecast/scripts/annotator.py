"""Rule-based granular topic annotation + compact AI override merge."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


def _normalize_statute(s: str) -> str:
    return re.sub(r"\s+", "", s)


def annotate_dataset(
    dataset_path: Path,
    taxonomy_path: Path,
    output_path: Path,
    overrides_path: Path | None = None,
    low_conf_batch_path: Path | None = None,
) -> dict[str, Any]:
    """Annotate every MCQ with granular topic_id(s) from taxonomy + optional AI overrides."""
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    taxonomy = json.loads(taxonomy_path.read_text(encoding="utf-8"))
    topics = taxonomy["topics"]

    overrides: dict[str, dict[str, Any]] = {}
    if overrides_path and overrides_path.exists():
        ov_data = json.loads(overrides_path.read_text(encoding="utf-8"))
        for item in ov_data.get("overrides", []):
            overrides[item["question_id"]] = item

    compiled_topics = [
        (
            t,
            {_normalize_statute(s) for s in t.get("statutes", [])},
            t.get("core_keywords", []),
            t.get("keywords", []),
            t.get("negative_keywords", []),
        )
        for t in topics
    ]

    stats = {"high": 0, "medium": 0, "low": 0, "override": 0, "unmapped": 0}
    low_conf_items: list[dict[str, Any]] = []

    for paper in dataset.get("papers", []):
        for q in paper.get("questions", []):
            qid = q["question_id"]
            if qid in overrides:
                ov = overrides[qid]
                q["primary_topic"] = ov["primary_topic"]
                q["secondary_topics"] = ov.get("secondary_topics", [])
                q["annotation_confidence"] = "override"
                q["annotation_reason"] = ov.get("reason", "AI review override")
                stats["override"] += 1
                continue

            passage_text = q.get("passage_context", "")
            stem_text = q.get("stem", "")
            stem_and_passage = f"{passage_text} {stem_text}".strip() if passage_text else stem_text
            full_text = f"{stem_and_passage} {' '.join(q.get('options', {}).values())}".strip()
            q_statutes = {_normalize_statute(s) for s in q.get("citations", {}).get("statutes", [])}

            scored: list[tuple[float, str, list[str]]] = []
            for t, stat_exact, core_kws, kws, neg_kws in compiled_topics:
                score = 0.0
                reasons: list[str] = []

                for qs in q_statutes:
                    if qs in stat_exact:
                        score += 4.0
                        reasons.append(f"法條:{qs}")
                    else:
                        for se in stat_exact:
                            if "第" not in se and qs.startswith(se):
                                score += 2.5
                                reasons.append(f"法規:{se}")

                for ckw in core_kws:
                    if ckw in stem_and_passage:
                        score += 3.5
                        reasons.append(f"核心詞:{ckw}")
                    elif ckw in full_text:
                        score += 2.0
                        reasons.append(f"選項核心詞:{ckw}")

                for kw in kws:
                    if kw in stem_and_passage:
                        score += 1.8
                        reasons.append(f"題幹:{kw}")
                    elif kw in full_text:
                        score += 0.9
                        reasons.append(f"選項:{kw}")

                for nkw in neg_kws:
                    if nkw and nkw in full_text:
                        score -= 2.0
                        reasons.append(f"排除詞:{nkw}")

                if score > 0:
                    scored.append((score, t["topic_id"], reasons))

            scored.sort(key=lambda x: x[0], reverse=True)

            if not scored:
                q["primary_topic"] = None
                q["secondary_topics"] = []
                q["annotation_confidence"] = "unmapped"
                q["annotation_reason"] = "no_rule_match"
                stats["unmapped"] += 1
                item = {
                    "question_id": qid,
                    "stem": stem_text,
                    "options": q.get("options", {}),
                    "answer": q.get("answer"),
                    "citations": q.get("citations", {}),
                    "candidate_topics": [],
                }
                if passage_text:
                    item["passage_context"] = passage_text
                if q.get("warnings"):
                    item["warnings"] = q["warnings"]
                low_conf_items.append(item)
            else:
                top_score, top_id, top_reasons = scored[0]
                sec_ids = [tid for sc, tid, _ in scored[1:3] if sc >= top_score * 0.55 and sc >= 1.8]
                conf = "high" if top_score >= 3.5 else ("medium" if top_score >= 1.8 else "low")
                q["primary_topic"] = top_id
                q["secondary_topics"] = sec_ids
                q["annotation_confidence"] = conf
                q["annotation_reason"] = "; ".join(top_reasons[:4])
                stats[conf] += 1

                if conf == "low":
                    item = {
                        "question_id": qid,
                        "stem": stem_text,
                        "options": q.get("options", {}),
                        "answer": q.get("answer"),
                        "citations": q.get("citations", {}),
                        "candidate_topics": [tid for _, tid, _ in scored[:3]],
                    }
                    if passage_text:
                        item["passage_context"] = passage_text
                    if q.get("warnings"):
                        item["warnings"] = q["warnings"]
                    low_conf_items.append(item)

    dataset["annotation_stats"] = stats
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(dataset, ensure_ascii=False, indent=2), encoding="utf-8")

    if low_conf_batch_path is not None:
        low_conf_batch_path.parent.mkdir(parents=True, exist_ok=True)
        low_conf_batch_path.write_text(
            json.dumps({"count": len(low_conf_items), "items": low_conf_items}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return {"stats": stats, "low_or_unmapped_count": len(low_conf_items)}
