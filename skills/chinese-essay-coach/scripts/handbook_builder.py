"""
國考國文作文完全攻略手冊編譯模組 (由 update_trends.py 呼叫)

動態解析 references/ 下的知識庫與 data/essays_db.json，
同步編譯出單檔離線互動網頁 (guokao_essay_handbook.html)
與合訂版 Markdown 手冊 (guokao_essay_handbook.md)。
"""

from __future__ import annotations

import html as html_lib
import json
import re
from datetime import datetime
from pathlib import Path


def render_inline_md(text: str) -> str:
    """Convert inline Markdown (**bold**, `code`, 【`slot`】) to clean HTML."""
    s = html_lib.escape(text)
    s = re.sub(r"【`([^`]+)`】", r'<span class="hl-slot">\1</span>', s)
    s = re.sub(r"`([^`]+)`", r'<span class="hl-slot">\1</span>', s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    return s


def render_model_md_to_html(md_text: str) -> str:
    """Convert a model essay Markdown section into clean semantic HTML without raw syntax."""
    lines = md_text.splitlines()
    out: list[str] = []
    in_ul = False
    quote_buf: list[str] = []

    def flush_ul() -> None:
        nonlocal in_ul
        if in_ul:
            out.append("</ul>")
            in_ul = False

    def flush_quote() -> None:
        if quote_buf:
            paras = "".join(f"<p>{render_inline_md(p)}</p>" for p in quote_buf if p.strip())
            out.append(f'<blockquote class="essay-quote">{paras}</blockquote>')
            quote_buf.clear()

    for ln in lines:
        s = ln.strip()
        if re.match(r"^##\s+範例", s):
            continue
        if s.startswith(">"):
            flush_ul()
            content = re.sub(r"^>\s?", "", s)
            if content:
                quote_buf.append(content)
            continue
        flush_quote()

        if not s:
            flush_ul()
            continue
        if s == "---":
            flush_ul()
            out.append('<hr class="essay-hr" />')
            continue
        if s.startswith("### "):
            flush_ul()
            out.append(f'<h3 class="essay-h3">{render_inline_md(s[4:].strip())}</h3>')
            continue
        if s.startswith("* ") or s.startswith("- "):
            if not in_ul:
                out.append('<ul class="essay-list">')
                in_ul = True
            out.append(f"<li>{render_inline_md(s[2:].strip())}</li>")
            continue

        flush_ul()
        out.append(f'<p class="essay-p">{render_inline_md(s)}</p>')

    flush_quote()
    flush_ul()
    return "\n".join(out)


def build_notion_toggle_markdown(skill_dir: Path) -> str:
    """Build Notion-import-friendly Markdown wrapping chapters in <details> toggles."""
    refs = skill_dir / "references"
    order = [
        ("exam-intel.md", "壹、考場情報與時間戰術（120 分鐘配比／行數速算／五大避雷）"),
        ("trend-report.md", "貳、歷屆命題趨勢報告（近 7 年主趨勢與 YoY 差異）"),
        ("theme-taxonomy.md", "參、七大高頻母題分類樹與代表真題"),
        ("structure-templates.md", "肆、短文／長文雙軌結構與萬用句型庫"),
        ("material-bank.md", "伍、一魚多吃素材庫（18 則案例＋6 則個人經驗模板）與 24 則經典名言"),
        ("model-essays.md", "陸、高分範例文章拆解（雙題組＋三大高頻母題）"),
    ]
    out = [
        "# 國考國文作文完全攻略手冊（Notion 可收折匯入版）\n",
        f"> **編譯時間**：{datetime.now().strftime('%Y-%m-%d %H:%M')} ｜ 匯入 Notion 後，各章節將自動呈現金鑰可展開／收折的 Toggle 區塊。\n\n---\n",
    ]
    for fn, heading in order:
        p = refs / fn
        if p.exists():
            txt = p.read_text(encoding="utf-8").strip()
            out.append(f"<details>\n<summary><strong>{heading}</strong></summary>\n\n{txt}\n\n</details>\n")
    return "\n".join(out)


def parse_material_bank(md_text: str) -> tuple[list[dict], list[dict], list[dict]]:
    """Parse M01-M18 cases, P01-P06 personal templates, and Q01-Q24 quotes."""
    cases: list[dict] = []
    case_blocks = re.split(r"(?=^### M\d{2}｜)", md_text, flags=re.MULTILINE)
    for blk in case_blocks:
        hm = re.match(r"^### (M\d{2})｜(.+?)\s*$", blk, flags=re.MULTILINE)
        if not hm:
            continue
        cid, title = hm.group(1), hm.group(2).strip()
        thm_m = re.search(r"-\s*\*\*適用母題\*\*\s*[:：]\s*(.+)", blk)
        themes = re.findall(r"`([^`]+)`", thm_m.group(1)) if thm_m else []
        short_m = re.search(r"-\s*\*\*短文濃縮版[^*]*\*\*\s*[:：]\s*(.+)", blk)
        long_m = re.search(r"-\s*\*\*長文展開版[^*]*\*\*\s*[:：]\s*(.+)", blk)
        ctr_m = re.search(r"-\s*\*\*反面／反思切入\*\*\s*[:：]\s*(.+)", blk)
        cases.append({
            "id": cid,
            "title": title,
            "themes": themes,
            "short": short_m.group(1).strip() if short_m else "",
            "long": long_m.group(1).strip() if long_m else "",
            "counter": ctr_m.group(1).strip() if ctr_m else "",
        })

    personal: list[dict] = []
    p_blocks = re.split(r"(?=^### P\d{2}｜)", md_text, flags=re.MULTILINE)
    for blk in p_blocks:
        hm = re.match(r"^### (P\d{2})｜(.+?)\s*$", blk, flags=re.MULTILINE)
        if not hm:
            continue
        pid, title = hm.group(1), hm.group(2).strip()
        thm_m = re.search(r"-\s*\*\*適用母題\*\*\s*[:：]\s*(.+)", blk)
        themes = re.findall(r"`([^`]+)`", thm_m.group(1)) if thm_m else []
        short_m = re.search(r"-\s*\*\*短文濃縮版[^*]*\*\*\s*[:：]\s*(.+)", blk)
        long_m = re.search(r"-\s*\*\*長文展開版[^*]*\*\*\s*[:：]\s*(.+)", blk)
        tip_m = re.search(r"-\s*\*\*個人化替換提示\*\*\s*[:：]\s*(.+)", blk)
        personal.append({
            "id": pid,
            "title": title,
            "themes": themes,
            "short": short_m.group(1).strip() if short_m else "",
            "long": long_m.group(1).strip() if long_m else "",
            "tip": tip_m.group(1).strip() if tip_m else "",
        })

    quotes: list[dict] = []
    for line in md_text.splitlines():
        qm = re.match(r"^\|\s*\*\*(Q\d{2})\*\*\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|$", line.strip())
        if qm:
            src = qm.group(2).strip()
            quotes.append({
                "id": qm.group(1),
                "source": src,
                "source_html": render_inline_md(src),
                "theme": qm.group(3).strip(),
                "sentence": qm.group(4).strip(),
            })
    return cases, personal, quotes


def parse_model_essays(md_text: str) -> list[dict]:
    """Parse model essays into structured cards for the interactive viewer."""
    sections = re.split(r"(?=^## 範例)", md_text, flags=re.MULTILINE)
    essays: list[dict] = []
    for sec in sections:
        hm = re.match(r"^## (.+?)\s*$", sec, flags=re.MULTILINE)
        if not hm:
            continue
        title = hm.group(1).strip()
        essays.append({
            "title": title,
            "body_html": render_model_md_to_html(sec.strip()),
        })
    return essays


def build_combined_markdown(skill_dir: Path) -> str:
    """Assemble all reference files into a single Notion/print-ready Markdown compendium."""
    refs = skill_dir / "references"
    parts = [
        ("國考國文作文完全攻略手冊（合訂版）", f"> **編譯時間**：{datetime.now().strftime('%Y-%m-%d %H:%M')} ｜ 本手冊由 `chinese-essay-coach` 自動彙整最新考情、歷屆趨勢、雙軌版型、18 則素材、24 則名言與範例文章。\n\n---"),
    ]
    order = [
        ("exam-intel.md", "壹、考場情報與時間戰術"),
        ("trend-report.md", "貳、歷屆命題趨勢報告"),
        ("theme-taxonomy.md", "參、七大高頻母題分類樹"),
        ("structure-templates.md", "肆、短文／長文雙軌結構與萬用句型"),
        ("material-bank.md", "伍、一魚多吃素材庫與 24 則經典名言"),
        ("model-essays.md", "陸、高分範例文章拆解"),
    ]
    out = [f"# {parts[0][0]}\n\n{parts[0][1]}\n"]
    for fn, heading in order:
        p = refs / fn
        if p.exists():
            txt = p.read_text(encoding="utf-8").strip()
            out.append(f"\n\n<!-- SECTION: {fn} -->\n# {heading}\n\n{txt}\n\n---\n")
    return "\n".join(out)


def build_notion_toggle_markdown(skill_dir: Path) -> str:
    """Build Notion-import-friendly Markdown wrapping chapters in <details> toggles."""
    refs = skill_dir / "references"
    order = [
        ("exam-intel.md", "壹、考場情報與時間戰術（120 分鐘配比／行數速算／五大避雷）"),
        ("trend-report.md", "貳、歷屆命題趨勢報告（近 7 年主趨勢與 YoY 差異）"),
        ("theme-taxonomy.md", "參、七大高頻母題分類樹與代表真題"),
        ("structure-templates.md", "肆、短文／長文雙軌結構與萬用句型庫"),
        ("material-bank.md", "伍、一魚多吃素材庫（18 則案例＋6 則個人經驗模板）與 24 則經典名言"),
        ("model-essays.md", "陸、高分範例文章拆解（雙題組＋三大高頻母題）"),
    ]
    out = [
        "# 國考國文作文完全攻略手冊（Notion 可收折匯入版）\n",
        f"> **編譯時間**：{datetime.now().strftime('%Y-%m-%d %H:%M')} ｜ 匯入 Notion 後，各章節將自動呈現金鑰可展開／收折的 Toggle 區塊。\n\n---\n",
    ]
    for fn, heading in order:
        p = refs / fn
        if p.exists():
            txt = p.read_text(encoding="utf-8").strip()
            out.append(f"<details>\n<summary><strong>{heading}</strong></summary>\n\n{txt}\n\n</details>\n")
    return "\n".join(out)


def build_handbook_html(
    skill_dir: Path,
    qs: list[dict],
    window_years: int,
    themes_order: list[str],
    formats_order: list[str],
    theme_tips: dict[str, str],
) -> str:
    refs = skill_dir / "references"
    mat_text = (refs / "material-bank.md").read_text(encoding="utf-8") if (refs / "material-bank.md").exists() else ""
    mod_text = (refs / "model-essays.md").read_text(encoding="utf-8") if (refs / "model-essays.md").exists() else ""

    cases, personal_templates, quotes = parse_material_bank(mat_text)
    model_essays = parse_model_essays(mod_text)

    years = sorted({q["year"] for q in qs})
    max_y = max(years)
    min_active = (max_y - window_years + 1) if window_years > 0 else min(years)

    payload = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "window_years": window_years,
        "min_active_year": min_active,
        "max_year": max_y,
        "years": years,
        "themes": themes_order,
        "formats": formats_order,
        "theme_tips": theme_tips,
        "questions": qs,
        "cases": cases,
        "personal_templates": personal_templates,
        "quotes": quotes,
        "model_essays": model_essays,
    }
    embedded_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    notion_import_md = build_notion_toggle_markdown(skill_dir).replace("</", "<\\/")
    notion_copy_md = build_combined_markdown(skill_dir).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="zh-Hant-TW">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>國考國文作文完全攻略手冊（{min(years)}–{max_y} 年實戰版）</title>
