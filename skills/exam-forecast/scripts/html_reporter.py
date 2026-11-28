"""Deterministic modern blue-slate interactive HTML dashboard generator for exam-forecast."""

from __future__ import annotations

import hashlib
import html
import json
from pathlib import Path
from typing import Any


def _safe_json_for_html(obj: Any) -> str:
    """Serialize JSON safely for inline <script> embedding."""
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def _format_years_range(years: list[int]) -> str:
    if not years:
        return "—"
    ys = sorted(int(y) for y in years)
    if len(ys) >= 2 and ys[-1] - ys[0] == len(ys) - 1:
        return f"{ys[0]}–{ys[-1]} 年（{len(ys)} 年）"
    return "、".join(f"{y}" for y in ys) + f" 年（{len(ys)} 年）"


def _build_topics_payload(rankings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for r in rankings:
        tier = str(r.get("tier", "")).upper()
        if tier not in ("A", "B", "C"):
            continue
        comp = r.get("components", {})
        raw = r.get("raw", {})
        active_sigs = raw.get("active_signals") or []
        entry: dict[str, Any] = {
            "rank": int(r.get("rank", 0)),
            "tier": tier,
            "code": str(r.get("topic_id", "")),
            "name": str(r.get("label", "")),
            "score": round(float(r.get("score", 0.0)), 3),
            "spillover": list(raw.get("spillover_hits") or [])[: (4 if tier == "A" else 3)],
            "signals": [str(s.get("signal_id", "")) for s in active_sigs if s.get("signal_id")],
            "changes": [str(s.get("title", "")) for s in active_sigs if s.get("title")],
            "examples": list(raw.get("target_examples") or [])[:2],
        }
        if tier == "A":
            years_cnt = len(raw.get("target_years_active") or [])
            entry["freqDesc"] = f"{raw.get('target_hits', 0)} ({years_cnt}年)"
        else:
            entry["sFreq"] = round(float(comp.get("S_freq", 0.0)), 2)
            entry["sCycle"] = round(float(comp.get("S_cycle", 0.0)), 2)
            entry["sSpill"] = round(float(comp.get("S_spillover", 0.0)), 2)
            entry["sChg"] = round(float(comp.get("S_change", 0.0)), 2)
        items.append(entry)
    return items


def _normalize_quiz_questions(quiz_questions: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    if not quiz_questions:
        return []
    out: list[dict[str, Any]] = []
    for idx, q in enumerate(quiz_questions, start=1):
        opts = q.get("options") or []
        if isinstance(opts, dict):
            opts = [{"key": str(k), "text": str(v)} for k, v in opts.items()]
        else:
            opts = [{"key": str(o.get("key", "")), "text": str(o.get("text", ""))} for o in opts]
        out.append(
            {
                "id": int(q.get("id", idx)),
                "tags": [str(t) for t in (q.get("tags") or [])],
                "source": str(q.get("source", "考前擬真演練")),
                "question": str(q.get("question", "")),
                "options": opts,
                "answer": str(q.get("answer", "")).strip().upper(),
                "explanation": str(q.get("explanation", "")),
            }
        )
    return out


DEFAULT_HTML_TERMINOLOGY: dict[str, str] = {
    "subtitle": "整合歷屆目標考科、同年度跨考外溢考題、最新修法與實務裁定之視覺化複習指南",
    "signal_label": "最新修法與判決",
    "signal_desc": "融合最新修法、憲法法庭判決與最高法院大法庭裁定，專防冷門突襲題。",
    "signal_filter_btn": "只看有新修法／判決訊號",
    "tier_c_desc": "低頻但今年有強修法/裁定訊號",
    "search_placeholder": "搜尋考點代碼、法條關鍵字或變動訊號...",
}


def render_forecast_html(
    forecast: dict[str, Any],
    target_year: int,
    out_html: Path,
    subject: str = "行政法概要",
    target_exam: str = "地方特考四等",
    quiz_questions: list[dict[str, Any]] | None = None,
    cost_ledger: dict[str, Any] | None = None,
    terminology: dict[str, Any] | None = None,
) -> Path:
    """Compile a modern blue-slate interactive forecast dashboard HTML from forecast JSON."""
    term = dict(DEFAULT_HTML_TERMINOLOGY)
    if terminology:
        for k, v in terminology.items():
            if v:
                term[k] = str(v)
    rankings = forecast.get("rankings") or []
    topics = _build_topics_payload(rankings)
    tier_a_cnt = sum(1 for t in topics if t["tier"] == "A")
    tier_b_cnt = sum(1 for t in topics if t["tier"] == "B")
    tier_c_cnt = sum(1 for t in topics if t["tier"] == "C")
    total_cnt = len(topics)

    quiz_list = _normalize_quiz_questions(quiz_questions)
    quiz_cnt = len(quiz_list)

    train_years = forecast.get("train_years") or []
    spillover_years = forecast.get("spillover_years") or []
    as_of = str(forecast.get("as_of") or "—")
    active_sig_cnt = int((forecast.get("signal_summary") or {}).get("active_count", 0))
    weights = forecast.get("weights") or {}

    weight_parts = [
        f"freq {round(float(weights.get('freq', 0)) * 100):.0f}%",
        f"spill {round(float(weights.get('spillover', 0)) * 100):.0f}%",
        f"chg {round(float(weights.get('change', 0)) * 100):.0f}%",
    ]
    if float(weights.get("cycle", 0) or 0) > 0:
        weight_parts.insert(1, f"cycle {round(float(weights.get('cycle', 0)) * 100):.0f}%")
    weights_label = " · ".join(weight_parts)

    slug = hashlib.sha1(f"{subject}|{target_exam}|{target_year}".encode("utf-8")).hexdigest()[:10]
    storage_key = f"forecast_{target_year}_checked_{slug}_v1"

    train_desc = _format_years_range(train_years)
    spill_desc = (
        "、".join(str(y) for y in sorted(int(y) for y in spillover_years)) + " 年同級全選擇題"
        if spillover_years
        else "無外溢池"
    )

    ledger_items = cost_ledger or {
        "納入預測考點數": f"{total_cnt} 項（A {tier_a_cnt} / B {tier_b_cnt} / C {tier_c_cnt}）",
        "外部變動訊號數": f"{active_sig_cnt} 筆（截止日 {as_of}）",
        "外部付費 LLM API 費用": "$0（確定性 Python 管線 + 宿主 AI 精簡覆核）",
    }
    ledger_cards_html = "".join(
        f"""<div class="ledger-card">
                <div class="meta-pill-label">{html.escape(str(k))}</div>
                <div class="ledger-val">{html.escape(str(v))}</div>
              </div>"""
        for k, v in ledger_items.items()
    )

    quiz_tab_class = "tab-btn" if quiz_cnt > 0 else "tab-btn hidden"
    page_title = f"{target_year} 年{target_exam}《{subject}》｜猜題預測與實戰複習儀表板"

    html_doc = f"""<!DOCTYPE html>
<html lang="zh-Hant-TW">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(page_title)}</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Fira+Code:wght@400;500;600;700&family=Fira+Sans:wght@400;500;600;700&family=Noto+Sans+TC:wght@400;500;600;700&display=swap" rel="stylesheet" />
  <style>
    :root {{
      --color-primary: #1E40AF;
      --color-primary-soft: #EFF6FF;
      --color-primary-border: #BFDBFE;
      --color-on-primary: #FFFFFF;
      --color-secondary: #3B82F6;
      --color-accent: #D97706;
      --color-accent-soft: #FEF3C7;
      --color-accent-border: #FDE68A;
      --color-danger: #DC2626;
      --color-danger-soft: #FEE2E2;
      --color-success: #059669;
      --color-success-soft: #D1FAE5;
      --color-purple: #7C3AED;
      --color-purple-soft: #EDE9FE;

      --bg-page: #F8FAFC;
      --bg-surface: #FFFFFF;
      --bg-subtle: #F1F5F9;
      --border-color: #E2E8F0;
      --border-strong: #CBD5E1;

      --text-main: #0F172A;
      --text-secondary: #334155;
      --text-muted: #64748B;

      --shadow-sm: 0 1px 2px 0 rgba(15, 23, 42, 0.05);
      --shadow-md: 0 4px 6px -1px rgba(15, 23, 42, 0.07), 0 2px 4px -2px rgba(15, 23, 42, 0.05);
      --radius-md: 10px;
      --radius-lg: 14px;
      --radius-pill: 9999px;
      --transition-fast: 180ms cubic-bezier(0.4, 0, 0.2, 1);
    }}

    html[data-theme="dark"] {{
      --color-primary: #60A5FA;
      --color-primary-soft: rgba(59, 130, 246, 0.16);
      --color-primary-border: rgba(96, 165, 250, 0.35);
      --color-on-primary: #0F172A;
      --color-secondary: #3B82F6;
      --color-accent: #FBBF24;
      --color-accent-soft: rgba(245, 158, 11, 0.16);
      --color-accent-border: rgba(251, 191, 36, 0.35);
      --color-danger: #F87171;
      --color-danger-soft: rgba(248, 113, 113, 0.16);
      --color-success: #34D399;
      --color-success-soft: rgba(52, 211, 153, 0.16);
      --color-purple: #A78BFA;
      --color-purple-soft: rgba(167, 139, 250, 0.16);

      --bg-page: #0B1120;
      --bg-surface: #111827;
      --bg-subtle: #1E293B;
      --border-color: #1F2937;
      --border-strong: #334155;

      --text-main: #F8FAFC;
      --text-secondary: #CBD5E1;
      --text-muted: #94A3B8;

      --shadow-sm: 0 1px 2px 0 rgba(0, 0, 0, 0.3);
      --shadow-md: 0 4px 10px -1px rgba(0, 0, 0, 0.45);
    }}

    *, *::before, *::after {{ box-sizing: border-box; }}

    body {{
      margin: 0;
      font-family: "Fira Sans", "Noto Sans TC", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background-color: var(--bg-page);
      color: var(--text-main);
      line-height: 1.6;
      -webkit-font-smoothing: antialiased;
    }}

    code, .mono {{
      font-family: "Fira Code", ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    }}

    button, input, select {{ font-family: inherit; }}

    :focus-visible {{
      outline: 2px solid var(--color-primary);
      outline-offset: 2px;
    }}

    @media (prefers-reduced-motion: reduce) {{
      *, *::before, *::after {{
        animation-duration: 0.01ms !important;
        transition-duration: 0.01ms !important;
        scroll-behavior: auto !important;
      }}
    }}

    .app-shell {{
      max-width: 1280px;
      margin: 0 auto;
      padding: 20px 20px 64px;
    }}

    .top-header {{
      background: var(--bg-surface);
      border: 1px solid var(--border-color);
      border-radius: var(--radius-lg);
      padding: 24px 28px;
      box-shadow: var(--shadow-sm);
      margin-bottom: 20px;
    }}

    .header-top-row {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: flex-start;
      gap: 16px;
      margin-bottom: 18px;
    }}

    .eyebrow {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: 0.8125rem;
      font-weight: 600;
      color: var(--color-primary);
      background: var(--color-primary-soft);
      border: 1px solid var(--color-primary-border);
      padding: 4px 12px;
      border-radius: var(--radius-pill);
      margin-bottom: 10px;
    }}

    h1 {{
      margin: 0;
      font-size: clamp(1.375rem, 2.5vw, 1.875rem);
      font-weight: 700;
      letter-spacing: -0.01em;
      line-height: 1.3;
    }}

    .subtitle {{
      margin: 6px 0 0;
      font-size: 0.9375rem;
      color: var(--text-muted);
    }}

    .header-actions {{
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
    }}

    .icon-btn {{
      display: inline-flex;
      align-items: center;
      gap: 7px;
      padding: 8px 14px;
      min-height: 40px;
      border-radius: var(--radius-md);
      border: 1px solid var(--border-strong);
      background: var(--bg-surface);
      color: var(--text-secondary);
      font-size: 0.875rem;
      font-weight: 500;
      cursor: pointer;
      transition: background-color var(--transition-fast), border-color var(--transition-fast);
    }}

    .icon-btn:hover {{
      background: var(--bg-subtle);
      border-color: var(--color-primary);
    }}

    .meta-pills {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 12px;
      padding-top: 16px;
      border-top: 1px solid var(--border-color);
    }}

    .meta-pill-card {{
      background: var(--bg-subtle);
      border-radius: var(--radius-md);
      padding: 12px 14px;
      display: flex;
      align-items: flex-start;
      gap: 10px;
    }}

    .meta-pill-icon {{
      color: var(--color-primary);
      flex-shrink: 0;
      margin-top: 2px;
    }}

    .meta-pill-label {{
      font-size: 0.75rem;
      font-weight: 600;
      color: var(--text-muted);
      text-transform: uppercase;
      letter-spacing: 0.03em;
    }}

    .meta-pill-value {{
      font-size: 0.875rem;
      font-weight: 600;
      color: var(--text-main);
      margin-top: 2px;
    }}

    .strategy-grid {{
      display: grid;
      grid-template-columns: 2fr 1fr;
      gap: 16px;
      margin-bottom: 20px;
    }}

    @media (max-width: 900px) {{
      .strategy-grid {{ grid-template-columns: 1fr; }}
    }}

    .panel {{
      background: var(--bg-surface);
      border: 1px solid var(--border-color);
      border-radius: var(--radius-lg);
      padding: 20px 22px;
      box-shadow: var(--shadow-sm);
    }}

    .panel-title {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      font-size: 1rem;
      font-weight: 700;
      margin: 0 0 12px;
    }}

    .panel-title-left {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
    }}

    .alloc-bar {{
      display: flex;
      height: 36px;
      border-radius: var(--radius-md);
      overflow: hidden;
      border: 1px solid var(--border-color);
      margin-bottom: 12px;
    }}

    .alloc-seg {{
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 0.8125rem;
      font-weight: 700;
      color: #FFFFFF;
      cursor: pointer;
      border: none;
      transition: filter var(--transition-fast);
      white-space: nowrap;
      padding: 0 8px;
    }}

    .alloc-seg:hover {{ filter: brightness(1.08); }}
    .alloc-seg.seg-a {{ width: 70%; background: #1E40AF; }}
    .alloc-seg.seg-b {{ width: 20%; background: #D97706; }}
    .alloc-seg.seg-c {{ width: 10%; background: #7C3AED; }}

    .alloc-legend {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 10px;
    }}

    @media (max-width: 640px) {{
      .alloc-legend {{ grid-template-columns: 1fr; }}
    }}

    .alloc-item {{
      background: var(--bg-subtle);
      border-radius: var(--radius-md);
      padding: 10px 12px;
      border-left: 4px solid transparent;
      cursor: pointer;
      transition: background-color var(--transition-fast);
    }}

    .alloc-item:hover {{ background: var(--color-primary-soft); }}
    .alloc-item.tier-a {{ border-left-color: #1E40AF; }}
    .alloc-item.tier-b {{ border-left-color: #D97706; }}
    .alloc-item.tier-c {{ border-left-color: #7C3AED; }}

    .alloc-item-head {{
      font-size: 0.875rem;
      font-weight: 700;
      display: flex;
      justify-content: space-between;
    }}

    .alloc-item-desc {{
      font-size: 0.8125rem;
      color: var(--text-muted);
      margin-top: 2px;
    }}

    .progress-ring-wrap {{ display: flex; align-items: center; gap: 18px; }}
    .progress-stats {{ flex: 1; }}
    .progress-big {{ font-size: 1.75rem; font-weight: 700; line-height: 1.1; color: var(--color-primary); }}
    .progress-sub {{ font-size: 0.8125rem; color: var(--text-muted); margin-top: 4px; }}
    .progress-mini-bars {{ margin-top: 12px; display: grid; gap: 6px; font-size: 0.75rem; }}
    .mini-bar-row {{ display: flex; align-items: center; gap: 8px; }}
    .mini-bar-label {{ width: 44px; font-weight: 600; color: var(--text-secondary); }}
    .mini-bar-track {{ flex: 1; height: 7px; background: var(--bg-subtle); border-radius: var(--radius-pill); overflow: hidden; }}
    .mini-bar-fill {{ height: 100%; border-radius: var(--radius-pill); transition: width 300ms ease; }}

    .nav-tabs {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 16px;
      background: var(--bg-surface);
      padding: 8px;
      border-radius: var(--radius-lg);
      border: 1px solid var(--border-color);
      box-shadow: var(--shadow-sm);
    }}

    .tab-btn {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 10px 16px;
      min-height: 44px;
      border: none;
      border-radius: var(--radius-md);
      background: transparent;
      color: var(--text-secondary);
      font-size: 0.9375rem;
      font-weight: 600;
      cursor: pointer;
      transition: all var(--transition-fast);
    }}

    .tab-btn:hover {{ background: var(--bg-subtle); color: var(--text-main); }}
    .tab-btn.active {{ background: var(--color-primary); color: var(--color-on-primary); }}
    .tab-badge {{ font-size: 0.75rem; padding: 2px 7px; border-radius: var(--radius-pill); background: rgba(128, 128, 128, 0.16); font-weight: 700; }}
    .tab-btn.active .tab-badge {{ background: rgba(255, 255, 255, 0.25); color: inherit; }}

    .filter-bar {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 16px;
      background: var(--bg-surface);
      padding: 12px 16px;
      border-radius: var(--radius-md);
      border: 1px solid var(--border-color);
    }}

    .search-box {{ position: relative; flex: 1; min-width: 240px; max-width: 440px; }}
    .search-icon {{ position: absolute; left: 12px; top: 50%; transform: translateY(-50%); color: var(--text-muted); pointer-events: none; }}
    .search-input {{
      width: 100%;
      min-height: 40px;
      padding: 8px 12px 8px 38px;
      border-radius: var(--radius-md);
      border: 1px solid var(--border-strong);
      background: var(--bg-page);
      color: var(--text-main);
      font-size: 0.9375rem;
    }}

    .filter-toggles {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }}
    .chip-toggle {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 7px 12px;
      min-height: 38px;
      border-radius: var(--radius-pill);
      border: 1px solid var(--border-strong);
      background: var(--bg-page);
      color: var(--text-secondary);
      font-size: 0.8125rem;
      font-weight: 600;
      cursor: pointer;
      transition: all var(--transition-fast);
    }}

    .chip-toggle.active {{
      background: var(--color-accent-soft);
      border-color: var(--color-accent);
      color: var(--text-main);
    }}

    .topics-list {{ display: grid; gap: 12px; }}
    .topic-card {{
      background: var(--bg-surface);
      border: 1px solid var(--border-color);
      border-radius: var(--radius-lg);
      padding: 18px 20px;
      box-shadow: var(--shadow-sm);
      transition: border-color var(--transition-fast), box-shadow var(--transition-fast);
    }}

    .topic-card:hover {{ border-color: var(--color-secondary); box-shadow: var(--shadow-md); }}
    .topic-card.is-done {{ opacity: 0.76; border-left: 4px solid var(--color-success); }}
    .topic-header {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-start; gap: 12px; }}
    .topic-title-group {{ display: flex; align-items: flex-start; gap: 12px; flex: 1; min-width: 260px; }}

    .check-btn {{
      width: 26px;
      height: 26px;
      min-width: 26px;
      border-radius: 7px;
      border: 2px solid var(--border-strong);
      background: var(--bg-page);
      color: transparent;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      cursor: pointer;
      margin-top: 2px;
      transition: all var(--transition-fast);
    }}
    .check-btn:hover {{ border-color: var(--color-success); }}
    .check-btn.checked {{ background: var(--color-success); border-color: var(--color-success); color: #FFFFFF; }}

    .rank-badge {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-width: 32px;
      height: 26px;
      padding: 0 8px;
      border-radius: 6px;
      font-size: 0.8125rem;
      font-weight: 700;
      font-family: "Fira Code", monospace;
    }}
    .tier-badge-A {{ background: var(--color-primary-soft); color: var(--color-primary); border: 1px solid var(--color-primary-border); }}
    .tier-badge-B {{ background: var(--color-accent-soft); color: var(--color-accent); border: 1px solid var(--color-accent-border); }}
    .tier-badge-C {{ background: var(--color-purple-soft); color: var(--color-purple); border: 1px solid rgba(124, 58, 237, 0.3); }}

    .code-tag {{
      font-family: "Fira Code", monospace;
      font-size: 0.8125rem;
      font-weight: 600;
      color: var(--text-secondary);
      background: var(--bg-subtle);
      padding: 2px 8px;
      border-radius: 5px;
    }}

    .topic-name {{ margin: 4px 0 0; font-size: 1.0625rem; font-weight: 700; color: var(--text-main); }}
    .score-pill {{ display: flex; flex-direction: column; align-items: flex-end; min-width: 110px; }}
    .score-num {{ font-family: "Fira Code", monospace; font-size: 1.25rem; font-weight: 700; color: var(--color-primary); }}
    .score-bar-track {{ width: 110px; height: 6px; background: var(--bg-subtle); border-radius: var(--radius-pill); overflow: hidden; margin-top: 4px; }}
    .score-bar-fill {{ height: 100%; border-radius: var(--radius-pill); background: var(--color-primary); }}

    .subscores-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 12px;
      padding-top: 12px;
      border-top: 1px dashed var(--border-color);
      font-size: 0.8125rem;
    }}

    .metric-chip {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      background: var(--bg-subtle);
      padding: 4px 10px;
      border-radius: 6px;
      color: var(--text-secondary);
    }}
    .metric-chip strong {{ font-family: "Fira Code", monospace; color: var(--text-main); }}

    .evidence-grid {{ display: grid; gap: 8px; margin-top: 12px; }}
    .evidence-row {{ display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px; font-size: 0.875rem; }}
    .ev-label {{ font-size: 0.75rem; font-weight: 700; padding: 2px 8px; border-radius: 5px; white-space: nowrap; }}
    .ev-spill {{ background: var(--color-primary-soft); color: var(--color-primary); }}
    .ev-chg {{ background: var(--color-danger-soft); color: var(--color-danger); }}
    .ev-hist {{ background: var(--bg-subtle); color: var(--text-secondary); }}
    .ev-tag {{
      font-family: "Fira Code", monospace;
      font-size: 0.78rem;
      background: var(--bg-page);
      border: 1px solid var(--border-color);
      padding: 2px 7px;
      border-radius: 5px;
      color: var(--text-secondary);
    }}
    .ev-text-alert {{ color: var(--text-main); font-weight: 500; }}

    .overview-grid {{ display: grid; grid-template-columns: 1fr; gap: 16px; }}
    .chart-row {{
      display: grid;
      grid-template-columns: 260px 1fr 64px;
      align-items: center;
      gap: 12px;
      padding: 7px 8px;
      border-radius: 8px;
      cursor: pointer;
      transition: background-color var(--transition-fast);
    }}
    .chart-row:hover {{ background: var(--bg-subtle); }}
    @media (max-width: 720px) {{ .chart-row {{ grid-template-columns: 1fr; gap: 4px; }} }}
    .chart-label {{ font-size: 0.84rem; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .chart-bar-wrap {{ height: 16px; background: var(--bg-subtle); border-radius: var(--radius-pill); overflow: hidden; display: flex; }}
    .chart-bar-val {{ font-family: "Fira Code", monospace; font-size: 0.84rem; font-weight: 700; text-align: right; }}

    .weights-cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; }}
    .weight-card {{ background: var(--bg-subtle); border-radius: var(--radius-md); padding: 14px 16px; }}
    .weight-pct {{ font-family: "Fira Code", monospace; font-size: 1.35rem; font-weight: 700; color: var(--color-primary); }}

    .quiz-summary-bar {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      background: var(--color-primary-soft);
      border: 1px solid var(--color-primary-border);
      border-radius: var(--radius-md);
      padding: 14px 18px;
      margin-bottom: 16px;
    }}
    .quiz-card {{
      background: var(--bg-surface);
      border: 1px solid var(--border-color);
      border-radius: var(--radius-lg);
      padding: 22px;
      margin-bottom: 16px;
      box-shadow: var(--shadow-sm);
    }}
    .quiz-q-meta {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 10px; }}
    .quiz-q-text {{ font-size: 1.05rem; font-weight: 600; margin: 0 0 14px; color: var(--text-main); }}
    .quiz-options {{ display: grid; gap: 10px; }}
    .quiz-opt-btn {{
      display: flex;
      align-items: flex-start;
      gap: 12px;
      width: 100%;
      text-align: left;
      padding: 12px 16px;
      min-height: 46px;
      border-radius: var(--radius-md);
      border: 1px solid var(--border-strong);
      background: var(--bg-page);
      color: var(--text-main);
      font-size: 0.9375rem;
      cursor: pointer;
      transition: all var(--transition-fast);
    }}
    .quiz-opt-btn:hover:not(:disabled) {{ border-color: var(--color-primary); background: var(--color-primary-soft); }}
    .quiz-opt-btn:disabled {{ cursor: default; }}
    .quiz-opt-btn.opt-correct {{ background: var(--color-success-soft); border-color: var(--color-success); font-weight: 600; }}
    .quiz-opt-btn.opt-wrong {{ background: var(--color-danger-soft); border-color: var(--color-danger); }}
    .opt-letter {{
      font-family: "Fira Code", monospace;
      font-weight: 700;
      min-width: 28px;
      height: 28px;
      border-radius: 6px;
      background: var(--bg-subtle);
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }}
    .quiz-explanation {{
      margin-top: 14px;
      padding: 14px 16px;
      border-radius: var(--radius-md);
      background: var(--bg-subtle);
      border-left: 4px solid var(--color-primary);
      font-size: 0.92rem;
    }}
    .quiz-explanation.exp-correct {{ border-left-color: var(--color-success); }}
    .quiz-explanation.exp-wrong {{ border-left-color: var(--color-danger); }}

    .ledger-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; }}
    .ledger-card {{ background: var(--bg-subtle); border-radius: var(--radius-md); padding: 14px 16px; }}
    .ledger-val {{ font-size: 1.12rem; font-weight: 700; color: var(--text-main); margin: 4px 0; }}
    .empty-state {{
      text-align: center;
      padding: 40px 20px;
      background: var(--bg-surface);
      border: 1px dashed var(--border-strong);
      border-radius: var(--radius-lg);
      color: var(--text-muted);
    }}
    .hidden {{ display: none !important; }}
  </style>
</head>
<body>
  <div class="app-shell">
    <header class="top-header">
      <div class="header-top-row">
        <div>
          <div class="eyebrow">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 20V10"/><path d="M18 20V4"/><path d="M6 20v-4"/></svg>
            {target_year} 年考試預測與實戰複習儀表板
          </div>
          <h1>{target_year} 年{html.escape(target_exam)}《{html.escape(subject)}》</h1>
          <p class="subtitle">{html.escape(term["subtitle"])}</p>
        </div>
        <div class="header-actions">
          <button type="button" class="icon-btn" id="themeToggleBtn" aria-label="切換深色或淺色模式">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/></svg>
            <span id="themeToggleLabel">深色模式</span>
          </button>
          <button type="button" class="icon-btn" id="resetProgressBtn" title="清除已勾選的複習紀錄">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/></svg>
            重置複習紀錄
          </button>
        </div>
      </div>

      <div class="meta-pills">
        <div class="meta-pill-card">
          <svg class="meta-pill-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect width="18" height="18" x="3" y="4" rx="2"/><path d="M16 2v4"/><path d="M8 2v4"/><path d="M3 10h18"/></svg>
          <div>
            <div class="meta-pill-label">目標歷史盤</div>
            <div class="meta-pill-value">{html.escape(train_desc)}</div>
          </div>
        </div>
        <div class="meta-pill-card">
          <svg class="meta-pill-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/></svg>
          <div>
            <div class="meta-pill-label">外溢題庫口徑</div>
            <div class="meta-pill-value">{html.escape(spill_desc)}</div>
          </div>
        </div>
        <div class="meta-pill-card">
          <svg class="meta-pill-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="m22 12-4-4v3H3v2h15v3z"/></svg>
          <div>
            <div class="meta-pill-label">外部變動訊號</div>
            <div class="meta-pill-value">截至 {html.escape(as_of)}（有效訊號 {active_sig_cnt} 筆）</div>
          </div>
        </div>
        <div class="meta-pill-card">
          <svg class="meta-pill-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>
          <div>
            <div class="meta-pill-label">模型權重配比</div>
            <div class="meta-pill-value mono">{html.escape(weights_label)}</div>
          </div>
        </div>
      </div>
    </header>

    <section class="strategy-grid" aria-label="備考策略與複習進度">
      <div class="panel">
        <h2 class="panel-title">
          <span class="panel-title-left">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
            備考時間黃金分配（點擊區塊快速跳轉）
          </span>
        </h2>
        <div class="alloc-bar" role="group" aria-label="時間分配比例">
          <button type="button" class="alloc-seg seg-a" data-jump-tab="A">A 級基本盤 70%</button>
          <button type="button" class="alloc-seg seg-b" data-jump-tab="B">B 級 20%</button>
          <button type="button" class="alloc-seg seg-c" data-jump-tab="C">C 10%</button>
        </div>
        <div class="alloc-legend">
          <div class="alloc-item tier-a" data-jump-tab="A" role="button" tabindex="0">
            <div class="alloc-item-head"><span>A 級：必守核心盤</span><span class="mono">70%</span></div>
            <div class="alloc-item-desc">Top {tier_a_cnt} 高頻穩定考點，拿穩基本分數</div>
          </div>
          <div class="alloc-item tier-b" data-jump-tab="B" role="button" tabindex="0">
            <div class="alloc-item-head"><span>B 級：高潛力熱點</span><span class="mono">20%</span></div>
            <div class="alloc-item-desc">{tier_b_cnt} 項外溢/變動共振，猜題 ROI 最高</div>
          </div>
          <div class="alloc-item tier-c" data-jump-tab="C" role="button" tabindex="0">
            <div class="alloc-item-head"><span>C 級：黑馬防突襲</span><span class="mono">10%</span></div>
            <div class="alloc-item-desc">{tier_c_cnt} 項{html.escape(term["tier_c_desc"])}</div>
          </div>
        </div>
      </div>

      <div class="panel">
        <h2 class="panel-title">
          <span class="panel-title-left">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>
            我的複習完成度
          </span>
        </h2>
        <div class="progress-ring-wrap">
          <div class="progress-stats">
            <div class="progress-big" id="totalProgressText">0 / {total_cnt}</div>
            <div class="progress-sub" id="totalProgressSub">點擊考點左側方框即可紀錄進度（自動儲存）</div>
            <div class="progress-mini-bars">
              <div class="mini-bar-row">
                <span class="mini-bar-label">A 級</span>
                <div class="mini-bar-track"><div class="mini-bar-fill" id="barA" style="width:0%;background:#1E40AF;"></div></div>
                <span class="mono" id="txtA">0/{tier_a_cnt}</span>
              </div>
              <div class="mini-bar-row">
                <span class="mini-bar-label">B 級</span>
                <div class="mini-bar-track"><div class="mini-bar-fill" id="barB" style="width:0%;background:#D97706;"></div></div>
                <span class="mono" id="txtB">0/{tier_b_cnt}</span>
              </div>
              <div class="mini-bar-row">
                <span class="mini-bar-label">C 級</span>
                <div class="mini-bar-track"><div class="mini-bar-fill" id="barC" style="width:0%;background:#7C3AED;"></div></div>
                <span class="mono" id="txtC">0/{tier_c_cnt}</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>

    <nav class="nav-tabs" role="tablist" aria-label="報告分區導覽">
      <button type="button" class="tab-btn active" role="tab" aria-selected="true" data-tab="overview">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect width="7" height="9" x="3" y="3" rx="1"/><rect width="7" height="5" x="14" y="3" rx="1"/><rect width="7" height="9" x="14" y="12" rx="1"/><rect width="7" height="5" x="3" y="16" rx="1"/></svg>
        白話總覽與圖表
      </button>
      <button type="button" class="tab-btn" role="tab" aria-selected="false" data-tab="A">
        A 級必守核心 <span class="tab-badge">{tier_a_cnt}</span>
      </button>
      <button type="button" class="tab-btn" role="tab" aria-selected="false" data-tab="B">
        B 級高潛力熱點 <span class="tab-badge">{tier_b_cnt}</span>
      </button>
      <button type="button" class="tab-btn" role="tab" aria-selected="false" data-tab="C">
        C 級黑馬防突襲 <span class="tab-badge">{tier_c_cnt}</span>
      </button>
      <button type="button" class="tab-btn" role="tab" aria-selected="false" data-tab="ALL">
        全部考點一覽 <span class="tab-badge">{total_cnt}</span>
      </button>
      <button type="button" class="{quiz_tab_class}" role="tab" aria-selected="false" data-tab="quiz">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>
        考前擬真單選實戰 <span class="tab-badge">{quiz_cnt} 題</span>
      </button>
    </nav>

    <div class="filter-bar hidden" id="filterBar">
      <div class="search-box">
        <svg class="search-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>
        <input type="search" id="searchInput" class="search-input" placeholder="{html.escape(term["search_placeholder"])}" aria-label="搜尋考點" />
      </div>
      <div class="filter-toggles">
        <button type="button" class="chip-toggle" id="filterSignalBtn">{html.escape(term["signal_filter_btn"])}</button>
        <button type="button" class="chip-toggle" id="filterUndoneBtn">只看尚未複習</button>
      </div>
    </div>

    <main id="mainContent"></main>
  </div>

  <script>
    const TOPICS = {_safe_json_for_html(topics)};
    const QUIZ_QUESTIONS = {_safe_json_for_html(quiz_list)};
    const META_WEIGHTS = {_safe_json_for_html({
        "freq_pct": round(float(weights.get("freq", 0)) * 100),
        "spill_pct": round(float(weights.get("spillover", 0)) * 100),
        "chg_pct": round(float(weights.get("change", 0)) * 100),
        "cycle_pct": round(float(weights.get("cycle", 0) or 0) * 100),
    })};
    const TERM = {_safe_json_for_html(term)};
    const LEDGER_CARDS_HTML = {_safe_json_for_html(ledger_cards_html)};

    const STORAGE_KEY = {json.dumps(storage_key)};
    const THEME_KEY = "exam_forecast_theme_v1";
    const MAX_SCORE = Math.max(...TOPICS.map(t => t.score), 0.001);

    let state = {{
      activeTab: "overview",
      search: "",
      onlySignals: false,
      onlyUndone: false,
      checkedCodes: new Set(JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]")),
      quizAnswers: {{}}
    }};

    const savedTheme = localStorage.getItem(THEME_KEY) || "light";
    document.documentElement.setAttribute("data-theme", savedTheme);

    function updateThemeBtnUI() {{
      const isDark = document.documentElement.getAttribute("data-theme") === "dark";
      document.getElementById("themeToggleLabel").textContent = isDark ? "淺色模式" : "深色模式";
    }}
    updateThemeBtnUI();

    document.getElementById("themeToggleBtn").addEventListener("click", () => {{
      const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      localStorage.setItem(THEME_KEY, next);
      updateThemeBtnUI();
    }});

    document.getElementById("resetProgressBtn").addEventListener("click", () => {{
      state.checkedCodes.clear();
      localStorage.setItem(STORAGE_KEY, "[]");
      updateProgressUI();
      render();
    }});

    function toggleChecked(code) {{
      if (state.checkedCodes.has(code)) state.checkedCodes.delete(code);
      else state.checkedCodes.add(code);
      localStorage.setItem(STORAGE_KEY, JSON.stringify([...state.checkedCodes]));
      updateProgressUI();
      render();
    }}

    function updateProgressUI() {{
      const total = TOPICS.length;
      const doneTotal = TOPICS.filter(t => state.checkedCodes.has(t.code)).length;
      document.getElementById("totalProgressText").textContent = `${{doneTotal}} / ${{total}}`;
      ["A", "B", "C"].forEach(tier => {{
        const list = TOPICS.filter(t => t.tier === tier);
        const done = list.filter(t => state.checkedCodes.has(t.code)).length;
        const pct = list.length ? Math.round((done / list.length) * 100) : 0;
        document.getElementById(`bar${{tier}}`).style.width = `${{pct}}%`;
        document.getElementById(`txt${{tier}}`).textContent = `${{done}}/${{list.length}}`;
      }});
    }}

    function hasSignal(topic) {{
      return (topic.signals && topic.signals.length > 0) || (topic.changes && topic.changes.length > 0);
    }}

    function switchTab(tabName) {{
      state.activeTab = tabName;
      document.querySelectorAll(".tab-btn").forEach(btn => {{
        const isMatch = btn.dataset.tab === tabName;
        btn.classList.toggle("active", isMatch);
        btn.setAttribute("aria-selected", isMatch ? "true" : "false");
      }});
      const showFilter = ["A", "B", "C", "ALL"].includes(tabName);
      document.getElementById("filterBar").classList.toggle("hidden", !showFilter);
      render();
    }}

    document.querySelectorAll(".tab-btn").forEach(btn => {{
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    }});
    document.querySelectorAll("[data-jump-tab]").forEach(el => {{
      el.addEventListener("click", () => switchTab(el.dataset.jumpTab));
      el.addEventListener("keydown", e => {{
        if (e.key === "Enter" || e.key === " ") {{
          e.preventDefault();
          switchTab(el.dataset.jumpTab);
        }}
      }});
    }});

    document.getElementById("searchInput").addEventListener("input", e => {{
      state.search = e.target.value.trim().toLowerCase();
      render();
    }});
    document.getElementById("filterSignalBtn").addEventListener("click", e => {{
      state.onlySignals = !state.onlySignals;
      e.currentTarget.classList.toggle("active", state.onlySignals);
      render();
    }});
    document.getElementById("filterUndoneBtn").addEventListener("click", e => {{
      state.onlyUndone = !state.onlyUndone;
      e.currentTarget.classList.toggle("active", state.onlyUndone);
      render();
    }});

    function escapeHtml(str) {{
      return String(str)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }}

    function renderOverview() {{
      const tierColor = {{ A: "#1E40AF", B: "#D97706", C: "#7C3AED" }};
      const chartRows = TOPICS.map(t => {{
        const pct = Math.min(100, Math.round((t.score / MAX_SCORE) * 100));
        return `
          <div class="chart-row" data-jump-topic="${{t.tier}}" title="點擊前往 ${{t.tier}} 級考點">
            <div class="chart-label">
              <span class="rank-badge tier-badge-${{t.tier}}" style="min-width:26px;height:20px;font-size:0.72rem;margin-right:6px;">#${{t.rank}}</span>
              <span class="mono" style="font-size:0.78rem;color:var(--text-muted);">${{escapeHtml(t.code)}}</span>
              ${{escapeHtml(t.name)}}
            </div>
            <div class="chart-bar-wrap">
              <div style="width:${{pct}}%;background:${{tierColor[t.tier]}};border-radius:9999px;transition:width 300ms ease;"></div>
            </div>
            <div class="chart-bar-val" style="color:${{tierColor[t.tier]}};">${{t.score.toFixed(3)}}</div>
          </div>
        `;
      }}).join("");

      return `
        <div class="overview-grid">
          <section class="panel">
            <h2 class="panel-title">
              <span class="panel-title-left">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg>
                預測模型怎麼算？（白話版）
              </span>
            </h2>
            <div class="weights-cards">
              <div class="weight-card">
                <div class="weight-pct">${{META_WEIGHTS.freq_pct}}% 歷年穩定度 (freq)</div>
                <p style="margin:6px 0 0;font-size:0.875rem;color:var(--text-secondary);">目標考試歷年高頻核心題型。分數越高代表「年年穩定必考」，是必須拿穩的基本盤。</p>
              </div>
              ${{META_WEIGHTS.cycle_pct > 0 ? `
              <div class="weight-card">
                <div class="weight-pct" style="color:var(--color-primary);">${{META_WEIGHTS.cycle_pct}}% 隔年輪考週期 (cycle)</div>
                <p style="margin:6px 0 0;font-size:0.875rem;color:var(--text-secondary);">曾多次命題但近 1～3 年暫未出現之考點，捕捉命題委員隔年輪動出題節奏。</p>
              </div>
              ` : ""}}
              <div class="weight-card">
                <div class="weight-pct" style="color:var(--color-accent);">${{META_WEIGHTS.spill_pct}}% 同年外溢效應 (spillover)</div>
                <p style="margin:6px 0 0;font-size:0.875rem;color:var(--text-secondary);">同年其他同級國考剛考出的熱門題，常在同一考季內「外溢」重現。</p>
              </div>
              <div class="weight-card">
                <div class="weight-pct" style="color:var(--color-danger);">${{META_WEIGHTS.chg_pct}}% ${{escapeHtml(TERM.signal_label)}} (change)</div>
                <p style="margin:6px 0 0;font-size:0.875rem;color:var(--text-secondary);">${{escapeHtml(TERM.signal_desc)}}</p>
              </div>
            </div>
          </section>

          <section class="panel">
            <h2 class="panel-title">
              <span class="panel-title-left">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M3 3v18h18"/><path d="M7 16h8"/><path d="M7 11h12"/><path d="M7 6h3"/></svg>
                ${{TOPICS.length}} 個核心考點總分排行榜（依 A / B / C 分級著色）
              </span>
              <span style="font-size:0.8rem;color:var(--text-muted);font-weight:500;">點擊任一列可跳至該分級</span>
            </h2>
            <div>${{chartRows}}</div>
          </section>

          <section class="panel">
            <h2 class="panel-title">
              <span class="panel-title-left">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
                實測成本與資料可信度帳本
              </span>
            </h2>
            <div class="ledger-grid">${{LEDGER_CARDS_HTML}}</div>
          </section>
        </div>
      `;
    }}

    function renderTopics(tierFilter) {{
      let filtered = TOPICS.filter(t => tierFilter === "ALL" || t.tier === tierFilter);
      if (state.onlySignals) filtered = filtered.filter(hasSignal);
      if (state.onlyUndone) filtered = filtered.filter(t => !state.checkedCodes.has(t.code));
      if (state.search) {{
        const q = state.search;
        filtered = filtered.filter(t => {{
          const hay = [
            t.code, t.name, t.freqDesc || "",
            ...(t.spillover || []),
            ...(t.signals || []),
            ...(t.changes || []),
            ...(t.examples || [])
          ].join(" ").toLowerCase();
          return hay.includes(q);
        }});
      }}

      if (filtered.length === 0) {{
        return `<div class="empty-state">找不到符合條件的考點，請嘗試清除搜尋關鍵字或篩選條件。</div>`;
      }}

      const cards = filtered.map(t => {{
        const isDone = state.checkedCodes.has(t.code);
        const pct = Math.min(100, Math.round((t.score / MAX_SCORE) * 100));

        let subRow = "";
        if (t.tier === "A") {{
          subRow = `
            <div class="subscores-row">
              <span class="metric-chip">歷年命中：<strong>${{escapeHtml(t.freqDesc || "—")}}</strong></span>
              ${{t.signals && t.signals.length ? t.signals.map(s => `<span class="metric-chip" style="background:var(--color-danger-soft);color:var(--color-danger);">變動訊號：<strong>${{escapeHtml(s)}}</strong></span>`).join("") : `<span class="metric-chip">無近期變動訊號（題型穩定）</span>`}}
            </div>
          `;
        }} else {{
          subRow = `
            <div class="subscores-row">
              ${{t.sFreq !== undefined ? `<span class="metric-chip">歷年頻率 S_freq：<strong>${{t.sFreq.toFixed(2)}}</strong></span>` : ""}}
              ${{t.sCycle !== undefined ? `<span class="metric-chip">週期 S_cycle：<strong>${{t.sCycle.toFixed(2)}}</strong></span>` : ""}}
              <span class="metric-chip">外溢 S_spill：<strong>${{(t.sSpill || 0).toFixed(2)}}</strong></span>
              <span class="metric-chip" style="${{(t.sChg || 0) > 0 ? "background:var(--color-danger-soft);color:var(--color-danger);" : ""}}">變動 S_chg：<strong>${{(t.sChg || 0).toFixed(2)}}</strong></span>
            </div>
          `;
        }}

        const spilloverHtml = t.spillover && t.spillover.length ? `
          <div class="evidence-row">
            <span class="ev-label ev-spill">同年外溢命中</span>
            ${{t.spillover.map(s => `<span class="ev-tag">${{escapeHtml(s)}}</span>`).join("")}}
          </div>
        ` : "";

        const changesHtml = t.changes && t.changes.length ? `
          <div class="evidence-row">
            <span class="ev-label ev-chg">${{escapeHtml(TERM.signal_label)}}</span>
            <span class="ev-text-alert">${{t.changes.map(escapeHtml).join("；")}}</span>
          </div>
        ` : "";

        const examplesHtml = t.examples && t.examples.length ? `
          <div class="evidence-row">
            <span class="ev-label ev-hist">歷屆代表例題</span>
            ${{t.examples.map(s => `<span class="ev-tag">${{escapeHtml(s)}}</span>`).join("")}}
          </div>
        ` : "";

        return `
          <article class="topic-card ${{isDone ? "is-done" : ""}}">
            <div class="topic-header">
              <div class="topic-title-group">
                <button type="button" class="check-btn ${{isDone ? "checked" : ""}}" data-toggle-code="${{escapeHtml(t.code)}}" aria-label="標記 ${{escapeHtml(t.code)}} 為${{isDone ? "未複習" : "已複習"}}">
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="20 6 9 17 4 12"/></svg>
                </button>
                <div>
                  <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                    <span class="rank-badge tier-badge-${{t.tier}}">${{t.tier}} 級 #${{t.rank}}</span>
                    <span class="code-tag">${{escapeHtml(t.code)}}</span>
                    ${{hasSignal(t) ? `<span class="ev-label ev-chg">有變動訊號</span>` : ""}}
                  </div>
                  <h3 class="topic-name">${{escapeHtml(t.name)}}</h3>
                </div>
              </div>
              <div class="score-pill">
                <span class="score-num">${{t.score.toFixed(3)}}</span>
                <div class="score-bar-track"><div class="score-bar-fill" style="width:${{pct}}%;"></div></div>
              </div>
            </div>
            ${{subRow}}
            <div class="evidence-grid">
              ${{changesHtml}}
              ${{spilloverHtml}}
              ${{examplesHtml}}
            </div>
          </article>
        `;
      }}).join("");

      return `<div class="topics-list">${{cards}}</div>`;
    }}

    function renderQuiz() {{
      const totalQ = QUIZ_QUESTIONS.length;
      const answeredCount = Object.keys(state.quizAnswers).length;
      const correctCount = QUIZ_QUESTIONS.filter(q => state.quizAnswers[q.id] === q.answer).length;

      const summaryHtml = `
        <div class="quiz-summary-bar">
          <div>
            <strong>B／C 級強訊號實戰演練（共 ${{totalQ}} 題）</strong>
            <div style="font-size:0.875rem;color:var(--text-secondary);">針對高潛力熱點與近期變動訊號設計，點選選項立即對答案與看解析。</div>
          </div>
          <div style="display:flex;align-items:center;gap:12px;">
            <span class="mono" style="font-weight:700;font-size:1rem;">作答進度 ${{answeredCount}}/${{totalQ}} · 答對 ${{correctCount}} 題</span>
            <button type="button" class="icon-btn" id="resetQuizBtn">重新作答</button>
          </div>
        </div>
      `;

      const cardsHtml = QUIZ_QUESTIONS.map(q => {{
        const userAns = state.quizAnswers[q.id];
        const isAnswered = Boolean(userAns);
        const isCorrect = userAns === q.answer;

        const optsHtml = q.options.map(opt => {{
          let cls = "quiz-opt-btn";
          if (isAnswered) {{
            if (opt.key === q.answer) cls += " opt-correct";
            else if (opt.key === userAns) cls += " opt-wrong";
          }}
          return `
            <button type="button" class="${{cls}}" data-quiz-q="${{q.id}}" data-quiz-opt="${{escapeHtml(opt.key)}}" ${{isAnswered ? "disabled" : ""}}>
              <span class="opt-letter">${{escapeHtml(opt.key)}}</span>
              <span>${{escapeHtml(opt.text)}}</span>
            </button>
          `;
        }}).join("");

        const expHtml = isAnswered ? `
          <div class="quiz-explanation ${{isCorrect ? "exp-correct" : "exp-wrong"}}">
            <div style="font-weight:700;margin-bottom:4px;">
              ${{isCorrect ? "答對了！" : `答錯了（你選 ${{escapeHtml(userAns)}}），`}} 正確答案為 (${{escapeHtml(q.answer)}})
            </div>
            <div>${{escapeHtml(q.explanation)}}</div>
          </div>
        ` : "";

        return `
          <article class="quiz-card">
            <div class="quiz-q-meta">
              <span class="rank-badge tier-badge-B">第 ${{q.id}} 題</span>
              ${{(q.tags || []).map(tg => `<span class="code-tag">${{escapeHtml(tg)}}</span>`).join("")}}
              <span class="ev-label ev-chg">${{escapeHtml(q.source)}}</span>
            </div>
            <p class="quiz-q-text">${{escapeHtml(q.question)}}</p>
            <div class="quiz-options">${{optsHtml}}</div>
            ${{expHtml}}
          </article>
        `;
      }}).join("");

      return summaryHtml + cardsHtml;
    }}

    function render() {{
      const container = document.getElementById("mainContent");
      if (state.activeTab === "overview") {{
        container.innerHTML = renderOverview();
        container.querySelectorAll("[data-jump-topic]").forEach(row => {{
          row.addEventListener("click", () => switchTab(row.dataset.jumpTopic));
        }});
      }} else if (state.activeTab === "quiz") {{
        container.innerHTML = renderQuiz();
        container.querySelectorAll("[data-quiz-q]").forEach(btn => {{
          btn.addEventListener("click", () => {{
            const qId = Number(btn.dataset.quizQ);
            state.quizAnswers[qId] = btn.dataset.quizOpt;
            render();
          }});
        }});
        const resetBtn = document.getElementById("resetQuizBtn");
        if (resetBtn) {{
          resetBtn.addEventListener("click", () => {{
            state.quizAnswers = {{}};
            render();
          }});
        }}
      }} else {{
        container.innerHTML = renderTopics(state.activeTab);
        container.querySelectorAll("[data-toggle-code]").forEach(btn => {{
          btn.addEventListener("click", () => toggleChecked(btn.dataset.toggleCode));
        }});
      }}
    }}

    updateProgressUI();
    render();
  </script>
</body>
</html>
"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(html_doc, encoding="utf-8")
    return out_html
