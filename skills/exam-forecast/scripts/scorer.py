"""Multi-factor topic scoring and A/B/C tier assignment."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

from signals import load_active_signals


def _minmax_normalize(raw: dict[str, float]) -> dict[str, float]:
    if not raw:
        return {}
    max_v = max(raw.values())
    if max_v <= 0:
        return {k: 0.0 for k in raw}
    return {k: round(v / max_v, 4) for k, v in raw.items()}


def score_topics(
    dataset: dict[str, Any],
    taxonomy: dict[str, Any],
    weights_cfg: dict[str, Any],
    signals_path: Path | None,
    train_years: list[int],
    spillover_years: list[int],
    as_of: str,
    weights_override: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Compute S_freq, S_cycle, S_spillover, S_change and composite scores for all topics."""
    w = weights_override if weights_override else weights_cfg["weights"]
    spill_w_map: dict[str, float] = weights_cfg.get("spillover_exam_weights", {})
    rec_cfg = weights_cfg.get("signal_recency_months", {})

    sig_bundle = load_active_signals(
        signals_path=signals_path,
        as_of=as_of,
        full_weight_max_months=float(rec_cfg.get("full_weight_max_months", 18.0)),
        half_weight_max_months=float(rec_cfg.get("half_weight_max_months", 24.0)),
        old_weight=float(rec_cfg.get("old_weight", 0.2)),
    )

    topic_meta = {t["topic_id"]: t for t in taxonomy["topics"]}
    all_tids = list(topic_meta.keys())

    target_counts_by_year: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    target_examples: dict[str, list[str]] = defaultdict(list)
    spillover_raw: dict[str, float] = {tid: 0.0 for tid in all_tids}
    spillover_hits: dict[str, list[str]] = defaultdict(list)

    train_year_set = set(train_years)
    spill_year_set = set(spillover_years)
    max_train_year = max(train_years) if train_years else 0

    for paper in dataset.get("papers", []):
        yr = paper.get("year")
        eg = paper.get("exam_group", "")
        is_target = bool(paper.get("is_target"))

        for q in paper.get("questions", []):
            tid = q.get("primary_topic")
            if not tid or tid not in topic_meta:
                continue
            all_q_tids = [tid] + [s for s in q.get("secondary_topics", []) if s in topic_meta]

            if is_target and yr in train_year_set:
                for idx_t, t_id in enumerate(all_q_tids):
                    wt = 1.0 if idx_t == 0 else 0.35
                    target_counts_by_year[t_id][yr] += wt
                    if idx_t == 0:
                        target_examples[t_id].append(q["question_id"])

            if (not is_target) and yr in spill_year_set:
                ew = float(spill_w_map.get(eg, 1.0))
                for idx_t, t_id in enumerate(all_q_tids):
                    wt = ew if idx_t == 0 else ew * 0.35
                    spillover_raw[t_id] += wt
                    if idx_t == 0:
                        spillover_hits[t_id].append(f"{yr}{eg}#{q['question_number']}")

    freq_raw: dict[str, float] = {tid: 0.0 for tid in all_tids}
    cycle_raw: dict[str, float] = {tid: 0.0 for tid in all_tids}

    for tid in all_tids:
        yr_map = target_counts_by_year[tid]
        total_hits = sum(yr_map.values())
        weighted_hits = 0.0
        for yr, cnt in yr_map.items():
            rec = 1.2 if yr >= max_train_year - 2 else 1.0
            weighted_hits += cnt * rec
        freq_raw[tid] = weighted_hits

        if total_hits >= 1.5 and max_train_year > 0:
            active_yrs = sorted(y for y, c in yr_map.items() if c >= 1.0)
            if active_yrs:
                gap = max_train_year - active_yrs[-1]
                if gap >= 1:
                    cycle_raw[tid] = min(gap, 3) * min(total_hits, 6.0) / 6.0

    change_raw = {tid: float(sig_bundle["topic_raw_scores"].get(tid, 0.0)) for tid in all_tids}
    norm_freq = _minmax_normalize(freq_raw)
    norm_cycle = _minmax_normalize(cycle_raw)
    norm_spill = _minmax_normalize(spillover_raw)
    norm_change = _minmax_normalize(change_raw)

    rows: list[dict[str, Any]] = []
    for tid in all_tids:
        sf = norm_freq.get(tid, 0.0)
        sc = norm_cycle.get(tid, 0.0)
        ss = norm_spill.get(tid, 0.0)
        sg = norm_change.get(tid, 0.0)
        total_score = round(
            w["freq"] * sf + w["cycle"] * sc + w["spillover"] * ss + w["change"] * sg,
            4,
        )
        rows.append({
            "topic_id": tid,
            "domain": topic_meta[tid]["domain"],
            "label": topic_meta[tid]["label"],
            "score": total_score,
            "components": {"S_freq": sf, "S_cycle": sc, "S_spillover": ss, "S_change": sg},
            "raw": {
                "target_hits": round(sum(target_counts_by_year[tid].values()), 2),
                "target_years_active": sorted(y for y, c in target_counts_by_year[tid].items() if c >= 1.0),
                "spillover_hits": spillover_hits[tid],
                "active_signals": [
                    {
                        "signal_id": s["signal_id"],
                        "title": s["title"],
                        "published_date": s["published_date"],
                        "effective_weight": s["effective_weight"],
                    }
                    for s in sig_bundle["topic_signals_map"].get(tid, [])
                ],
                "target_examples": target_examples[tid][:6],
            },
        })

    rows.sort(key=lambda r: (r["score"], r["components"]["S_freq"], r["components"]["S_spillover"]), reverse=True)

    tiers_cfg = weights_cfg.get("tiers", {})
    tier_a_n = int(tiers_cfg.get("tier_a_top_n", 12))
    tier_b_n = int(tiers_cfg.get("tier_b_top_n", 24))
    tier_c_thresh = float(tiers_cfg.get("tier_c_min_signal_or_spillover", 0.25))

    for rank, row in enumerate(rows, start=1):
        row["rank"] = rank
        c = row["components"]
        if rank <= tier_a_n:
            row["tier"] = "A"
        elif rank <= tier_b_n:
            row["tier"] = "B"
        elif c["S_change"] >= tier_c_thresh or c["S_spillover"] >= tier_c_thresh:
            row["tier"] = "C"
        else:
            row["tier"] = "D"

    return {
        "train_years": train_years,
        "spillover_years": spillover_years,
        "as_of": as_of,
        "weights": w,
        "signal_summary": {
            "active_count": sig_bundle["active_count"],
            "filtered_out_count": sig_bundle["filtered_out_count"],
        },
        "rankings": rows,
    }