<style>
  :root {{
    --bg: #FAF8F5;
    --surface: #FFFFFF;
    --border: #E7E2D8;
    --ink: #1E3A5F;
    --ink-soft: #2E507B;
    --accent: #C27D2E;
    --accent-bg: #FDF4E7;
    --text: #22252A;
    --muted: #636A75;
    --up: #1E7E48;
    --up-bg: #EAF6EF;
    --down: #B83A3A;
    --down-bg: #FDECEC;
    --c1: #1E3A5F;
    --c2: #4A7298;
    --c3: #C27D2E;
    --c4: #D9A760;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 0; background: var(--bg); color: var(--text);
    font-family: "Noto Sans TC", "Microsoft JhengHei", system-ui, -apple-system, sans-serif;
    line-height: 1.65;
  }}
  .tnum {{ font-variant-numeric: tabular-nums; }}
  header {{
    background: var(--ink); color: #FAF8F5;
    padding: 24px 24px 0; border-bottom: 4px solid var(--accent);
  }}
  .container {{ max-width: 1200px; margin: 0 auto; padding: 0 20px; }}
  header h1 {{
    margin: 0 0 6px; font-family: "Noto Serif TC", "PMingLiU", Georgia, serif;
    font-size: 1.8rem; font-weight: 700; letter-spacing: 0.03em;
  }}
  header .sub {{ color: #D7E1EC; font-size: 0.9rem; display: flex; flex-wrap: wrap; gap: 12px; align-items: center; margin-bottom: 18px; }}
  .badge {{ display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: 0.78rem; font-weight: 600; background: rgba(255,255,255,0.16); color: #FFF; }}
  .nav-tabs {{
    display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px;
  }}
  .nav-tab {{
    background: rgba(255,255,255,0.08); color: #DCE5F0; border: none;
    padding: 10px 16px; border-radius: 8px 8px 0 0; cursor: pointer;
    font-size: 0.92rem; font-weight: 600; font-family: inherit; transition: all 0.15s;
  }}
  .nav-tab:hover {{ background: rgba(255,255,255,0.18); color: #FFF; }}
  .nav-tab.active {{ background: var(--bg); color: var(--ink); }}
  main {{ padding: 24px 0 64px; }}
  .tab-panel {{ display: none; }}
  .tab-panel.active {{ display: block; }}
  .card {{
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 10px; padding: 18px 20px; margin-bottom: 18px;
    box-shadow: 0 1px 3px rgba(30,58,95,0.04);
  }}
  h2.sec-title {{
    font-family: "Noto Serif TC", "PMingLiU", Georgia, serif;
    font-size: 1.25rem; color: var(--ink); margin: 0 0 14px;
    padding-bottom: 8px; border-bottom: 2px solid var(--border);
    display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;
  }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin-bottom: 20px; }}
  .kpi-label {{ font-size: 0.82rem; color: var(--muted); margin-bottom: 4px; }}
  .kpi-val {{ font-size: 1.6rem; font-weight: 700; color: var(--ink); line-height: 1.2; }}
  .kpi-note {{ font-size: 0.78rem; color: var(--muted); margin-top: 4px; }}
  .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-bottom: 18px; }}
  @media (max-width: 860px) {{ .two-col {{ grid-template-columns: 1fr; }} }}
  .timeline-bar {{ display: flex; height: 28px; border-radius: 6px; overflow: hidden; margin: 8px 0 6px; font-size: 0.78rem; font-weight: 600; color: #FFF; }}
  .tl-seg {{ display: flex; align-items: center; justify-content: center; white-space: nowrap; overflow: hidden; padding: 0 6px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.88rem; }}
  th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; vertical-align: top; }}
  th {{ color: var(--muted); font-weight: 600; font-size: 0.82rem; background: #FAF8F5; }}
  td.num, th.num {{ text-align: right; }}
  .controls {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 14px; }}
  select, input[type="text"] {{
    padding: 7px 11px; border: 1px solid var(--border); border-radius: 6px;
    background: #FFF; color: var(--text); font-size: 0.88rem; font-family: inherit;
  }}
  .btn-copy {{
    background: var(--accent-bg); color: #8B5313; border: 1px solid #EBD4B4;
    padding: 3px 10px; border-radius: 5px; font-size: 0.78rem; font-weight: 600;
    cursor: pointer; font-family: inherit;
  }}
  .btn-copy:hover {{ background: #F7E5CA; }}
  .bar-row {{ margin-bottom: 11px; }}
  .bar-head {{ display: flex; justify-content: space-between; font-size: 0.88rem; margin-bottom: 4px; }}
  .bar-track {{ height: 11px; background: #EFECE5; border-radius: 6px; overflow: hidden; }}
  .bar-fill {{ height: 100%; background: var(--ink); border-radius: 6px; }}
  .bar-fill.top3 {{ background: var(--accent); }}
  .stack-row {{ display: flex; align-items: center; gap: 10px; margin-bottom: 8px; font-size: 0.84rem; }}
  .stack-yr {{ width: 46px; font-weight: 600; color: var(--ink); }}
  .stack-bar {{ flex: 1; height: 16px; display: flex; border-radius: 4px; overflow: hidden; background: #EFECE5; }}
  .stack-seg {{ height: 100%; }}
  .legend {{ display: flex; flex-wrap: wrap; gap: 12px; font-size: 0.8rem; color: var(--muted); margin-bottom: 10px; }}
  .legend span {{ display: inline-flex; align-items: center; gap: 5px; }}
  .dot {{ width: 10px; height: 10px; border-radius: 2px; display: inline-block; }}
  .delta {{ display: inline-block; padding: 1px 8px; border-radius: 999px; font-size: 0.78rem; font-weight: 600; }}
  .delta.up {{ background: var(--up-bg); color: var(--up); }}
  .delta.down {{ background: var(--down-bg); color: var(--down); }}
  .delta.flat {{ background: #F1EFEA; color: var(--muted); }}
  .tag {{ display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 0.76rem; font-weight: 600; }}
  .tag-yr {{ background: #EBF0F5; color: var(--ink); }}
  .tag-fmt {{ background: var(--accent-bg); color: #9A5E1A; }}
  .tag-thm {{ background: #F2EFE9; color: #4A4E57; }}
  .tag-arc {{ background: #ECEEF2; color: #636A75; }}
  .case-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 14px; }}
  .case-card {{ border: 1px solid var(--border); border-radius: 9px; padding: 15px 17px; background: #FFF; }}
  .case-card h4 {{ margin: 0 0 6px; color: var(--ink); font-size: 1rem; }}
  .sub-tabs {{ display: flex; gap: 6px; margin: 10px 0 8px; }}
  .sub-tab {{
    padding: 4px 10px; border-radius: 5px; border: 1px solid var(--border);
    background: #FAF8F5; color: var(--muted); font-size: 0.78rem; font-weight: 600; cursor: pointer;
  }}
  .sub-tab.active {{ background: var(--ink); color: #FFF; border-color: var(--ink); }}
  .case-text {{ font-size: 0.88rem; color: #2D3138; background: #FAF8F5; padding: 10px 12px; border-radius: 6px; min-height: 74px; }}
  .tpl-box {{ border-left: 4px solid var(--ink); background: #FAF8F5; padding: 12px 15px; border-radius: 0 8px 8px 0; margin-bottom: 12px; }}
  .tpl-quote {{ background: #FFF; border: 1px dashed var(--accent); padding: 10px 12px; border-radius: 6px; margin-top: 8px; font-size: 0.88rem; display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }}
  .essay-pre {{ font-size: 0.92rem; line-height: 1.75; background: #FAF8F5; padding: 16px 20px; border-radius: 8px; border: 1px solid var(--border); }}
  .essay-h3 {{ font-family: "Noto Serif TC", "PMingLiU", Georgia, serif; color: var(--ink); font-size: 1.08rem; margin: 16px 0 8px; padding-bottom: 4px; border-bottom: 1px solid var(--border); }}
  .essay-quote {{ margin: 10px 0 14px; padding: 12px 16px; background: #FFFFFF; border-left: 4px solid var(--accent); border-radius: 0 6px 6px 0; }}
  .essay-quote p {{ margin: 0 0 8px; }}
  .essay-quote p:last-child {{ margin-bottom: 0; }}
  .essay-list {{ margin: 8px 0 12px; padding-left: 20px; font-size: 0.9rem; }}
  .essay-list li {{ margin-bottom: 4px; }}
  .essay-p {{ margin: 6px 0 10px; }}
  .essay-hr {{ border: none; border-top: 1px dashed var(--border); margin: 16px 0; }}
  .hl-slot {{ background: var(--accent-bg); color: #8B5313; padding: 1px 6px; border-radius: 4px; font-weight: 600; font-size: 0.82rem; }}
  .print-toc {{ display: none; }}
  .toc-list {{ list-style: none; padding: 0; margin: 16px 0 0; }}
  .toc-list li {{ border-bottom: 1px dashed var(--border); padding: 10px 4px; display: flex; justify-content: space-between; align-items: baseline; gap: 12px; }}
  .toc-list a {{ color: var(--ink); font-weight: 700; text-decoration: none; font-size: 1rem; }}
  .toc-sub {{ color: var(--muted); font-size: 0.84rem; }}
  .q-card {{ border: 1px solid var(--border); border-radius: 8px; padding: 13px 16px; background: #FFF; margin-bottom: 10px; }}
  .q-body {{ font-size: 0.88rem; color: #363A42; white-space: pre-wrap; display: none; margin-top: 8px; padding-top: 8px; border-top: 1px dashed var(--border); }}
  .q-card.open .q-body {{ display: block; }}
  .q-toggle {{ background: none; border: none; color: var(--ink-soft); cursor: pointer; font-size: 0.82rem; padding: 0; font-weight: 600; }}
  .header-top {{ display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 14px; }}
  .export-bar {{ display: flex; flex-wrap: wrap; gap: 8px; }}
  .btn-export {{
    background: rgba(255,255,255,0.14); color: #FAF8F5; border: 1px solid rgba(255,255,255,0.28);
    padding: 6px 13px; border-radius: 6px; font-size: 0.84rem; font-weight: 600;
    cursor: pointer; font-family: inherit; transition: background 0.15s;
  }}
  .btn-export:hover {{ background: rgba(255,255,255,0.24); }}
  .btn-export.primary {{ background: var(--accent); border-color: var(--accent); color: #FFF; }}
  .btn-export.primary:hover {{ background: #B06F24; }}
  @media print {{
    * {{ -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; }}
    .nav-tabs, .export-bar, .controls, .btn-copy, .q-toggle {{ display: none !important; }}
    header {{ padding: 16px 20px; }}
    .print-toc {{ display: block !important; page-break-after: always; }}
    .tab-panel {{ display: block !important; page-break-after: always; }}
    .tab-panel:last-of-type {{ page-break-after: auto; }}
    .card, .case-card, .q-card {{ break-inside: avoid; }}
    body {{ background: #FFF; }}
  }}
</style>
</head>
<body>
<header>
  <div class="container">
    <div class="header-top">
      <div>
        <h1>國考國文作文完全攻略手冊</h1>
        <div class="sub">
          <span>收錄年度：<strong class="tnum">{min(years)}–{max_y} 年</strong></span>
          <span class="badge tnum">主趨勢視窗：{min_active}–{max_y} 年（近 {window_years if window_years > 0 else len(years)} 年）</span>
          <span class="badge tnum">18 則萬用素材 · 24 則經典名言</span>
          <span>編譯：{payload["generated_at"]}</span>
        </div>
      </div>
      <div class="export-bar">
        <button class="btn-export primary" onclick="window.print()">📄 一鍵匯出 PDF</button>
        <button class="btn-export" onclick="downloadNotionMd()">⬇️ 下載 Notion (.md)</button>
        <button class="btn-export" onclick="copyNotionMd(this)">📋 複製 Notion 格式</button>
      </div>
    </div>
    <nav class="nav-tabs" id="nav-tabs">
      <button class="nav-tab active" data-tab="intel">1. 考試情報與時間戰術</button>
      <button class="nav-tab" data-tab="trends">2. 歷屆趨勢與跨年對比</button>
      <button class="nav-tab" data-tab="templates">3. 雙軌結構與萬用句型</button>
      <button class="nav-tab" data-tab="materials">4. 素材庫與 24 則名言</button>
      <button class="nav-tab" data-tab="models">5. 高分範例文章拆解</button>
      <button class="nav-tab" data-tab="cram">6. 考前 10 分鐘速查</button>
    </nav>
  </div>
</header>

<main class="container">
  <!-- PRINT-ONLY COVER & CLICKABLE TOC -->
  <section class="print-toc card">
    <h2 class="sec-title" style="font-size:1.5rem;">目錄｜國考國文作文完全攻略手冊</h2>
    <p style="font-size:0.88rem;color:var(--muted);margin-top:0;">
      收錄年度：{min(years)}–{max_y} 年（主趨勢滾動視窗：{min_active}–{max_y} 年）｜編譯日期：{payload["generated_at"]}
    </p>
    <ul class="toc-list">
      <li><a href="#tab-intel">壹、考試情報與時間戰術</a><span class="toc-sub">三大卷別 120 分鐘配比、行數頁數速算、五大避雷清單</span></li>
      <li><a href="#tab-trends">貳、歷屆趨勢與跨年對比</a><span class="toc-sub">七大母題熱度、短文／長文體裁演變、YoY 差異與真題庫</span></li>
      <li><a href="#tab-templates">參、雙軌結構與萬用句型</a><span class="toc-sub">Part A 短文版型、Part B 長文骨架、Part C 雙題防撞檢核</span></li>
      <li><a href="#tab-materials">肆、一魚多吃素材與 24 則名言庫</a><span class="toc-sub">18 則當代經典案例（短文／長文／反思三版本）＋ 24 則名言</span></li>
      <li><a href="#tab-models">伍、高分範例文章拆解</a><span class="toc-sub">112～115 新制雙題組示範與三大高頻母題範文</span></li>
      <li><a href="#tab-cram">陸、考前 10 分鐘速查表</a><span class="toc-sub">實戰口訣、Top 5 百搭名言與七大母題切入策略</span></li>
    </ul>
  </section>

  <!-- TAB 1: EXAM INTEL -->
  <section class="tab-panel active" id="tab-intel">
    <div class="card">
      <h2 class="sec-title">112 新制三大常見卷別：120 分鐘時間戰術</h2>
      <p style="font-size:0.9rem;color:var(--muted);margin-top:0;">112 年起廢除公文，作文佔分拉高至 80%（或 100%）。守住各區塊停損點，是避免寫不完的關鍵：</p>

      <div style="margin-bottom:18px;">
        <strong>卷型 A｜測驗 20 分 ＋ 短文 20～30 分 ＋ 長文 50～60 分（高普考／地特／一般警察主流）</strong>
        <div class="timeline-bar tnum">
          <div class="tl-seg" style="width:12.5%;background:#4A7298;">測驗 15m</div>
          <div class="tl-seg" style="width:18.3%;background:#C27D2E;">短文 22m (350-400字)</div>
          <div class="tl-seg" style="width:65%;background:#1E3A5F;">長文 78m (審題8m + 寫作65m + 潤飾5m / 850-1100字)</div>
          <div class="tl-seg" style="width:4.2%;background:#636A75;">5m</div>
        </div>
      </div>

      <div style="margin-bottom:18px;">
        <strong>卷型 B｜測驗 20 分 ＋ 單篇長文 80 分（部分高普／升資考）</strong>
        <div class="timeline-bar tnum">
          <div class="tl-seg" style="width:12.5%;background:#4A7298;">測驗 15m</div>
          <div class="tl-seg" style="width:83.3%;background:#1E3A5F;">單篇長文 100m (審題10m + 寫作85m + 檢核5m / 1000-1250字)</div>
          <div class="tl-seg" style="width:4.2%;background:#636A75;">5m</div>
        </div>
      </div>

      <div>
        <strong>卷型 C｜雙長文卷 50 分 ＋ 50 分，無測驗（專技高考／司法官／社工師）</strong>
        <div class="timeline-bar tnum">
          <div class="tl-seg" style="width:47.5%;background:#1E3A5F;">第一篇長文 57m (750-900字 · 嚴格停損)</div>
          <div class="tl-seg" style="width:48.3%;background:#C27D2E;">第二篇長文 58m (750-900字)</div>
          <div class="tl-seg" style="width:4.2%;background:#636A75;">5m</div>
        </div>
      </div>
    </div>

    <div class="two-col">
      <div class="card">
        <h2 class="sec-title">申論試卷「行數與頁數」速算</h2>
        <p style="font-size:0.84rem;color:var(--muted);margin-top:0;">國考標準申論紙每頁 <strong>22 行</strong>，每行約書寫 <strong>22～24 字</strong>（以 22 字估算）：</p>
        <table>
          <thead><tr><th>目標字數</th><th class="num">約需行數</th><th class="num">約需頁數</th><th>適用題型</th></tr></thead>
          <tbody>
            <tr><td><strong>350～400 字</strong></td><td class="num tnum">16～18 行</td><td class="num tnum">約 0.8 頁</td><td>新制短文（不可爆頁）</td></tr>
            <tr><td><strong>750～900 字</strong></td><td class="num tnum">34～41 行</td><td class="num tnum">1.6～1.9 頁</td><td>雙篇 50 分制單篇</td></tr>
            <tr><td><strong>900～1150 字</strong></td><td class="num tnum">41～52 行</td><td class="num tnum">2.0～2.4 頁</td><td>60～80 分主力長文</td></tr>
          </tbody>
        </table>
      </div>
      <div class="card">
        <h2 class="sec-title">五大考場失分避雷清單</h2>
        <ol style="font-size:0.88rem;padding-left:20px;margin:0;">
          <li><strong>漏答引導材料小問</strong>：新制常問「作者觀點為何＋舉實例」，沒先回答直接抒發易判偏題。</li>
          <li><strong>短文慢熱破題</strong>：350 字短文開頭寫三行排比，還沒進重點字數就滿了。</li>
          <li><strong>雙題組前後撞素材</strong>：同一份試卷兩題舉同一個人物或名言。</li>
          <li><strong>雙長文頭重腳輕</strong>：第一篇寫 75 分鐘，第二篇只剩 40 分鐘草草收尾。</li>
          <li><strong>高頻錯字與格式失誤</strong>：再接再「厲」、迫不「及」待、按「部」就班、防微杜「漸」。</li>
        </ol>
      </div>
    </div>
  </section>

  <!-- TAB 2: TRENDS -->
  <section class="tab-panel" id="tab-trends">
    <div class="kpi-grid" id="kpi-grid"></div>
    <div class="two-col">
      <div class="card">
        <h2 class="sec-title">七大高頻母題分布 <span style="font-size:0.8rem;color:var(--muted);font-weight:400;">（近 {window_years if window_years > 0 else len(years)} 年主趨勢）</span></h2>
        <div id="theme-bars"></div>
      </div>
      <div class="card">
        <h2 class="sec-title">歷年體裁演變（短文 vs 長文）</h2>
        <div class="legend">
          <span><i class="dot" style="background:var(--c1)"></i>長文-引導論述</span>
          <span><i class="dot" style="background:var(--c2)"></i>長文-傳統命題</span>
          <span><i class="dot" style="background:var(--c3)"></i>短文-閱讀評析</span>
          <span><i class="dot" style="background:var(--c4)"></i>短文-情境應用</span>
        </div>
        <div id="format-stacks"></div>
      </div>
    </div>

    <div class="card">
      <h2 class="sec-title">
        <span>跨年度差異比對器（YoY Diff）</span>
        <div class="controls" style="margin:0;">
          <select id="diff-a"></select>
          <span style="font-size:0.85rem;color:var(--muted);">對比</span>
          <select id="diff-b"></select>
        </div>
      </h2>
      <div style="overflow-x:auto;">
        <table>
          <thead><tr><th>母題／體裁</th><th class="num" id="th-a"></th><th class="num" id="th-b"></th><th class="num">變化幅度</th></tr></thead>
          <tbody id="diff-tbody"></tbody>
        </table>
      </div>
    </div>

    <div class="card">
      <h2 class="sec-title">歷屆真題互動檢索庫 <span id="q-count" style="font-size:0.85rem;color:var(--muted);font-weight:400;"></span></h2>
      <div class="controls">
        <select id="flt-year"><option value="">全部年度</option></select>
        <select id="flt-theme"><option value="">全部母題</option></select>
        <select id="flt-fmt"><option value="">全部體裁</option></select>
        <input type="text" id="flt-kw" placeholder="搜尋題目或關鍵字..." style="min-width:210px;" />
        <label style="font-size:0.86rem;color:var(--muted);display:inline-flex;align-items:center;gap:6px;cursor:pointer;">
          <input type="checkbox" id="flt-archive" checked /> 顯示 {min_active} 年以前歷史封存
        </label>
      </div>
      <div id="q-list"></div>
    </div>
  </section>

  <!-- TAB 3: TEMPLATES -->
  <section class="tab-panel" id="tab-templates">
    <div class="card">
      <h2 class="sec-title">Part A：短篇精準打擊版型（350～400 字 / 20～30 分）</h2>
      <p style="font-size:0.88rem;color:var(--muted);margin-top:0;">鐵律：禁止慢熱開頭！第 1 句直接破題表態，把 70% 字數留給論證與實例。</p>

      <div class="tpl-box">
        <strong>版型 A1：觀點摘要 ＋ 個人啟發型</strong>（第1段摘要破題 110字 → 第2段短文濃縮案例 170字 → 第3段精簡收束 80字）
        <div class="tpl-quote">
          <span>「【引文作者】所揭示的核心觀點，在於『【15字內核心主張】』。這段論述打破了世人慣於【常見迷思】的盲點，提醒我們唯有【核心作為】，方能真正【達成價值】。」</span>
          <button class="btn-copy" onclick="copyText(this)">複製</button>
        </div>
      </div>

      <div class="tpl-box">
        <strong>版型 A2：限定列舉 ／ 實例對策型</strong>（第1段總原則 70字 → 第2段「首先…其次…再者…」分點實例 240字 → 第3段總結 60字）
        <div class="tpl-quote">
          <span>「面對【題目挑戰】，徒有口號無濟於事，關鍵在於『【核心原則】』的具體實踐。以【實例名稱】為例，透過【作法一】與【作法二】，成功將【問題】轉化為【成果】。」</span>
          <button class="btn-copy" onclick="copyText(this)">複製</button>
        </div>
      </div>

      <div class="tpl-box">
        <strong>版型 A3：概念辨析 ＋ 立場表態型</strong>（第1段亮明立場 80字 → 第2段簡短讓步後轉折論證 210字 → 第3段定調 70字）
        <div class="tpl-quote">
          <span>「對於『【爭議說法】』之論斷，我認為其精準切中了【現象核心】。固然，外在環境的【客觀因素】不容忽視；然而，若忽略了內在的【關鍵本質】，往往正是問題滋生的根源。」</span>
          <button class="btn-copy" onclick="copyText(this)">複製</button>
        </div>
      </div>
    </div>

    <div class="card">
      <h2 class="sec-title">Part B：長篇高分論證版型（800～1200 字 / 50～80 分）</h2>
      <div class="tpl-box">
        <strong>開頭破題 B-O1：引導材料轉化法（新制閱讀引導題首選）</strong>
        <div class="tpl-quote">
          <span>「【題幹故事／實驗】看似日常，實則映照出當代社會最深刻的課題——『【核心命題】』。當外在環境劇烈變動，人們往往習於【舊有慣性】，卻忽略了真正決定成敗的，始終在於我們是否具備【核心素養】。」</span>
          <button class="btn-copy" onclick="copyText(this)">複製</button>
        </div>
      </div>
      <div class="tpl-box">
        <strong>中段骨架 B-M1（三層遞進：個人修為 → 組織職場 → 公共社會）｜B-M2（正反合辯證：肯定 → 隱憂 → 平衡解方）</strong>
        <div class="tpl-quote">
          <span>過渡金句：「推己及人，當這份素養走出個人心境，進入群體協作與公共治理時，更顯其關鍵價值。」</span>
          <button class="btn-copy" onclick="copyText(this)">複製</button>
        </div>
      </div>
      <div class="tpl-box">
        <strong>結尾昇華版型（扣回首段意象 ＋ 公務願景收束）</strong>
        <div class="tpl-quote">
          <span>「總而言之，『【題目核心】』並非高不可攀的道德口號，而是日復一日在選擇與實踐中累積的功夫。唯有在個人層面【動詞＋作為】，進而在公共事務中秉持【公共價值】，方能在變動時代裡站穩腳跟。」</span>
          <button class="btn-copy" onclick="copyText(this)">複製</button>
        </div>
      </div>
    </div>

    <div class="card">
      <h2 class="sec-title">Part C：雙題組「防撞素材」互斥檢核</h2>
      <ul style="font-size:0.88rem;margin:0;padding-left:20px;">
        <li><strong>案例錯位</strong>：第一題用當代／台灣案例，第二題改用歷史人物／西方實驗，絕不重複同一編號（<span class="hl-slot">M01–M18</span>）。</li>
        <li><strong>開頭錯位</strong>：第一題短文採結論先行，第二題長文採引導材料轉化或現象對比。</li>
        <li><strong>視角錯位</strong>：第一題聚焦「個人心理與微觀選擇」，第二題拉高至「制度設計與公共治理」。</li>
      </ul>
    </div>
  </section>

  <!-- TAB 4: MATERIALS & QUOTES -->
  <section class="tab-panel" id="tab-materials">
    <div class="card">
      <h2 class="sec-title">一魚多吃精選素材庫（18 則） <span id="m-count" style="font-size:0.85rem;color:var(--muted);font-weight:400;"></span></h2>
      <div class="controls">
        <select id="m-flt-theme"><option value="">全部母題篩選</option></select>
        <input type="text" id="m-flt-kw" placeholder="搜尋人物、案例關鍵字..." style="min-width:220px;" />
      </div>
      <div class="case-grid" id="case-grid"></div>
    </div>

    <div class="card">
      <h2 class="sec-title">個人經驗萬用敘事模板（6 則，支援插槽替換） <span id="p-count" style="font-size:0.85rem;color:var(--muted);font-weight:400;"></span></h2>
      <p style="font-size:0.86rem;color:var(--muted);margin-top:0;">只要將高亮的 <span class="hl-slot">【...】</span> 括號替換成自己的真實小事（童年、求學、家庭或職場經驗），就能寫出有溫度且不撞稿的個人段落。</p>
      <div class="controls">
        <select id="p-flt-theme"><option value="">全部母題篩選</option></select>
        <input type="text" id="p-flt-kw" placeholder="搜尋經驗情境關鍵字..." style="min-width:220px;" />
      </div>
      <div class="case-grid" id="personal-grid"></div>
    </div>

    <div class="card">
      <h2 class="sec-title">高泛用經典與現代名言庫（24 則） <span id="qt-count" style="font-size:0.85rem;color:var(--muted);font-weight:400;"></span></h2>
      <div class="controls">
        <select id="qt-flt-theme"><option value="">全部母題篩選</option></select>
        <input type="text" id="qt-flt-kw" placeholder="搜尋名言、出處或套用句..." style="min-width:220px;" />
      </div>
      <div style="overflow-x:auto;">
        <table>
          <thead><tr><th>編號</th><th>名言出處與原文</th><th>適用母題</th><th>考場直接套用句型</th><th></th></tr></thead>
          <tbody id="quote-tbody"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- TAB 5: MODEL ESSAYS -->
  <section class="tab-panel" id="tab-models">
    <div id="model-list"></div>
  </section>

  <!-- TAB 6: CRAM SHEET -->
  <section class="tab-panel" id="tab-cram">
    <div class="two-col">
      <div class="card">
        <h2 class="sec-title">考前 10 分鐘口訣</h2>
        <ol style="font-size:0.9rem;padding-left:20px;margin:0;">
          <li><strong>看題先分軌</strong>：短文直球不鋪陳（18 行內），長文三層或正反合（寫滿 2 頁）。</li>
          <li><strong>引導題必扣題幹</strong>：開頭先點出題幹故事或實驗，再展開論點。</li>
          <li><strong>雙題組必錯開</strong>：一題現代／運動，一題歷史／實驗，絕不撞素材。</li>
          <li><strong>公務視角加分</strong>：長文第三段或結尾適度拉高到「程序正義、公共信任、當責服務」。</li>
        </ol>
      </div>
      <div class="card">
        <h2 class="sec-title">萬用百搭名言 Top 5（最後一眼速記）</h2>
        <ul style="font-size:0.88rem;padding-left:20px;margin:0;">
          <li><strong>《論語》</strong>：「知之為知之，不知為不知，是知也。」（思辨／查證）</li>
          <li><strong>《論語》</strong>：「民無信不立。」／「君子和而不同。」（公僕倫理／溝通）</li>
          <li><strong>朱熹</strong>：「問渠那得清如許，為有源頭活水來。」（閱讀／創新）</li>
          <li><strong>《易經》</strong>：「窮則變，變則通，通則久。」（變革／調適）</li>
          <li><strong>羅曼・羅蘭</strong>：「認清生活的真相後，依然熱愛生活。」（韌性／逆境）</li>
        </ul>
      </div>
    </div>
    <div class="card">
      <h2 class="sec-title">七大母題考場切入策略速查</h2>
      <div id="cram-tips"></div>
    </div>
  </section>
</main>

<script id="hb-notion-import" type="text/plain">{notion_import_md}</script>
<script id="hb-notion-copy" type="text/plain">{notion_copy_md}</script>
<script id="hb-data" type="application/json">{embedded_json}</script>
<script>
const DATA = JSON.parse(document.getElementById("hb-data").textContent);
const QS = DATA.questions;
const ACTIVE = QS.filter(q => q.year >= DATA.min_active_year);

// Nav tabs
document.querySelectorAll(".nav-tab").forEach(btn => {{
  btn.onclick = () => {{
    document.querySelectorAll(".nav-tab").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach(p => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
  }};
}});

function esc(s) {{
  return String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
}}

function safeCopy(txt, btn) {{
  const flash = () => {{
    if (!btn) return;
    const old = btn.textContent;
    btn.textContent = "已複製 ✓";
    setTimeout(() => btn.textContent = old, 1400);
  }};
  if (navigator.clipboard && window.isSecureContext) {{
    navigator.clipboard.writeText(txt).then(flash).catch(() => fallbackCopy(txt, flash));
  }} else {{
    fallbackCopy(txt, flash);
  }}
}}

function fallbackCopy(txt, cb) {{
  const ta = document.createElement("textarea");
  ta.value = txt;
  ta.style.position = "fixed";
  ta.style.left = "-9999px";
  document.body.appendChild(ta);
  ta.select();
  try {{ document.execCommand("copy"); if (cb) cb(); }} catch (e) {{}}
  document.body.removeChild(ta);
}}

function copyText(btn) {{
  const span = btn.parentElement.querySelector("span");
  safeCopy(span ? span.textContent : "", btn);
}}

function copyQuote(btn) {{
  const row = btn.closest("tr");
  const txt = row && row.children[3] ? row.children[3].textContent : "";
  safeCopy(txt, btn);
}}

function downloadNotionMd() {{
  const md = document.getElementById("hb-notion-import").textContent;
  const blob = new Blob([md], {{ type: "text/markdown;charset=utf-8" }});
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "國考國文作文完全攻略手冊_Notion可收折版.md";
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}}

function copyNotionMd(btn) {{
  const md = document.getElementById("hb-notion-copy").textContent;
  safeCopy(md, btn);
}}

function calcStats(list) {{
  const denom = list.length || 1;
  const themes = {{}}, formats = {{}};
  DATA.themes.forEach(t => themes[t] = 0);
  DATA.formats.forEach(f => formats[f] = 0);
  const papers = new Set(), dualPapers = new Set();
  list.forEach(q => {{
    themes[q.theme] = (themes[q.theme] || 0) + 1;
    formats[q.format] = (formats[q.format] || 0) + 1;
    papers.add(q.paper_id);
    if (q.is_dual_paper) dualPapers.add(q.paper_id);
  }});
  return {{ total: list.length, denom, papers: papers.size, dualPapers: dualPapers.size, themes, formats }};
}}

function renderTrends() {{
  const s = calcStats(ACTIVE);
  const newEra = QS.filter(q => q.year >= 112);
  const newPapers = new Set(newEra.map(q => q.paper_id)).size;
  const newDual = new Set(newEra.filter(q => q.is_dual_paper).map(q => q.paper_id)).size;
  const dualPct = newPapers ? ((newDual / newPapers) * 100).toFixed(1) : "0.0";
  const top3 = [...DATA.themes].sort((a,b) => s.themes[b] - s.themes[a]).slice(0,3);
  const top3Pct = ((top3.reduce((acc,t) => acc + s.themes[t], 0) / s.denom) * 100).toFixed(1);

  document.getElementById("kpi-grid").innerHTML = [
    {{ label: `主視窗收錄 (${{DATA.min_active_year}}–${{DATA.max_year}}年)`, val: `${{s.total}} 題`, note: `來自 ${{s.papers}} 份試卷（全庫 ${{QS.length}} 題）` }},
    {{ label: "112+ 新制雙題組佔比", val: `${{dualPct}}%`, note: `${{newDual}} / ${{newPapers}} 份新制試卷採雙題制` }},
    {{ label: "前三大母題集中度", val: `${{top3Pct}}%`, note: top3.map(t => t.slice(0,4)).join(" · ") }},
    {{ label: "歷史封存題庫", val: `${{QS.length - ACTIVE.length}} 題`, note: `${{DATA.min_active_year}} 年以前（不計入主趨勢，保留檢索）` }},
  ].map(c => `<div class="card"><div class="kpi-label">${{c.label}}</div><div class="kpi-val tnum">${{c.val}}</div><div class="kpi-note">${{c.note}}</div></div>`).join("");

  const sorted = [...DATA.themes].sort((a,b) => s.themes[b] - s.themes[a]);
  const maxVal = Math.max(...sorted.map(t => s.themes[t]), 1);
  document.getElementById("theme-bars").innerHTML = sorted.map((t, idx) => {{
    const cnt = s.themes[t], pct = (cnt / s.denom * 100).toFixed(1), w = (cnt / maxVal * 100).toFixed(1);
    return `<div class="bar-row"><div class="bar-head"><span>${{idx+1}}. ${{t}}</span><strong class="tnum">${{cnt}} 題 (${{pct}}%)</strong></div><div class="bar-track"><div class="bar-fill ${{idx < 3 ? 'top3' : ''}}" style="width:${{w}}%"></div></div></div>`;
  }}).join("");

  const colors = {{ "長文-引導論述": "var(--c1)", "長文-傳統命題": "var(--c2)", "短文-閱讀評析": "var(--c3)", "短文-情境應用": "var(--c4)" }};
  document.getElementById("format-stacks").innerHTML = [...DATA.years].reverse().map(yr => {{
    const ls = QS.filter(q => q.year === yr);
    const st = calcStats(ls);
    const segs = DATA.formats.map(f => `<div class="stack-seg" style="width:${{(st.formats[f]/st.denom*100).toFixed(1)}}%;background:${{colors[f]}}" title="${{yr}}年 ${{f}}: ${{st.formats[f]}}題"></div>`).join("");
    const shortCnt = st.formats["短文-閱讀評析"] + st.formats["短文-情境應用"];
    return `<div class="stack-row"><span class="stack-yr tnum">${{yr}}年</span><div class="stack-bar">${{segs}}</div><span class="tnum" style="width:78px;text-align:right;color:var(--muted);">${{st.total}}題(短${{shortCnt}})</span></div>`;
  }}).join("");

  const selA = document.getElementById("diff-a"), selB = document.getElementById("diff-b");
  const opts = [...[...DATA.years].reverse().map(y => ({{ val: `y:${{y}}`, label: `${{y}} 年度` }})), {{ val: "era:new", label: "112+ 新制整體" }}, {{ val: "era:old", label: "107–111 舊制整體" }}];
  const htmlOpts = opts.map(o => `<option value="${{o.val}}">${{o.label}}</option>`).join("");
  selA.innerHTML = htmlOpts; selB.innerHTML = htmlOpts;
  selA.value = `y:${{DATA.max_year}}`;
  selB.value = `y:${{DATA.years.includes(DATA.max_year - 1) ? DATA.max_year - 1 : DATA.years[0]}}`;
  const pickSlice = val => val === "era:new" ? QS.filter(q => q.year >= 112) : (val === "era:old" ? QS.filter(q => q.year < 112) : QS.filter(q => q.year === parseInt(val.split(":")[1], 10)));
  const drawDiff = () => {{
    document.getElementById("th-a").textContent = selA.options[selA.selectedIndex].text;
    document.getElementById("th-b").textContent = selB.options[selB.selectedIndex].text;
    const sa = calcStats(pickSlice(selA.value)), sb = calcStats(pickSlice(selB.value));
    const rows = [
      ...DATA.themes.map(t => ({{ name: t, ca: sa.themes[t], cb: sb.themes[t], pa: sa.themes[t]/sa.denom*100, pb: sb.themes[t]/sb.denom*100 }})),
      ...DATA.formats.map(f => ({{ name: `[體裁] ${{f}}`, ca: sa.formats[f], cb: sb.formats[f], pa: sa.formats[f]/sa.denom*100, pb: sb.formats[f]/sb.denom*100 }})),
    ];
    document.getElementById("diff-tbody").innerHTML = rows.map(r => {{
      const d = r.pa - r.pb;
      const cls = d > 0.05 ? "up" : (d < -0.05 ? "down" : "flat");
      const txt = d > 0.05 ? `↑ +${{d.toFixed(1)}}%` : (d < -0.05 ? `↓ ${{d.toFixed(1)}}%` : "— 0.0%");
      return `<tr><td>${{r.name}}</td><td class="num tnum">${{r.pa.toFixed(1)}}% (${{r.ca}})</td><td class="num tnum">${{r.pb.toFixed(1)}}% (${{r.cb}})</td><td class="num"><span class="delta ${{cls}} tnum">${{txt}}</span></td></tr>`;
    }}).join("");
  }};
  selA.onchange = drawDiff; selB.onchange = drawDiff; drawDiff();

  const fy = document.getElementById("flt-year"), ft = document.getElementById("flt-theme"), ff = document.getElementById("flt-fmt"), fkw = document.getElementById("flt-kw"), farc = document.getElementById("flt-archive");
  fy.innerHTML += [...DATA.years].reverse().map(y => `<option value="${{y}}">${{y}} 年</option>`).join("");
  ft.innerHTML += DATA.themes.map(t => `<option value="${{t}}">${{t}}</option>`).join("");
  ff.innerHTML += DATA.formats.map(f => `<option value="${{f}}">${{f}}</option>`).join("");
  const drawExplorer = () => {{
    const y = fy.value, t = ft.value, f = ff.value, kw = fkw.value.trim().toLowerCase(), showArc = farc.checked;
    const filtered = QS.filter(q => (showArc || q.year >= DATA.min_active_year) && (!y || String(q.year) === y) && (!t || q.theme === t) && (!f || q.format === f) && (!kw || `${{q.title}} ${{q.text}} ${{q.exam}}`.toLowerCase().includes(kw))).slice().reverse();
    document.getElementById("q-count").textContent = `顯示 ${{Math.min(filtered.length, 60)}} / 共符合 ${{filtered.length}} 題`;
    document.getElementById("q-list").innerHTML = filtered.slice(0, 60).map(q => {{
      const isArc = q.year < DATA.min_active_year, pts = q.points ? ` · ${{q.points}}分` : "";
      const title = q.title ? `《${{esc(q.title)}}》` : esc(q.text.replace(/\\s+/g," ").slice(0, 48)) + "…";
      return `<div class="q-card"><div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:6px;"><span class="tag tag-yr tnum">${{q.year}}年${{pts}}</span><span class="tag tag-fmt">${{esc(q.format)}}</span><span class="tag tag-thm">${{esc(q.theme)}}</span>${{isArc ? '<span class="tag tag-arc">歷史封存</span>' : ''}}<span style="color:var(--muted);font-size:0.78rem;">${{esc(q.exam.replace(/_試題\\.pdf|_混合試題\\.pdf/g,""))}}</span></div><div style="font-weight:700;color:var(--ink);margin-bottom:4px;">${{title}}</div><button class="q-toggle" onclick="this.parentElement.classList.toggle('open'); this.textContent = this.parentElement.classList.contains('open') ? '收合完整題幹 ▲' : '展開完整題幹 ▼';">展開完整題幹 ▼</button><div class="q-body">${{esc(q.text)}}</div></div>`;
    }}).join("") || `<div style="color:var(--muted);padding:12px;">查無符合條件的題目。</div>`;
  }};
  [fy, ft, ff, farc].forEach(el => el.onchange = drawExplorer); fkw.oninput = drawExplorer; drawExplorer();
}}

function renderMaterials() {{
  const mft = document.getElementById("m-flt-theme"), mkw = document.getElementById("m-flt-kw");
  const pft = document.getElementById("p-flt-theme"), pkw = document.getElementById("p-flt-kw");
  const qft = document.getElementById("qt-flt-theme"), qkw = document.getElementById("qt-flt-kw");
  DATA.themes.forEach(t => {{
    mft.innerHTML += `<option value="${{t}}">${{t}}</option>`;
    pft.innerHTML += `<option value="${{t}}">${{t}}</option>`;
    qft.innerHTML += `<option value="${{t}}">${{t}}</option>`;
  }});

  const hlSlots = txt => esc(txt).replace(/【([^】]+)】/g, '<span class="hl-slot">【$1】</span>');

  const drawCases = () => {{
    const t = mft.value, kw = mkw.value.trim().toLowerCase();
    const list = DATA.cases.filter(c => (!t || c.themes.includes(t)) && (!kw || `${{c.id}} ${{c.title}} ${{c.short}} ${{c.long}}`.toLowerCase().includes(kw)));
    document.getElementById("m-count").textContent = `顯示 ${{list.length}} / ${{DATA.cases.length}} 則`;
    document.getElementById("case-grid").innerHTML = list.map(c => `
      <div class="case-card">
        <h4><span class="tag tag-yr tnum" style="margin-right:6px;">${{c.id}}</span>${{esc(c.title)}}</h4>
        <div style="display:flex;flex-wrap:wrap;gap:5px;margin-bottom:6px;">${{c.themes.map(th => `<span class="tag tag-thm">${{esc(th)}}</span>`).join("")}}</div>
        <div class="sub-tabs">
          <button class="sub-tab active" onclick="switchCaseTab(this, '${{c.id}}', 'short')">短文濃縮版</button>
          <button class="sub-tab" onclick="switchCaseTab(this, '${{c.id}}', 'long')">長文展開版</button>
          <button class="sub-tab" onclick="switchCaseTab(this, '${{c.id}}', 'counter')">反思切入</button>
        </div>
        <div class="case-text" id="ct-${{c.id}}">${{esc(c.short)}}</div>
      </div>
    `).join("");
  }};

  window.switchCaseTab = (btn, id, mode) => {{
    btn.parentElement.querySelectorAll(".sub-tab").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    const c = DATA.cases.find(x => x.id === id);
    document.getElementById("ct-" + id).textContent = c ? c[mode] : "";
  }};

  const drawPersonal = () => {{
    const t = pft.value, kw = pkw.value.trim().toLowerCase();
    const list = (DATA.personal_templates || []).filter(p => (!t || p.themes.includes(t)) && (!kw || `${{p.id}} ${{p.title}} ${{p.short}} ${{p.long}} ${{p.tip}}`.toLowerCase().includes(kw)));
    document.getElementById("p-count").textContent = `顯示 ${{list.length}} / ${{(DATA.personal_templates || []).length}} 則`;
    document.getElementById("personal-grid").innerHTML = list.map(p => `
      <div class="case-card">
        <h4><span class="tag tag-fmt tnum" style="margin-right:6px;">${{p.id}}</span>${{esc(p.title)}}</h4>
        <div style="display:flex;flex-wrap:wrap;gap:5px;margin-bottom:6px;">${{p.themes.map(th => `<span class="tag tag-thm">${{esc(th)}}</span>`).join("")}}</div>
        <div class="sub-tabs">
          <button class="sub-tab active" onclick="switchPersonalTab(this, '${{p.id}}', 'short')">短文濃縮版</button>
          <button class="sub-tab" onclick="switchPersonalTab(this, '${{p.id}}', 'long')">長文展開版</button>
          <button class="sub-tab" onclick="switchPersonalTab(this, '${{p.id}}', 'tip')">個人化替換提示</button>
        </div>
        <div class="case-text" id="pt-${{p.id}}">${{hlSlots(p.short)}}</div>
      </div>
    `).join("");
  }};

  window.switchPersonalTab = (btn, id, mode) => {{
    btn.parentElement.querySelectorAll(".sub-tab").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    const p = (DATA.personal_templates || []).find(x => x.id === id);
    document.getElementById("pt-" + id).innerHTML = p ? hlSlots(p[mode]) : "";
  }};

  const drawQuotes = () => {{
    const t = qft.value, kw = qkw.value.trim().toLowerCase();
    const list = DATA.quotes.filter(q => (!t || q.theme.includes(t)) && (!kw || `${{q.id}} ${{q.source}} ${{q.sentence}}`.toLowerCase().includes(kw)));
    document.getElementById("qt-count").textContent = `顯示 ${{list.length}} / ${{DATA.quotes.length}} 則`;
    document.getElementById("quote-tbody").innerHTML = list.map(q => `
      <tr>
        <td class="tnum" style="font-weight:700;color:var(--ink);">${{q.id}}</td>
        <td>${{q.source_html}}</td>
        <td><span class="tag tag-thm">${{esc(q.theme)}}</span></td>
        <td><span>${{esc(q.sentence)}}</span></td>
        <td><button class="btn-copy" onclick="copyQuote(this)">複製</button></td>
      </tr>
    `).join("");
  }};

  mft.onchange = drawCases; mkw.oninput = drawCases; drawCases();
  pft.onchange = drawPersonal; pkw.oninput = drawPersonal; drawPersonal();
  qft.onchange = drawQuotes; qkw.oninput = drawQuotes; drawQuotes();
}}

function renderModels() {{
  document.getElementById("model-list").innerHTML = DATA.model_essays.map(m => {{
    return `<div class="card"><h2 class="sec-title">${{esc(m.title)}}</h2><div class="essay-pre">${{m.body_html}}</div></div>`;
  }}).join("");
}}

function renderCram() {{
  document.getElementById("cram-tips").innerHTML = DATA.themes.map(t => `
    <div style="border-left:4px solid var(--accent);padding:8px 12px;margin-bottom:8px;background:#FAF8F5;border-radius:0 6px 6px 0;">
      <strong style="color:var(--ink);">${{t}}</strong>：${{DATA.theme_tips[t]}}
    </div>
  `).join("");
}}

renderTrends();
renderMaterials();
renderModels();
renderCram();
</script>
</body>
</html>
"""
