"""External legal change signals loader with strict --as-of anti-leakage filtering."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any


def _months_between(older: date, newer: date) -> float:
    return (newer.year - older.year) * 12.0 + (newer.month - older.month) + (newer.day - older.day) / 30.0


def load_active_signals(
    signals_path: Path | None,
    as_of: str,
    full_weight_max_months: float = 18.0,
    half_weight_max_months: float = 24.0,
    old_weight: float = 0.2,
) -> dict[str, Any]:
    """Load signals published on or before `as_of` (YYYY-MM-DD) and compute recency weights."""
    if signals_path is None or not signals_path.exists():
        return {
            "as_of": as_of,
            "active_count": 0,
            "filtered_out_count": 0,
            "active_signals": [],
            "filtered_out": [],
            "topic_raw_scores": {},
            "topic_signals_map": {},
        }

    cutoff = date.fromisoformat(as_of)
    raw = json.loads(signals_path.read_text(encoding="utf-8"))

    active: list[dict[str, Any]] = []
    filtered_out: list[dict[str, Any]] = []
    topic_signal_scores: dict[str, float] = {}
    topic_signals_map: dict[str, list[dict[str, Any]]] = {}

    for sig in raw.get("signals", []):
        pub_str = sig["published_date"]
        pub_date = date.fromisoformat(pub_str)
        if pub_date > cutoff:
            filtered_out.append({
                "signal_id": sig["signal_id"],
                "published_date": pub_str,
                "reason": f"published after cutoff {as_of}",
            })
            continue

        age_months = max(0.0, _months_between(pub_date, cutoff))
        if age_months <= full_weight_max_months:
            recency = 1.0
        elif age_months <= half_weight_max_months:
            recency = 0.5
        else:
            recency = old_weight

        eff_weight = round(float(sig.get("weight_hint", 1.0)) * recency, 4)
        enriched = dict(sig)
        enriched["age_months_at_cutoff"] = round(age_months, 1)
        enriched["effective_weight"] = eff_weight
        active.append(enriched)

        for tid in sig.get("mapped_topic_ids", []):
            topic_signal_scores[tid] = topic_signal_scores.get(tid, 0.0) + eff_weight
            topic_signals_map.setdefault(tid, []).append(enriched)

    return {
        "as_of": as_of,
        "active_count": len(active),
        "filtered_out_count": len(filtered_out),
        "active_signals": active,
        "filtered_out": filtered_out,
        "topic_raw_scores": topic_signal_scores,
        "topic_signals_map": topic_signals_map,
    }
