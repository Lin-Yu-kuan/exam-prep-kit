"""Strict temporal blind backtesting against held-out target exam year."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from scorer import score_topics


def eval_recall(
    rankings: list[dict[str, Any]],
    held_out_qs: list[dict[str, Any]],
    ks: tuple[int, ...] = (10, 15, 20, 25),
) -> dict[str, Any]:
    total = len(held_out_qs)
    ranked_ids = [r["topic_id"] for r in rankings]
    tier_map = {r["topic_id"]: r["tier"] for r in rankings}

    recalls: dict[str, Any] = {}
    for k in ks:
        top_set = set(ranked_ids[:k])
        hits = [q for q in held_out_qs if q.get("primary_topic") in top_set]
        recalls[f"Recall@{k}"] = round(len(hits) / total, 4) if total else 0.0
        recalls[f"Hits@{k}"] = len(hits)

    ab_set = {tid for tid, t in tier_map.items() if t in ("A", "B")}
    abc_set = {tid for tid, t in tier_map.items() if t in ("A", "B", "C")}
    ab_hits = [q for q in held_out_qs if q.get("primary_topic") in ab_set]
    abc_hits = [q for q in held_out_qs if q.get("primary_topic") in abc_set]

    recalls["Tier_AB_Coverage"] = round(len(ab_hits) / total, 4) if total else 0.0
    recalls["Tier_AB_Hits"] = len(ab_hits)
    recalls["Tier_ABC_Coverage"] = round(len(abc_hits) / total, 4) if total else 0.0
    recalls["Tier_ABC_Hits"] = len(abc_hits)
    return recalls


def run_backtest(
    dataset_path: Path,
    taxonomy_path: Path,
    weights_path: Path,
    signals_path: Path | None,
    train_years: list[int],
    test_year: int,
    spillover_years: list[int],
    as_of: str,
    output_path: Path | None = None,
) -> dict[str, Any]:
    """Compare Multi-Factor forecast vs Frequency-Only baseline on held-out target exam."""
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    taxonomy = json.loads(taxonomy_path.read_text(encoding="utf-8"))
    weights_cfg = json.loads(weights_path.read_text(encoding="utf-8"))

    held_out_qs: list[dict[str, Any]] = [
        q
        for paper in dataset.get("papers", [])
        if paper.get("is_target") and paper.get("year") == test_year
        for q in paper.get("questions", [])
    ]
    if not held_out_qs:
        raise ValueError(f"No held-out target questions found for test_year={test_year}")

    multi = score_topics(
        dataset=dataset, taxonomy=taxonomy, weights_cfg=weights_cfg,
        signals_path=signals_path, train_years=train_years,
        spillover_years=spillover_years, as_of=as_of,
    )
    baseline = score_topics(
        dataset=dataset, taxonomy=taxonomy, weights_cfg=weights_cfg,
        signals_path=signals_path, train_years=train_years,
        spillover_years=spillover_years, as_of=as_of,
        weights_override={"freq": 1.0, "cycle": 0.0, "spillover": 0.0, "change": 0.0},
    )

    multi_eval = eval_recall(multi["rankings"], held_out_qs)
    base_eval = eval_recall(baseline["rankings"], held_out_qs)
    lift = {
        k: round(multi_eval[k] - base_eval[k], 4)
        for k in multi_eval
        if k.startswith("Recall@") or k.endswith("_Coverage")
    }

    multi_top20 = {r["topic_id"]: r for r in multi["rankings"][:20]}
    base_top20 = {r["topic_id"] for r in baseline["rankings"][:20]}
    rescued_topics = set(multi_top20.keys()) - base_top20
    rescued_questions = [
        {
            "question_id": q["question_id"],
            "primary_topic": q.get("primary_topic"),
            "stem_preview": q.get("stem", "")[:60],
            "rank_multi": multi_top20[q["primary_topic"]]["rank"],
            "spillover_hits": multi_top20[q["primary_topic"]]["raw"]["spillover_hits"],
            "active_signals": [s["signal_id"] for s in multi_top20[q["primary_topic"]]["raw"]["active_signals"]],
        }
        for q in held_out_qs
        if q.get("primary_topic") in rescued_topics
    ]

    multi_abc = {r["topic_id"] for r in multi["rankings"] if r["tier"] in ("A", "B", "C")}
    multi_rank_map = {r["topic_id"]: r["rank"] for r in multi["rankings"]}
    missed_questions = [
        {
            "question_id": q["question_id"],
            "primary_topic": q.get("primary_topic"),
            "rank_multi": multi_rank_map.get(q.get("primary_topic")),
            "stem_preview": q.get("stem", "")[:70],
        }
        for q in held_out_qs
        if q.get("primary_topic") not in multi_abc
    ]

    result = {
        "test_year": test_year,
        "held_out_count": len(held_out_qs),
        "train_years": train_years,
        "spillover_years": spillover_years,
        "as_of": as_of,
        "multi_factor_eval": multi_eval,
        "baseline_freq_eval": base_eval,
        "lift": lift,
        "rescued_by_multifactor_top20": rescued_questions,
        "missed_outside_abc": missed_questions,
        "actual_topic_distribution": dict(Counter(q.get("primary_topic") or "UNMAPPED" for q in held_out_qs).most_common()),
        "multi_rankings": multi["rankings"],
        "baseline_rankings": baseline["rankings"],
    }
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
