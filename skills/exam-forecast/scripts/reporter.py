"""Markdown report generators for blind backtest and target-year forecast."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def render_backtest_report(
    bt: dict[str, Any],
    out_md: Path,
    subject: str = "行政法概要",
    target_exam: str = "地方特考四等",
    terminology: dict[str, Any] | None = None,
) -> Path:
    """Write human-readable blind backtest evaluation report."""
    m = bt["multi_factor_eval"]
    b = bt["baseline_freq_eval"]
    lift = bt["lift"]
    sig_label = (terminology or {}).get("signal_label", "外部變動訊號")

    lines = [
        f"# {bt['test_year']} 年 {target_exam}《{subject}》— 歷史盲測回測報告",
        "",
        "## 1. 盲測實驗設計（防未來資料洩漏）",
        f"- **嚴格遮蔽驗證集**：`{bt['test_year']} 年 {target_exam}・{subject}`（共 {bt['held_out_count']} 題）",
        f"- **目標歷史訓練集**：`{bt['train_years']}` 年 {target_exam}",
        f"- **同年度外溢池**：`{bt['spillover_years']}` 年同級相關考試",
        f"- **{sig_label}截止日**：`{bt['as_of']}`（僅載入考前已公布變動與公開訊號）",
        "",
        "## 2. 多因子模型 vs. 純歷年高頻基準（Baseline）",
        "",
        "| 評估指標 | 多因子猜題模型 | 純高頻 Baseline (`w_freq=1.0`) | 增益 (Lift) | 實際命中題數 (多因子 / 基準) |",
        "| :--- | :---: | :---: | :---: | :---: |",
    ]
    for k in (10, 15, 20, 25):
        rk, hk = f"Recall@{k}", f"Hits@{k}"
        lines.append(
            f"| Top-{k} 考點覆蓋率 | **{m[rk]*100:.1f}%** | {b[rk]*100:.1f}% | {lift[rk]*100:+.1f}% | {m[hk]} / {b[hk]} 題 |"
        )
    lines.extend([
        f"| A+B 級覆蓋率 (Top-24) | **{m['Tier_AB_Coverage']*100:.1f}%** | {b['Tier_AB_Coverage']*100:.1f}% | {lift['Tier_AB_Coverage']*100:+.1f}% | {m['Tier_AB_Hits']} / {b['Tier_AB_Hits']} 題 |",
        f"| A+B+C 級總覆蓋率 (含黑馬) | **{m['Tier_ABC_Coverage']*100:.1f}%** | {b['Tier_ABC_Coverage']*100:.1f}% | {lift['Tier_ABC_Coverage']*100:+.1f}% | {m['Tier_ABC_Hits']} / {b['Tier_ABC_Hits']} 題 |",
        "",
        "## 3. 靠「外溢訊號／變動訊號」額外救援命中的真題（Top-20 增益驗證）",
        "",
    ])

    rescued = bt.get("rescued_by_multifactor_top20", [])
    if rescued:
        lines.append("| 題號 | 考點代碼 | 多因子排名 | 外溢考試命中 | 變動訊號 | 題幹摘要 |")
        lines.append("| :--- | :---: | :---: | :--- | :--- | :--- |")
        for r in rescued:
            sp = ", ".join(r["spillover_hits"][:3]) or "—"
            sg = ", ".join(r["active_signals"]) or "—"
            lines.append(f"| `{r['question_id']}` | `{r['primary_topic']}` | #{r['rank_multi']} | {sp} | {sg} | {r['stem_preview']}... |")
    else:
        lines.append("（本輪 Top-20 兩模型重疊度高，無額外擠入的單題。）")

    lines.extend(["", "## 4. 漏網真題復盤（落在 A/B/C 級之外的考題）", ""])
    missed = bt.get("missed_outside_abc", [])
    if missed:
        lines.append(f"共有 {len(missed)} 題未進入 A/B/C 推薦名單：")
        lines.append("")
        lines.append("| 題號 | 實際考點 | 多因子排名 | 題幹摘要 |")
        lines.append("| :--- | :---: | :---: | :--- |")
        for ms in missed:
            lines.append(f"| `{ms['question_id']}` | `{ms['primary_topic'] or 'UNMAPPED'}` | #{ms['rank_multi'] or '—'} | {ms['stem_preview']}... |")
    else:
        lines.append("全數考題皆已落入 A/B/C 分級覆蓋範圍。")

    lines.extend([
        "",
        "## 5. 預測 Top-25 考點與實際考題分布對照",
        "",
        "| 排名 | 分級 | 考點代碼 | 考點名稱 | 總分 | S_freq | S_cycle | S_spill | S_chg | 實考題數 |",
        "| :---: | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])
    dist = bt.get("actual_topic_distribution", {})
    for r in bt["multi_rankings"][:25]:
        c = r["components"]
        lines.append(
            f"| {r['rank']} | {r['tier']} | `{r['topic_id']}` | {r['label']} | {r['score']:.3f} | "
            f"{c['S_freq']:.2f} | {c['S_cycle']:.2f} | {c['S_spillover']:.2f} | {c['S_change']:.2f} | {dist.get(r['topic_id'], 0)} |"
        )

    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text("\n".join(lines), encoding="utf-8")
    return out_md


def render_forecast_report(
    forecast: dict[str, Any],
    target_year: int,
    out_md: Path,
    subject: str = "行政法概要",
    target_exam: str = "地方特考四等",
    cost_ledger: dict[str, Any] | None = None,
    terminology: dict[str, Any] | None = None,
) -> Path:
    """Write actionable forecast report for target exam year with evidence chains & cost ledger."""
    rankings = forecast["rankings"]
    tier_a = [r for r in rankings if r["tier"] == "A"]
    tier_b = [r for r in rankings if r["tier"] == "B"]
    tier_c = [r for r in rankings if r["tier"] == "C"]
    sig_label = (terminology or {}).get("signal_label", "新修法與最新實務見解")

    lines = [
        f"# {target_year} 年 {target_exam}《{subject}》— 猜題預測與實戰複習報告",
        "",
        "## 1. 預測基準與訊號口徑",
        f"- **目標歷史盤**：`{forecast['train_years']}` 年 {target_exam}・{subject}",
        f"- **最新外溢題庫**：`{forecast['spillover_years']}` 年同級相關外溢考試",
        f"- **外部變動訊號截止日**：`{forecast['as_of']}`（有效訊號 {forecast['signal_summary']['active_count']} 筆）",
        f"- **模型權重**：`freq={forecast['weights']['freq']}`, `cycle={forecast['weights']['cycle']}`, `spillover={forecast['weights']['spillover']}`, `change={forecast['weights']['change']}`",
        "",
        f"> **備考時間分配建議**：70% 時間守住 A 級必考基本盤 ＋ 20% 精讀 B 級年度熱點外溢題 ＋ 10% 掃描 C 級{sig_label}防突襲。",
        "",
        f"## 2. A 級：必守核心盤（Top {len(tier_a)}，高頻穩定）",
        "",
        "| 排名 | 考點代碼 | 考點名稱 | 總分 | 歷年命中次數 | 同年外溢命中 | 相關變動訊號 |",
        "| :---: | :---: | :--- | :---: | :---: | :--- | :--- |",
    ]
    for r in tier_a:
        raw = r["raw"]
        sp = ", ".join(raw["spillover_hits"][:4]) or "—"
        sg = ", ".join(s["signal_id"] for s in raw["active_signals"]) or "—"
        lines.append(
            f"| {r['rank']} | `{r['topic_id']}` | {r['label']} | **{r['score']:.3f}** | {raw['target_hits']} ({len(raw['target_years_active'])}年) | {sp} | {sg} |"
        )

    lines.extend([
        "",
        f"## 3. B 級：高潛力年度熱點（共 {len(tier_b)} 項，外溢／變動共振，猜題 ROI 最高）",
        "",
        "| 排名 | 考點代碼 | 考點名稱 | 總分 | S_freq | S_cycle | S_spill | S_chg | 證據鏈摘要 |",
        "| :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |",
    ])
    for r in tier_b:
        c, raw = r["components"], r["raw"]
        ev_parts = []
        if raw["spillover_hits"]:
            ev_parts.append(f"外溢: {', '.join(raw['spillover_hits'][:3])}")
        if raw["active_signals"]:
            ev_parts.append(f"變動: {', '.join(s['title'] for s in raw['active_signals'][:2])}")
        if raw["target_examples"]:
            ev_parts.append(f"例題: {', '.join(raw['target_examples'][:2])}")
        lines.append(
            f"| {r['rank']} | `{r['topic_id']}` | {r['label']} | **{r['score']:.3f}** | "
            f"{c['S_freq']:.2f} | {c['S_cycle']:.2f} | {c['S_spillover']:.2f} | {c['S_change']:.2f} | {'；'.join(ev_parts) or '—'} |"
        )

    lines.extend([
        "",
        f"## 4. C 級：黑馬防突襲區（共 {len(tier_c)} 項，歷年低頻但今年出現強變動或外溢訊號）",
        "",
    ])
    if tier_c:
        lines.append("| 排名 | 考點代碼 | 考點名稱 | 總分 | S_spill | S_chg | 觸發證據 |")
        lines.append("| :---: | :---: | :--- | :---: | :---: | :---: | :--- |")
        for r in tier_c:
            c, raw = r["components"], r["raw"]
            ev = [s["title"] for s in raw["active_signals"]]
            if raw["spillover_hits"]:
                ev.append(f"外溢: {', '.join(raw['spillover_hits'][:3])}")
            lines.append(
                f"| {r['rank']} | `{r['topic_id']}` | {r['label']} | {r['score']:.3f} | {c['S_spillover']:.2f} | {c['S_change']:.2f} | {'；'.join(ev)} |"
            )
    else:
        lines.append("（本輪無額外 C 級黑馬考點，所有強訊號考點皆已進入 A/B 級。）")

    if cost_ledger:
        lines.extend(["", "## 5. 實測成本與可行性帳本", "", "| 成本維度 | 實測數據 |", "| :--- | :--- |"])
        for k, v in cost_ledger.items():
            lines.append(f"| {k} | {v} |")

    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text("\n".join(lines), encoding="utf-8")
    return out_md
