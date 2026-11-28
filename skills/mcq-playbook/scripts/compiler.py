"""Compiler for mcq-playbook: generates Markdown and single-page interactive HTML handbooks."""

from __future__ import annotations

import hashlib
import html
import json
from datetime import date
from pathlib import Path
from typing import Any

DEFAULT_PLAYBOOK_TERMINOLOGY: dict[str, str] = {
    "signal_card_label": "C 型｜新法紅燈卡",
    "signal_card_short": "新法紅燈",
    "signal_section_heading": "⚠️ 新法／實務紅燈區",
    "old_rule_label": "舊題失效警示",
    "new_rule_label": "現行新制結論",
}


def _resolve_terminology(manifest: dict[str, Any]) -> dict[str, str]:
    term = dict(DEFAULT_PLAYBOOK_TERMINOLOGY)
    raw = manifest.get("terminology")
    if isinstance(raw, dict):
        for k, v in raw.items():
            if v:
                term[k] = str(v)
    return term


def _card_type_labels(term: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
    labels = {
        "decision_tree": "A 型｜決策樹卡",
        "matrix_card": "B 型｜對照矩陣卡",
        "signal_alert": term["signal_card_label"],
    }
    short = {
        "decision_tree": "決策樹",
        "matrix_card": "對照矩陣",
        "signal_alert": term["signal_card_short"],
    }
    return labels, short


def _md_escape(text: Any) -> str:
    return str(text or "").replace("|", "\\|").replace("\r\n", " ").replace("\n", " ").strip()


def _dry_run_stats(card: dict[str, Any]) -> tuple[int, int, float]:
    items = card.get("dry_run") or []
    total = len(items)
    passed = sum(1 for x in items if x.get("passed"))
    acc = (passed / total) if total else 0.0
    return passed, total, acc


def compile_markdown(manifest: dict[str, Any], cards: list[dict[str, Any]], title: str) -> str:
    """Render all validated playbook cards into a structured Markdown handbook."""
    term = _resolve_terminology(manifest)
    type_labels, _ = _card_type_labels(term)
    lines: list[str] = [
        f"# {title}",
        "",
        f"- **產出日期**：{date.today().isoformat()}",
        f"- **涵蓋考點數**：{len(cards)} 項",
        f"- **歷史年份**：`{manifest.get('train_years', [])}`｜**外溢年份**：`{manifest.get('spillover_years', [])}`",
        "",
        "## 總覽索引",
        "",
        "| 排名 | 考點代碼 | 考點名稱 | 分級 | 卡型 | 變動警訊 | Dry-Run 命中率 |",
        "| :---: | :---: | :--- | :---: | :---: | :---: | :---: |",
    ]

    for card in cards:
        passed, total, acc = _dry_run_stats(card)
        sig_count = len(card.get("signal_alerts") or [])
        sig_text = f"⚠️ {sig_count} 筆" if sig_count else "—"
        ctype = type_labels.get(card.get("card_type", ""), card.get("card_type", ""))
        lines.append(
            f"| {card.get('rank', '-')} | `{card.get('topic_id')}` | {_md_escape(card.get('topic_label'))} "
            f"| {card.get('tier')} | {ctype} | {sig_text} | {passed}/{total} ({acc:.0%}) |"
        )

    lines.append("")

    for card in cards:
        tid = card.get("topic_id", "")
        label = card.get("topic_label", "")
        ctype = type_labels.get(card.get("card_type", ""), card.get("card_type", ""))
        passed, total, acc = _dry_run_stats(card)

        lines.extend(
            [
                "---",
                "",
                f"## [{card.get('tier')} 級 #{card.get('rank')}] `{tid}` {label}",
                "",
                f"- **領域**：{card.get('domain', '')}｜**卡型**：{ctype}｜**Dry-Run 命中**：`{passed}/{total} ({acc:.0%})`",
                f"- **分流理由**：{card.get('triage_reason', '')}",
                "",
                "### 1. 題幹觸發詞",
                "",
            ]
        )
        for trig in card.get("triggers") or []:
            lines.append(f"- {trig}")
        lines.append("")

        alerts = card.get("signal_alerts") or []
        if alerts:
            lines.extend([f"### {term['signal_section_heading']}", ""])
            for al in alerts:
                lines.append(f"> **{al.get('signal_id', '')}｜{al.get('title', '')}**")
                lines.append(f"> - **{term['old_rule_label']}**：{al.get('old_rule_warning', '')}")
                lines.append(f"> - **{term['new_rule_label']}**：{al.get('new_rule_conclusion', '')}")
                lines.append("")

        if card.get("mermaid_tree"):
            lines.extend(
                [
                    "### 2. 選答決策樹",
                    "",
                    "```mermaid",
                    str(card["mermaid_tree"]).strip(),
                    "```",
                    "",
                ]
            )

        qm = card.get("quick_matrix")
        if isinstance(qm, dict) and qm.get("headers") and qm.get("rows"):
            lines.extend([f"### 速查對照表：{qm.get('title', '')}", ""])
            headers = [_md_escape(h) for h in qm["headers"]]
            lines.append("| " + " | ".join(headers) + " |")
            lines.append("| " + " | ".join([":---"] * len(headers)) + " |")
            for row in qm["rows"]:
                lines.append("| " + " | ".join(_md_escape(c) for c in row) + " |")
            lines.append("")

        supps = card.get("supplement_rules") or []
        if supps:
            lines.extend(["### 補充支線規則與口訣", ""])
            for sp in supps:
                lines.append(f"- {sp}")
            lines.append("")

        lines.extend(
            [
                "### 誘答陷阱雷達",
                "",
                "| 陷阱名稱 | 錯誤選項常見改寫套路 | 破解反制規則 | 證據題號 |",
                "| :--- | :--- | :--- | :--- |",
            ]
        )
        for trap in card.get("trap_radar") or []:
            qids = ", ".join(f"`{q}`" for q in (trap.get("evidence_qids") or [])) or "—"
            lines.append(
                f"| **{_md_escape(trap.get('trap_name'))}** | {_md_escape(trap.get('distractor_pattern'))} "
                f"| {_md_escape(trap.get('counter_rule'))} | {qids} |"
            )
        lines.append("")

        lines.extend(
            [
                f"### 真題 Dry-Run 回測（{passed}/{total}，{acc:.0%}）",
                "",
                "| 題號 | 題目核心情境 | 推導路徑 | 預測 | 正解 | 結果 |",
                "| :--- | :--- | :--- | :---: | :---: | :---: |",
            ]
        )
        for dr in card.get("dry_run") or []:
            mark = "✅" if dr.get("passed") else "❌"
            lines.append(
                f"| `{dr.get('question_id')}` | {_md_escape(dr.get('summary'))} "
                f"| {_md_escape(dr.get('path_taken'))} | {dr.get('predicted_answer')} "
                f"| {dr.get('official_answer')} | {mark} |"
            )
        lines.append("")

        noise = card.get("noise_questions") or []
        if noise:
            lines.extend(["### 標註雜訊剔除紀錄", ""])
            for nq in noise:
                lines.append(f"- `{nq.get('question_id')}`：{nq.get('reason', '')}")
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _render_card_html(card: dict[str, Any], term: dict[str, str] | None = None) -> str:
    active_term = term or DEFAULT_PLAYBOOK_TERMINOLOGY
    type_labels, _ = _card_type_labels(active_term)
    tid = html.escape(str(card.get("topic_id", "")))
    label = html.escape(str(card.get("topic_label", "")))
    domain = html.escape(str(card.get("domain", "")))
    tier = html.escape(str(card.get("tier", "A")))
    rank = html.escape(str(card.get("rank", "")))
    ctype = str(card.get("card_type", ""))
    ctype_label = html.escape(type_labels.get(ctype, ctype))
    triage = html.escape(str(card.get("triage_reason", "")))
    passed, total, acc = _dry_run_stats(card)

    triggers_html = "".join(
        f'<span class="chip">{html.escape(str(t))}</span>' for t in (card.get("triggers") or [])
    )

    alerts_html = ""
    if card.get("signal_alerts"):
        items = []
        for al in card["signal_alerts"]:
            items.append(
                f"""<div class="alert-box">
  <div class="alert-title">⚠️ {html.escape(str(al.get('signal_id', '')))}｜{html.escape(str(al.get('title', '')))}</div>
  <p><strong>{html.escape(active_term['old_rule_label'])}：</strong>{html.escape(str(al.get('old_rule_warning', '')))}</p>
  <p><strong>{html.escape(active_term['new_rule_label'])}：</strong>{html.escape(str(al.get('new_rule_conclusion', '')))}</p>
</div>"""
            )
        alerts_html = "".join(items)

    mermaid_html = ""
    if card.get("mermaid_tree"):
        mermaid_code = html.escape(str(card["mermaid_tree"]).strip())
        diagram_title = html.escape(f"{card.get('topic_id', '')} {card.get('topic_label', '')}".strip())
        mermaid_html = f"""<div class="section-block">
  <h3>選答決策樹</h3>
  <div class="mermaid-wrap" data-diagram-title="{diagram_title}">
    <div class="mermaid-toolbar">
      <span class="mermaid-hint">預設為卡片預覽尺寸；點擊圖表或右側按鈕可放大檢視</span>
      <div class="mermaid-actions">
        <button type="button" class="m-btn" title="縮小" onclick="zoomInlineMermaid(this, -0.2)">－</button>
        <span class="m-zoom-label">100%</span>
        <button type="button" class="m-btn" title="放大" onclick="zoomInlineMermaid(this, 0.2)">＋</button>
        <button type="button" class="m-btn" title="適應卡片／原寸切換" onclick="fitInlineMermaid(this)">適應卡片</button>
        <button type="button" class="m-btn m-btn-primary" title="放大檢視決策樹" onclick="openMermaidModal(this)">⛶ 放大檢視</button>
      </div>
    </div>
    <div class="mermaid-viewport" tabindex="0" role="button" aria-label="點擊放大檢視選答決策樹" title="點擊可放大檢視">
      <div class="mermaid-stage"><pre class="mermaid">{mermaid_code}</pre></div>
    </div>
  </div>
</div>"""

    matrix_html = ""
    qm = card.get("quick_matrix")
    if isinstance(qm, dict) and qm.get("headers") and qm.get("rows"):
        ths = "".join(f"<th>{html.escape(str(h))}</th>" for h in qm["headers"])
        trs = []
        for row in qm["rows"]:
            tds = "".join(f"<td>{html.escape(str(c))}</td>" for c in row)
            trs.append(f"<tr>{tds}</tr>")
        matrix_html = f"""<div class="section-block">
  <h3>速查對照表：{html.escape(str(qm.get('title', '')))}</h3>
  <div class="table-wrap">
    <table><thead><tr>{ths}</tr></thead><tbody>{''.join(trs)}</tbody></table>
  </div>
</div>"""

    supp_html = ""
    if card.get("supplement_rules"):
        lis = "".join(f"<li>{html.escape(str(s))}</li>" for s in card["supplement_rules"])
        supp_html = f"""<div class="section-block">
  <h3>補充支線規則與口訣</h3>
  <ul class="supp-list">{lis}</ul>
</div>"""

    trap_rows = []
    for trap in card.get("trap_radar") or []:
        qids = ", ".join(
            f"<code>{html.escape(str(q))}</code>" for q in (trap.get("evidence_qids") or [])
        ) or "—"
        trap_rows.append(
            f"""<tr>
  <td><strong>{html.escape(str(trap.get('trap_name', '')))}</strong></td>
  <td>{html.escape(str(trap.get('distractor_pattern', '')))}</td>
  <td>{html.escape(str(trap.get('counter_rule', '')))}</td>
  <td>{qids}</td>
</tr>"""
        )

    dry_rows = []
    for dr in card.get("dry_run") or []:
        mark = "✅" if dr.get("passed") else "❌"
        note = html.escape(str(dr.get("note", "")))
        note_html = f'<div class="muted small">{note}</div>' if note else ""
        dry_rows.append(
            f"""<tr class="quiz-row">
  <td><code>{html.escape(str(dr.get('question_id', '')))}</code></td>
  <td>{html.escape(str(dr.get('summary', '')))}</td>
  <td class="quiz-secret"><span class="secret-body">{html.escape(str(dr.get('path_taken', '')))}</span>{note_html}</td>
  <td class="center quiz-secret"><span class="secret-body"><strong>{html.escape(str(dr.get('official_answer', '')))}</strong></span></td>
  <td class="center"><button type="button" class="reveal-btn" onclick="toggleRowReveal(this)">顯示答案</button> <span class="quiz-mark">{mark}</span></td>
</tr>"""
        )

    noise_html = ""
    if card.get("noise_questions"):
        nlis = "".join(
            f"<li><code>{html.escape(str(n.get('question_id', '')))}</code>：{html.escape(str(n.get('reason', '')))}</li>"
            for n in card["noise_questions"]
        )
        noise_html = f"""<details class="noise-details"><summary>標註雜訊剔除紀錄（{len(card['noise_questions'])} 題）</summary><ul>{nlis}</ul></details>"""

    search_blob = html.escape(
        f"{tid} {card.get('topic_label', '')} {card.get('domain', '')} {' '.join(card.get('triggers') or [])}".lower()
    )

    return f"""<article class="card" id="card-{tid}" data-topic-id="{tid}" data-tier="{tier}" data-type="{html.escape(ctype)}" data-search="{search_blob}">
  <header class="card-header">
    <div class="card-header-top">
      <div class="badges">
        <span class="badge tier-{tier}">{tier} 級 #{rank}</span>
        <span class="badge type-{html.escape(ctype)}">{ctype_label}</span>
        <span class="badge dry-badge">Dry-Run {passed}/{total}（{acc:.0%}）</span>
      </div>
      <button type="button" class="done-toggle" data-done-btn="{tid}" onclick="toggleCardDone('{tid}')">☐ 標記已複習</button>
    </div>
    <h2><code>{tid}</code> {label}</h2>
    <div class="meta-line">領域：{domain}｜分流依據：{triage}</div>
    <div class="triggers-row"><span class="triggers-label">題幹觸發詞：</span>{triggers_html}</div>
  </header>
  {alerts_html}
  {mermaid_html}
  {matrix_html}
  {supp_html}
  <div class="section-block">
    <h3>誘答陷阱雷達</h3>
    <div class="table-wrap">
      <table>
        <thead><tr><th>陷阱名稱</th><th>錯誤選項常見改寫套路</th><th>破解反制規則</th><th>證據題號</th></tr></thead>
        <tbody>{''.join(trap_rows)}</tbody>
      </table>
    </div>
  </div>
  <div class="section-block">
    <h3>真題 Dry-Run 回測（{passed}/{total}，{acc:.0%}）</h3>
    <div class="table-wrap">
      <table>
        <thead><tr><th>題號</th><th>題目核心情境</th><th>推導路徑</th><th>正解</th><th>自測檢核</th></tr></thead>
        <tbody>{''.join(dry_rows)}</tbody>
      </table>
    </div>
  </div>
  {noise_html}
</article>"""


def compile_html(manifest: dict[str, Any], cards: list[dict[str, Any]], title: str) -> str:
    """Compile validated playbook cards into an offline-friendly interactive single-page HTML handbook."""
    term = _resolve_terminology(manifest)
    _, type_short = _card_type_labels(term)
    toc_items = []
    card_sections = []
    for card in cards:
        tid = html.escape(str(card.get("topic_id", "")))
        label = html.escape(str(card.get("topic_label", "")))
        tier = html.escape(str(card.get("tier", "A")))
        ctype_short = html.escape(type_short.get(str(card.get("card_type", "")), ""))
        toc_items.append(
            f'<a class="toc-item" href="#card-{tid}" data-tier="{tier}" data-type="{html.escape(str(card.get("card_type", "")))}">'
            f'<span class="toc-tier tier-{tier}">{tier}</span>'
            f'<span class="toc-text"><code>{tid}</code> {label}</span>'
            f'<span class="toc-type">{ctype_short}</span></a>'
        )
        card_sections.append(_render_card_html(card, term=term))

    total_dr_passed = sum(sum(1 for x in (c.get("dry_run") or []) if x.get("passed")) for c in cards)
    total_dr_count = sum(len(c.get("dry_run") or []) for c in cards)
    overall_acc = (total_dr_passed / total_dr_count) if total_dr_count else 0.0
    slug = hashlib.sha1(title.encode("utf-8")).hexdigest()[:10]
    done_storage_key = f"mcq_playbook_done_{slug}_v1"

    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>
  :root {{
    --bg: #f6f4ef;
    --paper: #ffffff;
    --topbar-bg: rgba(255, 255, 255, 0.96);
    --subtle: #f1efe9;
    --hover-bg: #f3f1eb;
    --th-bg: #f8f6f1;
    --chip-bg: #f8fafc;
    --ink: #1e293b;
    --heading: #0f172a;
    --muted: #64748b;
    --border: #e2ddd3;
    --accent: #0f766e;
    --accent-soft: #ccfbf1;
    --success: #059669;
    --success-soft: #d1fae5;
    --warn-bg: #fff7ed;
    --warn-border: #ea580c;
    --warn-title: #9a3412;
    --tier-a: #991b1b;
    --tier-a-bg: #fee2e2;
    --tier-b: #9a3412;
    --tier-b-bg: #ffedd5;
    --tier-c: #1e40af;
    --tier-c-bg: #dbeafe;
  }}
  html[data-theme="dark"] {{
    --bg: #111315;
    --paper: #1a1d21;
    --topbar-bg: rgba(26, 29, 33, 0.96);
    --subtle: #252a30;
    --hover-bg: #262b32;
    --th-bg: #22262b;
    --chip-bg: #252a30;
    --ink: #e5e7eb;
    --heading: #f8fafc;
    --muted: #9ca3af;
    --border: #2e343d;
    --accent: #2dd4bf;
    --accent-soft: rgba(45, 212, 191, 0.16);
    --success: #34d399;
    --success-soft: rgba(52, 211, 153, 0.16);
    --warn-bg: rgba(234, 88, 12, 0.14);
    --warn-border: #fb923c;
    --warn-title: #fdba74;
    --tier-a: #fca5a5;
    --tier-a-bg: rgba(220, 38, 38, 0.22);
    --tier-b: #fdba74;
    --tier-b-bg: rgba(234, 88, 12, 0.22);
    --tier-c: #93c5fd;
    --tier-c-bg: rgba(59, 130, 246, 0.22);
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--ink);
    font-family: "Noto Sans TC", "PingFang TC", "Microsoft JhengHei", system-ui, -apple-system, sans-serif;
    line-height: 1.65;
  }}
  code {{
    font-family: "JetBrains Mono", "Cascadia Code", Consolas, monospace;
    background: var(--subtle);
    padding: 0.1em 0.35em;
    border-radius: 4px;
    font-size: 0.9em;
  }}
  .topbar {{
    position: sticky;
    top: 0;
    z-index: 20;
    background: var(--topbar-bg);
    backdrop-filter: blur(8px);
    border-bottom: 1px solid var(--border);
    padding: 0.85rem 1.5rem;
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem 1rem;
    align-items: center;
    justify-content: space-between;
  }}
  .brand h1 {{
    margin: 0;
    font-size: 1.15rem;
    font-weight: 700;
    color: var(--heading);
  }}
  .brand .sub {{
    font-size: 0.82rem;
    color: var(--muted);
  }}
  .controls {{
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    align-items: center;
  }}
  .search-input {{
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 0.42rem 0.75rem;
    font-size: 0.9rem;
    min-width: 200px;
    background: var(--paper);
    color: var(--ink);
  }}
  .filter-group {{
    display: inline-flex;
    gap: 0.25rem;
    background: var(--subtle);
    padding: 0.2rem;
    border-radius: 8px;
  }}
  .btn {{
    border: 0;
    background: transparent;
    padding: 0.32rem 0.65rem;
    border-radius: 6px;
    font-size: 0.84rem;
    cursor: pointer;
    color: var(--ink);
  }}
  .btn.active {{
    background: var(--accent);
    color: #0f172a;
    font-weight: 700;
  }}
  html:not([data-theme="dark"]) .btn.active {{
    color: #fff;
  }}
  .btn-quiz {{
    border: 1px solid var(--accent);
    background: var(--paper);
    color: var(--accent);
    font-weight: 600;
    padding: 0.38rem 0.75rem;
    border-radius: 8px;
    cursor: pointer;
    font-size: 0.84rem;
  }}
  .btn-quiz.active {{
    background: var(--accent);
    color: #fff;
  }}
  html[data-theme="dark"] .btn-quiz.active {{
    color: #0f172a;
  }}
  .btn-ghost {{
    border: 1px solid var(--border);
    background: var(--paper);
    color: var(--ink);
    font-weight: 600;
    padding: 0.38rem 0.7rem;
    border-radius: 8px;
    cursor: pointer;
    font-size: 0.84rem;
  }}
  .btn-ghost.active {{
    border-color: var(--accent);
    background: var(--accent-soft);
  }}
  .progress-pill {{
    font-size: 0.82rem;
    font-weight: 700;
    padding: 0.34rem 0.68rem;
    border-radius: 8px;
    background: var(--subtle);
    color: var(--ink);
  }}
  .layout {{
    max-width: 1360px;
    margin: 0 auto;
    display: grid;
    grid-template-columns: 290px 1fr;
    gap: 1.5rem;
    padding: 1.5rem;
  }}
  .sidebar {{
    position: sticky;
    top: 5.2rem;
    align-self: start;
    max-height: calc(100vh - 6.5rem);
    overflow-y: auto;
    background: var(--paper);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 0.9rem;
  }}
  .sidebar-title {{
    font-size: 0.82rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--muted);
    margin: 0 0 0.6rem;
    font-weight: 700;
  }}
  .toc-item {{
    display: flex;
    align-items: center;
    gap: 0.45rem;
    padding: 0.42rem 0.5rem;
    border-radius: 8px;
    text-decoration: none;
    color: var(--ink);
    font-size: 0.86rem;
    margin-bottom: 0.25rem;
  }}
  .toc-item:hover {{ background: var(--hover-bg); }}
  .toc-item.is-done {{ opacity: 0.65; text-decoration: line-through; }}
  .toc-tier {{
    font-size: 0.72rem;
    font-weight: 700;
    padding: 0.1rem 0.38rem;
    border-radius: 4px;
    flex-shrink: 0;
  }}
  .toc-text {{ flex: 1; min-width: 0; }}
  .toc-type {{ font-size: 0.72rem; color: var(--muted); flex-shrink: 0; }}
  .main {{ min-width: 0; }}
  .card {{
    background: var(--paper);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 1.35rem 1.5rem;
    margin-bottom: 1.4rem;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
  }}
  .card.is-done {{
    border-left: 4px solid var(--success);
  }}
  .card-header-top {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
  }}
  .done-toggle {{
    border: 1px solid var(--border);
    background: var(--chip-bg);
    color: var(--ink);
    border-radius: 8px;
    padding: 0.28rem 0.65rem;
    font-size: 0.82rem;
    font-weight: 600;
    cursor: pointer;
  }}
  .done-toggle.done {{
    background: var(--success-soft);
    border-color: var(--success);
    color: var(--success);
  }}
  .card-header h2 {{
    margin: 0.45rem 0 0.35rem;
    font-size: 1.3rem;
    color: var(--heading);
  }}
  .badges {{ display: flex; flex-wrap: wrap; gap: 0.45rem; }}
  .badge {{
    font-size: 0.78rem;
    font-weight: 700;
    padding: 0.18rem 0.58rem;
    border-radius: 999px;
  }}
  .tier-A {{ background: var(--tier-a-bg); color: var(--tier-a); }}
  .tier-B {{ background: var(--tier-b-bg); color: var(--tier-b); }}
  .tier-C {{ background: var(--tier-c-bg); color: var(--tier-c); }}
  .type-decision_tree {{ background: var(--accent-soft); color: #115e59; }}
  .type-matrix_card {{ background: #e0e7ff; color: #3730a3; }}
  .type-signal_alert {{ background: #fef3c7; color: #92400e; }}
  html[data-theme="dark"] .type-decision_tree {{ color: #5eead4; }}
  html[data-theme="dark"] .type-matrix_card {{ background: rgba(99, 102, 241, 0.22); color: #c7d2fe; }}
  html[data-theme="dark"] .type-signal_alert {{ background: rgba(245, 158, 11, 0.22); color: #fcd34d; }}
  .dry-badge {{ background: var(--subtle); color: var(--ink); }}
  .meta-line {{ font-size: 0.88rem; color: var(--muted); margin-bottom: 0.55rem; }}
  .triggers-row {{ display: flex; flex-wrap: wrap; gap: 0.4rem; align-items: center; }}
  .triggers-label {{ font-size: 0.85rem; font-weight: 600; color: var(--muted); }}
  .chip {{
    font-size: 0.82rem;
    background: var(--chip-bg);
    border: 1px solid var(--border);
    padding: 0.15rem 0.55rem;
    border-radius: 999px;
  }}
  .alert-box {{
    margin-top: 1rem;
    background: var(--warn-bg);
    border-left: 4px solid var(--warn-border);
    border-radius: 8px;
    padding: 0.85rem 1rem;
  }}
  .alert-title {{ font-weight: 700; color: var(--warn-title); margin-bottom: 0.35rem; }}
  .alert-box p {{ margin: 0.25rem 0; font-size: 0.92rem; }}
  .section-block {{ margin-top: 1.15rem; }}
  .section-block h3 {{
    font-size: 1.02rem;
    margin: 0 0 0.55rem;
    color: var(--heading);
    border-left: 3px solid var(--accent);
    padding-left: 0.55rem;
  }}
  .mermaid-wrap {{
    background: #faf9f6;
    color: #1e293b;
    border: 1px solid var(--border);
    border-radius: 10px;
    overflow: hidden;
  }}
  .mermaid-toolbar {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    padding: 0.45rem 0.75rem;
    background: #f1efe9;
    border-bottom: 1px solid #e2ddd3;
    font-size: 0.8rem;
    color: #475569;
  }}
  .mermaid-actions {{
    display: inline-flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.35rem;
  }}
  .m-btn {{
    border: 1px solid #cbd5e1;
    background: #ffffff;
    color: #1e293b;
    border-radius: 6px;
    padding: 0.2rem 0.52rem;
    font-size: 0.8rem;
    font-weight: 600;
    cursor: pointer;
    line-height: 1.3;
  }}
  .m-btn:hover {{ background: #f8fafc; border-color: #94a3b8; }}
  .m-btn:focus-visible,
  .mermaid-viewport:focus-visible {{
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }}
  .m-btn-primary {{
    background: #0f766e;
    border-color: #0f766e;
    color: #ffffff;
  }}
  .m-btn-primary:hover {{ background: #0d9488; border-color: #0d9488; }}
  .m-zoom-label {{
    min-width: 3rem;
    text-align: center;
    font-weight: 700;
    color: #0f172a;
    font-variant-numeric: tabular-nums;
  }}
  .mermaid-viewport {{
    padding: 0.85rem;
    overflow: auto;
    max-height: 400px;
    cursor: zoom-in;
    display: flex;
    align-items: flex-start;
    transition: background-color 0.15s ease;
  }}
  .mermaid-viewport:hover {{
    background: #f5f3ed;
  }}
  .mermaid-stage {{
    margin: 0 auto;
    flex: 0 0 auto;
  }}
  .mermaid-stage svg {{
    display: block;
    max-width: none !important;
    height: auto;
  }}
  pre.mermaid {{ margin: 0; font-size: 0.95rem; }}
  .mermaid-modal {{
    position: fixed;
    inset: 0;
    z-index: 1000;
    background: rgba(15, 23, 42, 0.78);
    backdrop-filter: blur(4px);
    display: none;
    align-items: center;
    justify-content: center;
    padding: 1.5rem;
  }}
  .mermaid-modal.open {{ display: flex; }}
  .mermaid-modal-dialog {{
    background: #faf9f6;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 14px;
    width: min(92vw, 1280px);
    height: min(84vh, 780px);
    max-width: 100%;
    max-height: 100%;
    display: flex;
    flex-direction: column;
    overflow: hidden;
    box-shadow: 0 24px 48px rgba(0, 0, 0, 0.35);
  }}
  .mermaid-modal-header {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.65rem;
    padding: 0.7rem 1rem;
    background: #f1efe9;
    border-bottom: 1px solid #e2ddd3;
  }}
  .mermaid-modal-title {{
    font-weight: 700;
    font-size: 0.98rem;
    color: #0f172a;
  }}
  .mermaid-modal-canvas {{
    flex: 1;
    overflow: auto;
    padding: 1.25rem;
    cursor: default;
    background: #faf9f6;
    display: flex;
    align-items: flex-start;
    justify-content: flex-start;
  }}
  .mermaid-modal-canvas.pannable {{
    cursor: grab;
  }}
  .mermaid-modal-canvas.dragging {{
    cursor: grabbing;
    user-select: none;
  }}
  .mermaid-modal-stage {{
    margin: auto;
    flex: 0 0 auto;
  }}
  .mermaid-modal-stage svg {{
    display: block;
    max-width: none !important;
  }}
  .table-wrap {{ overflow-x: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; }}
  th, td {{
    border: 1px solid var(--border);
    padding: 0.5rem 0.65rem;
    text-align: left;
    vertical-align: top;
  }}
  th {{ background: var(--th-bg); font-weight: 700; }}
  .center {{ text-align: center; white-space: nowrap; }}
  .supp-list {{ margin: 0.3rem 0; padding-left: 1.3rem; }}
  .supp-list li {{ margin-bottom: 0.3rem; font-size: 0.93rem; }}
  .noise-details {{ margin-top: 0.9rem; font-size: 0.86rem; color: var(--muted); }}
  .muted {{ color: var(--muted); }}
  .small {{ font-size: 0.8rem; margin-top: 0.2rem; }}
  .reveal-btn {{ display: none; border: 1px solid var(--border); background: var(--paper); color: var(--ink); border-radius: 6px; padding: 0.2rem 0.5rem; cursor: pointer; font-size: 0.8rem; }}
  body.quiz-mode .quiz-secret .secret-body,
  body.quiz-mode .quiz-secret .muted,
  body.quiz-mode .quiz-mark {{ display: none; }}
  body.quiz-mode .quiz-row.revealed .quiz-secret .secret-body,
  body.quiz-mode .quiz-row.revealed .quiz-secret .muted,
  body.quiz-mode .quiz-row.revealed .quiz-mark {{ display: inline; }}
  body.quiz-mode .reveal-btn {{ display: inline-block; }}
  .hidden {{ display: none !important; }}
  @media (max-width: 960px) {{
    .layout {{ grid-template-columns: 1fr; }}
    .sidebar {{ position: static; max-height: none; }}
  }}
  @media (max-width: 768px) {{
    .mermaid-modal {{ padding: 0.5rem; }}
    .mermaid-modal-dialog {{ width: 100%; height: 90vh; }}
  }}
  @media print {{
    .topbar, .sidebar, .reveal-btn, .done-toggle, .mermaid-toolbar, .mermaid-modal {{ display: none !important; }}
    .layout {{ display: block; padding: 0; }}
    .card {{ break-inside: avoid; box-shadow: none; }}
    .mermaid-viewport {{ max-height: none; overflow: visible; }}
    .mermaid-stage svg {{ max-width: 100% !important; width: auto !important; height: auto !important; }}
  }}
</style>
</head>
<body>
<header class="topbar">
  <div class="brand">
    <h1>{html.escape(title)}</h1>
    <div class="sub">涵蓋 {len(cards)} 個考點｜真題 Dry-Run 總命中 {total_dr_passed}/{total_dr_count}（{overall_acc:.0%}）｜產出日 {date.today().isoformat()}</div>
  </div>
  <div class="controls">
    <span id="doneProgress" class="progress-pill">已複習 0 / {len(cards)}</span>
    <input id="searchBox" class="search-input" type="search" placeholder="搜尋考點代碼、名稱或觸發詞…">
    <div class="filter-group" id="tierFilters">
      <button class="btn active" data-tier="ALL">全部級別</button>
      <button class="btn" data-tier="A">A 級</button>
      <button class="btn" data-tier="B">B 級</button>
      <button class="btn" data-tier="C">C 級</button>
    </div>
    <div class="filter-group" id="typeFilters">
      <button class="btn active" data-type="ALL">全部卡型</button>
      <button class="btn" data-type="decision_tree">決策樹</button>
      <button class="btn" data-type="matrix_card">對照矩陣</button>
      <button class="btn" data-type="signal_alert">{html.escape(term['signal_card_short'])}</button>
    </div>
    <button id="undoneFilterBtn" class="btn-ghost" type="button">只看未複習</button>
    <button id="quizToggle" class="btn-quiz" type="button">自測模式：關閉</button>
    <button id="themeToggleBtn" class="btn-ghost" type="button">深色模式</button>
  </div>
</header>

<div class="layout">
  <aside class="sidebar">
    <div class="sidebar-title">考點快速導覽</div>
    {''.join(toc_items)}
  </aside>
  <main class="main">
    {''.join(card_sections)}
  </main>
</div>

<div id="mermaidModal" class="mermaid-modal" role="dialog" aria-modal="true" aria-labelledby="mermaidModalTitle">
  <div class="mermaid-modal-dialog">
    <div class="mermaid-modal-header">
      <div id="mermaidModalTitle" class="mermaid-modal-title">選答決策樹</div>
      <div class="mermaid-actions">
        <button type="button" class="m-btn" title="縮小 (-)" onclick="zoomModalMermaid(-0.2)">－</button>
        <span id="mermaidModalZoomLabel" class="m-zoom-label">100%</span>
        <button type="button" class="m-btn" title="放大 (+)" onclick="zoomModalMermaid(0.2)">＋</button>
        <button type="button" class="m-btn" title="適應視窗" onclick="fitModalMermaid()">適應視窗</button>
        <button type="button" class="m-btn" title="重設 100% (0)" onclick="resetModalMermaid()">100%</button>
        <button id="mermaidModalCloseBtn" type="button" class="m-btn m-btn-primary" title="關閉 (Esc)" onclick="closeMermaidModal()">✕ 關閉 (Esc)</button>
      </div>
    </div>
    <div id="mermaidModalCanvas" class="mermaid-modal-canvas" title="滾輪可縮放，放大超出畫布時按住左鍵可拖曳平移">
      <div id="mermaidModalStage" class="mermaid-modal-stage"></div>
    </div>
  </div>
</div>

<script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"></script>
<script>
  function _measureSvgNaturalSize(svg) {{
    const vb = svg.viewBox && svg.viewBox.baseVal;
    if (vb && vb.width > 0 && vb.height > 0) {{
      return {{ width: vb.width, height: vb.height }};
    }}
    const rect = svg.getBoundingClientRect();
    const attrW = parseFloat(svg.getAttribute("width")) || rect.width || 640;
    const attrH = parseFloat(svg.getAttribute("height")) || rect.height || 400;
    return {{ width: attrW, height: attrH }};
  }}

  function _applySvgScale(svg, scale) {{
    const baseW = parseFloat(svg.dataset.baseWidth || "640");
    const baseH = parseFloat(svg.dataset.baseHeight || "400");
    svg.style.width = `${{Math.round(baseW * scale)}}px`;
    svg.style.height = `${{Math.round(baseH * scale)}}px`;
    svg.style.maxWidth = "none";
    svg.dataset.scale = String(scale);
  }}

  function _computeFitScale(baseW, baseH, availW, availH, maxScale, minScale) {{
    const raw = Math.min(availW / Math.max(1, baseW), availH / Math.max(1, baseH), maxScale);
    return Math.max(minScale, Math.round(raw * 100) / 100);
  }}

  function _cloneMermaidSvgForModal(srcSvg) {{
    const clone = srcSvg.cloneNode(true);
    const origId = srcSvg.getAttribute("id");
    const suffix = "-modal";
    const idMap = new Map();

    if (origId) {{
      const modalId = `${{origId}}${{suffix}}`;
      clone.setAttribute("id", modalId);
      idMap.set(origId, modalId);
    }} else {{
      clone.setAttribute("id", "mermaid-modal-svg");
    }}

    clone.querySelectorAll("[id]").forEach((el) => {{
      const oldId = el.getAttribute("id");
      if (!oldId) return;
      const newId = `${{oldId}}${{suffix}}`;
      el.setAttribute("id", newId);
      idMap.set(oldId, newId);
    }});

    if (origId) {{
      const escaped = origId.replace(/[.*+?^${{}}()|[\\]\\\\]/g, "\\\\$&");
      const selectorRe = new RegExp(`#${{escaped}}(?=[\\\\s{{.:,[>+~]|$)`, "g");
      clone.querySelectorAll("style").forEach((styleEl) => {{
        styleEl.textContent = (styleEl.textContent || "").replace(selectorRe, `#${{origId}}${{suffix}}`);
      }});
    }}

    if (idMap.size > 0) {{
      const urlRe = /url\\((['"]?)#([^)'"]+)\\1\\)/g;
      clone.querySelectorAll("*").forEach((el) => {{
        for (const attr of Array.from(el.attributes)) {{
          if (attr.name === "id") continue;
          const val = attr.value;
          if (!val || !val.includes("#")) continue;
          if ((attr.name === "href" || attr.name === "xlink:href") && val.startsWith("#")) {{
            const target = val.slice(1);
            if (idMap.has(target)) el.setAttribute(attr.name, `#${{idMap.get(target)}}`);
          }} else if (val.includes("url(")) {{
            const updated = val.replace(urlRe, (m, q, refId) =>
              idMap.has(refId) ? `url(${{q}}#${{idMap.get(refId)}}${{q}})` : m
            );
            if (updated !== val) el.setAttribute(attr.name, updated);
          }}
        }}
      }});
    }}
    return clone;
  }}

  function initMermaidInteractive() {{
    document.querySelectorAll(".mermaid-wrap").forEach((wrap) => {{
      const viewport = wrap.querySelector(".mermaid-viewport");
      const svg = wrap.querySelector("svg");
      if (!svg) return;
      const size = _measureSvgNaturalSize(svg);
      svg.dataset.baseWidth = String(size.width);
      svg.dataset.baseHeight = String(size.height);
      const availW = Math.max(240, (viewport ? viewport.clientWidth : 640) - 28);
      const inlineFit = _computeFitScale(size.width, size.height, availW, 340, 0.92, 0.18);
      svg.dataset.fitScale = String(inlineFit);
      _applySvgScale(svg, inlineFit);
      const label = wrap.querySelector(".m-zoom-label");
      if (label) label.textContent = `${{Math.round(inlineFit * 100)}}%`;
      if (viewport && !viewport.dataset.boundClick) {{
        viewport.dataset.boundClick = "1";
        viewport.addEventListener("click", () => openMermaidModal(wrap));
        viewport.addEventListener("keydown", (e) => {{
          if (e.key === "Enter" || e.key === " ") {{
            e.preventDefault();
            openMermaidModal(wrap);
          }}
        }});
      }}
    }});
  }}

  function zoomInlineMermaid(btn, delta) {{
    const wrap = btn.closest(".mermaid-wrap");
    const svg = wrap && wrap.querySelector("svg");
    if (!svg) return;
    const cur = parseFloat(svg.dataset.scale || "1");
    const next = Math.min(2.5, Math.max(0.2, Math.round((cur + delta) * 100) / 100));
    _applySvgScale(svg, next);
    const label = wrap.querySelector(".m-zoom-label");
    if (label) label.textContent = `${{Math.round(next * 100)}}%`;
  }}

  function fitInlineMermaid(btn) {{
    const wrap = btn.closest(".mermaid-wrap");
    const viewport = wrap && wrap.querySelector(".mermaid-viewport");
    const svg = wrap && wrap.querySelector("svg");
    if (!viewport || !svg) return;
    const cur = parseFloat(svg.dataset.scale || "1");
    const baseW = parseFloat(svg.dataset.baseWidth || "640");
    const baseH = parseFloat(svg.dataset.baseHeight || "400");
    const availW = Math.max(240, viewport.clientWidth - 28);
    const fitScale = _computeFitScale(baseW, baseH, availW, 340, 0.92, 0.18);
    svg.dataset.fitScale = String(fitScale);
    const next = Math.abs(cur - fitScale) < 0.05 ? 1.0 : fitScale;
    _applySvgScale(svg, next);
    const label = wrap.querySelector(".m-zoom-label");
    if (label) label.textContent = `${{Math.round(next * 100)}}%`;
  }}

  let _modalScale = 1.0;
  let _lastFocusedEl = null;
  function _getModalSvg() {{
    const stage = document.getElementById("mermaidModalStage");
    return stage ? stage.querySelector("svg") : null;
  }}

  function _updateModalPannable(canvas) {{
    if (!canvas) return;
    const canPan = canvas.scrollWidth > canvas.clientWidth + 2 || canvas.scrollHeight > canvas.clientHeight + 2;
    canvas.classList.toggle("pannable", canPan);
    if (!canPan) canvas.classList.remove("dragging");
  }}

  function _syncModalScale(next) {{
    const svg = _getModalSvg();
    const canvas = document.getElementById("mermaidModalCanvas");
    if (!svg) return;
    _modalScale = Math.min(3.0, Math.max(0.15, Math.round(next * 100) / 100));
    _applySvgScale(svg, _modalScale);
    const label = document.getElementById("mermaidModalZoomLabel");
    if (label) label.textContent = `${{Math.round(_modalScale * 100)}}%`;
    _updateModalPannable(canvas);
  }}

  function openMermaidModal(triggerEl) {{
    const wrap = triggerEl.closest ? triggerEl.closest(".mermaid-wrap") : triggerEl;
    const srcSvg = wrap && wrap.querySelector("svg");
    const modal = document.getElementById("mermaidModal");
    const stage = document.getElementById("mermaidModalStage");
    const titleEl = document.getElementById("mermaidModalTitle");
    const canvas = document.getElementById("mermaidModalCanvas");
    const closeBtn = document.getElementById("mermaidModalCloseBtn");
    if (!srcSvg || !modal || !stage) return;

    _lastFocusedEl = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    titleEl.textContent = (wrap.dataset.diagramTitle || "選答決策樹") + " — 決策樹放大檢視";
    const clone = _cloneMermaidSvgForModal(srcSvg);
    const natural = _measureSvgNaturalSize(srcSvg);
    clone.dataset.baseWidth = srcSvg.dataset.baseWidth || String(natural.width);
    clone.dataset.baseHeight = srcSvg.dataset.baseHeight || String(natural.height);
    stage.innerHTML = "";
    stage.appendChild(clone);
    modal.classList.add("open");
    document.body.style.overflow = "hidden";

    const baseW = parseFloat(clone.dataset.baseWidth);
    const baseH = parseFloat(clone.dataset.baseHeight);
    const availW = Math.max(280, canvas.clientWidth - 40);
    const availH = Math.max(200, canvas.clientHeight - 40);
    const fitScale = _computeFitScale(baseW, baseH, availW, availH, 1.35, 0.15);
    _syncModalScale(fitScale);
    canvas.scrollTop = 0;
    canvas.scrollLeft = 0;
    if (closeBtn) closeBtn.focus();
  }}

  function closeMermaidModal() {{
    const modal = document.getElementById("mermaidModal");
    const stage = document.getElementById("mermaidModalStage");
    if (!modal) return;
    modal.classList.remove("open");
    if (stage) stage.innerHTML = "";
    document.body.style.overflow = "";
    if (_lastFocusedEl && typeof _lastFocusedEl.focus === "function") {{
      _lastFocusedEl.focus();
    }}
    _lastFocusedEl = null;
  }}

  function zoomModalMermaid(delta) {{
    _syncModalScale(_modalScale + delta);
  }}

  function fitModalMermaid() {{
    const svg = _getModalSvg();
    const canvas = document.getElementById("mermaidModalCanvas");
    if (!svg || !canvas) return;
    const baseW = parseFloat(svg.dataset.baseWidth || "640");
    const baseH = parseFloat(svg.dataset.baseHeight || "400");
    const availW = Math.max(280, canvas.clientWidth - 40);
    const availH = Math.max(200, canvas.clientHeight - 40);
    _syncModalScale(_computeFitScale(baseW, baseH, availW, availH, 1.8, 0.15));
  }}

  function resetModalMermaid() {{
    _syncModalScale(1.0);
  }}

  (function bindModalInteractions() {{
    const modal = document.getElementById("mermaidModal");
    const canvas = document.getElementById("mermaidModalCanvas");
    if (!modal || !canvas) return;

    modal.addEventListener("click", (e) => {{
      if (e.target === modal) closeMermaidModal();
    }});

    canvas.addEventListener("wheel", (e) => {{
      if (!modal.classList.contains("open")) return;
      e.preventDefault();
      const factor = e.deltaY < 0 ? 1.15 : 1 / 1.15;
      _syncModalScale(_modalScale * factor);
    }}, {{ passive: false }});

    let dragging = false;
    let startX = 0;
    let startY = 0;
    let startLeft = 0;
    let startTop = 0;
    canvas.addEventListener("mousedown", (e) => {{
      if (e.button !== 0 || !canvas.classList.contains("pannable")) return;
      dragging = true;
      canvas.classList.add("dragging");
      startX = e.clientX;
      startY = e.clientY;
      startLeft = canvas.scrollLeft;
      startTop = canvas.scrollTop;
    }});
    window.addEventListener("mousemove", (e) => {{
      if (!dragging) return;
      canvas.scrollLeft = startLeft - (e.clientX - startX);
      canvas.scrollTop = startTop - (e.clientY - startY);
    }});
    window.addEventListener("mouseup", () => {{
      if (!dragging) return;
      dragging = false;
      canvas.classList.remove("dragging");
    }});

    document.addEventListener("keydown", (e) => {{
      if (!modal.classList.contains("open")) return;
      if (e.key === "Escape") closeMermaidModal();
      else if (e.key === "+" || e.key === "=") zoomModalMermaid(0.2);
      else if (e.key === "-") zoomModalMermaid(-0.2);
      else if (e.key === "0") resetModalMermaid();
    }});
  }})();

  if (window.mermaid) {{
    window.mermaid.initialize({{
      startOnLoad: false,
      theme: "neutral",
      securityLevel: "strict",
      flowchart: {{
        useMaxWidth: false,
        htmlLabels: true,
        curve: "basis",
        nodeSpacing: 32,
        rankSpacing: 44,
        padding: 14
      }},
      themeVariables: {{
        fontSize: "17px",
        fontFamily: '"Noto Sans TC", "PingFang TC", "Microsoft JhengHei", system-ui, sans-serif'
      }}
    }});
    window.mermaid.run({{ querySelector: ".mermaid" }}).then(initMermaidInteractive);
  }}

  const DONE_STORAGE_KEY = {json.dumps(done_storage_key)};
  const THEME_STORAGE_KEY = "mcq_playbook_theme_v1";
  let doneSet = new Set(JSON.parse(localStorage.getItem(DONE_STORAGE_KEY) || "[]"));

  const savedTheme = localStorage.getItem(THEME_STORAGE_KEY) || "light";
  document.documentElement.setAttribute("data-theme", savedTheme);
  const themeBtn = document.getElementById("themeToggleBtn");
  function syncThemeLabel() {{
    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    themeBtn.textContent = isDark ? "淺色模式" : "深色模式";
  }}
  syncThemeLabel();
  themeBtn.addEventListener("click", () => {{
    const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem(THEME_STORAGE_KEY, next);
    syncThemeLabel();
  }});

  let activeTier = "ALL";
  let activeType = "ALL";
  let onlyUndone = false;
  let searchQuery = "";

  function syncDoneUI() {{
    const cards = document.querySelectorAll(".card");
    const total = cards.length;
    let doneCount = 0;
    cards.forEach((card) => {{
      const tid = card.dataset.topicId;
      const isDone = doneSet.has(tid);
      if (isDone) doneCount += 1;
      card.classList.toggle("is-done", isDone);
      const btn = card.querySelector("[data-done-btn]");
      if (btn) {{
        btn.classList.toggle("done", isDone);
        btn.textContent = isDone ? "☑ 已複習" : "☐ 標記已複習";
      }}
    }});
    document.querySelectorAll(".toc-item").forEach((item) => {{
      const href = item.getAttribute("href") || "";
      const tid = href.replace(/^#card-/, "");
      item.classList.toggle("is-done", doneSet.has(tid));
    }});
    document.getElementById("doneProgress").textContent = `已複習 ${{doneCount}} / ${{total}}`;
  }}

  function toggleCardDone(tid) {{
    if (doneSet.has(tid)) doneSet.delete(tid);
    else doneSet.add(tid);
    localStorage.setItem(DONE_STORAGE_KEY, JSON.stringify([...doneSet]));
    syncDoneUI();
    applyFilters();
  }}

  function applyFilters() {{
    const cards = document.querySelectorAll(".card");
    const tocs = document.querySelectorAll(".toc-item");
    cards.forEach((card) => {{
      const matchTier = activeTier === "ALL" || card.dataset.tier === activeTier;
      const matchType = activeType === "ALL" || card.dataset.type === activeType;
      const matchUndone = !onlyUndone || !doneSet.has(card.dataset.topicId);
      const matchSearch = !searchQuery || (card.dataset.search || "").includes(searchQuery);
      card.classList.toggle("hidden", !(matchTier && matchType && matchUndone && matchSearch));
    }});
    tocs.forEach((item) => {{
      const href = item.getAttribute("href") || "";
      const tid = href.replace(/^#card-/, "");
      const matchTier = activeTier === "ALL" || item.dataset.tier === activeTier;
      const matchType = activeType === "ALL" || item.dataset.type === activeType;
      const matchUndone = !onlyUndone || !doneSet.has(tid);
      const matchSearch = !searchQuery || item.textContent.toLowerCase().includes(searchQuery);
      item.classList.toggle("hidden", !(matchTier && matchType && matchUndone && matchSearch));
    }});
  }}

  document.querySelectorAll("#tierFilters .btn").forEach((btn) => {{
    btn.addEventListener("click", () => {{
      document.querySelectorAll("#tierFilters .btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      activeTier = btn.dataset.tier;
      applyFilters();
    }});
  }});

  document.querySelectorAll("#typeFilters .btn").forEach((btn) => {{
    btn.addEventListener("click", () => {{
      document.querySelectorAll("#typeFilters .btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      activeType = btn.dataset.type;
      applyFilters();
    }});
  }});

  document.getElementById("undoneFilterBtn").addEventListener("click", (e) => {{
    onlyUndone = !onlyUndone;
    e.currentTarget.classList.toggle("active", onlyUndone);
    applyFilters();
  }});

  document.getElementById("searchBox").addEventListener("input", (e) => {{
    searchQuery = e.target.value.trim().toLowerCase();
    applyFilters();
  }});

  const quizBtn = document.getElementById("quizToggle");
  quizBtn.addEventListener("click", () => {{
    const enabled = document.body.classList.toggle("quiz-mode");
    quizBtn.classList.toggle("active", enabled);
    quizBtn.textContent = enabled ? "自測模式：開啟（已隱藏答案）" : "自測模式：關閉";
    if (!enabled) {{
      document.querySelectorAll(".quiz-row.revealed").forEach((r) => r.classList.remove("revealed"));
    }}
  }});

  function toggleRowReveal(btn) {{
    const row = btn.closest(".quiz-row");
    if (!row) return;
    const shown = row.classList.toggle("revealed");
    btn.textContent = shown ? "隱藏" : "顯示答案";
  }}

  syncDoneUI();
</script>
</body>
</html>
"""


def build_handbook(
    out_dir: Path,
    title: str | None = None,
    subject: str | None = None,
    target_exam: str | None = None,
    md_out: Path | None = None,
    html_out: Path | None = None,
) -> dict[str, Any]:
    """Load manifest + card JSONs from out_dir and write Markdown and HTML handbooks."""
    out_resolved = out_dir.resolve()
    cards_dir = out_resolved / "cards"
    manifest_path = out_resolved / "packs" / "manifest.json"

    manifest = (
        json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest_path.is_file()
        else {}
    )
    card_files = sorted(cards_dir.glob("*.json"))
    if not card_files:
        raise FileNotFoundError(f"No card JSON files found under {cards_dir}.")

    cards = [json.loads(p.read_text(encoding="utf-8")) for p in card_files]
    cards.sort(key=lambda c: (int(c.get("rank") or 9999), str(c.get("topic_id") or "")))

    if not title:
        prefix = " ".join(x for x in (target_exam, subject) if x).strip()
        title = f"{prefix} — 選擇題考點自適應解題手冊" if prefix else "選擇題考點自適應解題手冊"

    md_path = (md_out or (out_resolved / "playbook_handbook.md")).resolve()
    html_path = (html_out or (out_resolved / "playbook_handbook.html")).resolve()
    md_path.parent.mkdir(parents=True, exist_ok=True)
    html_path.parent.mkdir(parents=True, exist_ok=True)

    md_path.write_text(compile_markdown(manifest, cards, title), encoding="utf-8")
    html_path.write_text(compile_html(manifest, cards, title), encoding="utf-8")

    return {
        "title": title,
        "card_count": len(cards),
        "md_path": str(md_path),
        "html_path": str(html_path),
    }
